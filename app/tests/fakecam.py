"""A HERO3 Black made of its own firmware, for testing the app without the camera.

* camera/.. commands are answered by the original machine code of HD3.03.03.00, run by firmware/tests/armemu.py
* /gp/gpExec follows the disassembled original (parameter order, lengths, decoding, quotes)
* start.sh and api.sh are the real files from the card, run by a real shell; only paths, mount and wget are redirected
Not the real thing: recording, preview pictures and everything that needs hardware are acted out.

python app/tests/fakecam.py [--wifi 8010] [--web 8080] [--card FOLDER]
"""
import argparse
import asyncio
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote_to_bytes
from aiohttp import web

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "src"), str(ROOT / "firmware" / "tests")]
import armemu  # noqa: E402
import build  # noqa: E402
import camshell  # noqa: E402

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


class Rtos:
    """the part of the camera's main program that answers Wi-Fi commands"""

    def __init__(self):
        image = build.stock_firmware()[1].b
        self.fn = handlers()
        c = self.c = armemu.CPU(bytes(image))
        self.lock, self.recording, self.busy_since = threading.RLock(), False, 0.0
        self.minutes, self.photos_left, self.photos, self.videos, self.bars, self.card, self.preview = 92, 2310, 0, 0, 2, True, False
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
        h[0xC033065C] = lambda c: int(time.time() - self.busy_since) if self.recording else 0
        h[0xC01ABA3C] = lambda c: self.photos_left
        h[0xC0330674] = lambda c: self.minutes * 60
        h[0xC0308514] = lambda c: self.videos
        h[0xC0336214] = lambda c: 0
        h[0xC01749B8] = lambda c: self.bars
        h[0xC013E9C4] = lambda c: 67
        for off, v in ((0x02, 2), (0x95, 5), (0x96, 2), (0x97, 2), (0x9A, 4), (0x9C, 5), (0xA3, 0)):
            c.wb(CFG + off, v)
        c.put(CFG + 0xAD, b"HERO3 Black\0")
        for code, v in (("PT", 0), ("VV", 3), ("FS", 7), ("FV", 0), ("BS", 2), ("LB", 2), ("PR", 5), ("BU", 4), ("TI", 5), ("DM", 0)):
            self.run(code, bytes([v]))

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


