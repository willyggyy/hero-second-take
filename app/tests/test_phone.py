"""The Android app's own part (app/android/src, all of it that needs no phone) against the simulated camera.

It runs on the PC with app/android/tests/Desk.java in place of the phone.  Needs a JDK, see app/android/build_app.py.
"""
import asyncio
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
import aiohttp
import yarl

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "app" / "android")]
import build_app
import fakecam
from test_app import START, free

PLAIN = ["Phone", "Diary", "Camera", "Finder", "Saver", "Server", "Film", "Reel"]


def compile_desk(to):
    java = build_app.tools()[0]
    src = ROOT / "app" / "android"
    exe = ".exe" if os.name == "nt" else ""
    build_app.run(java / ("javac" + exe), "-encoding", "UTF-8", "-d", to, *[src / "src/tw/hero3/remote" / (n + ".java") for n in PLAIN], src / "tests" / "Desk.java")
    return [str(java / ("java" + exe)), "-XX:TieredStopAtLevel=1", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(to), "tw.hero3.remote.Desk"]


class Phone(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="t_phone", ignore_cleanup_errors=True)
        t = Path(self.tmp.name)
        try:
            desk = await asyncio.to_thread(compile_desk, t / "classes")
        except SystemExit as e:
            if "no JDK" in str(e):
                self.skipTest(str(e))
            raise
        self.card, self.work = t / "card", t / "work"
        await asyncio.to_thread(fakecam.sample, self.card, False)
        self.wifi, self.web, push, port = free(4)
        self.cam = fakecam.Camera(self.card, self.wifi)
        await self.cam.serve(self.wifi, self.web, push)
        self.work.mkdir()
        with open(self.work / "out.txt", "wb") as out:
            self.desk = subprocess.Popen(desk + [str(port), str(self.wifi), str(self.web), str(ROOT / "app"), str(self.work), str(push)], stdout=out, stderr=subprocess.STDOUT)
        for _ in range(200):
            if (self.work / "address.txt").exists() and (self.work / "address.txt").stat().st_size:
                break
            await asyncio.sleep(0.05)
        self.start = (self.work / "address.txt").read_text()
        self.base = self.start.split("/?")[0]
        self.http = aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True))

    async def asyncTearDown(self):
        await self.http.close()
        self.desk.kill()
        self.desk.wait()
        for r in self.cam.runners:
            await r.cleanup()
        self.cam.stream(False)
        self.tmp.cleanup()

    # ---- helpers
    async def get(self, path, **k):
        async with self.http.get(yarl.URL(self.base + path, encoded=True), allow_redirects=False, **k) as r:
            return r.status, await r.read(), r.headers

    async def app(self, what):
        code, body, _ = await self.get("/~/" + what)
        self.assertEqual(code, 200, what)
        return json.loads(body)

    async def until(self, test, seconds=12):
        end = time.time() + seconds
        while True:
            s = await self.app("state")
            if test(s):
                return s
            self.assertLess(time.time(), end, s)
            await asyncio.sleep(0.05)

    async def settled(self):
        return await self.until(lambda s: not s["busy"])

    async def do(self, *lines):
        (self.work / "cmd.new").write_text("\n".join(lines))
        (self.work / "cmd.new").rename(self.work / "cmd")
        while (self.work / "cmd").exists():
            await asyncio.sleep(0.03)
        await asyncio.sleep(0.1)

    async def button(self, name):
        async with self.http.get("http://127.0.0.1:%d/button/%s" % (self.wifi, name)) as r:
            return await r.json()

    async def enter(self):
        await self.get(self.start[len(self.base):])

    async def connect(self):
        await self.enter()
        await self.app("seek?new")
        self.assertEqual((await self.settled())["step"], "joined")

    def said(self):
        return (self.work / "out.txt").read_text(encoding="utf-8").splitlines()

    # ---- tests
    async def test_door(self):
        """only the app's own page gets in"""
        for p in ("/app/", "/~/state", "/videos/DCIM/100GOPRO/GOPR0003.JPG", "/?k=0123456789abcdef0123456789abcdef", "/"):
            self.assertEqual((await self.get(p))[0], 403, p)
        code, _, head = await self.get(self.start[len(self.base):])
        self.assertEqual((code, head["Location"]), (302, "/app/?phone"))
        self.assertIn("HttpOnly", head["Set-Cookie"])
        code, body, _ = await self.get("/app/?phone")
        self.assertEqual((code, body), (200, (ROOT / "app" / "index.html").read_bytes()))
        self.assertEqual((await self.get("/app/icon.png"))[1], (ROOT / "app" / "icon.png").read_bytes())
        for p in ("/app/api.sh", "/app/../key.jks", "/etc/passwd", "/favicon.ico"):
            self.assertEqual((await self.get(p))[0], 404, p)
        async with self.http.post(self.base + "/~/state") as r:
            self.assertEqual(r.status, 405)
        self.assertEqual((await self.get("/videos/DCIM/100GOPRO/GOPR0003.JPG"))[0], 504)          # not connected yet

    async def test_joining(self):
        await self.enter()
        self.assertEqual((await self.app("state"))["step"], "idle")
        await self.do("radio off")
        await self.app("seek")
        self.assertEqual((await self.settled())["step"], "radio")
        await self.do("radio on")                                         # goes on by itself
        self.assertEqual((await self.until(lambda s: s["step"] not in ("radio", "checking")))["step"], "first")
        await self.do("wrong on")
        s = await self.app("seek?new")
        self.assertEqual((s["busy"], s["pass"]), (True, "goprohero"))
        self.assertEqual((await self.settled())["step"], "denied")
        await self.do("wrong off")
        await self.app("pass?my%20secret%2B1&")
        await self.app("seek?new")
        s = await self.settled()
        self.assertEqual((s["step"], s["ssid"], s["pass"]), ("joined", self.cam.ssid, "goprohero"))              # the camera tells its real password
        self.assertIn("join null null my secret+1", self.said())
        await self.app("seek")                                            # the page was opened anew: all is well, no second join
        self.assertEqual((await self.settled())["step"], "joined")
        # the connection breaks: the page asks again, and this time the phone knows where to go
        await self.do("away")
        self.assertEqual((await self.app("state"))["step"], "lost")
        self.assertEqual((await self.get("/~/ask?camera/sx"))[0], 504)
        await self.app("seek")
        self.assertEqual((await self.settled())["step"], "joined")
        mac = ":".join("%02x" % b for b in self.cam.mac)
        self.assertEqual(self.said()[-1], "join %s %s goprohero" % (self.cam.ssid, mac))
        # switched off at the camera's side: not found, once the address is known to be right it is not tried a second time
        await self.button("wifi")
        await self.app("leave")
        self.assertEqual((await self.app("state"))["step"], "idle")
        await self.app("seek")
        self.assertEqual((await self.settled())["step"], "none")
        self.assertEqual(sum(x.startswith("join ") for x in self.said()), 4)
        # joined by hand in the phone's settings
        await self.button("wifi")
        await self.do("manual on")
        self.assertEqual((await self.until(lambda s: s["step"] == "joined"))["ssid"], self.cam.ssid)
        # another camera: asks again although one is known; the search can be called off
        await self.do("manual off")
        await self.app("seek?other")
        self.assertEqual((await self.until(lambda s: s["step"] != "checking"))["step"], "asking")
        self.assertEqual((await self.app("leave"))["busy"], False)
        await asyncio.sleep(1.5)
        self.assertEqual((await self.app("state"))["step"], "idle")
        # a phone that cannot join by itself
        await self.do("old on")
        await self.app("seek")
        self.assertEqual((await self.settled())["step"], "old")

    async def test_wrong_address(self):
        """should the camera's Wi-Fi have another address than it says, the name alone has to do"""
        await self.connect()
        await self.do("othermac on")
        await self.app("leave")
        for _ in range(2):
            await self.app("seek")
            self.assertEqual((await self.settled())["step"], "joined")
            await self.app("leave")
        mac = ":".join("%02x" % b for b in self.cam.mac)
        self.assertEqual([x.split()[2] for x in self.said() if x.startswith("join GOPRO")], [mac, "null", "null"])

    async def test_talking(self):
        await self.connect()
        code, body, _ = await self.get("/~/ask?camera/sx")
        self.assertEqual((code, len(body)), (200, 56))
        self.assertEqual((await self.get("/~/ask?camera/CM=%01"))[1][0], 0)
        self.assertEqual((await self.get("/~/ask?camera/sx"))[1][1], 1)
        self.assertEqual((await self.get("/~/ask?bacpac/se"))[1][9], 1)
        for bad in ("camera/../x", "camera/SX1", "http://1.2.3.4/", "camera/CM=%01&t=1", ""):
            self.assertEqual((await self.get("/~/ask?" + bad))[0], 400, bad)
        name = "100GOPRO/GOPR0003.JPG"
        data = (self.card / "DCIM" / name).read_bytes()
        code, body, head = await self.get("/videos/DCIM/" + name)
        self.assertEqual((code, body), (200, data))
        self.assertIn("Last-Modified", head)
        code, body, head = await self.get("/videos/DCIM/" + name, headers={"Range": "bytes=1000-1999"})
        self.assertEqual((code, body, head["Content-Range"]), (206, data[1000:2000], "bytes 1000-1999/%d" % len(data)))
        async with self.http.head(self.base + "/videos/DCIM/" + name) as r:
            self.assertEqual((r.status, int(r.headers["Content-Length"])), (200, len(data)))
        self.assertEqual((await self.get("/videos/DCIM/100GOPRO/NIX.JPG"))[0], 404)
        self.assertEqual(json.loads((await self.get("/gp/gpMediaList"))[1])["media"][0]["d"], "100GOPRO")
        self.assertEqual((await self.get("/gp/gpMediaMetadata?p=/" + name))[1][:2], b"\xff\xd8")
        start = re.search(r"const START = '([^']+)'", (ROOT / "app" / "index.html").read_text(encoding="utf-8"))[1]
        self.assertEqual((await self.get(start))[0], 200)
        helper = "/gp/hd2medialist?h3b=%s&" % json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["key"]
        self.assertEqual([(await self.get(helper + q))[:2] for q in ("look=own,4,4,2,film.100", "view=2", "view=9")], [(409, b"new\n"), (200, b"ok\n"), (404, b"card\n")])
        await self.button("power")
        self.assertEqual((await self.get("/~/ask?camera/sx"))[0], 410)                             # asleep: the page gets to know
        self.assertEqual((await self.get("/~/ask?bacpac/se"))[1][9], 0)
        self.assertEqual((await self.get("/~/ask?bacpac/PW=%01"))[0], 200)
        self.assertEqual((await self.get("/~/ask?bacpac/se"))[1][9], 1)

    async def test_live_picture(self):
        """the way round the camera's own web server, asked for exactly as the page does it, comes through the app's server"""
        page = (ROOT / "app" / "index.html").read_text(encoding="utf-8")
        links = re.search(r"const LINKS = '([^']+)'", page)[1]
        await self.connect()
        self.cam.stream(True)
        self.assertEqual((await self.get(links))[0], 504)             # the first preview starts the camera's web server anew
        for _ in range(12):
            await asyncio.sleep(0.4)
            if (code := (await self.get(links))[0]) == 200:
                break
        self.assertEqual((code, self.cam.linux.links), (200, {"x", "y"}))
        way = lambda turn: "/live/" + "".join("xy"[turn >> i & 1] + "/" for i in range(10))
        names, end = [], time.time() + 12
        for turn in range(1000):
            code, text, _ = await self.get(way(turn) + "amba.m3u8")
            names = [n for n in text.decode().split("\n") if n.endswith(".ts")] if code == 200 else []
            if names or time.time() > end:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(len(names), 8)
        code, piece, _ = await self.get(way(turn + 1) + names[-1])
        self.assertEqual((code, piece[:1], len(piece) % 188), (200, b"G", 0))
        self.assertEqual(piece, (self.cam.root / "var" / "www" / "live" / names[-1]).read_bytes())

    async def test_pushed_picture(self):
        """every picture goes on to the page at once, and a colour look the other way"""
        await self.connect()
        await self.get("/videos/app/")
        self.assertEqual((await self.get(START))[0], 200)
        key = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["key"]
        await self.get("/~/ask?camera/PV=%02")
        async with self.http.get(self.base + "/push/" + key) as r:
            self.assertEqual(r.status, 200)
            data, began, took = b"", time.time(), 0
            while time.time() - began < 2.5:
                data += await r.content.readany()
                took += 1
        kinds, times = [], []
        while len(data) >= 24:
            mark, kind, lost, n, t = struct.unpack("<2sBBII", data[:12])
            self.assertEqual((mark, lost), (b"H3", 0))
            kinds.append(kind)
            if kind < 2:
                times.append(t)
            data = data[24 + n:]
        first = [k for k in kinds if k < 2][0]
        self.assertEqual((first, {b - a for a, b in zip(times, times[1:])}), (1, {3003}))
        self.assertGreater(min(len(times), took), 40)                 # not kept back until a buffer is full
        self.assertEqual([(await self.get("/push/" + x))[0] for x in (key + "/now", "0" * 24, key + "/other", "../x", key + "/look")], [200, 403, 404, 404, 404])

        async def post(what, body):
            async with self.http.post(self.base + "/push/" + what, data=body) as r:
                return r.status
        self.assertEqual([await post(key + "/look", b"film.100\n\n"), await post(key + "/look", b"film.100\n\n" + b"\1" * 52608), await post(key, b"x"), await post(key + "/look", bytes(100000))], [200, 409, 405, 400])
        self.assertEqual(self.cam.worn, ["film.100"])

    async def test_picture_of_its_own(self):
        """the phone shows the live picture itself: it reads the stream as the page does, tells the page how it goes, and stops when the page goes away"""
        await self.connect()
        self.assertEqual((await self.get(START))[0], 200)
        key = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["key"]
        await self.get("/~/ask?camera/PV=%02")
        self.assertEqual([(await self.get("/~/" + x))[0] for x in ("live?" + key, "shot")], [501, 404])          # this one cannot: the browser has to do it
        async with self.http.get(self.base + "/push/" + key) as r:
            data, began = b"", time.time()
            while time.time() - began < 1.5:
                data += await r.content.readany()
        # the same stream with the description that the real camera sends, and with one that has a scaling list and tells more about itself
        stream = self.work / "stream.bin"
        real = bytes.fromhex("27640020ac34c80d83db016e020202800001f480ea6074300219000219 15de5c686004320004322bbcb87708".replace(" ", ""))
        out = bytearray()
        for i, sps in enumerate((None, real, bytes.fromhex("6764001facd940a02ff9610000030001000003003c8f18319600"))):
            nal = b"" if sps is None else b"\0\0\0\1" + sps + b"\0\0\1\x28\xee\x3c\xb0\0\0\1\x25\x88\x84\0\0\3\1\x7f"
            out += data if sps is None else struct.pack("<2sBBIIIII", b"H3", 1, 0, len(nal), 7 + i, 0, 0, 0) + nal
        stream.write_bytes(out)
        java = subprocess.run(self.desk.args[:self.desk.args.index("tw.hero3.remote.Desk") + 1] + ["reel", str(stream)], capture_output=True, text=True)
        self.assertEqual(java.returncode, 0, java.stderr)
        java = json.loads(java.stdout)
        page = subprocess.run(["node", str(HERE / "page.js")], input=json.dumps({"files": {"stream": str(stream)}, "run": ["""(() => {
            const cut = K.slicer(), open = K.opener(), hex = b => Buffer.from(b).toString('hex'), out = [];
            for (const p of cut(stream)) if (p.kind < 2) { const { what, shot } = open(K.units(p.data), p.t); if (shot) out.push([what ? [what.w, what.h, hex(what.sps), hex(what.pps)] : null, p.t, shot.key, ...shot.nal.map(hex)]); }
            return out; })()"""]}).encode(), capture_output=True)
        self.assertEqual(page.returncode, 0, page.stderr[-900:])
        page = json.loads(page.stdout)[0]
        self.assertGreater(len(page), 30)
        self.assertEqual([[x[0], *x[2:]] for x in java], [[x[0], *x[2:]] for x in page])
        n = len(page) - 2
        self.assertEqual([b[1] - a[1] for a, b in zip(java[:n], java[1:n])], [b[1] - a[1] for a, b in zip(page[:n], page[1:n])])
        self.assertEqual([x[0][:2] for x in java[-2:]], [[864, 480], [640, 360]])
        # and now it can
        await self.do("shows on")
        self.assertEqual((await self.get("/~/shot"))[:2], (200, b"\1\2\3"))
        self.assertEqual([(await self.get("/~/" + x))[0] for x in ("place?1,2,300,-4", "live?" + "0" * 24)], [200, 403])
        async with self.http.get(self.base + "/~/live?" + key) as r:
            self.assertEqual(r.status, 200)
            lines = [json.loads(await r.content.readline()) for _ in range(6)]
        self.assertEqual((lines[0], sorted(lines[1]["facts"])[:4]), ({"size": [432, 240]}, ["behind", "bytes", "came", "lost"]))
        self.assertGreater(lines[5]["facts"]["came"], lines[1]["facts"]["came"] + 10)
        for _ in range(40):
            await asyncio.sleep(.1)
            if "shown " in (self.work / "out.txt").read_text(encoding="utf-8", errors="replace"):
                break
        said = (self.work / "out.txt").read_text(encoding="utf-8", errors="replace")
        self.assertIn("place [1, 2, 300, -4]", said)
        self.assertIn("shown ", said)                                 # it has stopped, although nobody told it

    async def test_saving(self):
        await self.connect()
        big = random.Random(3).randbytes(14000000)
        (self.card / "DCIM/100GOPRO/GOPR0020.MP4").write_bytes(big)
        await self.button("crawl")
        s = await self.app("save?100GOPRO/GOPR0020.MP4,100GOPRO/GOPR0003.JPG,../evil,100GOPRO/NIX.JPG,100GOPRO/GOPR0003.JPG")
        self.assertEqual((s["save"]["busy"], s["save"]["of"]), (True, 3))
        await self.until(lambda s: s["save"]["part"] > 0.15)
        await self.button("cut")                                          # goes on where it stopped
        await self.until(lambda s: s["save"]["part"] > 0.3)
        await self.do("away")                                             # the whole Wi-Fi is gone, and no page asks for it
        await self.button("cut")
        self.assertNotEqual((await self.app("state"))["step"], "joined")
        await self.until(lambda s: s["step"] == "joined")
        await self.until(lambda s: s["save"]["part"] > 0.55)
        await self.button("shutter")
        s = await self.until(lambda s: s["save"]["waiting"])
        self.assertTrue(s["save"]["busy"])
        await self.button("shutter")
        s = await self.until(lambda s: not s["save"]["busy"], 20)
        self.assertEqual({k: s["save"][k] for k in ("of", "bad", "now", "full")}, {"of": 3, "bad": 1, "now": 3, "full": False})
        self.assertEqual(s["save"]["where"], "HERO3")
        self.assertEqual((self.work / "GOPR0020.MP4").read_bytes(), big)
        self.assertEqual((self.work / "GOPR0003.JPG").read_bytes(), (self.card / "DCIM/100GOPRO/GOPR0003.JPG").read_bytes())
        self.assertAlmostEqual((self.work / "GOPR0003.JPG").stat().st_mtime, (self.card / "DCIM/100GOPRO/GOPR0003.JPG").stat().st_mtime, delta=2)
        self.assertEqual([x for x in self.said() if x.startswith("saving")], ["saving true", "saving false"])
        self.assertIsNone((await self.app("done"))["save"])
        # once more: it is there already
        t = time.time()
        await self.app("save?100GOPRO/GOPR0020.MP4")
        s = await self.until(lambda s: not s["save"]["busy"])
        self.assertEqual((s["save"]["bad"], time.time() - t < 1), (0, True))
        # the photos of a time-lapse have a folder of their own
        await self.app("save?lapse:100GOPRO/G0010004.JPG,lapse:100GOPRO/G0010005.JPG,other:100GOPRO/G0010006.JPG")
        s = await self.until(lambda s: not s["save"]["busy"])
        self.assertEqual((s["save"]["of"], s["save"]["bad"], s["save"]["where"]), (2, 0, "HERO3 縮時"))
        self.assertEqual({f.name: f.read_bytes() for f in (self.work / "HERO3 縮時").iterdir()}, {n: (self.card / "DCIM/100GOPRO" / n).read_bytes() for n in ("G0010004.JPG", "G0010005.JPG")})
        self.assertFalse((self.work / "G0010004.JPG").exists())
        await self.app("save?lapse:100GOPRO/G0010007.JPG,100GOPRO/GOPR0016.JPG")
        s = await self.until(lambda s: not s["save"]["busy"])
        self.assertEqual((s["save"]["bad"], s["save"]["where"], (self.work / "GOPR0016.JPG").exists()), (0, "HERO3」和「HERO3 縮時", True))
        # stopped, and a phone without room
        (self.work / "GOPR0020.MP4").unlink()
        await self.app("save?100GOPRO/GOPR0020.MP4,100GOPRO/GOPR0014.JPG")
        await self.until(lambda s: s["save"]["part"] > 0.1)
        s = await self.app("stop")
        s = await self.until(lambda s: not s["save"]["busy"])
        self.assertEqual((s["save"]["bad"], list(self.work.glob("*.part")), (self.work / "GOPR0020.MP4").exists()), (2, [], False))
        await self.do("full on")
        await self.app("save?100GOPRO/GOPR0014.JPG,100GOPRO/GOPR0016.JPG")
        s = await self.until(lambda s: not s["save"]["busy"])
        self.assertEqual((s["save"]["bad"], s["save"]["full"]), (2, True))

    async def test_diary(self):
        await self.connect()
        await self.app("note?%E7%9B%B8%E6%A9%9F+1%0Atwo")
        code, body, _ = await self.get("/~/log?0")
        n, *lines = body.decode("utf-8").split("\n")
        self.assertEqual(int(n), len(lines))
        self.assertTrue(lines[-1].endswith("page: 相機+1 two"), lines[-1])
        self.assertTrue(any("joined " + self.cam.ssid in x for x in lines))
        self.assertEqual((await self.get("/~/log?" + n))[1].decode(), n + "\n")
        self.assertNotIn("goprohero", body.decode("utf-8"))               # no passwords in what may be handed on
        self.assertNotIn("goprohero", (self.work / "diary.txt").read_text(encoding="utf-8"))
        await self.app("hold?11")
        await self.app("share?log")
        await self.app("share")
        await self.app("wifi")
        self.assertEqual(self.said()[-4:], ["hold true true", "share true", "share false", "settings"])
        self.assertEqual((await self.get("/~/nonsense"))[0], 404)


