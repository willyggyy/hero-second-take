"""The app against the simulated camera: python app/tests/run_all.py

The page's program runs in node, the answers come from the original firmware's own code (see fakecam.py).
"""
import asyncio
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path
import aiohttp
import yarl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fakecam
import stream

START = "/gp/gpExec?p=../../../../bin/sh&a=%22/tmp/fuse_d/app/start.sh%22&c=run"


def page(*run, site=None, **files):
    """expressions evaluated inside the page's program"""
    r = subprocess.run(["node", str(HERE / "page.js")], input=json.dumps({"run": run, "site": site, "files": {k: str(v) for k, v in files.items()}}).encode(), capture_output=True)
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

    def test_from_high_to_low(self):
        """the list of resolutions names no pictures per second; a new resolution keeps them, or goes to the nearest it has"""
        formats, *rows = page("FORMATS.map(f => [f.px, f.t])", *("[0, 1].map(p => { cam = { pal: p }; return FORMATS.map(f => FORMATS.flatMap(g => g.fs.map(fs => [+FPS[pal(fs)], +FPS[pal(nearest(f.vv, pal(fs)))], f.fs.map(x => +FPS[pal(x)])]))); })",))
        sizes = [int(px.split(" × ")[0]) * int(px.split(" × ")[1]) for px, _ in formats]
        self.assertEqual((len(sizes), sizes), (9, sorted(sizes, reverse=True)))
        for _, text in formats:
            self.assertNotRegex(text, r"\d")
        for was, now, there in (x for television in rows[0] for f in television for x in f):
            self.assertIn(now, there)
            self.assertEqual(abs(now - was), min(abs(v - was) for v in there))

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
        shutil.copy(self.card / "h3b/plain.ash", self.card / "autoexec.ash")                       # the shortest that loads looks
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
        (self.card / "DCIM/100GOPRO/GOPR0002.LRV").write_bytes(b"x")
        for folders in (True, False):                                                             # from the folder pages, and when there are none from the camera's program
            self.cam.folders, self.cam.asked = folders, []
            mine, again, how = await self.look("(async () => { const [x, y] = await Promise.all([listMedia(), listMedia()]); return x === y ? x : null; })()", "listMedia()", "diary.at(-1)")
            self.assertEqual(mine, again)
            self.assertRegex(how, r"album: %s, 6 items" % ("folders" if folders else "list"))
            self.assertEqual(self.cam.asked.count("gpMediaList"), 0 if folders else 2)            # two who ask at the same time share one question
            for x, y in zip(mine, a):
                self.assertLess(abs(x.pop("size") - y["size"]), 600 * len(x["names"]) + y["size"] / 15)      # folder pages round
                self.assertEqual(x.pop("low"), folders and x["n"] == "GOPR0002.MP4") if "low" in x else None
                self.assertEqual(x, {k: v for k, v in y.items() if k not in ("size", "low")})
            self.assertEqual(len(mine), len(a))
        self.cam.folders = True
        (self.card / "DCIM/100GOPRO/GOPR0002.LRV").unlink()
        self.assertEqual([v["n"] for v in a], ["GOPR0016.JPG", "GOPR0014.JPG", "G0010004.JPG", "GOPR0003.JPG", "GOPR0002.MP4", "GOPR0001.MP4"])
        self.assertEqual(sorted(n for v in a for n in v["names"]), sorted(p.name for p in (self.card / "DCIM/100GOPRO").iterdir()))
        size = lambda n: "%%%02x%s" % (len("100GOPRO/" + n), "100GOPRO/" + n)
        self.assertEqual((await self.ask("camera/DF=" + size("GOPR0014.JPG")))[1], b"\0")
        self.assertEqual((await self.ask("camera/DG=" + size("G0010004.JPG")))[1], b"\0")
        self.assertEqual([v["n"] for v in await album()], ["GOPR0016.JPG", "GOPR0003.JPG", "GOPR0002.MP4", "GOPR0001.MP4"])

    async def test_a_busy_list(self):
        """the camera's list program was cut off just before: it refuses for a while, and the page waits for it"""
        self.cam.folders, self.cam.takes, self.cam.sulks = False, 1.5, 3
        with self.assertRaises(asyncio.TimeoutError):
            async with self.http.get("http://127.0.0.1:%d/gp/gpMediaList" % self.web, timeout=aiohttp.ClientTimeout(total=.5)):
                pass
        await asyncio.sleep(1.2)
        self.assertEqual((await self.get("/gp/gpMediaList"))[0], 420)
        self.assertEqual(await self.look("(async () => { cam = parse(new Uint8Array(56)); return (await listMedia()).length; })()"), [4])
        self.assertGreater(self.cam.asked.count("gpMediaList"), 2)

    async def test_battery(self):
        """the camera's own percentage; without our file at its start only the bars"""
        read = "(async () => { const c = parse(await ask('camera/sx')); return [c.bat, c.power]; })()"
        self.assertEqual(await self.look(read), [[2, 0]])
        await asyncio.to_thread(self.cam.boot)
        for percent, charging, want in ((64, False, [2, 64]), (100, False, [3, 100]), (3, False, [0, 3]), (42, True, [4, 42])):
            self.cam.rtos.percent, self.cam.rtos.charging = percent, charging
            self.assertEqual(await self.look(read), [want])

    async def test_a_bigger_picture(self):
        """tried while the camera runs, and only what worked is there at the next start"""
        await asyncio.to_thread(self.cam.boot)
        state = lambda: self.look("[link.view, link.tries]")
        self.assertEqual((await state(), self.cam.viewfinder()), ([["0", 0]], ("432x240", "30000/1001", 8, unittest.mock.ANY)))
        self.assertEqual(await self.ask("view=1"), (200, b"live\n"))
        self.assertEqual((await state(), self.cam.viewfinder()[:3]), ([["0", 1]], ("864x480", "30000/1001", 4)))
        await asyncio.to_thread(self.cam.boot)
        self.assertEqual((await state(), self.cam.viewfinder()[0]), ([["0", 1]], "432x240"))
        self.assertEqual((await self.ask("view=1"), await state()), ((200, b"live\n"), [["0", 2]]))
        self.assertEqual((await self.ask("view=1,keep"), await state()), ((200, b"kept\n"), [["1", 0]]))
        await asyncio.to_thread(self.cam.boot)
        self.assertEqual((await state(), self.cam.viewfinder()[0]), ([["1", 0]], "864x480"))
        await self.ask("camera/VV=%04")
        self.assertEqual(self.cam.viewfinder()[0], "640x480")
        self.assertEqual(await self.ask("view=0"), (200, b"live\n"))
        self.assertEqual(self.cam.viewfinder()[:3], ("320x240", "24000/1001", 8))
        self.cam.rtos.recording = True
        self.assertEqual((await self.ask("view=2"))[0], 409)
        self.cam.rtos.recording = False
        self.assertEqual([(await self.ask(x))[0] for x in ("view=5", "view=", "view=1,2", "view=x")], [404, 400, 400, 400])
        await self.ask("use=none")
        self.assertEqual((await state())[0][0], "")                                               # nothing on the card would load it

    async def test_the_cameras_own_colours(self):
        """saved at every start; what is not complete is noticed, and saved once more while the camera runs, with a look and without"""
        h3b, base = self.card / "h3b", b"".join(fakecam.cube(i) for i in range(5))
        await asyncio.to_thread(self.cam.boot)
        for own in (False, True):
            if own:
                self.assertEqual(await self.look("applyLook(fresh('film'), () => { })"), ["live"])
            colours = self.colours()
            self.assertEqual((await self.look("link.base"), (h3b / "base").read_bytes(), (h3b / "baseh").read_bytes()), ([1], base, fakecam.cube(6)))
            for wrong in (b"".join(self.cam.colours()[:3]),) if own else (bytes(87680), base[:50000], base[:-9] + bytes(9)):
                (h3b / "base").write_bytes(wrong)
                (h3b / "new").write_bytes(wrong)
                (self.cam.root / "tmp/h3b/base").unlink(missing_ok=True)                          # as after switching on
                self.assertEqual(await self.look("link.base"), [0])
                self.assertEqual(await self.ask("look=own,4,4,2,film.100"), (404, b"base\n"))
                self.assertEqual(await self.ask("look=base"), (200, b"1\n"))
                self.assertEqual((await self.look("link.base"), (h3b / "base").read_bytes(), self.colours()), ([1], base, colours))
        (h3b / "new").write_bytes(bytes(87680))                                                   # a failed start does not harm what is there
        self.assertEqual(await self.look("link.base"), [1])

    def colours(self):
        return [hashlib.md5(t).hexdigest() for t in self.cam.colours()]

    async def look(self, *run):
        """the page's program does it by itself, over HTTP"""
        site = "http://127.0.0.1:%d" % self.web
        return (await asyncio.to_thread(page, "(async () => { link = await get(API, 10000, { as: 'json' }); })()", *run, site=site))[1:]

    async def test_looks(self):
        """a colour look: from the page into the memory of the running camera, there and back"""
        h3b = self.card / "h3b"
        await asyncio.to_thread(self.cam.boot)
        tables = self.cam.colours()
        stock = self.colours()
        now, how, then, share = await self.look("[link.base, link.look, link.live]", "applyLook({ ...fresh('film'), contrast: 25, warm: -40 }, () => { })", "[link.look, link.live]", """(async () => {
            const [a, b] = await Promise.all(['base', 'baseh'].map(n => get('/videos/h3b/' + n))), f = graded(unpack(link.look));
            return TABLES.map(([, file, n]) => Buffer.from(cube(new Uint32Array(file === 'base' ? a : b, n * CUBE + 128, 4096), f).buffer).toString('base64')); })()""")
        name = "film.100.0.25.0.0.0.0.-40.0.-2.-1.-1"
        self.assertEqual((now, how, then), ([1, "", "none"], "live", [name, name]))
        mine = [a[:128] + base64.b64decode(b) + a[-1024:] for a, b in zip(tables, share)]             # the camera's own first and last bytes around it
        self.assertEqual([len(x) for x in mine], [17536] * 4)
        mine = [hashlib.md5(t).hexdigest() for t in mine]
        self.assertEqual(self.colours(), mine)
        self.assertEqual([a != b for a, b in zip(stock, mine)], [True] * 4)
        # only the camera's own processing changes: the tables are not sent again
        times = {t: (h3b / t).stat().st_mtime_ns for t in ("t0", "t1", "t3", "th")}
        self.assertEqual(await self.look("applyLook({ ...unpack(link.look), sharp: 2, lift: 0 }, () => { })", "link.live", "diary.at(-1)"), ["live", name[:-8] + "2.-1.0", unittest.mock.ANY])
        self.assertEqual((self.colours(), {t: (h3b / t).stat().st_mtime_ns for t in times}), (mine, times))
        # switched off and on it is there again by itself, and the same goes for a table that got lost on the card: it is sent anew
        await asyncio.to_thread(self.cam.boot)
        self.assertEqual(self.colours(), mine)
        (h3b / "t1").unlink()
        self.assertEqual(await self.look("applyLook({ ...unpack(link.look), sharp: -2 }, () => { })"), ["live"])
        self.assertEqual((self.colours(), (h3b / "t1").stat().st_size), (mine, 17536))
        # a look with no strength is the camera's own picture again, but for the last bit or two
        self.assertEqual(await self.look("applyLook({ ...fresh('std'), strength: 0 }, () => { })"), ["live"])
        for a, b in zip(tables, self.cam.colours()):
            a, b = (struct.unpack("<4096I", t[128:128 + 16384]) for t in (a, b))
            self.assertLessEqual(max(abs((x >> s & 1023) - (y >> s & 1023)) for x, y in zip(a, b) for s in (0, 10, 20)), 2)
        self.assertEqual(await self.ask("look=stock,4,4,2,stock.100"), (200, b"live\n"))                  # not in the page any more: the camera's own tables and nothing on the card
        self.assertEqual((self.colours(), await self.look("link.look", "inUse()")), (stock, ["", None]))
        self.assertFalse((h3b / "look.ash").exists() or (h3b / "look.txt").exists())

    async def test_looks_refused(self):
        """what does not fit is not begun, and the page is told why"""
        put = "put=t%s.%s=" + "A" * 2731 + "="
        for what, code, why in (("look=own,4,4,2,film.100", 404, b"base"), ("look=same,4,4,2,film.100", 404, b"tables"), ("look=own,9,4,2,x", 400, b"request"), ("look=own,4,4,2,x;y", 400, b"characters"), ("look=own,4,4,2,x,y", 400, b"name"),
                                ("look=own,4,4,2," + "x" * 101, 400, b"name"), (put % (0, 0), 409, b"new"), ("look=new", 200, b"ok"), (put % (0, 0), 200, b"ok"), (put % (2, 0), 400, b"request"), (put % (0, 8), 400, b"request"), ("put=t0.1=AAAA", 400, b"size")):
            self.assertEqual(await self.ask(what), (code, why + b"\n"), what[:40])
        await asyncio.to_thread(self.cam.boot)
        stock = self.colours()
        self.assertEqual(await self.ask("look=own,4,4,2,film.100"), (400, b"parts\n"))                     # 31 of 32 are missing
        self.cam.rtos.recording = True
        self.assertEqual(await self.ask("look=stock,5,4,2,stock.100"), (409, b"recording\n"))
        self.cam.rtos.recording = False
        self.assertEqual(self.colours(), stock)

    async def test_looks_and_profiles(self):
        """a look needs a profile that loads it: without one, plain is switched on; without our files at the start nobody claims that a look is in use"""
        auto, now = self.card / "autoexec.ash", lambda: self.get("/gp/hd2medialist?h3b")
        await asyncio.to_thread(self.cam.boot)
        self.assertEqual((await self.ask("use=none"))[0], 200)
        self.assertEqual(await self.look("applyLook(fresh('sea'), () => { })", "link.use"), ["live", "plain"])
        self.assertIn(b"look.ash", auto.read_bytes())
        self.assertEqual((await self.ask("use=none"))[0], 200)
        self.cam.asleep()
        await asyncio.to_thread(self.cam.boot)
        self.assertEqual((await self.get(START))[0], 200)
        got = json.loads((await now())[1])
        self.assertEqual((got["use"], got["live"], got["look"].split(".")[0]), ("", "", "sea"))
        auto.write_bytes(b"sleep 1\necho mine > d:\\x.txt\n")                                          # somebody else's file is kept
        self.key = got["key"]
        self.assertEqual(await self.ask("look=stock,5,4,2,stock.100"), (200, b"restart\n"))              # nobody listens in the camera
        self.assertEqual(((self.card / "h3b/last.ash").read_bytes()[:7], auto.read_bytes()), (b"sleep 1", (self.card / "h3b/plain.ash").read_bytes()))

    async def test_asleep(self):
        await self.ask("bacpac/PW=%00")
        self.assertNotEqual((await self.ask("camera/sx"))[0], 200)
        async with self.http.get("http://127.0.0.1:%d/bacpac/PW?t=goprohero&p=%%01" % self.wifi) as r:
            self.assertEqual(r.status, 200)
        self.assertEqual((await self.get(START))[0], 200)
        self.assertNotEqual((await self.ask("camera/sx"))[0], 200)                                # a new start, a new key
        self.key = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["key"]
        self.assertEqual(len((await self.ask("camera/sx"))[1]), 56)


