"""The app against the simulated camera: python app/tests/run_all.py

The page's program runs in node, the answers come from the original firmware's own code (see fakecam.py).
"""
import asyncio
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
import aiohttp
import yarl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fakecam

START = "/gp/gpExec?p=../../../../bin/sh&a=%22/tmp/fuse_d/app/start.sh%22&c=run"


def page(*run, **files):
    """expressions evaluated inside the page's program"""
    r = subprocess.run(["node", str(HERE / "page.js")], input=json.dumps({"run": run, "files": {k: str(v) for k, v in files.items()}}).encode(), capture_output=True)
    if r.returncode:
        raise AssertionError(r.stderr.decode("utf-8", "replace")[-1500:])
    return json.loads(r.stdout)


def free(n):
    s = [socket.create_server(("127.0.0.1", 0)) for _ in range(n)]
    ports = [x.getsockname()[1] for x in s]
    for x in s:
        x.close()
    return ports


class Settings(unittest.TestCase):
    """what the page offers is what the camera takes, and the page reads it back correctly"""

    @classmethod
    def setUpClass(cls):
        cls.r = fakecam.Rtos()

    def send(self, code, *v):
        return self.r.command(code, bytes(v), lambda c, p: True)[0]

    def status(self):
        return list(self.r.command("sx", b"", lambda c, p: True))

    def test_every_resolution(self):
        formats, palfs = page("FORMATS.map(f => ({vv: f.vv, fs: f.fs, fov: f.fs.map(x => f.fov ? f.fov(x) : [0]), raw: f.raw || []}))", "PALFS")
        seen, wanted, rules = [], [], []
        for pal in (0, 1):
            self.send("VM", pal)
            for f in formats:
                for fs, views in zip(f["fs"], f["fov"]):
                    fs = palfs.get(str(fs), fs) if pal else fs
                    for protune in (0, 1):
                        self.send("PT", 0), self.send("LO", 0), self.send("PN", 0), self.send("VV", f["vv"]), self.send("FS", fs)
                        for v in views:
                            self.assertEqual(self.send("FV", v), 0)
                            self.assertEqual(self.status()[7], v, "view %d in %s" % (v, (f["vv"], fs)))
                        self.send("FV", 0)
                        if protune:
                            self.send("PT", 1)
                            self.send("VV", f["vv"]), self.send("FS", fs)            # asked again, the camera goes to a mode that has Protune
                            self.assertTrue(self.status()[30] & 2)
                            self.assertEqual(self.status()[50:52] != [f["vv"], fs], fs in f["raw"], (f["vv"], fs))
                            if fs in f["raw"]:
                                continue
                        self.assertEqual(self.status()[50:52], [f["vv"], fs])
                        seen.append(self.status())
                        wanted.append([f["vv"], fs, bool(protune), bool(pal)])
                        self.send("LO", 1)
                        loops = self.status()[37] == 1
                        snaps = not protune and self.r.c.rb(fakecam.CFG + 2) in (2, 38, 41, 7)      # C01AB180
                        rules.append([loops, snaps])
        self.send("VM", 0), self.send("PT", 0), self.send("LO", 0)
        got = page("%s.map(b => { const c = parse(b); return [[c.vv, c.fs, c.protune, c.pal], [canLoop(c), canSnap(c)]]; })" % json.dumps(seen))[0]
        self.assertEqual([g[0] for g in got], wanted)
        self.assertEqual([g[1] for g in got], rules)
        self.assertGreater(len(got), 40)

    def test_every_choice(self):
        """each setting: command, its values, the name the page reads it by"""
        photo, burst, every = page("Object.keys(PHOTO).map(Number)", "BURST.map((b, i) => i)", "EVERY.map(e => e[0])")
        todo = [("PR", photo, "photo"), ("BU", burst, "burst"), ("TI", every, "every"), ("CS", [3, 5, 10, 0], "hold"), ("BS", [0, 1, 2], "beep"), ("LB", [0, 1, 2], "led"), ("AO", [1, 2, 3, 0], "off"),
                ("DM", [1, 2, 3, 0], "start"), ("EX", [1, 0], "spot"), ("UP", [1, 0], "flip"), ("OB", [1, 0], "one"), ("DS", [1, 0], "osd"), ("PN", [1, 2, 3, 4, 0], "pn")]
        self.send("VV", 3), self.send("FS", 4)
        seen, wanted = [], []
        for code, values, name in todo:
            for v in values:
                self.assertEqual(self.send(code, v), 0, (code, v))
                seen.append((self.status(), name))
                wanted.append(v)
        got = page("%s.map(([b, n]) => Number(parse(b)[n]))" % json.dumps(seen))[0]
        self.assertEqual([(n, g) for (_, n), g in zip(seen, got)], [(n, w) for (_, n), w in zip(seen, wanted)])

    def test_nothing_changes_while_recording(self):
        self.r.recording = True
        try:
            before = self.status()[50:52]
            self.assertNotEqual(self.send("VV", 1), 0)
            now = self.status()
            self.assertEqual(now[50:52], before)
            self.assertTrue(page("parse(%s).rec" % json.dumps(now))[0])
        finally:
            self.r.recording = False


