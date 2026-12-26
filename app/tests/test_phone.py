"""The Android app's own part (app/android/src, all of it that needs no phone) against the simulated camera.

It runs on the PC with app/android/tests/Desk.java in place of the phone.  Needs a JDK, see app/android/build_app.py.
"""
import asyncio
import json
import os
import random
import re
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
from test_app import free

PLAIN = ["Phone", "Diary", "Camera", "Finder", "Saver", "Server", "Film"]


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
        self.wifi, self.web, port = free(3)
        self.cam = fakecam.Camera(self.card, self.wifi)
        await self.cam.serve(self.wifi, self.web)
        self.work.mkdir()
        with open(self.work / "out.txt", "wb") as out:
            self.desk = subprocess.Popen(desk + [str(port), str(self.wifi), str(self.web), str(ROOT / "app"), str(self.work)], stdout=out, stderr=subprocess.STDOUT)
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
        part = "put=t0.0=" + "A" * 2731 + "="                                                      # the longest thing the page sends
        self.assertEqual([(await self.get(helper + q))[:2] for q in (part, "look=new", part)], [(409, b"new\n"), (200, b"ok\n"), (200, b"ok\n")])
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
