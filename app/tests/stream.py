"""The live picture as HD3.03.03.00 writes it, with ffmpeg's test pictures in it.

* the tables are the camera's own bytes, made by running its code.  The first entry of the first table is not the film but 0x1F
* a picture is one PES packet, its last transport packet is filled up (C03A9234)
* eight pictures are one piece, or as many as there are from one whole picture to the next (firmware/src/view.py).  Each piece begins with a
  whole picture, but only every second one with an IDR, from which a player can start: so it is in the small films of the original
* 16 file names take turns (1 to 16, C02EF2B8) and are written over in place; the list names the newest eight and appears when there are that many.
  Its sequence number is the number in the first name, so it goes round too
"""
import subprocess
import tempfile
import threading
from collections import deque
from pathlib import Path

TABLES = b"".join(bytes.fromhex(x).ljust(188, b"\xff") for x in (
    "474000100000b0110000c100000000e01f0001e100235aab82",
    "474100100002b0350001c10000f001f00c050448444d5688040ffffcfc1bf011f012051048444d56ff1b002f00000000000000000ff100f00083b0c276",
    "47401f10007ff019ffffc10000f00a6308c0afc8ffffffffff00018000aeb43a35"))
CLOCK, VIDEO, SOUND = 0x1001, 0x1011, 0x1100
RING, LISTED, EACH = 16, 8, 8
SILENCE = bytes.fromhex("fff14c80021ffc" "210049900219002380")     # one AAC frame, 1024 samples at 48 kHz


def units(annexb):
    """the NAL units of a picture, without start codes"""
    return [u.rstrip(b"\0") for u in annexb.split(b"\0\0\1")[1:]]


def golomb(bits, at):
    n = bits.index("1", at) - at
    return at + 2 * n + 1