class Linux:
    """the other half of the camera: a file tree, gpExec and the CGI folder"""

    def __init__(self, root, card, wifi_port):
        self.root, self.port = Path(root), wifi_port
        for d in ("tmp", "proc", "usr/local/gopro/bin", "usr/local/gopro/cgi-bin", "bin", "var/www/live", "stub", "run"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        self.card = Path(card)
        self.put("proc/uptime", "123.45 100.00\n")
        self.put("proc/stat", "cpu 1 2 3 4 %f\n" % time.time())
        self.put("proc/mounts", "tmpfs /tmp tmpfs rw 0 0\n")
        self.put("bin/sh", "")
        self.put("usr/local/gopro/cgi-bin/hd2medialist", "#!/bin/sh\nprintf 'Content-type: application/json\\n\\n{\"stock\":true}\\n'\n")
        self.sh = shutil.which("sh") or next((str(p) for p in (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git").glob("**/bin/sh.exe")), None)
        if not self.sh:
            raise SystemExit("this test needs a shell; Git for Windows brings one")
        r = self.posix(self.root)
        self.put("stub/mount", '#!/bin/sh\n[ "$1" = --bind ] && [ $# = 3 ] || { echo "mount: $*" >&2; exit 1; }\n[ -e "$2" ] && [ -e "$3" ] || exit 1\necho "none ${3#%s} tmpfs rw 0 0" >> %s/proc/mounts\necho "${2#%s} ${3#%s}" >> %s/run/binds\n' % (r, r, r, r, r))
        self.put("stub/setsid", '#!/bin/sh\nexec "$@"\n')
        self.put("stub/wget", '#!/bin/sh\n# only what BusyBox 1.19.3 knows\n[ "$1" = -q ] && [ "$2" = -T ] && [ "$4" = -O ] && [ "$5" = - ] && [ $# = 6 ] || { echo "wget: $*" >&2; exit 1; }\nurl="$6"\ncase "$url" in http://10.9.9.9/*) ;; *) exit 1 ;; esac\nexec curl -s -f --globoff -m "$3" "http://127.0.0.1:%d/${url#http://10.9.9.9/}"\n' % wifi_port)
        for n in ("mount", "setsid", "wget"):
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
        text = text.replace("/tmp/fuse_d", "@CARD@")
        text = re.sub(r"(?<![\w.}])/(tmp|proc|usr/local/gopro|var/www)/", lambda m: r + "/" + m.group(1) + "/", text)
        text = re.sub(r"(?<![\w.}])/tmp\b", r + "/tmp", text)
        return text.replace("@CARD@", self.posix(self.card))

    def shell(self, script, env=None, wait=True):
        """runs a script file of the camera"""
        text = Path(script).read_text(encoding="ascii")
        fd, tmp = tempfile.mkstemp(suffix=".sh", dir=self.root / "run")
        with os.fdopen(fd, "w", newline="\n") as f:
            f.write("PATH=%s:$PATH\n" % self.posix(self.root / "stub").replace(" ", "\\ ") + self.local(text).replace("setsid /bin/sh $D/api", "setsid %s $0" % self.posix(self.sh).replace(" ", "\\ ")).replace("exec $D/original", "exec sh $D/original"))
        e = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP", "WINDIR", "COMSPEC")}
        e.update(PATH=os.pathsep.join([str(Path(self.sh).parent), str(Path(self.sh).parent.parent / "usr" / "bin"), str(Path(self.sh).parent.parent / "ucrt64" / "bin"), str(Path(self.sh).parent.parent / "mingw64" / "bin"), os.environ.get("PATH", "")]), LC_ALL="C", **(env or {}))
        return subprocess.run([self.sh, tmp.replace("\\", "/")], stdin=subprocess.DEVNULL, capture_output=True, env=e, timeout=60)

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


MAC = bytes.fromhex("D4D919A0B1C2")


class Camera:
    def __init__(self, card, wifi_port=8010, root=None, password="goprohero"):
        self.on, self.password, self.preview = True, password, None
        self.radio, self.ssid, self.mac = True, "GOPRO-BP-" + MAC.hex().upper(), MAC
        self.slow, self.woke = False, 0.0                         # slow: starting up takes as long as in the real one
        self.speed, self.cut = 0, False                           # bytes a second for files, 0: no limit
        atexit.register(lambda: self.preview and self.preview.kill())
        self.rtos = Rtos()
        self.root = Path(root or tempfile.mkdtemp(prefix="fakecam"))
        if not root:
            atexit.register(shutil.rmtree, self.root, True)
        self.card = Path(card)
        self.linux = Linux(self.root, self.card, wifi_port)
        self.log = []
        self.count()

    def boot(self):
        """switching on: the original shell runs autoexec.ash from the card and writes its log there"""
        import patches as P
        auto = self.card / "autoexec.ash"
        (self.card / "h3b" / "log.txt").unlink(missing_ok=True)
        if not auto.is_file():
            return
        stock = build.stock_firmware()[1]
        sh = camshell.Shell(bytes(stock.b), {"d:\\" + p.relative_to(self.card).as_posix().replace("/", "\\"): p.read_bytes() for p in [auto, *(self.card / "h3b").glob("*.ash")]})
        use = lambda: sh.cpu.put(P.AAA_LIVE, sh.cpu.mem(P.AAA_STATIC, 0x60))       # what a mode change does
        use()
        sh.stubs["t"] = lambda av: use() if av[:3] == ["t", "app", "appmode"] else None
        sh.stubs["ver"] = lambda av: None
        sh.boot()
        for name, data in sh.files.items():
            if name.endswith("log.txt"):
                (self.card / "h3b" / "log.txt").write_bytes(bytes(data))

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

    def act(self, code, p):
        """what the commands do in the world outside the settings"""
        r = self.rtos
        if code == "SH":
            mode = r.c.rb(SYS + 0x49)
            if p == b"\1" and mode == 0 and not r.recording:
                r.recording, r.busy_since = True, time.time()
                self.stream(False)
            elif p == b"\0" and r.recording:
                r.recording = False
                self.new_file(".MP4")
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
        """the preview as the original writes it: pieces of eight pictures, a list of the newest ones"""
        d = self.root / "var" / "www" / "live"
        self.rtos.preview = bool(on)
        if self.preview and not on:
            self.preview.terminate()
            self.preview.wait()
            for f in d.iterdir():
                f.unlink()
            self.preview = None
        elif on and not self.preview:
            size = "320x240" if self.rtos.c.rb(CFG + 2) in (37, 41, 42, 30, 43) else "432x240"
            self.preview = subprocess.Popen(["ffmpeg", "-v", "error", "-re", "-f", "lavfi", "-i", "testsrc2=s=%s:r=30000/1001" % size, "-c:v", "libx264", "-profile:v", "main", "-preset", "veryfast", "-tune", "zerolatency", "-pix_fmt", "yuv420p", "-b:v", "600k", "-maxrate", "600k", "-bufsize", "300k",
                                             "-force_key_frames", "expr:not(mod(n,8))", "-x264-params", "cabac=0:bframes=0:open-gop=1:scenecut=0:keyint=32:min-keyint=1:8x8dct=0:weightp=0",
                                             "-f", "hls", "-hls_time", "0.26", "-hls_list_size", "8", "-hls_flags", "delete_segments+omit_endlist", "-hls_segment_filename", str(d / "amba_hls-%d.ts"), str(d / "amba.m3u8")], stdin=subprocess.DEVNULL)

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
        self.rtos.recording = False
        self.stream(False)
        shutil.rmtree(self.root / "tmp" / "h3b", ignore_errors=True)
        (self.root / "run" / "binds").unlink(missing_ok=True)
        self.linux.put("proc/mounts", "tmpfs /tmp tmpfs rw 0 0\n")

    # ---- the web server (port 8080 from outside)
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
        if name == "gpExec":
            status, why = await asyncio.to_thread(self.linux.gpexec, query)
            return web.json_response({"status": "ok"} if status == 200 else {"status": "fail", "code": why}, status=status)
        if name == "gpMediaList":
            return web.json_response(self.medialist())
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
        f = self.root / "var" / "www" / "live" / Path(q.match_info["path"]).name
        try:
            return web.Response(body=f.read_bytes(), headers={"Cache-Control": "no-store"})
        except OSError:
            return web.Response(status=404)

    async def serve(self, wifi_port, web_port, host="127.0.0.1"):
        a, b = web.Application(), web.Application()
        a.router.add_get("/{kind:camera|bacpac}/{code}", self.wifi)
        a.router.add_get("/button/{name}", self.button)
        b.router.add_get("/gp/{name}", self.gp)
        b.router.add_get("/videos/{path:.*}", self.files)
        b.router.add_get("/live/{path:.*}", self.live)

        async def local(request, answer):                         # the camera's clock knows no time zone: it calls local time GMT
            if answer.last_modified:
                answer.last_modified = answer.last_modified.timestamp() + time.localtime().tm_gmtoff
        b.on_response_prepare.append(local)
        self.runners = [web.AppRunner(a), web.AppRunner(b)]
        for r, port in zip(self.runners, (wifi_port, web_port)):
            await r.setup()
            await web.TCPSite(r, host, port).start()


def sample(card, clips=True):
    """a card as the user makes it, with a few pictures and clips on it"""
    import cv2
    import numpy as np
    import sdcard
    card = Path(card)
    d = card / "DCIM" / "100GOPRO"
    d.mkdir(parents=True, exist_ok=True)
    (card / "app").mkdir(exist_ok=True)
    for f in ("index.html", "icon.png", "start.sh", "api.sh"):
        if (ROOT / "app" / f).exists():
            shutil.copy(ROOT / "app" / f, card / "app" / f)
    for name, data in sdcard.library(build.stock_firmware()[1]).items():
        (card / name).parent.mkdir(exist_ok=True)
        (card / name).write_bytes(data)

    def photo(name, n, w=1600, h=1200):
        x, y = np.meshgrid(np.linspace(0, 1, w, dtype=np.float32), np.linspace(0, 1, h, dtype=np.float32))
        hill = 0.55 - 0.12 * np.abs(np.sin(x * 7 + n)) - 0.05 * np.abs(np.sin(x * 19 + 2 * n))
        im = np.where((y > hill)[..., None], np.stack([60 + 30 * x, 110 - 40 * y, 80 + 50 * np.sin(n + x * 3)], -1), np.stack([225 - 60 * y, 190 + 40 * y, 150 + 90 * y], -1))
        cv2.putText(im := im.clip(0, 255).astype(np.uint8), name[:8], (60, h - 90), cv2.FONT_HERSHEY_SIMPLEX, 4, (245, 245, 245), 10)
        cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(d / name)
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
        await cam.serve(o.wifi, o.web)
        print("camera ready: http://127.0.0.1:%d/videos/app/" % o.web, flush=True)
        await asyncio.Event().wait()
    asyncio.run(run())


if __name__ == "__main__":
    main()