class Card(unittest.IsolatedAsyncioTestCase):
    """the helper on the card, over HTTP"""

    async def asyncSetUp(self):
        self.card = Path(tempfile.mkdtemp(prefix="t_card"))
        await asyncio.to_thread(fakecam.sample, self.card, False)
        self.wifi, self.web = free(2)
        self.cam = fakecam.Camera(self.card, self.wifi)
        await self.cam.serve(self.wifi, self.web)
        self.http = aiohttp.ClientSession(auto_decompress=False)
        self.assertEqual((await self.get(START))[0], 200)
        self.key = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["key"]

    async def asyncTearDown(self):
        await self.http.close()
        for r in self.cam.runners:
            await r.cleanup()
        shutil.rmtree(self.card, ignore_errors=True)

    async def get(self, path):
        async with self.http.get(yarl.URL("http://127.0.0.1:%d%s" % (self.web, path), encoded=True)) as r:
            return r.status, await r.read()

    async def ask(self, what):
        return await self.get("/gp/hd2medialist?h3b=%s&%s" % (self.key, what))

    async def test_commands(self):
        st, b = await self.ask("camera/sx")
        self.assertEqual((st, len(b)), (200, 56))
        self.assertEqual((await self.ask("camera/VV=%04"))[1][0], 0)
        self.assertEqual((await self.ask("camera/FS=%05"))[1][0], 0)
        self.assertEqual(list((await self.ask("camera/sx"))[1][50:52]), [4, 5])
        self.assertIn(b"HD3.03.03.00", (await self.ask("camera/cv"))[1])
        self.assertEqual((await self.ask("camera/VV=%63"))[1][:1], b"\1")
        self.assertEqual((await self.get("/gp/hd2medialist?h3b=0000000000000000&camera/sx"))[0], 403)
        for bad in ("camera/sx;reboot", "use=../x", "use=nothere", "job=1,2", "job=1,2,7", "job=x,1,1", "bad"):
            self.assertIn((await self.ask(bad))[0], (400, 404), bad)
        old = await self.get("/gp/hd2medialist")                                                  # the original program still answers
        self.assertEqual(old[0], 200)
        self.assertNotIn(b"h3b", old[1])

    async def test_diary(self):
        """what the page writes down ends up on the card, and does not grow for ever"""
        f = self.card / "h3b" / "app.txt"
        self.assertEqual((await self.ask("log=12%3A00%20%E7%9B%B8%E6%A9%9F%0Atwo"))[0], 200)
        self.assertEqual((await self.ask("log=three"))[0], 200)
        self.assertEqual(f.read_text(), "12%3A00%20%E7%9B%B8%E6%A9%9F%0Atwo\nthree\n")
        f.write_text("x" * 200001)
        self.assertEqual((await self.ask("log=four"))[0], 200)
        self.assertEqual((f.read_text(), (self.card / "h3b" / "app.old").stat().st_size), ("four\n", 200001))
        shutil.rmtree(self.card / "h3b")                                                          # a card without our files stays clean
        self.assertEqual((await self.ask("log=five"))[0], 404)

    async def test_profiles(self):
        library = json.loads((self.card / "h3b" / "profiles.json").read_text(encoding="utf-8"))
        for p in library:
            self.assertEqual((await self.ask("use=" + p["id"]))[0], 200)
            self.assertEqual((self.card / "autoexec.ash").read_bytes(), (self.card / "h3b" / (p["id"] + ".ash")).read_bytes())
            self.assertEqual(json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["use"], p["id"])
        self.assertEqual((await self.ask("use=none"))[0], 200)
        self.assertEqual(json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["use"], "")

    async def test_timer(self):
        """after 1 s it records for 2 s, a new time replaces the old, the power-off setting comes back"""
        await self.ask("camera/AO=%02")
        self.assertEqual((await self.ask("job=600,30,2"))[0], 200)
        self.assertEqual((await self.ask("job=1,2,2"))[0], 200)
        t = time.time()
        while not self.cam.rtos.recording and time.time() - t < 12:
            await asyncio.sleep(0.05)
        began = time.time()
        self.assertTrue(self.cam.rtos.recording)
        while self.cam.rtos.recording and time.time() - began < 12:
            await asyncio.sleep(0.05)
        self.assertTrue(1.5 < time.time() - began < 6, time.time() - began)
        await asyncio.sleep(7)
        self.assertEqual((await self.ask("camera/sx"))[1][6], 2)
        self.assertEqual(json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["job"], "")

    async def test_album(self):
        """the page's list holds every file once, and deleting takes exactly what was chosen"""
        async def album():
            return page("sortMedia(%s)" % json.dumps(json.loads((await self.get("/gp/gpMediaList"))[1])["media"]))[0]
        (self.card / "DCIM/100GOPRO/G0010006.JPG").unlink()
        for n in ("GOPR0001.MP4", "GP010001.MP4", "GOPR0002.MP4"):
            (self.card / "DCIM/100GOPRO" / n).write_bytes(b"x" * 1000)
        a = await album()
        self.assertEqual([v["n"] for v in a], ["GOPR0016.JPG", "GOPR0014.JPG", "G0010004.JPG", "GOPR0003.JPG", "GOPR0002.MP4", "GOPR0001.MP4"])
        self.assertEqual(sorted(n for v in a for n in v["names"]), sorted(p.name for p in (self.card / "DCIM/100GOPRO").iterdir()))
        size = lambda n: "%%%02x%s" % (len("100GOPRO/" + n), "100GOPRO/" + n)
        self.assertEqual((await self.ask("camera/DF=" + size("GOPR0014.JPG")))[1], b"\0")
        self.assertEqual((await self.ask("camera/DG=" + size("G0010004.JPG")))[1], b"\0")
        self.assertEqual([v["n"] for v in await album()], ["GOPR0016.JPG", "GOPR0003.JPG", "GOPR0002.MP4", "GOPR0001.MP4"])

    async def test_asleep(self):
        await self.ask("bacpac/PW=%00")
        self.assertNotEqual((await self.ask("camera/sx"))[0], 200)
        async with self.http.get("http://127.0.0.1:%d/bacpac/PW?t=goprohero&p=%%01" % self.wifi) as r:
            self.assertEqual(r.status, 200)
        self.assertEqual((await self.get(START))[0], 200)
        self.assertNotEqual((await self.ask("camera/sx"))[0], 200)                                # a new start, a new key
        self.key = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["key"]
        self.assertEqual(len((await self.ask("camera/sx"))[1]), 56)