def later(unit, more=EACH):
    """picture 0..7 of a group becomes picture 8..15 of a longer one: frame_num + 8, and an IDR becomes an ordinary whole picture.
    Only for the encoder settings below: one reference, picture order type 2, four bits of frame_num, CAVLC"""
    head, bits = unit[0], bin(int.from_bytes(b"\1" + unescape(unit[1:]), "big"))[3:]
    at = golomb(bits, golomb(bits, golomb(bits, 0)))
    front, rest = bits[:at] + format(int(bits[at:at + 4], 2) + more, "04b"), bits[at + 4:]
    if head & 31 == 5:
        head, rest = head & 0xE0 | 1, "0" + rest[golomb(rest, 0) + 2:]
    bits = (front + rest).rstrip("0")
    bits += "0" * (-len(bits) % 8)
    return bytes([head]) + escape(int("1" + bits, 2).to_bytes(len(bits) // 8 + 1, "big")[1:])


def unescape(b):
    out, zeros = bytearray(), 0
    for x in b:
        if zeros >= 2 and x == 3:
            zeros = 0
            continue
        zeros = zeros + 1 if x == 0 else 0
        out.append(x)
    return bytes(out)


def escape(b):
    out, zeros = bytearray(), 0
    for x in b:
        if zeros >= 2 and x <= 3:
            out.append(3)
            zeros = 0
        zeros = zeros + 1 if x == 0 else 0
        out.append(x)
    return bytes(out)


def encoder(size, fps, live, seconds=None, each=EACH, kbit=600):
    """whole pictures every eight, no pictures that look ahead"""
    return ["ffmpeg", "-v", "error", *(["-re"] if live else []), "-f", "lavfi", "-i", "testsrc2=s=%s:r=%s%s" % (size, fps, ":d=%g" % seconds if seconds else ""), "-c:v", "libx264", "-profile:v", "main", "-preset", "veryfast", "-tune", "zerolatency",
            "-pix_fmt", "yuv420p", "-b:v", "%dk" % kbit, "-maxrate", "%dk" % kbit, "-bufsize", "%dk" % (kbit / 2), "-x264-params", "aud=1:cabac=0:bframes=0:ref=1:keyint=%d:min-keyint=%d:scenecut=0:8x8dct=0:weightp=0:sliced-threads=0:threads=1" % (each, each), "-flush_packets", "1", "-f", "h264", "-"]


def shots(source, each=EACH):
    """reads the encoder's output -> (number, NAL units), one picture after the other, as the camera has them"""
    mark, kept, n = b"\0\0\0\1\x09", b"", 0
    while True:
        new = source.read1(65536)
        kept += new
        parts = kept.split(mark)
        kept = parts.pop() if new else b""
        for p in parts:
            if not p:
                continue
            nal = units(p[1:])
            if n % (2 * each) >= each:
                nal = [later(u, each) for u in nal if u[0] & 31 in (1, 5)]
            yield n, [u for u in nal if u[0] & 31 != 6]
            n += 1
        if not new:
            return


class Writer:
    def __init__(self, step=3003, start=126000):
        self.step, self.start, self.heard, self.count = step, start, start, {}

    def stamp(self, t):
        return bytes([0x21 | t >> 29 & 14, t >> 22 & 255, t >> 14 & 254 | 1, t >> 7 & 255, t << 1 & 254 | 1])

    def packets(self, pid, pes):
        out = b""
        for at in range(0, len(pes), 184):
            part = pes[at:at + 184]
            n = self.count[pid] = self.count.get(pid, -1) + 1 & 15
            room = 184 - len(part)
            fill = (bytes([room - 1 & 255]) + b"\0" + b"\xff" * (room - 2))[:room]
            out += bytes([0x47, (0 if at else 0x40) | pid >> 8, pid & 255, (0x30 if room else 0x10) | n]) + fill + part
        return out

    def piece(self, group):
        """group: [(number, NAL units)] -> the bytes of one file"""
        out = TABLES
        for n, nal in group:
            t = self.start + int(n * self.step)
            if n % 2 == 0:
                c = t - 9000
                out += bytes([0x47, CLOCK >> 8, CLOCK & 255, 0x20, 0xB7, 0x10]) + (c << 15 | 0x7E00).to_bytes(6, "big") + b"\xff" * 176
            whole = any(u[0] & 31 == 5 for u in nal) or n == group[0][0]
            data = b"\0\0\0\1\x09" + (b"\x10" if whole else b"\x30") + b"\0" + b"".join(b"\0\0\0\1" + u for u in nal)
            out += self.packets(VIDEO, b"\0\0\1\xe0\0\0\x85\x80\5" + self.stamp(t) + data)
            sound, at = b"", self.heard
            while self.heard <= t:
                sound += SILENCE
                self.heard += 1920
            if sound:
                out += self.packets(SOUND, b"\0\0\1\xc0" + (len(sound) + 8).to_bytes(2, "big") + b"\x85\x80\5" + self.stamp(at) + sound)
        return out


def pieces(size, seconds, fps="30000/1001", step=3003, each=EACH):
    """for tests -> the plain H.264 of the encoder, the camera's pieces"""
    raw = subprocess.run(encoder(size, fps, False, seconds, each), capture_output=True, check=True).stdout
    with tempfile.TemporaryFile() as f:
        f.write(raw)
        f.seek(0)
        all_, w = list(shots(f, each)), Writer(step)
    return raw, [w.piece(all_[i:i + each]) for i in range(0, len(all_), each)]


class Preview(threading.Thread):
    """writes pieces and list into the folder until it is told to stop"""

    def __init__(self, folder, size, fps="30000/1001", each=EACH, kbit=600):
        super().__init__(daemon=True)
        step = {"30000/1001": 3003, "25": 3600, "24000/1001": 3753.75}[fps]
        self.folder, self.writer, self.size, self.each = Path(folder), Writer(step), size, each
        self.seconds = step * each / 90000
        self.encoder = subprocess.Popen(encoder(size, fps, True, None, each, kbit), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        self.over, self.count, self.recent = False, 0, deque(maxlen=64)      # recent: for the push program, (number, NAL units, time)
        self.start()

    def run(self):
        group = []
        for shot in shots(self.encoder.stdout, self.each):
            if self.over:
                return
            group.append(shot)
            self.recent.append((*shot, self.writer.start + int(shot[0] * self.writer.step)))
            if len(group) < self.each:
                continue
            (self.folder / ("amba_hls-%d.ts" % (self.count % RING + 1))).write_bytes(self.writer.piece(group))
            group = []
            self.count += 1
            if self.count >= LISTED:
                first = self.count - LISTED
                (self.folder / "amba.m3u8").write_text("#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXT-X-VERSION:3\n#EXT-X-ALLOW-CACHE:NO\n#EXT-X-MEDIA-SEQUENCE:%d\n" % (first % RING + 1)
                                                       + "".join("#EXTINF:%.5f,\namba_hls-%d.ts\n" % (self.seconds, i % RING + 1) for i in range(first, self.count)), newline="\n")

    def stop(self):
        self.over = True
        self.encoder.kill()
        self.encoder.wait()
        self.join()
