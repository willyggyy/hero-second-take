"""A HERO3 Black made of its own firmware, for testing the app without the camera.

* camera/.. commands are answered by the original machine code of HD3.03.03.00, run by firmware/tests/armemu.py
* /gp/gpExec follows the disassembled original (parameter order, lengths, decoding, quotes)
* start.sh and api.sh are the real files from the card, run by a real shell; only paths, mount and live are redirected
* app/live is a program for the camera's processor.  Camera.program and Camera.pushing do its work here, firmware/tests/test_live.py tries the program itself
* the scripts on the card run in the original's own shell with its rules for tasks (firmware/tests/camshell.py), when it is switched on
* a message to the main system while it runs (SendToItron) freezes it, and some seconds later it has restarted itself: what 1.2 and 1.3 did to a real one
* the live picture has the original's tables, packets and file names, and the web server forgets as little as the original's (stream.py, Memory)
Not the real thing: recording, what the preview shows and everything that needs hardware are acted out.

python app/tests/fakecam.py [--wifi 8010] [--web 8080] [--push 8554] [--card FOLDER]
"""
import argparse
import asyncio
import atexit
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes
import aiohttp
import yarl
from aiohttp import web

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "src"), str(ROOT / "firmware" / "tests")]
import armemu  # noqa: E402
import build  # noqa: E402
import camshell  # noqa: E402
import look  # noqa: E402
import patches as P  # noqa: E402
import stream  # noqa: E402
import view  # noqa: E402

CFG, SYS, APPS, BUF = 0xC4000000, 0xC08E6660, 0xC4100000, 0xC4200000
TABLE = {}                                     # two letters -> address of the handler, read from the image


def handlers():
    """the command table of the image, written out once: letters, name, message length, address"""
    if not TABLE:
        for line in (Path(__file__).with_name("commands.txt")).read_text().split("\n"):
            if line:
                code, name, size, fn = line.split()
                TABLE[code] = int(fn, 16)
    return TABLE


def cube(n):
    """stands for the camera's own colour table n (0-4, for high ISO 5-9): 16 x 16 x 16 x (r, g, b), 10 bits each, blue runs fastest.
    Two of the first five are there twice"""
    n = {2: 1, 4: 3}.get(n, n)
    out, more = [], 1.1 + 0.05 * n
    for i in range(4096):
        rgb = [(i >> s & 15) * 1023 / 15 for s in (8, 4, 0)]
        grey = sum(rgb) / 3
        r, g, b = (min(1023, max(0, round(grey + (v - grey) * more))) for v in rgb)
        out.append(r | g << 10 | b << 20 | (i & 1) << 30)
    return bytes([0xC0 + n]) * 128 + struct.pack("<4096I", *out) + bytes([0xD0 + n]) * 1024


look.MD5 = hashlib.md5(b"".join(cube(i) for i in range(5))).hexdigest()      # the real ones are the maker's and stay in the camera
SCENE = 18                                                                     # what the user's HERO3 films in: it uses the second of the three sets of tables
SMALL = {(3, 0), (3, 2), (3, 3), (3, 4), (3, 7), (1, 7), (1, 6)}                     # VV, FS: while it records these, a small picture is there too
VIEWFINDER = {7: 0x35, 30: 0x32, 33: 0x2C, 35: 0x2C, 34: 0x2D, 36: 0x2D, 37: 0x32, 38: 0x31, 39: 0x31, 41: 0x33, 42: 0x33, 43: 0x33}      # C0429E7C: which one goes with the mode that is recorded; all others 0x30


class Rtos:
    """the part of the camera's main program that answers Wi-Fi commands"""

    def __init__(self):
        image = build.stock_firmware()[1].b
        self.fn = handlers()
        c = self.c = armemu.CPU(bytes(image))
        self.lock, self.recording, self.busy_since = threading.RLock(), False, 0.0
        self.minutes, self.photos_left, self.photos, self.videos, self.percent, self.charging, self.card, self.preview = 92, 2310, 0, 0, 64, False, True, False
        armemu.THUMB.update({0xC0209F20: camshell._strlen, 0xC0209E10: camshell._strcpy, 0xC0209A60: camshell._memcpy, 0xC0209A80: camshell._memset})
        c.ww(0xC09E0140, CFG)
        c.put(CFG, bytes(0x400))
        c.wb(SYS + 0x44, 2)
        c.ww(APPS, 0x1234)
        h = c.hooks
        for a in (0, 0xC010CC8C, 0xC0135E70, 0xC0135F44, 0xC029B7CC, 0xC01AC74C, 0xC01AA36C, 0xC032FB7C, 0xC0174558):
            h[a] = lambda c: 0
        h[0xC01AC6AC] = lambda c: int(self.recording)
        h[0xC02EF9C4] = lambda c: (c.ww(c.r[0], APPS), 0)[1]
        h[0xC01747F8] = lambda c: (c.wb(CFG, c.rb(CFG + 0xA1)), 0)[1]
        h[0xC01AB878] = lambda c: 1
        h[0xC030D2F4] = lambda c: 0 if self.card else 0xFFFFFFFF
        h[0xC033065C] = lambda c: self.shown()
        h[0xC01ABA3C] = lambda c: self.photos_left
        h[0xC0330674] = lambda c: self.minutes * 60
        h[0xC0308514] = lambda c: self.videos
        h[0xC013E9C4] = lambda c: 67
        for off, v in ((0x02, 2), (0x95, 5), (0x96, 2), (0x97, 2), (0x9A, 4), (0x9C, 5), (0xA3, 0)):
            c.wb(CFG + off, v)
        c.put(CFG + 0xAD, b"HERO3 Black\0")
        for code, v in (("PT", 0), ("VV", 3), ("FS", 7), ("FV", 0), ("BS", 2), ("LB", 2), ("PR", 5), ("BU", 4), ("TI", 5), ("DM", 0)):
            self.run(code, bytes([v]))

    def lapse(self):
        """the seconds between two pictures while a time-lapse runs, otherwise 0"""
        return (.5, 1, 2, 5, 10, 30, 60)[self.c.rb(CFG + 0x95)] if self.recording and self.c.rb(SYS + 0x49) == 3 else 0

    def shown(self):
        """the time in the status, from the camera's little screen: how long it has been filming.  In a time-lapse with 2 s or more between the pictures
        it is something else, the seconds until the next one (C032650C), and with less it stays 0"""
        gone, every = int(time.time() - self.busy_since) if self.recording else 0, self.lapse()
        return gone if not every else -gone % every if every > 1 else 0

    def taken(self):
        """pictures of the time-lapse that is running: one at once, one more whenever that countdown is over"""
        return 1 + int((time.time() - self.busy_since) / self.lapse()) if self.lapse() else 0

    def run(self, code, payload=b""):
        """-> status, data"""
        c = self.c
        c.put(BUF, bytes(512))
        c.wh(BUF, 1 + len(payload))
        c.wh(BUF + 4, ord(code[1]))
        for i, b in enumerate(payload):
            c.wh(BUF + 6 + 2 * i, b)
        c.call(self.fn[code], BUF, limit=400000)
        n = c.rh(BUF)
        return c.rh(BUF + 2) & 255, bytes(c.rh(BUF + 4 + 2 * i) & 255 for i in range(max(0, n - 1)))

    def command(self, code, payload, act):
        with self.lock:
            if code not in self.fn:
                return None
            if code in ("SH", "PW", "DL", "DA", "DF", "DG", "FO", "TM", "VM", "PV", "LL"):
                if code != "SH" and self.recording:
                    return b"\1"
                ok = act(code, payload)
                if code in ("VM", "LL") and ok:
                    ok = self.run(code, payload)[0] == 0
                return b"\0" if ok else b"\1"
            self.c.ww(0xC09E0174, self.percent)
            self.c.wb(SYS + 0x74, self.charging)
            for i in (0, 1):
                self.c.wb(SYS + 0x54 + i, self.photos + self.taken() >> 8 * i & 255)
            status, data = self.run(code, payload)
            if code == "CM" and status == 0:
                self.c.wb(SYS + 0x49, payload[0])
            if code == "VV" and status == 0:
                act("VV", payload)
            if code == "sx" and len(data) >= 50:
                d = bytearray(data)
                d[18 - 1] |= 128 | self.preview                   # Linux is running, or nobody could ask
                d = bytes(d)
                data = d
            return bytes([status]) + data