class Live(unittest.TestCase):
    """the page's own player: pieces of the camera's stream become a film the browser can take, picture for picture"""

    def check(self, size, codec):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=%s:r=30:d=1.6" % size, *codec, "-pix_fmt", "yuv420p", "-g", "8", "-f", "mpegts", str(d / "a.ts")], check=True)
            w, h = map(int, size.split("x"))
            run = """(() => { const p = pictures(ts), first = p.find(x => x.nal.some(n => (n[0] & 31) === 7)), of = k => first.nal.find(n => (n[0] & 31) === k);
              const shots = p.map((x, i) => ({ len: 3000, key: x.nal.some(n => (n[0] & 31) === 5), nal: x.nal.filter(n => (n[0] & 31) === 1 || (n[0] & 31) === 5) }));
              const film = join(opening(of(7), of(8)), fragment(1, 0, shots.slice(0, 16)), fragment(2, 48000, shots.slice(16)));
              return { n: p.length, size: dimensions(of(7)), steps: p.slice(1).map((x, i) => x.t - p[i].t), film: Buffer.from(film).toString('base64') }; })()"""
            got = page(run, ts=d / "a.ts")[0]
            import base64
            (d / "a.mp4").write_bytes(base64.b64decode(got["film"]))
            self.assertEqual(got["n"], 48)
            self.assertEqual(got["size"], [w, h])
            self.assertEqual(set(got["steps"]), {3000})
            sums = [subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(d / f), "-map", "0:v", "-f", "framemd5", "-"], capture_output=True, text=True, check=True).stdout for f in ("a.ts", "a.mp4")]
            sums = [[x.split(",")[-1].strip() for x in s.splitlines() if x and x[0] != "#"] for s in sums]
            self.assertEqual(len(sums[0]), 48)
            self.assertEqual(sums[0], sums[1])

    def test_wide(self):
        self.check("432x240", ["-c:v", "libx264", "-profile:v", "baseline", "-bf", "0"])

    def test_tall_and_main_profile(self):
        self.check("320x240", ["-c:v", "libx264", "-profile:v", "main", "-bf", "0", "-slices", "3"])


if __name__ == "__main__":
    unittest.main()
