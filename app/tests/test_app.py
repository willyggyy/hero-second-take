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
from datetime import datetime, timedelta, timezone
from pathlib import Path
import aiohttp
import yarl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fakecam
import look
import sdcard
import stream

START = "/gp/gpExec?p=../../../../bin/sh&a=%22/tmp/fuse_d/app/start.sh%22&c=run"


def page(*run, site=None, push=None, search="", kept=None, **files):
    """expressions evaluated inside the page's program"""
    r = subprocess.run(["node", str(HERE / "page.js")], input=json.dumps({"run": run, "site": site, "push": push, "search": search, "kept": kept, "files": {k: str(v) for k, v in files.items()}}).encode(), capture_output=True)
    if r.returncode:
        raise AssertionError(r.stderr.decode("utf-8", "replace")[-1500:])
    return json.loads(r.stdout)


def photo_kind(f):
    """how the camera says it was taken"""
    return f.read_bytes()[1264]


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

    def test_time_lapse(self):
        """there the camera's time is the seconds until the next picture, again and again.  What the page shows goes on all the same, also when it was closed meanwhile"""
        self.addCleanup(self.send, "CM", 0)
        self.addCleanup(setattr, self.r, "recording", False)

        def seen(*when, kept=None):
            """the page asks for the status at these moments, in seconds after the start of the recording: what it shows then and a little later"""
            states = []
            for t in when:
                self.r.recording, self.r.busy_since = t >= 0, time.time() - t
                states.append([t, self.status()])
            self.r.recording = False                                                                # or it takes no other setting
            return page("""(async (states, kept) => { let now = 0; const out = [], real = Date.now; Date.now = () => 1.8e12 + now * 1000; store.get = k => k === 'lapse' ? kept : null; store.set = (k, v) => { if (k === 'lapse') kept = v; };
              for (const [t, b] of states) { now = t; ask = async () => Uint8Array.from(b); await look(); for (const more of [0, .5]) { now = t + more; if (cam.rec) out.push(ran()); } }
              Date.now = real; return [out, kept]; })(%s, %s)""" % (json.dumps(states), json.dumps(kept)))[0]
        clock = lambda s: "%02d:%02d" % (s // 60, s % 60)
        for every in (0, 1, 2, 5, 10, 30, 60):
            self.assertEqual((self.send("CM", 3), self.send("TI", every)), (0, 0))
            shown, kept = seen(-1, *(i + .2 for i in range(70)))
            self.assertEqual(shown, [[clock(i), "已拍 %d 張" % (1 + int((i + .2) / (every or .5)))] for i in range(70) for _ in (0, 1)], every)
            again = 4000.2                                                                         # opened anew after more than an hour, and put away in between
            for when in ((again,), (again - 3000, again), (-1, .2, again)):
                self.assertEqual(seen(*when, kept=kept)[0][-1], ["1:06:40", "已拍 %d 張" % (1 + int(again / (every or .5)))], (every, when))
            self.assertEqual(seen(again)[0], [["縮時中", ""]] * 2)                                  # begun without this page: it cannot know
            self.assertEqual(seen(-1, .2, 40.2, kept=json.dumps([1.8e12 - 4e6, 0]))[0][-1][0], "00:40")
            self.assertEqual(seen(100.2, kept=json.dumps([1.8e12 - 4e6, 0]))[0], [["縮時中", ""]] * 2)      # what it kept was another one
        self.send("CM", 0)
        self.assertEqual([x[0] for x in seen(-1, .2, 1.2, 2.2, 62.2)[0]], ["00:00", "00:00", "00:01", "00:01", "00:02", "00:02", "01:02", "01:02"])      # films as before
        self.assertEqual(seen(100.2)[0], [["01:40", ""]] * 2)

    def test_time_lapses_lie_apart(self):
        """in the album they have a folder of their own, and on the phone another one than the other photos"""
        card = [{"d": "100GOPRO", "fs": [{"n": "GOPR0001.MP4", "s": 9}, {"n": "GOPR0002.JPG", "s": 9}, {"n": "G0010003.JPG", "g": 1, "b": 3, "l": 12, "s": 9, "t": "b", "m": []}, {"n": "G0020013.JPG", "g": 2, "b": 13, "l": 1212, "s": 9, "t": "b", "m": []},
                                         {"n": "GOPR1213.JPG", "s": 9}, {"n": "G0031214.JPG", "g": 3, "b": 1214, "l": 1216, "s": 9, "t": "b", "m": []}]}]
        plain, series = ["G0031214.JPG", "GOPR1213.JPG", "G0010003.JPG", "GOPR0002.JPG", "GOPR0001.MP4"], ["G0020013.JPG"]
        see = "[kind, ...drawn.map(v => v.n)]"
        got = page("media = sortMedia(%s), tab = 'album', drawAlbum(), %s" % (json.dumps(card), see), "kind = 'photo', drawAlbum(), " + see, "enter(true), " + see, "enter(false), " + see, "kind = 'video', drawAlbum(), " + see,
                   "ways['100GOPRO/G0031214.JPG'] = 10, enter(true), " + see,                      # three photos, but the camera says so
                   "lies(media[1]), drawAlbum(), " + see, "lies(media[0]), drawAlbum(), " + see,   # the button with the last shot opens the place where that lies
                   "picked = new Set([media[0]]), ways['100GOPRO/G0031214.JPG'] = 9, mark(), " + see,      # what becomes known meanwhile does not move anything under the finger
                   "picked = null, media = media.filter(v => !lapsed(v)), drawAlbum(), " + see)
        self.assertEqual(got[:5], [["all", *plain], ["photo", *plain[:-1]], ["lapse", *series], ["photo", *plain[:-1]], ["video", plain[-1]]])
        self.assertEqual(got[5:], [["lapse", plain[0], *series], ["all", *plain[1:]], ["lapse", plain[0], *series], ["lapse", plain[0], *series], ["all", *plain]])
        # onto the phone.  The camera has not been asked yet, so that comes first: ten photos, and still a time-lapse.  Where the first photo cannot be read, their number decides
        note = list(fakecam.noted(b"\xff\xd8\xff\xd9", 10))
        asked = page("""(async () => { const got = [], photo = Uint8Array.from(%s); link = { key: 'x' }; cam = { rec: false };
            fetch = async u => { got.push(decodeURIComponent(String(u))); return { ok: true, status: 200, json: async () => ({ save: null }), arrayBuffer: async () => photo.buffer, ... /DCIM.*G00[23]/.test(u) && { ok: false, status: 416 } }; };
            setTimeout = (f, ms) => (ms < 3000 && f(), 0); media = sortMedia(%s); await save(media.filter(v => v.kind === 'photo')); return got.filter(u => u.startsWith('/~/save?')).map(u => u.slice(8).split(',')); })()""" % (json.dumps(note), json.dumps(card)), search="?phone")[0]
        names = [n for part in asked for n in part]
        self.assertEqual((max(map(len, asked)), len(names), len(set(names))), (500, 1215, 1215))
        self.assertEqual([sum(n.startswith("lapse:100GOPRO/G00" + g) for n in names) for g in "123"], [10, 1200, 0])
        self.assertEqual([n for n in names if n[:5] != "lapse"][:2] + names[-1:], ["100GOPRO/G0031214.JPG", "100GOPRO/G0031215.JPG", "100GOPRO/GOPR0002.JPG"])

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
        self.wifi, self.web, self.push = free(3)
        self.cam = fakecam.Camera(self.card, self.wifi)
        await self.cam.serve(self.wifi, self.web, self.push)
        self.http = aiohttp.ClientSession(auto_decompress=False)
        await self.hello()

    async def hello(self):
        self.assertEqual((await self.get(START))[0], 200)
        got = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])
        self.key = got["key"]
        return got

    async def ready(self):
        """the camera's own colours are looked for after the first answer.  Started once, like by the page: several at a time, and the last of
        them would still be at it when a test goes on"""
        got = await self.hello()
        for _ in range(100):
            if got["base"]:
                break
            await asyncio.sleep(.3)
            got = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])
        return got

    async def start(self):
        """switched off and on again"""
        self.cam.asleep()
        await asyncio.to_thread(self.cam.boot)
        return await self.ready()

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
        self.assertEqual((await self.ask("camera/zz")), (410, b"camera\n"))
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
        for n in ("GOPR0002.LRV", "GOPR0002.THM", "GOPR0001.THM"):
            (self.card / "DCIM/100GOPRO" / n).write_bytes(b"x")
        for way in ("names", "folders", "list"):                                                  # from the program on the card, else from the folder pages, else from the camera's program
            self.cam.folders, self.cam.asked, folders = way != "list", [], way != "list"
            mine, again, how = await self.look("(async () => { if (%s) link.h3b = 1; const [x, y] = await Promise.all([listMedia(), listMedia()]); if (%s) { media = x; await dated(); for (const v of x) { v.size = bytes(v); delete v.tile; } } return x === y ? x : null; })()" % (json.dumps(way != "names"), json.dumps(way == "names")), "listMedia().then(l => l.length)", "diary.at(-1)")
            self.assertEqual(again, len(mine))
            self.assertRegex(how, r"album: %s, 6 items" % way)
            self.assertEqual(self.cam.asked.count("gpMediaList"), 0 if folders else 2)            # two who ask at the same time share one question
            for x, y in zip(mine, a):
                self.assertLess(abs(x.pop("size") - y["size"]), 600 * len(x["names"]) + y["size"] / 15)      # folder pages round
                self.assertEqual(x.pop("low"), folders and x["n"] == "GOPR0002.MP4") if "low" in x else None
                self.assertEqual(x.pop("bare", None), folders and x["n"] == "GP010001.MP4" or None) if x["n"].endswith(".MP4") and not folders else x.pop("bare", None)
                self.assertEqual(x, {k: v for k, v in y.items() if k not in ("size", "low")})
            self.assertEqual(len(mine), len(a))
        self.cam.folders = True
        for f in [*(self.card / "DCIM/100GOPRO").glob("*.LRV"), *(self.card / "DCIM/100GOPRO").glob("*.THM")]:
            f.unlink()
        self.assertEqual([v["n"] for v in a], ["GOPR0016.JPG", "GOPR0014.JPG", "G0010004.JPG", "GOPR0003.JPG", "GOPR0002.MP4", "GOPR0001.MP4"])
        self.assertEqual(sorted(n for v in a for n in v["names"]), sorted(p.name for p in (self.card / "DCIM/100GOPRO").iterdir()))
        size = lambda n: "%%%02x%s" % (len("100GOPRO/" + n), "100GOPRO/" + n)
        self.assertEqual((await self.ask("camera/DF=" + size("GOPR0014.JPG")))[1], b"\0")
        self.assertEqual((await self.ask("camera/DG=" + size("G0010004.JPG")))[1], b"\0")
        self.assertEqual([v["n"] for v in await album()], ["GOPR0016.JPG", "GOPR0003.JPG", "GOPR0002.MP4", "GOPR0001.MP4"])

    async def test_a_picture_out_of_a_film(self):
        """a film without a small picture beside it: its second whole picture is found through the index and given to the decoder as the film holds it"""
        f = self.card / "DCIM/100GOPRO/GOPR0020.MP4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=3", "-f", "lavfi", "-i", "sine=440:r=48000:d=3", "-c:v", "libx264", "-bf", "0", "-g", "15",
                        "-sc_threshold", "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", f], check=True)
        packets = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_packets", "-of", "json", f], capture_output=True, check=True).stdout)["packets"]
        at, size = [(int(p["pos"]), int(p["size"])) for p in packets if p["flags"].startswith("K")][1]
        film, ask = f.read_bytes(), "(async () => still((await listMedia()).find(v => v.n === 'GOPR0020.MP4'), () => %s).then(() => 1, e => e.message))()"
        self.cam.asked = []
        got, again, stop, bare = await self.look("""(async () => {
            const got = [];
            coded = true;
            EncodedVideoChunk = class { constructor(x) { Object.assign(this, x); } };
            VideoDecoder = class { constructor(on) { this.on = on; } configure(x) { got.push(x.codec, x.codedWidth, x.codedHeight, btoa(String.fromCharCode(...x.description))); }
              decode(c) { got.push(c.type, Buffer.from(c.data).toString('base64')); this.on.output({ close() { } }); } async flush() { } close() { } };
            const how = await %s;
            return [how, ...got];
        })()""" % ask % "true", ask % "false", "stills.clear() || " + ask % "false", "listMedia().then(l => l.filter(v => v.bare).map(v => v.n))")
        self.assertEqual((got[0], got[2:4], got[5]), (1, [1280, 720], "key"))
        self.assertTrue(film[at:at + size].endswith(base64.b64decode(got[6])[-size // 2:]))
        self.assertIn(base64.b64decode(got[4])[-20:], film[:at])                                  # the decoder's description comes from the film too
        self.assertEqual((again, stop), (1, "not now"))                                           # kept: no second reading; nobody looks any more: none at all
        self.assertEqual(bare, ["GOPR0020.MP4"])

    async def test_days(self):
        """the album by days: the camera's clock, the order in which the pictures were taken, and honest about a clock that was not set"""
        d, now = self.card / "DCIM/100GOPRO", datetime.now(timezone.utc).replace(hour=0, minute=1, second=0, microsecond=0)
        early = now - timedelta(minutes=2)                                                       # the clock of the camera knows no time zones: as if it were UTC
        name = lambda t: "%s%d 月 %d 日" % ("" if t.year == datetime.now().year else "%d 年 " % t.year, t.month, t.day)
        shutil.copy(d / "GOPR0016.JPG", d / "GOPR0017.JPG")
        for f in d.iterdir():
            t = {"GOPR0003.JPG": datetime(2013, 1, 31, 13, 31, tzinfo=timezone.utc), "GOPR0014.JPG": early}.get(f.name, now if f.name > "GOPR0015" else datetime(2012, 1, 1, 0, 5, tzinfo=timezone.utc))
            os.utime(f, (t.timestamp(), t.timestamp()))
        (d / "GOPR0017.THM").write_bytes(b"x")
        st, text = await self.ask("dates")
        self.assertEqual((st, sorted(x.split()[1] for x in text.decode().splitlines())), (200, sorted("100GOPRO/" + f.name for f in d.iterdir() if f.suffix != ".THM")))
        days = "byDay(media).map(x => [x.name, x.all.map(v => v.n)])"
        want = [[name(now), ["GOPR0017.JPG", "GOPR0016.JPG"]], [name(early), ["GOPR0014.JPG"]], ["日期不明", ["G0010004.JPG"]], ["2013 年 1 月 31 日", ["GOPR0003.JPG"]]]
        plain, known, large = await self.look("(async () => { media = await listMedia(); return %s; })()" % days, "(async () => { await dated(); return %s; })()" % days, "[born(media[3]), born(media[3], 'G0010005.JPG')]")
        self.assertEqual(plain, [["", [n for x in want for n in x[1]]]])                          # nothing is said before it is known
        self.assertEqual((known, large), (want, [1325376300, 0]))                                 # of a group only the first is looked up
        # a shot that the page saw being taken belongs to today at once.  When it was only there, the camera has to say from when it is
        for live, other in ((True, name(datetime.now())), (False, "")):
            got = await self.look("""(async () => {
                media = await listMedia(); await dated(); cam = { linux: true, rec: false };
                listing = Promise.resolve([{ ...media[0], n: 'GOPR0018.JPG', names: ['GOPR0018.JPG'] }, ...media]);
                const all = document; let asked = 0;                                             // somebody looks at the album: else the card is left alone
                document = new Proxy(all, { get: (t, k) => k !== 'querySelector' ? t[k] : q => q === '#album' ? { get hidden() { return asked++ > 0; } } : t.querySelector(q) });
                await newest(0, %s); document = all; dating = Promise.resolve(); return %s; })()""" % (json.dumps(live), days))
            self.assertEqual([[n, v] for n, vs in got[0] for v in vs][:2], [[other, "GOPR0018.JPG"], [name(now), "GOPR0017.JPG"]])
        shutil.rmtree(self.card / "DCIM")
        self.assertEqual(await self.ask("dates"), (200, b""))

    async def test_a_full_card(self):
        """the names at once, what has to be looked up in pieces, the newest first, and the next time only what is new"""
        d = self.card / "DCIM/100GOPRO"
        for i in range(100, 200):
            (d / ("GOPR0%d.MP4" % i)).write_bytes(b"x" * i)
        told = """(async () => { const got = [], was = fetch; let after = null, kept = null; store.set = (k, v) => { if (k === 'files') kept = v; }; fetch = (u, how) => { if (/&dates/.test(u)) got.push(String(u).split(',').length); return was(u, how); };
            media = await listMedia(); const plain = media.map(v => bytes(v)); await dated(() => { after = media.filter(v => born(v)).length; }); fetch = was;
            return [got, after, media.length, plain.every(x => x === 0), media.slice(0, 3).map(v => [v.n, bytes(v)]), media.every(v => born(v) && bytes(v)), kept]; })()"""
        first = (await self.look(told))[0]
        self.assertEqual(first[:6], [[40, 40, 24], 40, 104, True, [["GOPR0199.MP4", 199], ["GOPR0198.MP4", 198], ["GOPR0197.MP4", 197]], True])
        known = "(() => { for (const [n, [t, s]] of Object.entries(JSON.parse(%s))) { made[n] = t; big[n] = s; } })()" % json.dumps(first[6])
        (d / "GOPR0200.MP4").write_bytes(b"x" * 200)
        again = (await self.look(known, told.replace("x === 0", "true")))[1]
        self.assertEqual((again[0], again[2], again[5]), ([40], 105, True))
        (d / "GOPR0190.MP4").write_bytes(b"xy")                                                   # another card, or one that was wiped: nothing of before is right any more
        again = (await self.look(known, told.replace("x === 0", "true")))[1]
        self.assertEqual((again[0], again[5]), ([40, 40, 25], True))
        for bad, st in (("dates=../../etc/passwd", 400), ("dates=*", 400), ("dates=100GOPRO/GOPR9999.MP4", 200)):
            self.assertEqual((await self.ask(bad))[0], st, bad)
        self.assertEqual(await self.ask("dates=100GOPRO/GOPR9999.MP4"), (200, b""))
        old = (await self.look("(async () => { const was = fetch; fetch = (u, how) => /&(dates=|names)/.test(u) ? Promise.resolve({ ok: false, status: 400 }) : was(u, how); media = await listMedia(); await dated(); fetch = was; return [diary.some(x => x.includes('album: folders, 105')), media.every(v => born(v)), media.every(known)]; })()"))[0]
        self.assertEqual(old, [True, True, True])                                                       # a card with files of an older version
        # photos that belong together: the camera has written into them how they were taken, and that is looked up once.  Where it is missing their number decides
        photo = (d / "GOPR0014.JPG").read_bytes()
        plain = photo[:2] + photo[4 + int.from_bytes(photo[4:6], "big"):]
        for group, how, n in ((2, 10, 10), (3, 9, 29), (4, 0, 45), (5, 0, 10), (6, 11, 7), (7, 0, 6)):
            for i in range(n):
                (d / ("G%03d%04d.JPG" % (group, 200 + 50 * group + i))).write_bytes(fakecam.noted(plain, how) if how else plain if group < 7 else b"")
        told = """(async () => { const asked = [], was = fetch; let kept = null; store.set = (k, v) => { if (k === 'files') kept = v; }; fetch = (u, how) => { if (how && how.headers && how.headers.Range) asked.push(String(u).slice(-12)); return was(u, how); };
            media = await listMedia(); const guess = media.filter(lapsed).map(v => v.n).sort(); await dated(); fetch = was; return [guess, media.filter(lapsed).map(v => v.n).sort(), asked.sort(), media.every(known), kept]; })()"""
        guess, right, asked, all_known, kept = (await self.look(told))[0]
        self.assertEqual((guess, right), (["G0030350.JPG", "G0040400.JPG", "G0060500.JPG", "G0070550.JPG"], ["G0020300.JPG", "G0040400.JPG", "G0070550.JPG"]))
        self.assertEqual((asked, all_known), (["G0010004.JPG", "G0020300.JPG", "G0030350.JPG", "G0040400.JPG", "G0050450.JPG", "G0060500.JPG", "G0070550.JPG"], True))
        self.assertEqual((await self.look(told, kept={"h3b.files": kept}))[0][:3], [right, right, ["G0070550.JPG"]])                    # an empty file has nothing worth keeping
        # everything known: nothing is asked.  After a new connection it is compared with the card once, and what is deleted is forgotten
        quiet, once, left = (await self.look("""(async () => { let asked = 0; const was = fetch; fetch = (u, how) => { if (/&dates=/.test(u)) asked++; return was(u, how); };
            media = await listMedia(); await dated(); asked = 0; await readAlbum(); await dating; const quiet = asked;
            newest(0); await wait(50); stale = false; await readAlbum(); await dating; await readAlbum(); await dating; const once = asked - quiet, v = media.find(v => v.n === 'G0060500.JPG');
            await remove([v]); return [quiet, once, [made, big, ways].filter(x => v.names.some(n => `${v.d}/${n}` in x)).length]; })()""", kept={"h3b.files": kept}))[0]
        self.assertEqual((quiet, once, left, list(d.glob("G006*"))), (0, 1, 0, []))
        for f in d.glob("G00[23]*"):                                                              # wiped, and the same names once more
            f.write_bytes(fakecam.noted(plain + b"x", 19 - photo_kind(f)))
        self.assertEqual((await self.look(told, kept={"h3b.files": kept}))[0][1], ["G0030350.JPG", "G0040400.JPG", "G0070550.JPG"])

    async def test_a_busy_list(self):
        """the camera's list program was cut off just before: it refuses for a while, and the page waits for it"""
        self.cam.folders, self.cam.takes, self.cam.sulks = False, 1.5, 3
        with self.assertRaises(asyncio.TimeoutError):
            async with self.http.get("http://127.0.0.1:%d/gp/gpMediaList" % self.web, timeout=aiohttp.ClientTimeout(total=.5)):
                pass
        await asyncio.sleep(1.2)
        self.assertEqual((await self.get("/gp/gpMediaList"))[0], 420)
        self.assertEqual(await self.look("(async () => { cam = parse(new Uint8Array(56)); link.h3b = 1; return (await listMedia()).length; })()"), [4])
        self.assertGreater(self.cam.asked.count("gpMediaList"), 2)

    async def test_battery(self):
        """the camera's own percentage; without our file at its start only the bars"""
        read = "(async () => { const c = parse(await ask('camera/sx')); return [c.bat, c.power]; })()"
        self.assertEqual(await self.look(read), [[2, 0]])
        await self.start()
        for percent, charging, want in ((64, False, [2, 64]), (100, False, [3, 100]), (3, False, [0, 3]), (42, True, [4, 42])):
            self.cam.rtos.percent, self.cam.rtos.charging = percent, charging
            self.assertEqual(await self.look(read), [want])

    async def test_versions(self):
        """the app, its helper on the card and the files there belong together"""
        said = page("[VERSION, PROGRAM]")[0]
        self.assertEqual(((await self.hello())["card"], said), (sdcard.VERSION, [sdcard.VERSION, 3]))
        self.assertIn('VERSION, CODE = "%s"' % sdcard.VERSION, (fakecam.ROOT / "app/android/build_app.py").read_text(encoding="utf-8"))

    async def test_another_live_picture(self):
        """the numbers are written into the camera's memory while it runs, not while it records, and are gone when it is switched off"""
        state = lambda got: (got["view"], self.cam.viewfinder()[0])
        self.assertEqual(state(await self.start()), ("0", "432x240"))
        for v, size in ((2, "864x480"), (3, "1280x720"), (1, "432x240"), (4, "864x480"), (5, "864x480"), (0, "432x240")):
            self.assertEqual(await self.ask("view=%d" % v), (200, b"ok\n"))
            self.assertEqual(state(await self.hello()), (str(v), size))
        self.cam.rtos.recording = True
        self.assertEqual((await self.ask("view=2"))[0], 409)
        self.cam.rtos.recording = False
        self.assertEqual([(await self.ask(x))[0] for x in ("view=6", "view=", "view=1,2", "view=x")], [404, 400, 400, 400])
        await self.ask("view=2")
        self.assertEqual(state(await self.start()), ("0", "432x240"))

    async def test_pictures(self):
        """as soon as they are there, over one connection; a small one while the camera records; whoever comes last gets them"""
        await self.start()
        await self.command("PV", 2)
        await asyncio.sleep(1.2)                                                                  # the camera starts its web server anew
        watch = """new Promise(r => { const got = [], t = K.tap(door(), x => got.push([x.what ? x.what.w + 'x' + x.what.h : 0, x.shot ? x.shot.t : 0, !!(x.shot && x.shot.key)]), m => { if (m.end) r([got, m.end]); }); setTimeout(() => { t.stop(); r([got, '']); }, %d); })"""
        got, end = (await self.look(watch % 2500))[0]
        self.assertEqual((got[0][0], got[0][2], end), ("432x240", True, ""))
        steps = [b[1] - a[1] for a, b in zip(got, got[1:])]
        self.assertEqual(set(steps), {3003})
        self.assertGreater(len(got), 60)
        await self.ask("view=2")
        await self.command("VV", 3), await self.command("FS", 4), await self.command("VV", 3)
        both = asyncio.gather(self.look(watch % 6000), self.after(1.5, self.command("SH", 1)), self.after(4, self.command("SH", 0)))
        got, end = (await both)[0][0]
        self.assertEqual(([x[0] for x in got if x[0]], end), (["864x480", "432x240", "864x480"], ""))
        first, second = await asyncio.gather(self.look(watch % 5000), self.after(2, self.look(watch % 1000)))
        self.assertEqual((first[0][1], second[0][1]), ("closed", ""))

    async def after(self, seconds, what):
        await asyncio.sleep(seconds)
        return await what

    async def command(self, code, value):
        async with self.http.get("http://127.0.0.1:%d/camera/%s?t=goprohero&p=%%%02X" % (self.wifi, code, value)) as r:
            return await r.read()

    async def test_the_cameras_own_colours(self):
        """taken from its memory.  What is not complete is noticed, and what is in use just now is not taken for the camera's own"""
        h3b, base = self.card / "h3b", b"".join(fakecam.cube(i) for i in range(5))
        mark = self.cam.root / "tmp/h3b/base"
        await self.ready()                                                                        # what setting up has begun is done
        self.assertEqual(((await self.start())["base"], (h3b / "base").read_bytes()), (1, base))
        for wrong in (bytes(87680), base[:50000], base[:-9] + bytes(9), None):
            (h3b / "base").write_bytes(wrong) if wrong else (h3b / "base").unlink()
            mark.unlink()
            self.assertEqual(((await self.ready())["base"], (h3b / "base").read_bytes()), (1, base))
        self.cam.cpu().ww(look.CUBES + 200, 1)
        (h3b / "base").unlink(), mark.unlink()
        self.assertEqual((await self.hello())["base"], 0)

    def colours(self):
        return [hashlib.md5(t).hexdigest() for t in self.cam.colours()]

    async def look(self, *run, kept=None):
        """the page's program does it by itself, over HTTP.  kept: what the browser has stored"""
        site, push = ("http://127.0.0.1:%d" % p for p in (self.web, self.push))
        return (await asyncio.to_thread(page, "(async () => { link = await get(API, 10000, { as: 'json' }); cam = { rec: false }; })()", *run, site=site, push=push, kept=kept))[1:]

    async def test_looks(self):
        """a colour look: from the page into the camera's memory, then onto the card, from where the next start takes it"""
        await self.start()
        tables, stock = self.cam.colours(), self.colours()
        now, _, then, share = await self.look("[link.base, link.look, link.live]", "wear({ ...fresh('film'), contrast: 25, warm: -40 })", "[trouble, link.look, link.live]", """(async () => {
            const own = await get('/videos/h3b/base'), f = graded(unpack(link.live));
            return TABLES.map(n => Buffer.from(cube(new Uint32Array(own, n * CUBE + 128, 4096), f).buffer).toString('base64')); })()""")
        name = "film.100.0.25.0.0.0.0.-40.0.-2.-1.-1"
        self.assertEqual((now, then), ([1, "", "none"], ["", "", name]))
        mine = [a[:128] + base64.b64decode(b) + a[-1024:] for a, b in zip(tables, share)]         # the camera's own first and last bytes around it
        self.assertEqual([len(x) for x in mine], [17536] * 3)
        mine = [hashlib.md5(t).hexdigest() for t in mine]
        self.assertEqual([a != b for a, b in zip(stock, mine)], [True] * 3)
        self.assertEqual(self.colours(), mine + stock[3:])                                        # at once.  Photos at high ISO keep the camera's own
        self.assertEqual([(await self.push_("/" + x))[0] for x in ("plain", "nothing")], [200, 404])
        self.assertEqual(self.colours(), stock)
        self.assertEqual(((await self.push_("/mine"))[0], self.colours()), (200, mine + stock[3:]))
        self.assertEqual((await self.start())["live"], "none")                                    # not kept: gone
        self.assertEqual(self.colours(), stock)
        self.assertEqual((await self.look("wear(unpack('%s'))" % name, "keep()", "link.look"))[-1], name)
        self.cam.runs = 20                                                                        # it stops soon after the start
        got = await self.start()
        self.assertEqual((got["look"], got["live"], self.colours()), (name, name, mine + stock[3:]))
        got = await self.start()
        self.assertEqual((got["look"], got["live"], self.colours()), (name, "none", stock))       # it has not proved itself
        self.assertEqual(await self.ask("look=same,2,3,1," + name), (200, b"ok\n"))
        self.cam.runs = 60
        for _ in range(2):
            got = await self.start()
            self.assertEqual((got["live"], got["base"], self.colours()), (name, 1, mine + stock[3:]))
        self.assertEqual(await self.ask("look=stock,4,4,2,stock.100"), (200, b"ok\n"))            # the camera's own tables and nothing on the card
        got = await self.start()
        self.assertEqual((self.colours(), got["look"], got["live"]), (stock, "", "none"))
        self.assertFalse([x for x in ("look.ash", "look.on", "look.txt") if (self.card / "h3b" / x).exists()])

    async def push_(self, what, data=None, key=None):
        url = "http://127.0.0.1:%d/%s%s" % (self.push, key or self.key, what)
        async with (self.http.post(url, data=data) if data is not None else self.http.get(url)) as r:
            return r.status, await r.read()

    async def test_looks_once_more(self):
        """what is on the card already is not sent again, and what got lost there is"""
        h3b = self.card / "h3b"
        await self.start()
        plain = self.cam.colours()
        await self.look("wear(fresh('film'))", "keep()")
        times = {t: (h3b / t).stat().st_mtime_ns for t in look.CARD_CUBES}
        name = (await self.look("wear({ ...unpack(link.live), sharp: 2, lift: 0 })", "keep()", "link.look"))[-1]
        self.assertEqual({t: (h3b / t).stat().st_mtime_ns for t in times}, times)
        self.assertEqual((name[-7:], (await self.start())["live"]), (".2.-1.0", name))
        mine = self.colours()
        (h3b / "t1").unlink()
        got = await self.look("wear({ ...unpack(link.live), sharp: -2 })", "keep()", "link.look", "wear({ ...unpack(link.live), warm: 1 })", "wear({ ...unpack(link.live), warm: 0 })", "keep()", "link.look")
        self.assertEqual((got[2], got[-1].split(".")[-3:], (h3b / "t1").stat().st_size), ("", ["-2", "-1", "0"], 17536))
        await self.start()
        self.assertEqual(self.colours(), mine)
        # a look with no strength is the camera's own picture again, but for the last bit or two
        await self.look("wear({ ...fresh('std'), strength: 0 })")
        for a, b in zip(plain, self.cam.colours()):
            a, b = (struct.unpack("<4096I", t[128:128 + 16384]) for t in (a, b))
            self.assertLessEqual(max(abs((x >> s & 1023) - (y >> s & 1023)) for x, y in zip(a, b) for s in (0, 10, 20)), 2)

    async def test_looks_refused(self):
        """what does not fit is not begun, and the page is told why"""
        for what, code, why in (("look=own,4,4,2,film.100", 409, b"new"), ("look=same,4,4,2,film.100", 404, b"tables"), ("look=keep", 400, b"request"), ("look=own,9,4,2,x", 400, b"request"), ("look=own,4,4,2,x;y", 400, b"characters"),
                                ("look=own,4,4,2,x,y", 400, b"name"), ("look=own,4,4,2," + "x" * 101, 400, b"name")):
            self.assertEqual(await self.ask(what), (code, why + b"\n"), what[:40])
        got = await self.start()
        stock = self.colours()
        self.assertEqual([(await self.push_("/look", b"film.100\n\n" + t))[0] for t in (bytes(52608), bytes(99))], [409, 409])
        self.assertEqual((await self.push_("/look", b"film.100\n\n", "0" * 16))[0], 403)
        self.cam.rtos.recording = True
        self.assertEqual(await self.ask("look=stock,5,4,2,stock.100"), (409, b"recording\n"))
        self.cam.rtos.recording = False
        self.assertEqual((self.colours(), got["live"]), (stock, "none"))
        self.assertFalse([x for x in ("look.ash", "look.on", "look.txt", "t0") if (self.card / "h3b" / x).exists()])

    async def test_looks_and_profiles(self):
        """a look needs a profile that loads it: without one, plain is switched on; without our files at the start nobody claims that a look is in use"""
        auto = self.card / "autoexec.ash"
        await self.start()
        self.assertEqual((await self.ask("use=none"))[0], 200)
        self.assertEqual((await self.look("wear(fresh('sea'))", "keep()", "news()", "link.use"))[-1], "plain")
        self.assertIn(b"look.ash", auto.read_bytes())
        self.assertEqual((await self.ask("use=none"))[0], 200)
        got = await self.start()
        self.assertEqual((got["use"], got["live"], got["view"], got["look"].split(".")[0]), ("", "", "0", "sea"))
        auto.write_bytes(b"sleep 1\necho mine > d:\\x.txt\n")                                          # somebody else's file is kept
        self.assertEqual(await self.ask("look=stock,5,4,2,stock.100"), (200, b"ok\n"))
        self.assertEqual(((self.card / "h3b/last.ash").read_bytes()[:7], auto.read_bytes()), (b"sleep 1", (self.card / "h3b/plain.ash").read_bytes()))

    async def test_started_again_without_us(self):
        """then the camera's own program is back, and says something to every question: the page does not take that for a yes"""
        await self.start()
        tell = "order('view=1').then(() => 'done', e => e.message)"
        self.assertEqual(await self.look(tell, "anew", "order('view=6').catch(e => e.message)", "anew"), ["done", False, "HTTP 404", False])
        self.cam.asleep()
        await asyncio.to_thread(self.cam.boot)
        site, ours = "http://127.0.0.1:%d" % self.web, "link = { h3b: 3, key: '%s' }" % self.key
        self.assertEqual((await asyncio.to_thread(page, ours, tell, "anew", site=site))[1:], ["HTTP 403", True])
        await self.hello()                                                                        # started by another phone: it has another key
        self.assertEqual((await asyncio.to_thread(page, ours, tell, "anew", site=site))[1:], ["HTTP 403", True])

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

    def test_a_bad_way(self):
        """a step down when pictures are left out although those that come are in time; and what to do when the phone is too close to the camera"""
        run = """(() => {
            const said = []; toast = x => said.push(x); note = () => { };
            cam = { rec: false, mode: 0, fov: 0 }; link = { view: '2', boot: 'b' }; down = poor = fair = loud = warned = 0;
            const v = { since: performance.now() - 20000, size: [864, 480] }, f = { came: 0, lost: 0, behind: 0, step: 16.7, said: '' };
            return %s.map(([times, came, lost, pause, signal]) => { while (times--) { f.came += came; f.lost += lost; f.pause = pause; f.signal = signal && [signal, 1, 58]; judge(f, v); } return [down, said.length, (said.at(-1) || '').slice(0, 8)]; });
        })()"""
        steps = [[[9, 60, 0, 20, -40]], [[9, 60, 1, 120, None]], [[2, 36, 24, 60, -40], [1, 36, 24, 60, -40]], [[4, 60, 0, 150, -15], [1, 60, 0, 150, -15], [60, 60, 0, 150, -15]], [[20, 60, 0, 30, -15]],
                 [[1, 60, 0, 60, -40], [1, 20, 100, 60, -40], [1, 60, 0, 60, -40], [1, 20, 100, 60, -40]], [[3, 60, 0, 60, -40], [1, 20, 100, 60, -40], [20, 60, 0, 60, -40], [1, 20, 100, 60, -40]], [[2, 20, 100, 200, -20]]]
        self.assertEqual(page(*(run % json.dumps(x) for x in steps)), [
            [[0, 0, ""]], [[0, 0, ""]],                                         # one picture now and then is no reason, and neither is a pause
            [[0, 0, ""], [1, 1, "Wi‑Fi 變慢"[:8]]],
            [[0, 0, ""], [0, 1, "手機離相機太近，"], [0, 1, "手機離相機太近，"]],       # said once
            [[0, 0, ""]],                                                       # it goes well all the same
            [[0, 0, ""], [0, 0, ""], [0, 0, ""], [1, 1, "Wi‑Fi 變慢"[:8]]],       # what was left out is told every other second
            [[0, 0, ""]] * 4,                                                   # a jam now and then
            [[1, 1, "手機離相機太近，"]]])                                       # that is why
        # next to the camera at once to what gets through there.  And while a look is on its way to the camera the pictures have to wait: that says nothing
        got = page(*("""(() => { toast = note = () => { }; store.get = k => k === 'view' ? '4' : null;
            cam = { rec: false, mode: 0, fov: 0 }; link = { view: '4', boot: 'b' }; down = poor = fair = loud = warned = 0; dressing = %s;
            const v = { since: performance.now() - 20000, size: [864, 480] }, f = { came: 0, lost: 0, behind: 300, step: 8.3, pause: 300, said: '', signal: [%d, 1, 72] }, out = [];
            for (let i = 0; i < 4; i++) { f.came += 20; f.lost += 100; judge(f, v); if (i === 1) dressing = null; }
            return grade(); })()""" % x for x in (("null", -18), ("null", -45), ("Promise.resolve()", -45))))
        self.assertEqual(got, ["5", "2", "4"])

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
        size, mine, other = page("(d => [d.w, d.h])(K.describe(Uint8Array.from(Buffer.from('%s', 'hex'))))" % camera,
                                 *("Buffer.from(K.describe(Uint8Array.from(Buffer.from('%s', 'hex'))).sps).toString('hex')" % s for s in (camera, plain.hex())))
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