class Package(unittest.TestCase):
    def test_same_page(self):
        """the APK on hand has the page as it is now"""
        f = ROOT / "HERO3.apk"
        if not f.exists():
            self.skipTest("no HERO3.apk, see app/android/build_app.py")
        with zipfile.ZipFile(f) as z:
            for n in ("index.html", "icon.png"):
                self.assertEqual(z.read("assets/" + n), (ROOT / "app" / n).read_bytes(), n + ": build the APK again")

    def test_older_phones(self):
        """nothing that came after Android 8 is used without a look at the phone's version"""
        r = subprocess.run([sys.executable, "-B", str(ROOT / "app/android/tests/check_api.py")], capture_output=True, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        said = (r.stdout + r.stderr).decode("utf-8", "replace")
        if r.returncode and "no JDK" in said:
            self.skipTest("no JDK")
        self.assertEqual(r.returncode, 0, said)
        self.assertRegex(said, r"\d{4} uses looked at")

    def test_film_clock(self):
        with tempfile.TemporaryDirectory(prefix="t_phone", ignore_cleanup_errors=True) as t:
            t = Path(t)
            try:
                desk = compile_desk(t / "classes")
            except SystemExit as e:
                if "no JDK" in str(e):
                    self.skipTest(str(e))
                raise
            f = t / "a.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=10:d=1", "-f", "lavfi", "-i", "sine=d=1", "-metadata", "creation_time=2026-12-24T21:30:00Z", str(f)], check=True)
            was = f.read_bytes()

            def times():
                out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=creation_time:stream_tags=creation_time", "-of", "json", str(f)], capture_output=True, check=True).stdout
                out = json.loads(out)
                return {out["format"]["tags"]["creation_time"], *(s["tags"]["creation_time"] for s in out["streams"])}
            shift = lambda s: subprocess.run(desk + ["film", str(f), str(s)], capture_output=True, check=True, text=True).stdout.strip()
            self.assertEqual(shift(28800), "10")
            self.assertEqual(times(), {"2026-12-24T13:30:00.000000Z"})
            self.assertEqual(shift(-28800), "10")
            self.assertEqual(f.read_bytes(), was)
            for broken in (was[:-200], was[:40], b"", random.Random(1).randbytes(5000)):          # anything odd stays as it is
                f.write_bytes(broken)
                self.assertIn(shift(28800), ("0", ""))
                self.assertEqual(f.read_bytes(), broken)


if __name__ == "__main__":
    unittest.main()