PROGRAM = r'''#!/bin/sh
# stands for app/live
at=http://127.0.0.1:%d/live
proc=%s/proc
case $1 in
ask)
	code=$(curl -s --globoff -m 20 -o "$0.$$" -w '%%{http_code}' "$at/ask?$2")
	[ "$code" != 200 ] || cat "$0.$$"
	rm -f "$0.$$"
	[ "$code" != 200 ] || exit 0
	[ "$code" -gt 400 ] && [ "$code" -lt 600 ] && exit $((code - 400))
	exit 104 ;;
idle) exit $(curl -s -m 20 "$at/idle?$2" || echo 104) ;;
do) curl -s "$at/do?${2##*/}" ;;
save) curl -s "$at/save" > "$2" ;;
serve)
	curl -s "$at/serve?$(cat "$2")"
	mkdir -p $proc/4242
	echo "4242 (live) S 1" > $proc/4242/stat
	echo 4242 > "${0%%/*}/pid" ;;
*) exit 1 ;;
esac
'''


class Linux:
    """the other half of the camera: a file tree, gpExec and the CGI folder"""

    def __init__(self, root, card, wifi_port):
        self.root, self.port = Path(root), wifi_port
        for d in ("tmp", "proc/sys/kernel/random", "usr/local/gopro/bin", "usr/local/gopro/cgi-bin", "bin", "var/www/live", "stub", "run"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        self.card = Path(card)
        self.put("proc/uptime", "123.45 100.00\n")
        self.put("proc/sys/kernel/random/uuid", "%s\n" % uuid.uuid4())
        self.put("proc/stat", "cpu 1 2 3 4 %f\n" % time.time())
        self.put("proc/mounts", "tmpfs /tmp tmpfs rw 0 0\n")
        self.put("bin/sh", "")
        self.put("bin/ln", "")
        self.links = set()                                        # in /tmp/live, each leads back to /tmp/live
        self.put("usr/local/gopro/cgi-bin/hd2medialist", "#!/bin/sh\nprintf 'Content-type: application/json\\n\\n{\"stock\":true}\\n'\n")
        self.sh = shutil.which("sh") or next((str(p) for p in (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git").glob("**/bin/sh.exe")), None)
        if not self.sh:
            raise SystemExit("this test needs a shell; Git for Windows brings one")
        r = self.posix(self.root)
        self.put("stub/mount", '#!/bin/sh\n[ "$1" = --bind ] && [ $# = 3 ] || { echo "mount: $*" >&2; exit 1; }\n[ -e "$2" ] && [ -e "$3" ] || exit 1\necho "none ${3#%s} tmpfs rw 0 0" >> %s/proc/mounts\necho "${2#%s} ${3#%s}" >> %s/run/binds\n' % (r, r, r, r, r))
        self.put("stub/setsid", '#!/bin/sh\nexec "$@"\n')
        self.put("stub/live", PROGRAM % (wifi_port, r))
        self.put("stub/SendToItron", "#!/bin/sh\nexec curl -s -f -m 20 http://127.0.0.1:%d/itron/$1\n" % wifi_port)
        self.put("stub/usleep", "#!/bin/sh\n[ $1 -lt 100000 ] && exec sleep 0.04\n")
        for n in ("mount", "setsid", "live", "SendToItron", "usleep"):
            os.chmod(self.root / "stub" / n, 0o755)
        self.commands = []

    def put(self, name, text):
        (self.root / name).write_text(text, newline="\n")

    @staticmethod
    def posix(p):
        p = str(p).replace("\\", "/")
        return re.sub(r"^([A-Za-z]):", lambda m: "/" + m.group(1).lower(), p) if os.name == "nt" else p

    def local(self, text):
        """the camera's paths -> the test folder"""
        r = self.posix(self.root)
        text = text.replace("$CARD/app/live", r + "/stub/live").replace("/tmp/fuse_d", "@CARD@")
        text = re.sub(r"(?<![\w.}])/(tmp|proc|usr/local/gopro|var/www)/", lambda m: r + "/" + m.group(1) + "/", text)
        text = re.sub(r"(?<![\w.}])/tmp\b", r + "/tmp", text)
        return text.replace("@CARD@", self.posix(self.card))

    def fit(self, text, api):
        """a copy that a shell here can run -> its place.  api: the script that goes on in the background"""
        fd, tmp = tempfile.mkstemp(suffix=".sh", dir=self.root / "run")
        with os.fdopen(fd, "w", newline="\n") as f:
            f.write("PATH=%s:$PATH\n" % self.posix(self.root / "stub").replace(" ", "\\ ") + self.local(text).replace("setsid /bin/sh $D/api", "setsid %s %s" % (self.posix(self.sh).replace(" ", "\\ "), api)).replace("exec $D/original", "exec sh $D/original"))
        return tmp.replace("\\", "/")

    def shell(self, script, env=None, wait=True):
        """runs a script file of the camera"""
        text = Path(script).read_text(encoding="ascii")
        api = self.fit((self.card / "app" / "api.sh").read_text(encoding="ascii"), "$0") if "H3B_BEGIN=1 setsid" in text else "$0"      # start.sh begins the other one
        tmp = self.fit(text, api)
        e = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "WINDIR", "COMSPEC")}
        e.update(PATH=os.pathsep.join([str(Path(self.sh).parent), str(Path(self.sh).parent.parent / "usr" / "bin"), str(Path(self.sh).parent.parent / "ucrt64" / "bin"), str(Path(self.sh).parent.parent / "mingw64" / "bin"), os.environ.get("PATH", "")]), LC_ALL="C", **(env or {}))
        return subprocess.run([self.sh, tmp], stdin=subprocess.DEVNULL, capture_output=True, env=e, timeout=60)

    def real(self, path):
        """follows the bind mounts of single files"""
        f = self.root / "run" / "binds"
        if f.exists():
            for line in f.read_text().split("\n"):
                a = line.split()
                if len(a) == 2 and a[1].lstrip("/") == str(path).replace("\\", "/").lstrip("/"):
                    return self.root / a[0].lstrip("/")
        return self.root / str(path).lstrip("/")

    def gpexec(self, query):
        """/usr/local/gopro/cgi-bin/gpExec, statement by statement"""
        parts = query.split("&", 2)
        if len(parts) < 3:
            raise RuntimeError("the original reads past the end of QUERY_STRING")
        if len(parts[0]) > 27 or len(parts[1]) > 99 or len(parts[2]) > 27:
            raise RuntimeError("the original would overwrite its own stack: %s" % [len(p) for p in parts])
        p, a, c = (re.match(k + r"=(\S*)", s) for k, s in zip("pac", parts))
        if not (p and a and c):
            raise RuntimeError("the original expects p, a, c in this order")
        p, c = p.group(1), c.group(1)
        a = unquote_to_bytes(a.group(1).replace("+", " ")).decode("latin1")[1:-1]
        if c not in ("start", "stop", "run"):
            return 400, "unknown command: " + c
        prog = os.path.normpath("/usr/local/gopro/bin/" + p).replace("\\", "/")
        if not (self.root / prog.lstrip("/")).is_file():
            return 400, "program does not exist: " + p
        line = "/usr/local/gopro/bin/%s %s" % (p, a)
        self.commands.append((c, line))
        if prog == "/bin/sh":
            words = a.split()
            f = Path(self.local(words[0])[1:2] + ":" + self.local(words[0])[2:]) if os.name == "nt" else Path(self.local(words[0]))
            if f.is_file():
                self.last = self.shell(f)
                if self.last.returncode or self.last.stderr:
                    print("%s ended with %d: %s" % (words[0], self.last.returncode, self.last.stderr.decode("utf-8", "replace").strip()), file=sys.stderr, flush=True)
        if prog == "/bin/ln":
            for one in line.split(";"):                           # the whole line goes to system()
                m = re.fullmatch(r"\s*(?:/usr/local/gopro/bin/[./]+/bin/)?ln -s \. /tmp/live/(\w+)", one)
                if m:
                    self.links.add(m[1])
        return 200, None

    def cgi(self, name, query):
        """-> status, headers, body; None when there is no such program"""
        f = self.real("/usr/local/gopro/cgi-bin/" + name)
        if not f.is_file():
            return None
        out = self.shell(f, {"QUERY_STRING": query})
        if out.stderr:
            print("stderr of %s: %s" % (name, out.stderr.decode("utf-8", "replace").strip()), file=sys.stderr, flush=True)
        head, _, body = out.stdout.partition(b"\n\n")
        lines = dict(re.split(r":\s*", h, maxsplit=1) for h in head.decode("latin1").split("\n") if ":" in h)
        low = {k.lower(): v for k, v in lines.items()}
        return int(low.pop("status", "200")[:3]), low, body


class Memory:
    """The camera's web server (cherokee 1.2.101, iocache = 1) knows its last 40 names, and for 300 s how long each file was or that there
    was none.  The contents always come from the file as it is now: when it was written over, it ends too early, or zeros follow
    and then the connection breaks.  Compared with the original's own code, run by armemu.py"""

    def __init__(self):
        self.names = OrderedDict()

    def read(self, name, file):
        """-> None, or the length it promises and the bytes that come"""
        size, until = self.names.pop(name, (None, 0))
        there = file is not None and file.is_file()
        if until < time.time():
            size, until = file.stat().st_size if there else None, time.time() + 300
        self.names[name] = size, until
        while len(self.names) > 40:
            self.names.popitem(last=False)
        if size is None:
            return None
        data = file.read_bytes() if there else b""
        return size, (data + bytes(-len(data) % 4096))[:size]


MAC = bytes.fromhex("D4D919A0B1C2")


class Camera:
    def __init__(self, card, wifi_port=8010, root=None, password="goprohero"):
        self.on, self.password, self.preview = True, password, None
        self.radio, self.ssid, self.mac = True, "GOPRO-BP-" + MAC.hex().upper(), MAC
        self.slow, self.woke = False, 0.0                         # slow: starting up takes as long as in the real one
        self.speed, self.cut = 0, False                           # bytes a second for files, 0: no limit
        self.folders, self.asking, self.takes, self.sulks, self.until, self.asked = True, 0, 0.0, 45, 0.0, []      # the list of films and photos, see medialist
        self.fragile, self.back, self.frozen = False, 3, 0        # fragile: does not bear a bigger live picture.  back: seconds until it has restarted itself
        self.runs = 60                                            # for how many seconds its start script can work before it is switched off again
        self.memory, self.served, self.away, self.told = Memory(), False, 0.0, None
        self.key, self.small, self.viewers, self.worn, self.port = None, None, 0, [], wifi_port      # the key of the push program while it runs; the small picture while it records; the looks it was given
        atexit.register(lambda: [p.stop() for p in (self.preview, self.small) if p])
        self.rtos = Rtos()
        self.root = Path(root or tempfile.mkdtemp(prefix="fakecam"))
        if not root:
            atexit.register(shutil.rmtree, self.root, True)
        self.card = Path(card)
        self.linux = Linux(self.root, self.card, wifi_port)
        self.log, self.shell, self.booting = [], None, threading.RLock()
        self.count()

    def boot(self):
        """switching on: the original shell runs autoexec.ash from the card and writes its log there"""
        with self.booting:
            (self.card / "h3b" / "log.txt").unlink(missing_ok=True)
            sh = self.shell = camshell.Running(bytes(build.stock_firmware()[1].b), {"z:\\a5s_cc_3d_color_%d_%s_%d.bin" % (s, kind, i): cube(n + i) for s in range(3) for n, kind in ((0, "still"), (5, "hiiso")) for i in range(5)})
            use = lambda: sh.cpu.put(P.AAA_LIVE, sh.cpu.mem(P.AAA_STATIC, 0x60))   # what a mode change does
            use()
            sh.stubs["t"] = lambda av: use() if av[:3] == ["t", "app", "appmode"] else av[1] == "cal"
            sh.stubs["ver"] = lambda av: None
            if (self.card / "autoexec.ash").is_file():
                self.with_card(lambda: sh.power_on(self.runs))
            for high in (0, 1):                                   # the card is faster: only now the camera sets up its picture and reads its colours
                sh.cpu.call(0xC04240E4, SCENE, high, limit=1_000_000)
            for i in range(4):
                self.rtos.c.ww(look.BATTERY + 4 * i, sh.cpu.rw(look.BATTERY + 4 * i))

    def with_card(self, act):
        """the main system reads and writes the files on the card"""
        sh, files = self.shell, [p for p in [self.card / "autoexec.ash", *(self.card / "h3b").glob("*")] if p.is_file()]
        before = {"d:\\" + p.relative_to(self.card).as_posix().replace("/", "\\"): p.read_bytes() for p in files}
        for name in [n for n in sh.files if n.startswith("d:")]:
            del sh.files[name]
        sh.files.update({k: bytearray(v) for k, v in before.items()})
        act()
        for name, data in sh.files.items():
            if name.startswith("d:") and before.get(name) != data:
                f = self.card / name[3:].replace("\\", "/")
                f.parent.mkdir(exist_ok=True)
                f.write_bytes(bytes(data))

    def freeze(self):
        """nothing moves any more, until it has restarted itself"""
        def back():
            time.sleep(self.back)
            self.asleep()
            self.boot()
            self.on, self.radio, self.woke = True, True, time.time()
        if self.on:
            self.on, self.radio, self.frozen = False, False, self.frozen + 1
            threading.Thread(target=back, daemon=True).start()

    def colours(self):
        """the tables 0, 1, 3 for low and 1 for high ISO that the camera uses now"""
        return [self.shell.cpu.mem(look.CUBES + i * look.CUBE, look.CUBE) for i in (0, 1, 3, 6)]

    # ---- the card
    def media(self):
        d = self.card / "DCIM"
        return sorted(p for p in d.glob("*GOPRO/*") if p.suffix.upper() in (".JPG", ".MP4")) if d.is_dir() else []

    def count(self):
        m = self.media()
        self.rtos.photos = sum(p.suffix.upper() == ".JPG" for p in m)
        self.rtos.videos = sum(p.name.upper().startswith("GOPR") and p.suffix.upper() == ".MP4" for p in m)
        self.rtos.c.wb(SYS + 0x54, self.rtos.photos & 255)
        self.rtos.c.wb(SYS + 0x55, self.rtos.photos >> 8)

    def new_file(self, ext):
        n = 1 + max([int(p.stem[4:]) for p in self.media() if p.stem[:4].upper() == "GOPR"] or [0])
        old = [p for p in self.media() if p.suffix.upper() == ext]
        d = self.card / "DCIM" / "100GOPRO"
        d.mkdir(parents=True, exist_ok=True)
        f = d / ("GOPR%04d%s" % (n, ext))
        f.write_bytes(old[-1].read_bytes() if old else b"")
        self.count()

    def new_group(self, n):
        """the pictures of a time-lapse: G001.... is the first series on the card, and the numbers of the files go on"""
        old = [p.stem for p in self.media()]
        first, group = 1 + max([int(s[4:]) for s in old] or [0]), 1 + max([int(s[1:4]) for s in old if s[0] == "G" and s[1:4].isdigit()] or [0])
        like = [p.read_bytes() for p in self.media() if p.suffix.upper() == ".JPG"]
        d = self.card / "DCIM" / "100GOPRO"
        d.mkdir(parents=True, exist_ok=True)
        for i in range(n):
            (d / ("G%03d%04d.JPG" % (group, first + i))).write_bytes(like[-1].replace(bytes([13]) + bytes(191), bytes([10]) + bytes(191), 1) if like else b"")
        self.count()

    def act(self, code, p):
        """what the commands do in the world outside the settings"""
        r = self.rtos
        if code == "SH":
            mode = r.c.rb(SYS + 0x49)
            if p == b"\1" and mode == 0 and not r.recording:
                r.recording, r.busy_since = True, time.time()
                self.stream(False)
                if (r.run("sx")[1][49], r.run("sx")[1][50]) in SMALL:
                    self.small = stream.Preview(tempfile.mkdtemp(dir=self.root), "432x240")
            elif p == b"\1" and mode == 3 and not r.recording:
                r.recording, r.busy_since = True, time.time()
            elif p == b"\0" and r.recording and mode == 3:
                n, r.recording = r.taken(), False
                self.new_group(n)
            elif p == b"\0" and r.recording:
                r.recording = False
                self.small = self.small and self.small.stop()
                self.new_file(".MP4")
                self.stream(True)
            elif p == b"\1" and mode in (1, 2):
                self.new_file(".JPG")
        elif code == "VV" and self.preview:                       # a new picture size starts the preview again
            self.stream(False)
            self.stream(True)
        elif code == "PV":
            self.stream(p == b"\2")
        elif code in ("DF", "DG", "DL"):
            m = self.media()
            if code == "DL":
                f = m[-1] if m else None
            else:
                name = p[1:1 + p[0]].decode("latin1")             # length, then the path after D:/DCIM/
                f = self.card / "DCIM" / name
            if not f or not f.is_file():
                return False
            if code == "DG" and not f.name.startswith("GOPR"):    # C0174D54: G0010004.JPG stands for all of G001....
                for other in f.parent.glob(f.name[:4] + "*"):
                    other.unlink()
            else:
                f.unlink()
        elif code in ("DA", "FO"):                                # one and the same in the original: "ALL/FORMAT"
            for f in self.card.iterdir():
                shutil.rmtree(f) if f.is_dir() else f.unlink()
            (self.card / "DCIM" / "100GOPRO").mkdir(parents=True)
        elif code == "TM":
            if len(p) != 6 or not (1 <= p[1] <= 12 and 1 <= p[2] <= 31 and p[3] < 24 and p[4] < 60 and p[5] < 60):
                return False
            self.clock = "20%02d-%02d-%02d %02d:%02d:%02d" % tuple(p)
        elif code == "PW":
            self.on = p != b"\0"
        self.count()
        return True

    def stream(self, on):
        """the preview; what it has written stays when it stops"""
        self.rtos.preview = bool(on)
        if self.preview and not on:
            self.preview.stop()
            self.preview = None
        elif on and not self.preview:
            if not self.served:                                   # C02EE978: the first time it starts the web server anew
                self.served, self.away, self.memory = True, time.time() + 1, Memory()
            size, fps, each, kbit = self.viewfinder()
            if self.fragile and int(size.split("x")[1]) > 240:
                return self.freeze()
            self.preview = stream.Preview(self.root / "var" / "www" / "live", size, fps, each, kbit)

    def viewfinder(self):
        """size, pictures a second, pictures in a piece and bitrate of the live picture: from the camera's tables, as C02F5CF4 reads them"""
        c = self.shell.cpu if self.shell else self.rtos.c
        mode, pal = VIEWFINDER.get(self.rtos.c.rb(CFG + 2), 0x30), self.rtos.run("sx")[1][17] >> 5 & 1
        w, h, _, rate = (c.rw(view.SIZES[pal] + 20 * mode + 4 * i) for i in range(1, 5))
        return "%dx%d" % (w, h), {24: "24000/1001", 25: "25"}.get(rate, "30000/1001"), min(8, c.rw(view.GROUP[0])), 1000 * struct.unpack("<f", c.mem(P.BITRATE + 0x40 * mode + 4, 4))[0]

    # ---- the Wi-Fi module
    async def wifi(self, q):
        kind, code = q.match_info["kind"], q.match_info["code"]
        raw = q.rel_url.raw_query_string
        args = {k: unquote_to_bytes(v) for k, _, v in (x.partition("=") for x in raw.split("&") if x)}
        self.log.append("%s/%s?%s" % (kind, code, raw))
        await self.air()
        if len(q.raw_path) + sum(len(k) + len(v) + 4 for k, v in q.raw_headers) > 740:      # the original has room for 768 bytes
            return web.Response(status=400)
        if kind == "bacpac" and code == "sd":
            return web.Response(body=bytes([0, len(self.password)]) + self.password.encode())
        if kind == "bacpac" and code == "cv":                     # versions, address, name of the network (WF3.03)
            return web.Response(body=bytes([0, 0, 1, 0, 0, 1, 6, 1, 0x12, 3, 4, 2]) + self.mac + bytes([len(self.ssid)]) + self.ssid.encode())
        if args.get("t") != self.password.encode():
            return web.Response(status=403)
        p = args.get("p", b"")
        if kind == "bacpac":
            if code == "PW":
                if p == b"\0" and self.rtos.recording:
                    self.act("SH", b"\0")
                if self.on and p == b"\0":
                    self.asleep()
                elif not self.on and p != b"\0":
                    threading.Thread(target=self.boot, daemon=True).start()
                self.woke = time.time() if not self.on else self.woke
                self.on = p != b"\0"
                return web.Response(body=b"\0")
            if code == "SH":
                kind, code = "camera", "SH"
            elif code == "se":
                return web.Response(body=bytes([0, 0, 1, 0, 4, 0, 0, 0, 0, self.on, 0, 0, 0, 0, 0, 0]))
            elif code == "WI":
                self.radio = p != b"\0"
                return web.Response(body=b"\0")
            else:
                return web.Response(status=410)
        if not self.on or self.since() < 5:
            return web.Response(status=410)
        body = await asyncio.to_thread(self.rtos.command, code, p, self.act)
        if code == "sx" and body and self.since() < 25:           # Linux needs longer
            body = body[:18] + bytes([body[18] & 127]) + body[19:]
        return web.Response(status=410) if body is None else web.Response(body=body)

    def since(self):
        """seconds since it was switched on"""
        return time.time() - self.woke if self.slow else 1e9

    async def air(self):
        """without its Wi-Fi the camera cannot be reached at all"""
        while not self.radio:
            await asyncio.sleep(0.2)

    async def from_linux(self, q):
        self.freeze()
        return web.Response(text="ok")

    # ---- the program app/live, see firmware/src/live.c
    async def program(self, q):
        what, arg = q.match_info["what"], q.rel_url.raw_query_string
        if what in ("ask", "idle"):
            async def get(path):
                async with aiohttp.ClientSession() as s, s.get(yarl.URL("http://127.0.0.1:%d%s" % (self.port, path), encoded=True)) as r:
                    return r.status, await r.read()
            name, given, p = arg.partition("=")
            code, body = await get("/bacpac/sd")
            code, body = await get("/%s?t=%s%s" % (name, quote(body[2:2 + body[1]].decode(), safe=""), "&p=" + p if given else ""))
            return web.Response(status=code, body=body) if what == "ask" else web.Response(text=str(9 * (body[29] == 1) if code == 200 else 104))
        if what == "do":
            return web.Response(text="%d\n" % self.carry((self.card / "h3b" / arg).read_text()))
        if what == "save":
            return web.Response(body=self.cpu().mem(look.CUBES, 5 * look.CUBE))
        self.key = arg
        return web.Response(text="")

    def cpu(self):
        return self.shell.cpu if self.shell else self.rtos.c

    def carry(self, text, deep=0):
        """the lines of a script that write into the memory, and those of the scripts it calls"""
        n, c = 0, self.cpu()
        for w in (line.split() for line in text.split("\n")):
            act = {"writel": c.ww, "writew": c.wh, "writeb": c.wb}.get(w[0]) if w else None
            if act:
                act(int(w[1], 0), int(w[2], 0))
                n += 1
            elif w and w[0].startswith("d:\\h3b\\") and deep < 3:
                n += self.carry((self.card / "h3b" / w[0][7:]).read_text(), deep + 1)
        return n

    def paint(self, tables):
        c, now = self.cpu(), [self.cpu().mem(look.CUBES + i * look.CUBE, look.CUBE) for i in range(5)]
        if any(a[:128] != b[:128] or a[16512:] != b[16512:] for a, b in zip(now, tables)):
            return False
        c.put(look.CUBES, b"".join(tables))
        return True

    def wear(self, data):
        head, _, tables = data.partition(b"\n\n")
        name, _, lines = head.partition(b"\n")
        if tables and (len(tables) != 3 * look.CUBE or not self.paint([tables[i * look.CUBE:(i + 1) * look.CUBE] for i in (0, 1, 1, 2, 2)])):
            return False
        if tables:
            (self.root / "tmp/h3b/tables").write_bytes(tables)
        self.carry(lines.decode())
        (self.root / "tmp/h3b/look").write_bytes(name + b"\n")
        self.worn.append(name.decode())
        return True

    async def pushing(self, q):
        await self.air()
        what, key = q.match_info.get("what", ""), self.key
        if not self.on or key is None:
            q.transport.abort()
            return web.Response(status=503)
        if q.match_info["key"] != key:
            return web.Response(status=403)
        if q.method == "POST":
            return web.Response(status=200 if self.wear(await q.read()) else 409)
        if what in ("plain", "mine"):
            own, kept = self.root / "tmp/h3b/own", self.root / "tmp/h3b/tables"
            t, order = (own, range(5)) if what == "plain" else (kept, (0, 1, 1, 2, 2))
            ok = not t.is_file() and what == "mine" or t.is_file() and self.paint([t.read_bytes()[i * look.CUBE:(i + 1) * look.CUBE] for i in order])
            return web.Response(status=200 if ok else 409)
        if what:
            return web.Response(text="%d" % (time.time() * 1000 % 1e9))
        way = q.transport                                         # by hand: it sends no pieces with lengths before them, as aiohttp does
        way.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nAccess-Control-Allow-Origin: *\r\nConnection: close\r\n\r\n")
        self.viewers += 1                                         # whoever comes last gets it
        me, source, last, said = self.viewers, None, -1, 0

        def record(kind, data, t=0, lost=0):
            ms = int(time.time() * 1000) & 0xFFFFFFFF
            return struct.pack("<2sBB5I", b"H3", kind, lost, len(data), t, ms, ms, 0) + data
        while self.on and me == self.viewers and self.key == key and not way.is_closing():
            now = self.preview or self.small
            if now is not source:
                source, last = now, None
            shots = list(source.recent) if source else []
            if last is None and shots:
                whole = [n for n, nal, t in shots if any(u[0] & 31 == 5 for u in nal)]
                last = whole[-1] - 1 if whole else None
            for n, nal, t in shots:
                if last is not None and n > last:
                    way.write(record(any(u[0] & 31 == 5 for u in nal), b"\0\0\0\1\x09\x10" + b"".join(b"\0\0\0\1" + u for u in nal), t))
                    last = n
            if time.time() - said > 2:
                said = time.time()
                way.write(record(2, b"picture %d film %d" % (last or 0, self.rtos.recording)))
            await asyncio.sleep(0.004)
        way.close()
        return web.Response()

    async def button(self, q):
        """the buttons on the camera, for tests: /button/wifi  /button/power  /button/shutter  /button/slow  /button/crawl  /button/cut"""
        name = q.match_info["name"]
        if name == "wifi":
            self.radio = not self.radio
        elif name == "power":
            if self.on:
                self.asleep()
            else:
                threading.Thread(target=self.boot, daemon=True).start()
            self.on, self.woke = not self.on, time.time()
        elif name == "slow":
            self.slow = not self.slow
        elif name == "crawl":
            self.speed = 0 if self.speed else 5000000
        elif name == "cut":
            self.cut = True
        elif name == "shutter" and self.on:
            await asyncio.to_thread(self.rtos.command, "SH", bytes([not self.rtos.recording]), self.act)
        return web.json_response({"wifi": self.radio, "on": self.on, "recording": self.rtos.recording})

    def asleep(self):
        """Linux and its memory disk are gone"""
        self.rtos.recording, self.shell = False, None
        self.stream(False)
        self.served, self.memory, self.key, self.small = False, Memory(), None, self.small and self.small.stop()
        self.linux.links.clear()
        shutil.rmtree(self.root / "proc" / "4242", ignore_errors=True)
        for f in (self.root / "var" / "www" / "live").iterdir():
            f.unlink()
        shutil.rmtree(self.root / "tmp" / "h3b", ignore_errors=True)
        (self.root / "run" / "binds").unlink(missing_ok=True)
        self.linux.put("proc/mounts", "tmpfs /tmp tmpfs rw 0 0\n")
        self.linux.put("proc/sys/kernel/random/uuid", "%s\n" % uuid.uuid4())

    # ---- the web server (port 8080 from outside)
    def folder_page(self, path, folder):
        """cherokee's list of a folder, with the camera's own templates; sizes as cherokee_strfsize rounds them"""
        def size(n):
            if n < 1000:
                return str(n), ""
            for unit in "KMGT":
                n, rest = n >> 10, n & 1023
                if n < 973:
                    break
            if n < 9 or n == 9 and rest < 973:
                rest = (rest * 5 + 256) // 512
                return ("%d.%d" % (n + rest // 10, rest % 10), unit)
            return str(n + (rest >= 512)), unit
        row = '<tr>\n  <td style="width: 1px;">\n    <img class="icon" src="/icons/%s.png" alt="[]" />\n  </td>\n  <td>\n    <a class="link" href="%s">%s</a>\n  </td>\n  %s\n</tr>\n'
        out = '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">\n<html>\n<body>\n<div id="main"><pre></pre>\n<div id="dirlist">\n<table>\n<thead class="headings"><tr><td>&nbsp;</td><td>\n<a href="?order=N">Name</a>\n</td><td>\n<a href="?order=S">Size</a>\n</td></tr></thead>\n<tbody>\n'
        out += row % ("arrow_turn_left", "..", "Parent Directory", "")
        for f in sorted(folder.iterdir(), key=lambda f: (f.is_file(), f.name)):
            name = f.name + "/" * f.is_dir()
            out += row % ("page_white", name, name, '<td class="size">\n    <span class="size">%s</span><span class="unit">%s</span>\n  </td>' % (("-", "") if f.is_dir() else size(f.stat().st_size)))
        return out + "</tbody>\n</table>\n</div>\n</div>\n</body>\n</html>\n"

    async def list_program(self, q):
        """gpMediaList and its helper lu_smarty: one at a time.  A second question at the same time, one while the camera records, and all for
        the next 45 s after an answer that nobody fetched get 420 and nothing else"""
        if self.asking or self.rtos.recording or time.time() < self.until:
            return web.Response(status=420)
        self.asking = 1
        try:
            await asyncio.sleep(self.takes)
        finally:
            self.asking = 0
        if q.transport is None or q.transport.is_closing():
            self.until = time.time() + self.sulks
            return web.Response(status=404)
        return web.json_response(self.medialist())

    def medialist(self):
        dirs = {}
        for f in self.media():
            fs = dirs.setdefault(f.parent.name, [])
            size, g = str(f.stat().st_size), re.fullmatch(r"G(\d{3})(\d{4})\.JPG", f.name, re.I)
            if g:
                e = next((x for x in fs if x.get("g") == str(int(g[1]))), None)
                if e:
                    e["m"] += [str(i) for i in range(int(e["l"]) + 1, int(g[2]))]                 # deleted ones
                    e["l"], e["s"] = str(int(g[2])), str(int(e["s"]) + int(size))
                else:
                    fs.append({"n": f.name, "g": str(int(g[1])), "b": str(int(g[2])), "l": str(int(g[2])), "s": size, "t": "b", "m": []})
            else:
                fs.append({"n": f.name, "s": size} | ({"ls": "-1"} if f.suffix.upper() == ".MP4" else {}))
        return {"id": "1", "media": [{"d": d, "fs": fs} for d, fs in dirs.items()]}

    async def gp(self, q):
        await self.air()
        if not self.on or self.since() < 25:
            return web.Response(status=504)
        name, query = q.match_info["name"], q.rel_url.raw_query_string
        self.asked.append(name)
        if name == "gpExec":
            status, why = await asyncio.to_thread(self.linux.gpexec, query)
            return web.json_response({"status": "ok"} if status == 200 else {"status": "fail", "code": why}, status=status)
        if name == "gpMediaList":
            return await self.list_program(q)
        if name == "gpMediaMetadata":
            f = self.card / "DCIM" / args_path(query)
            t = await asyncio.to_thread(thumbnail, f) if f.is_file() else None
            return web.Response(body=t, content_type="image/jpeg") if t else web.Response(status=404)
        if name == "hd2vf.m3u8":
            if not self.preview:
                return web.Response(status=404)
            text = (self.root / "var/www/live/amba.m3u8").read_text() if (self.root / "var/www/live/amba.m3u8").exists() else "#EXTM3U\n"
            return web.Response(text=text.replace("amba_hls", "/live/amba_hls"), content_type="application/x-mpegURL")
        r = await asyncio.to_thread(self.linux.cgi, name, query)
        if r is None:
            return web.Response(status=404)
        return web.Response(status=r[0], body=r[2], headers={"Content-Type": r[1].get("content-type", "text/plain")})

    async def files(self, q):
        await self.air()
        if not self.on or self.since() < 25:
            return web.Response(status=504)
        f = (self.card / q.match_info["path"]).resolve()
        if self.card.resolve() not in [f, *f.parents]:
            return web.Response(status=403)
        if f.is_dir():
            if not (f / "index.html").is_file():
                self.asked.append(q.path)
                return web.Response(text=self.folder_page(q.path, f), content_type="text/html") if self.folders and q.path.endswith("/") else web.Response(status=404)
            f = f / "index.html"
        if getattr(self, "live_app", False) and f.parent.name == "app" and (ROOT / "app" / f.name).is_file():
            shutil.copy(ROOT / "app" / f.name, f)                 # always the newest page while working on it
        if not f.is_file():
            return web.Response(status=404)
        if self.speed or self.rtos.recording or self.cut:
            return await self.crawl(q, f)
        return web.FileResponse(f, headers={"Content-Type": {".mp4": "video/mp4", ".jpg": "image/jpeg"}.get(f.suffix.lower(), "")} if f.suffix.lower() in (".mp4", ".jpg") else {})

    async def crawl(self, q, f):
        """as slow as the real camera's Wi-Fi; it breaks off when the camera starts recording, or at the button /cut"""
        size, m = f.stat().st_size, re.fullmatch(r"bytes=(\d+)-(\d*)", q.headers.get("Range", ""))
        a, b = (int(m[1]), int(m[2] or size - 1)) if m else (0, size - 1)
        r = web.StreamResponse(status=206 if m else 200, headers={"Content-Type": "application/octet-stream", "Accept-Ranges": "bytes", "Content-Length": str(b - a + 1)} | ({"Content-Range": "bytes %d-%d/%d" % (a, b, size)} if m else {}))
        r.last_modified = f.stat().st_mtime
        await r.prepare(q)
        began, sent = time.time(), 0
        with open(f, "rb") as s:
            s.seek(a)
            while a <= b and q.method != "HEAD":
                if self.rtos.recording or self.cut:
                    self.cut = False
                    q.transport.close()
                    break
                x = s.read(min(65536, b - a + 1))
                await r.write(x)
                a += len(x)
                sent += len(x)
                ahead = sent / (self.speed or 1e9) - (time.time() - began)
                if ahead > 0.05:                                  # Windows cannot sleep for less than 16 ms
                    await asyncio.sleep(ahead)
        return r

    async def live(self, q):
        await self.air()
        *way, name = [x for x in q.match_info["path"].split("/") if x not in ("", ".")] or [""]
        f = self.root / "var" / "www" / "live" / name if set(way) <= self.linux.links and len(way) <= 40 else None
        if not way and name == "amba.m3u8":                       # option -s: for this one name it waits until there is a new piece, 0.1 s at most
            end, count = time.time() + 0.1, lambda: self.preview and self.preview.count
            while time.time() < end and count() == self.told:
                await asyncio.sleep(0.01)
            self.told, name = count(), "aaba.m3u8"                # and answers with a copy
            if not f.is_file():
                return web.Response(status=404)
        found = self.memory.read("/".join([*way, name]), f)
        if found is None:
            return web.Response(status=404)
        size, data = found
        r = web.StreamResponse(headers={"Content-Length": str(size)})
        await r.prepare(q)
        await r.write(data)
        if len(data) < size:
            q.transport.close()
        return r

    async def serve(self, wifi_port, web_port, push_port=None, host="127.0.0.1"):
        @web.middleware
        async def there(q, handler):
            if time.time() < self.away:
                q.transport.abort()
                return web.Response(status=503)
            return await handler(q)
        a, b, c = web.Application(), web.Application(middlewares=[there]), web.Application()
        a.router.add_get("/{kind:camera|bacpac}/{code}", self.wifi)
        a.router.add_get("/button/{name}", self.button)
        a.router.add_get("/itron/{number}", self.from_linux)
        a.router.add_get("/live/{what}", self.program)
        c.router.add_get("/{key}", self.pushing)
        c.router.add_get("/{key}/{what:now|plain|mine}", self.pushing)
        c.router.add_post("/{key}/{what:look}", self.pushing)
        b.router.add_get("/gp/{name}", self.gp)
        b.router.add_get("/videos/{path:.*}", self.files)
        b.router.add_get("/live/{path:.*}", self.live)

        async def local(request, answer):                         # the camera's clock knows no time zone: it calls local time GMT
            if answer.last_modified:
                answer.last_modified = answer.last_modified.timestamp() + time.localtime().tm_gmtoff
        b.on_response_prepare.append(local)
        self.port, self.runners = wifi_port, []
        for r, port in ((web.AppRunner(a), wifi_port), (web.AppRunner(b), web_port), (web.AppRunner(c), push_port)):
            if port is None:
                continue
            self.runners.append(r)
            await r.setup()
            await web.TCPSite(r, host, port).start()


def noted(jpeg, how):
    """a photo with the note that the camera writes into each: how it was taken, at byte 1264 (C033778C: 9 burst, 10 time-lapse, 11 held, 13 single)"""
    at = lambda *v: struct.pack(">HHHII", 1, *v) + bytes(4)                     # a list with one entry, and none after it
    tiff = b"MM\0*\0\0\0\x08" + at(0x8769, 4, 1, 26) + at(0x927C, 7, 192, 1252)
    block = b"Exif\0\0" + tiff.ljust(1252, b"\0") + bytes([how]).ljust(192, b"\0")
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(block) + 2) + block + jpeg[2:]


def sample(card, clips=True):
    """a card as the user makes it, with a few pictures and clips on it"""
    import cv2
    import numpy as np
    import sdcard
    card = Path(card)
    d = card / "DCIM" / "100GOPRO"
    d.mkdir(parents=True, exist_ok=True)
    (card / "app").mkdir(exist_ok=True)
    for f in ("index.html", "icon.png", "start.sh", "api.sh", "live"):
        if (ROOT / "app" / f).exists():
            shutil.copy(ROOT / "app" / f, card / "app" / f)
    for name, data in sdcard.library(build.stock_firmware()[1]).items():
        (card / name).parent.mkdir(exist_ok=True)
        (card / name).write_bytes(data)

    def photo(name, n, w=1000, h=750):
        x, y = np.meshgrid(np.linspace(0, 1, w, dtype=np.float32), np.linspace(0, 1, h, dtype=np.float32))
        hill = 0.55 - 0.12 * np.abs(np.sin(x * 7 + n)) - 0.05 * np.abs(np.sin(x * 19 + 2 * n))
        im = np.where((y > hill)[..., None], np.stack([60 + 30 * x, 110 - 40 * y, 80 + 50 * np.sin(n + x * 3)], -1), np.stack([225 - 60 * y, 190 + 40 * y, 150 + 90 * y], -1))
        cv2.putText(im := im.clip(0, 255).astype(np.uint8), name[:8], (40, h - 56), cv2.FONT_HERSHEY_SIMPLEX, 2.5, (245, 245, 245), 6)
        (d / name).write_bytes(noted(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes(), 13 if name.startswith("GOPR") else 9))
    names = [("GOPR0003.JPG", 3)] + [("G001%04d.JPG" % i, i) for i in range(4, 14)] + [("GOPR0014.JPG", 14), ("GOPR0016.JPG", 16)]
    for n, i in names:
        photo(n, i)
    if clips:
        runs = [subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=%d,hue=h=%d" % (sec, hue), "-f", "lavfi", "-i", "sine=440:d=%d" % sec, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(d / n)])
                for n, sec, hue in (("GOPR0001.MP4", 5, 0), ("GP010001.MP4", 3, 60), ("GOPR0002.MP4", 4, 140), ("GOPR0015.MP4", 4, 220))]
        if any(r.wait() for r in runs):
            raise SystemExit("ffmpeg could not make the sample clips")


def args_path(query):
    return unquote_to_bytes(query.partition("p=")[2]).decode("latin1").lstrip("/")


def thumbnail(f):
    import cv2
    import numpy as np
    if f.suffix.upper() == ".JPG":
        im = cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_REDUCED_COLOR_4)
    else:
        c = cv2.VideoCapture(str(f))
        ok, im = c.read()
        c.release()
        im = im if ok else None
    if im is None:
        return None
    im = cv2.resize(im, (160, 160 * im.shape[0] // im.shape[1]), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", im)[1].tobytes()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--wifi", type=int, default=8010)
    a.add_argument("--web", type=int, default=8080)
    a.add_argument("--push", type=int, default=8554)
    a.add_argument("--card", type=Path, help="folder that plays the memory card; without it a sample card is made")
    o = a.parse_args()
    fresh = not o.card
    if fresh:
        o.card = Path(tempfile.mkdtemp(prefix="fakecard"))
        atexit.register(shutil.rmtree, o.card, True)
        sample(o.card)
    cam = Camera(o.card, o.wifi)
    cam.live_app = fresh
    threading.Thread(target=cam.boot, daemon=True).start()

    async def run():
        await cam.serve(o.wifi, o.web, o.push)
        print("camera ready: http://127.0.0.1:%d/videos/app/" % o.web, flush=True)
        await asyncio.Event().wait()
    asyncio.run(run())


if __name__ == "__main__":
    main()