class Looks(unittest.TestCase):
    """the colours of the looks, without a camera"""

    def test_the_curves_are_the_cameras(self):
        fw = fakecam.build.stock_firmware()[1].b
        for name, at in (("LINE", 0xC0662C8C), ("RAW", 0xC06A25EC)):
            whole = struct.unpack_from("<256H", fw, at - 0xC0100000)
            self.assertEqual(page(name)[0], [*whole[::16], whole[255]])
        line, raw = page(*("Array.from({ length: 1000 }, (_, i) => back(%s, along(%s, i / 999)))" % (n, n) for n in ("LINE", "RAW")))
        self.assertLess(max(abs(v - i / 999) for t in (line, raw) for i, v in enumerate(t)), 1e-9)

    def test_recipes(self):
        """one line for everything that was chosen: what the camera's helper takes, and the page reads it again"""
        ids, there, far, wrong = page("Object.keys(LOOKS)", "Object.keys(LOOKS).map(id => [recipe(fresh(id)), recipe(unpack(recipe(fresh(id))))])",
                                      "[[-1], [1]].map(([s]) => recipe({ id: 'negative', ...Object.fromEntries(Object.entries(KNOBS).map(([k, [, low, high]]) => [k, s < 0 ? low : high])) }))",
                                      "['', 'none', undefined, 'film', 'film.1.2.3', 'constructor.100.0.0.0.0.0.0.0.0.0.0.0', 'x.100.0.0.0.0.0.0.0.0.0.0.0'].map(unpack)")
        self.assertEqual((len(ids), ids[:2]), (12, ["std", "leica"]))
        for a, b in there:
            self.assertEqual(a, b)
        for a in [a for a, _ in there] + far:
            self.assertRegex(a, r"^[a-z][a-z0-9.-]{1,99}$")
        self.assertEqual(wrong, [None] * 7)
        self.assertEqual(page("recipe(unpack('film.500.-900.x.0.0.0.0.0.0.9.-9.1'))")[0], "film.100.-100.0.0.0.0.0.0.0.4.-2.1")

    def test_untouched_colours_stay(self):
        """the way into the camera's table and out again: at most two of 1023 steps"""
        base, same = page("Array.from(new Uint32Array(demo.cubes(1), 128, 4096), v => (v | 1 << 31) >>> 0)", "Array.from(cube(new Uint32Array(demo.cubes(1), 128, 4096).map(v => v | 1 << 31), graded({ ...fresh('std'), strength: 0 })))")
        self.assertEqual({v >> 30 for v in same}, {2})
        self.assertLessEqual(max(abs((a >> s & 1023) - (b >> s & 1023)) for a, b in zip(base, same) for s in (0, 10, 20)), 2)

    def test_greys(self):
        """in no look, at no position of a slider, something bright becomes darker than something dark, and what is grey stays grey unless it is meant to have a tint"""
        steps, tinted = 64, {"film", "negative", "night", "mono", "leica"}
        looks, moved = page("Object.fromEntries(Object.keys(LOOKS).map(id => { const f = graded(fresh(id)); return [id, Array.from({ length: %d }, (_, i) => f(i / 63, i / 63, i / 63))]; }))" % steps,
                            "Object.keys(LOOKS).flatMap(id => BY_HAND.flatMap(k => [KNOBS[k][1], KNOBS[k][2]].map(v => { const f = graded({ ...fresh(id), [k]: v }); return [id + ' ' + k + ' ' + v, Array.from({ length: %d }, (_, i) => f(i / 63, i / 63, i / 63))]; })))" % steps)
        light = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        for name, line in [*looks.items(), *moved]:
            y = [light(c) for c in line]
            self.assertTrue(all(b >= a - 0.002 for a, b in zip(y, y[1:])), name)
            self.assertTrue(all(0 <= v <= 1 for c in line for v in c), name)
        for name, line in looks.items():
            colour = max(max(c) - min(c) for c in line)
            self.assertLess(colour, 0.08 if name in tinted | {"clear", "vivid", "sea", "natural"} else 0.005, name)
            self.assertLess(light(line[0]), 0.07, name)
            self.assertGreater(light(line[-1]), 0.88, name)

    def test_preview(self):
        """what the page shows is what the table will do, and a look that is in the picture already can be taken out"""
        exact, back = page("""(() => { const g = gridFor(plainGrid(17), graded(fresh('film'))), f = graded(fresh('film')), n = 4000, d = new Uint8ClampedArray(n * 4).map((_, i) => i * 7919 % 256), was = d.slice(), out = [];
            through(d, g, 17); for (let i = 0; i < n; i++) { const c = f(...[0, 1, 2].map(k => was[i * 4 + k] / 255)); out.push(Math.max(...c.map((v, k) => Math.abs(v * 255 - d[i * 4 + k])))); } return out; })()""",
                           """Object.keys(LOOKS).filter(id => !LOOKS[id].mono).flatMap(id => { const f = graded(fresh(id)), out = []; for (let i = 0; i < 343; i++) { const c = [i / 49 | 0, (i / 7 | 0) % 7, i % 7].map(v => v / 6), y = f(...c), z = f(...undo(f, y)); out.push(255 * Math.max(...y.map((v, k) => Math.abs(v - z[k])))); } return out; })""")
        for errors, half, most in ((exact, 1, 4), (back, 2, 8)):
            errors.sort()
            self.assertLess(errors[len(errors) // 2], half)
            self.assertLess(errors[len(errors) * 95 // 100], most)


class Live(unittest.TestCase):
    """the page's own player: pieces of the camera's stream become a film the browser can take"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def reel(self, files, whole=True, lost=()):
        """feeds the pieces to the page -> what it said about each, and the film they make"""
        for i, b in enumerate(files):
            (self.d / ("p%d.ts" % i)).write_bytes(b)
        run = """(() => { const feed = reel(), film = [], said = [];
          for (const [i, ts] of [%s].entries()) {
            if (%s.includes(i)) feed.lost();
            const got = feed.add(ts, %s);
            said.push({ units: got.units, type: got.what ? got.what.codec : '', film: got.shots.length > 0 });
            if (got.what) film.push(opening(got.what, got.what.pps));
            if (got.shots.length) film.push(feed.film(got.shots));
          }
          return { said, film: Buffer.from(join(...film)).toString('base64') }; })()""" % (", ".join("p%d" % i for i in range(len(files))), json.dumps(list(lost)), json.dumps(whole))
        got = page(run, **{"p%d" % i: self.d / ("p%d.ts" % i) for i in range(len(files))})[0]
        (self.d / "film.mp4").write_bytes(base64.b64decode(got["film"]))
        return got["said"]

    def pictures(self, name):
        """what a decoder makes of it: a checksum of every picture"""
        r = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(self.d / name), "-map", "0:v", "-fps_mode", "passthrough", "-f", "framemd5", "-"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return [x.split(",")[-1].strip() for x in r.stdout.splitlines() if x and x[0] != "#"]

    def clock(self):
        """when each picture of the film begins and how long it stays"""
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "packet=pts,duration", "-of", "csv=p=0", str(self.d / "film.mp4")], capture_output=True, text=True, check=True)
        t = sorted(tuple(map(int, x.strip(",").split(",")[:2])) for x in r.stdout.split())
        for (a, n), (b, _) in zip(t, t[1:]):
            self.assertEqual(a + n, b, "the film has a hole or an overlap")
        return t

    def test_like_the_camera(self):
        """picture for picture, in every shape, size and rate; the first whole picture of every second piece is one to start from"""
        for size, fps, step, each in (("432x240", "30000/1001", 3003, 8), ("320x240", "25", 3600, 8), ("864x480", "30000/1001", 3003, 4), ("960x720", "24000/1001", 3753.75, 4)):
            raw, files = stream.pieces(size, 2.2, fps, step, each)
            files = files[:-1]
            self.assertEqual(files[0][13:21], bytes.fromhex("0000e01f0001e100"))          # what the page once took for the film
            (self.d / "raw.h264").write_bytes(raw)
            said = self.reel(files)
            self.assertEqual([s["units"][0] for s in said[:4]], ["9 7 8 5", "9 1", "9 7 8 5", "9 1"])
            self.assertRegex(said[0]["type"], r"^avc1\.[0-9a-f]{6}$")
            self.assertEqual([bool(s["type"]) for s in said], [True] + [False] * (len(files) - 1))
            self.assertEqual(self.pictures("film.mp4"), self.pictures("raw.h264")[:each * len(files)])
            self.assertLessEqual({n for _, n in self.clock()}, {int(step) - 1, int(step), int(step) + 1})
            w, h = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(self.d / "film.mp4")], capture_output=True, text=True, check=True).stdout.strip().split(",")
            self.assertEqual("%sx%s" % (w, h), size)

    def test_a_later_start(self):
        """who comes in the middle waits for a picture to start from, and what does not come leaves no hole"""
        raw, files = stream.pieces("432x240", 3.3)
        (self.d / "raw.h264").write_bytes(raw)
        true = self.pictures("raw.h264")
        self.assertEqual([s["film"] for s in self.reel(files[1:4])], [False, True, True])
        self.assertEqual(self.pictures("film.mp4"), true[16:32])
        self.reel([files[2], files[3], files[6], files[7]], lost=[2])                             # two pieces lost
        self.assertEqual(self.pictures("film.mp4"), true[16:32] + true[48:64])
        self.assertEqual({n for _, n in self.clock()}, {3003})                                    # too long to wait for
        self.reel([files[2], files[3], files[5], files[6]], lost=[2])                             # one lost, and the next is none to start from
        self.assertEqual(self.pictures("film.mp4"), true[16:32] + true[48:56])

    def test_nothing_waits(self):
        """the camera's own description lets a decoder keep a picture back.  Ours does not, says everything else as before, and is read by ffmpeg"""
        camera = "27640015ac34c81b1fb016e020202800001f48000ea607430004c4a0001312d5de5c68600098940002625abbcb8770884516"      # from the small film of a recording
        raw, _ = stream.pieces("432x240", 1)
        units = [u for u in raw.split(b"\0\0\0\1") if u]
        plain = next(u for u in units if u[0] & 31 == 7)
        size, mine, other = page("(d => [d.w, d.h])(describe(Uint8Array.from(Buffer.from('%s', 'hex'))))" % camera,
                                 *("Buffer.from(describe(Uint8Array.from(Buffer.from('%s', 'hex'))).sps).toString('hex')" % s for s in (camera, plain.hex())))
        self.assertEqual(size, [432, 240])

        def read(sps):
            """what ffmpeg reads out of it"""
            data = b"\0\0\0\1" + bytes.fromhex(sps)
            r = subprocess.run(["ffmpeg", "-v", "trace", "-f", "h264", "-i", "-", "-c", "copy", "-bsf:v", "trace_headers", "-f", "null", "-"], input=data, capture_output=True)
            lines = [x.split("]", 1)[-1].split() for x in r.stderr.decode("utf-8", "replace").splitlines() if "trace_headers" in x and " = " in x]
            return {x[1]: x[-1] for x in lines}
        for before, after in ((camera, mine), (plain.hex(), other)):
            a, b = read(before), read(after)
            self.assertGreater(len(b), 40)
            self.assertEqual((b["max_num_reorder_frames"], b["max_dec_frame_buffering"]), ("0", b["max_num_ref_frames"]))
            same = lambda d: {k: v for k, v in d.items() if k not in ("max_num_reorder_frames", "max_dec_frame_buffering", "rbsp_stop_one_bit", "rbsp_alignment_zero_bit")}
            self.assertEqual(same(a), same(b))
        self.assertEqual(read(camera)["max_num_reorder_frames"], "1")

    def test_wrong_lengths(self):
        """without the links the server cuts pieces off or sends something behind them, and breaks off in the middle"""
        raw, files = stream.pieces("432x240", 2.2)
        (self.d / "raw.h264").write_bytes(raw)
        true = self.pictures("raw.h264")
        self.reel([files[0], files[1] + bytes(3000), files[2] + bytes(188 * 9), files[3]], whole=False)
        self.assertEqual(self.pictures("film.mp4"), true[:32])
        self.clock()
        for cut in (188 * 20, 188 * 31 + 70, 188 * 40):
            said = self.reel([files[0], files[1][:-cut], files[2], files[3]], whole=False)
            n = len(said[1]["units"])
            self.assertTrue(1 <= n < 8, n)
            self.assertEqual(self.pictures("film.mp4"), true[:8 + n] + true[16:32])                # every picture that is there is a whole one
            long = [d for _, d in self.clock()]
            self.assertEqual((sum(long), max(long)), (32 * 3003, (9 - n) * 3003))                  # the next one bridges what is missing
        for nothing in (b"", bytes(5000), files[0][:188 * 5], os.urandom(3000)):
            self.assertFalse(self.reel([nothing], whole=False)[0]["film"])


if __name__ == "__main__":
    unittest.main()
