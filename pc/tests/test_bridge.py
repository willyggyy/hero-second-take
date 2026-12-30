"""The PC program between the page, the camera and the video tool: python pc/tests/run_all.py

The camera is the simulated one of app/tests/fakecam.py, everything else is real.
"""
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path
import aiohttp
import cv2
import numpy as np
import yarl
from aiohttp import web

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "pc"), str(ROOT / "app" / "tests")]
import bridge
import fakecam
import sdcard


def free(n):
    s = [socket.create_server(("127.0.0.1", 0)) for _ in range(n)]
    ports = [x.getsockname()[1] for x in s]
    for x in s:
        x.close()
    return ports


class Base(unittest.IsolatedAsyncioTestCase):
    camera, picked = False, None

    async def asyncSetUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="t_card"))
        self.cam, wifi, site, live = None, *["http://127.0.0.1:9"] * 3
        if self.camera:
            a, b, push = free(3)
            await asyncio.to_thread(fakecam.sample, self.dir / "card", False)
            self.cam = fakecam.Camera(self.dir / "card", a)
            await self.cam.serve(a, b, push)
            wifi, site, live = ("http://127.0.0.1:%d" % x for x in (a, b, push))
        self.port = free(1)[0]
        self.b = bridge.Bridge(wifi, site, live, self.port, self.dir / "home", self.picked)
        await self.b.serve()
        self.http = aiohttp.ClientSession(auto_decompress=False)
        self.key = self.b.key

    async def asyncTearDown(self):
        await self.http.close()
        await self.b.close()
        if self.cam:
            for r in self.cam.runners:
                await r.cleanup()
        shutil.rmtree(self.dir, ignore_errors=True)

    async def get(self, path, body=None, **headers):
        url = yarl.URL("http://127.0.0.1:%d%s" % (self.port, path), encoded=True)
        async with (self.http.get(url, headers=headers) if body is None else self.http.post(url, data=json.dumps(body), headers=headers)) as r:
            return r.status, await r.read()

    async def start(self, do, options=None, **source):
        st, b = await self.get("/pc/start?k=" + self.key, {"do": do, "options": options or {}, **source})
        return st, json.loads(b)

    async def jobs(self):
        return json.loads((await self.get("/pc/jobs?k=" + self.key))[1])

    async def done(self, ident, seconds=60):
        t = time.time()
        while time.time() - t < seconds:
            j = next(j for j in await self.jobs() if j["id"] == ident)
            if j["state"] != "run":
                return j
            await asyncio.sleep(0.1)
        self.fail("still running: %s" % j)


class Alone(Base):
    """without a camera"""

    async def test_who_may_ask(self):
        self.assertEqual((await self.get("/"))[0], 200)
        self.assertEqual((await self.get("/pc/jobs?k=" + self.key))[0], 200)
        for path, headers in (("/pc/jobs", {}), ("/pc/jobs?k=0", {}), ("/pc/jobs?k=" + self.key, {"Host": "evil.example"}), ("/", {"Host": "evil.example:%d" % self.port}), ("/gp/hd2medialist?h3b", {"Sec-Fetch-Site": "cross-site"})):
            self.assertEqual((await self.get(path, **headers))[0], 403, (path, headers))
        st, b = await self.get("/pc/start?k=0", {"do": "steady"})                                          # a page from before the program was started again
        self.assertEqual(st, 403)
        self.assertIn("F5", json.loads(b)["error"])
        hello = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])
        self.assertEqual((hello["key"], hello["pc"]), (self.key, 1))
        self.assertEqual((await self.get("/gp/hd2medialist?h3b=%s&camera/sx" % self.key))[0], 504)
        self.assertEqual((await self.get("/gp/gpMediaList"))[0], 504)

    async def test_what_is_refused(self):
        clip = self.dir / "a.mp4"
        clip.write_bytes(b"x")
        self.b.known.add(str(clip))
        files = [str(clip)]
        for body in ({"do": "rm"}, {"do": "steady", "files": []}, {"do": "steady", "files": [str(self.dir / "other.mp4")]}, {"do": "steady", "files": files, "options": {"view": "wide; calc"}}, {"do": "steady", "files": files, "options": {"out": "x"}},
                     {"do": "steady", "files": files, "options": {"speed": "2"}}, {"do": "steady", "files": files, "options": {"speed": 1000}}, {"do": "straight", "camera": {"d": "../../..", "names": ["GOPR0003.JPG"]}},
                     {"do": "straight", "camera": {"d": "100GOPRO", "names": ["..\\..\\x.JPG"]}}, {"do": "straight", "camera": {"d": "100GOPRO", "names": []}}):
            st, b = await self.get("/pc/start?k=" + self.key, body)
            self.assertEqual(st, 400, body)
            self.assertTrue(json.loads(b)["error"])
        self.assertEqual(await self.jobs(), [])
        self.assertEqual((await self.get("/pc/card?k=" + self.key, {"root": str(self.dir)}))[0], 400)       # only memory cards that are in the PC

    async def test_chosen_files(self):
        """from the file window, which writes C:/a/b on Windows, to the finished film: with the paths the page got"""
        clips = [self.dir / "有 空格" / ("GOPR000%d.MP4" % i) for i in (2, 1)]
        clips[0].parent.mkdir()
        for c in clips:
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=1", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(c)], check=True)
        real, said = asyncio.create_subprocess_exec, json.dumps([c.as_posix() for c in clips])

        async def window(*a, **k):
            return await real(*([sys.executable, "-c", "import sys; print(sys.argv[1])", said] if "--dialog" in a else a), **k)
        with unittest.mock.patch.object(bridge.asyncio, "create_subprocess_exec", window):
            st, b = await self.get("/pc/pick?what=videos&k=" + self.key)
            got = json.loads(b)
            self.assertEqual((st, [x["path"] for x in got]), (200, [str(c) for c in reversed(clips)]))
            for x in got:
                st, j = await self.start("steady", files=[x["path"]])
                self.assertEqual(st, 200, j)
                j = await self.done(j["id"])
                self.assertEqual((j["state"], j["out"]), ("done", [x["path"].replace(".MP4", "_steady.mp4")]), j["step"])
        clips[0].unlink()
        st, j = await self.start("steady", files=[str(clips[0])])
        self.assertEqual(st, 400)
        self.assertIn("找不到 GOPR0002.MP4", j["error"])

    async def test_failure_is_explained(self):
        clip = self.dir / "broken.mp4"
        clip.write_bytes(b"not a film")
        self.b.known.add(str(clip))
        j = await self.done((await self.start("steady", files=[str(clip)]))[1]["id"])
        self.assertEqual(j["state"], "fail")
        self.assertIn("broken.mp4", j["step"])
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["broken.mp4"])

    async def test_many_photos(self):
        """longer than a Windows command line may be"""
        photo = cv2.imencode(".jpg", np.full((120, 160, 3), 90, np.uint8))[1].tobytes()
        d = self.dir / ("a long folder name " * 3).strip()
        d.mkdir()
        files = [d / ("G001%04d.JPG" % i) for i in range(320)]
        for f in files:
            f.write_bytes(photo)
        self.b.known.update(map(str, files))
        self.assertGreater(sum(len(str(f)) + 1 for f in files), 32767)
        j = await self.done((await self.start("lapse", {"fps": 30}, files=[str(f) for f in files]))[1]["id"], 180)
        self.assertEqual(j["state"], "done", j["step"])
        self.assertEqual(int(cv2.VideoCapture(j["out"][0]).get(cv2.CAP_PROP_FRAME_COUNT)), 320)

    async def test_cancel(self):
        clip = self.dir / "GOPR0009.MP4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=5", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)], check=True)
        self.b.known.add(str(clip))
        ident = (await self.start("steady", files=[str(clip)]))[1]["id"]
        second = (await self.start("steady", files=[str(clip)]))[1]["id"]
        t = time.time()
        while not (self.dir / "GOPR0009_steady.mp4.part.mp4").exists() and time.time() - t < 90:
            await asyncio.sleep(0.1)
        self.assertTrue((self.dir / "GOPR0009_steady.mp4.part.mp4").exists())
        self.assertEqual({j["id"]: j["step"] for j in await self.jobs()}[second], "排隊中")                 # one at a time
        await self.get("/pc/stop?id=%s&k=%s" % (second, self.key), {})
        await self.get("/pc/stop?id=%s&k=%s" % (ident, self.key), {})
        self.assertEqual((await self.done(ident))["state"], "stop")
        for t in list(self.b.tasks):
            await t
        self.assertEqual([p.name for p in self.dir.iterdir() if p.is_file()], ["GOPR0009.MP4"])
        await self.get("/pc/stop?id=%s&k=%s" % (ident, self.key), {})                                       # and off the list
        self.assertEqual([j["id"] for j in await self.jobs()], [second])


class Camera(Base):
    """with the camera in the Wi-Fi"""
    camera = True

    async def ask(self, what):
        return await self.get("/gp/hd2medialist?h3b=%s&%s" % (self.key, what))

    async def test_passes_on(self):
        hello = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])
        self.assertEqual((hello["pc"], hello["use"]), (1, "std"))
        self.assertEqual(len((await self.ask("camera/sx"))[1]), 56)
        self.assertEqual((await self.ask("camera/VV=%04"))[1][0], 0)
        self.assertEqual((await self.ask("camera/sx"))[1][50], 4)
        self.assertEqual((await self.ask("use=night8"))[0], 200)
        self.assertIn(b"# profile night8", (self.dir / "card/autoexec.ash").read_bytes())
        self.assertRegex((await self.ask("dates"))[1], rb"(?m)^\d{10} 100GOPRO/GOPR0003\.JPG$")
        for bad in ("camera/sx?x", "http://x/", "use=a%20b", "camera/sx&t=1"):
            self.assertEqual((await self.ask(bad))[0], 400, bad)
        self.assertEqual((await self.get("/gp/hd2medialist?h3b=0&camera/sx"))[0], 403)
        whole = (self.dir / "card/DCIM/100GOPRO/GOPR0003.JPG").read_bytes()
        self.assertEqual(await self.get("/videos/DCIM/100GOPRO/GOPR0003.JPG"), (200, whole))
        self.assertEqual(await self.get("/videos/DCIM/100GOPRO/GOPR0003.JPG", Range="bytes=100-299"), (206, whole[100:300]))
        self.assertEqual((await self.get("/videos/DCIM/100GOPRO/GOPR9999.JPG"))[0], 404)
        self.assertEqual(json.loads((await self.get("/gp/gpMediaList"))[1])["media"][0]["d"], "100GOPRO")
        self.assertEqual((await self.get("/gp/gpMediaMetadata?p=/100GOPRO/GOPR0003.JPG"))[1][:2], b"\xff\xd8")

    async def test_looks(self):
        """a colour look goes to the program on the card, and its refusals come back as they are"""
        hello = json.loads((await self.get("/gp/hd2medialist?h3b"))[1])
        self.assertEqual([hello[k] for k in ("h3b", "look", "live", "view", "push", "card")], [3, "", "", "0", 1, sdcard.VERSION])

        async def post(what, body, key=self.key):
            async with self.http.post("http://127.0.0.1:%d/push/%s/%s" % (self.port, key, what), data=body) as r:
                return r.status
        self.assertEqual([await post("look", b"film.100\n\n"), await post("look", b"film.100\n\n" + b"\1" * 52608), await post("look", b"x", "0" * 16)], [200, 409, 403])
        self.assertEqual(self.cam.worn, ["film.100"])
        for what, code in (("look=own,4,4,2,film.100", 409), ("look=same,4,4,2,film.100", 404), ("look=x&y", 400)):
            self.assertEqual((await self.ask(what))[0], code, what[:30])
        self.assertEqual(await self.ask("look=stock,4,4,2,stock.100"), (200, b"ok\n"))
        self.assertEqual([(await self.ask(x))[0] for x in ("view=1", "view=9", "view=1,2")], [200, 404, 400])
        self.assertEqual(json.loads((await self.get("/gp/hd2medialist?h3b"))[1])["view"], "1")

    async def test_pushed_picture(self):
        """every picture goes on to the page at once.  Being greeted once more does not shut it out"""
        await self.get("/gp/hd2medialist?h3b")
        await self.ask("camera/PV=%02")
        greeting = asyncio.create_task(self.get("/gp/hd2medialist?h3b"))
        await asyncio.sleep(.05)
        async with self.http.get("http://127.0.0.1:%d/push/%s" % (self.port, self.key)) as r:
            self.assertEqual(r.status, 200)
            data, began, took = b"", time.time(), 0
            while time.time() - began < 2.5:
                data += await r.content.readany()
                took += 1
        self.assertEqual(json.loads((await greeting)[1])["push"], 1)
        kinds = []
        while len(data) >= 24:
            self.assertEqual(data[:2], b"H3")
            kinds.append(data[2])
            data = data[24 + int.from_bytes(data[4:8], "little"):]
        self.assertEqual([k for k in kinds if k < 2][0], 1)
        self.assertGreater(min(len(kinds), took), 40)
        self.assertEqual([(await self.get("/push/" + x))[0] for x in (self.key + "/now", "0" * 16, self.key + "/other")], [200, 403, 404])

    async def test_live_picture(self):
        """the links the page asks for reach the camera, no other command does, and a piece comes whole under its new names"""
        self.assertEqual((await self.get(bridge.LINKS))[0], 200)
        self.assertEqual(self.cam.linux.links, {"x", "y"})
        self.cam.linux.links.clear()
        for other in (bridge.LINKS.replace("live/x", "live/z"), bridge.START):
            await self.get(other)
        self.assertEqual(self.cam.linux.links, set())
        await self.get(bridge.LINKS)
        self.cam.stream(True)
        self.addCleanup(self.cam.stream, False)
        folder, turn = self.cam.root / "var" / "www" / "live", 0
        for _ in range(100):
            turn += 1
            st, text = await self.get("/live/%s/amba.m3u8" % "/".join("xy"[turn >> i & 1] for i in range(10)))
            names = [n for n in text.decode().split("\n") if n.endswith(".ts")] if st == 200 else []
            if names:
                break
            await asyncio.sleep(0.1)
        self.assertEqual(len(names), 8)
        turn += 1
        st, piece = await self.get("/live/%s/%s" % ("/".join("xy"[turn >> i & 1] for i in range(10)), names[-1]))
        self.assertEqual((st, piece[:1], len(piece) % 188), (200, b"G", 0))
        self.assertEqual(piece, (folder / names[-1]).read_bytes())

    async def test_photos_from_the_camera(self):
        names = ["G001%04d.JPG" % i for i in range(4, 14)]
        idents = [(await self.start(do, options, camera={"d": "100GOPRO", "names": n}))[1]["id"] for do, options, n in (
            ("straight", {}, names[:2]), ("straight", {}, names[:1]), ("lapse", {"fps": 10}, names), ("night", {"brighten": 1.5}, names))]
        a, b, c, d = [await self.done(i) for i in idents]
        self.assertEqual([x["state"] for x in (a, b, c, d)], ["done"] * 4, [x["step"] for x in (a, b, c, d)])
        self.assertEqual([Path(p).name for x in (a, b, c, d) for p in x["out"]], ["G0010004_linear.jpg", "G0010005_linear.jpg", "G0010004_linear_2.jpg", "G0010004_lapse.mp4", "G0010004_night.jpg"])
        self.assertEqual(int(cv2.VideoCapture(c["out"][0]).get(cv2.CAP_PROP_FRAME_COUNT)), 10)
        for n in names:
            self.assertEqual((self.dir / "home/100GOPRO" / n).read_bytes(), (self.dir / "card/DCIM/100GOPRO" / n).read_bytes())
        st, b = await self.get("/pc/file?id=%s&which=out&n=0&k=%s" % (d["id"], self.key))
        self.assertEqual((st, b), (200, Path(d["out"][0]).read_bytes()))


class Pieces(unittest.IsolatedAsyncioTestCase):
    async def test_download_goes_on(self):
        """the connection breaks twice; the file is whole and nothing is loaded twice"""
        data, asked = os.urandom(3_000_000), []

        async def clip(q):
            at = int((q.headers.get("Range") or "bytes=0-")[6:].split("-")[0])
            asked.append(at)
            r = web.StreamResponse(status=206 if at else 200, headers={"Content-Length": str(len(data) - at)})
            await r.prepare(q)
            end = len(data) if len(asked) > 2 else at + 1_000_000
            await r.write(data[at:end])
            if end < len(data):
                q.transport.close()
            return r
        port = free(1)[0]
        app = web.Application()
        app.router.add_get("/videos/DCIM/100GOPRO/GOPR0001.MP4", clip)
        run = web.AppRunner(app)
        await run.setup()
        await web.TCPSite(run, "127.0.0.1", port).start()
        with tempfile.TemporaryDirectory() as d:
            b = bridge.Bridge("", "http://127.0.0.1:%d" % port, home=d)
            async with aiohttp.ClientSession() as b.http:
                job = {}
                out = await b.download(job, "100GOPRO", ["GOPR0001.MP4"])
                self.assertEqual(Path(out[0]).read_bytes(), data)
                self.assertEqual(len(asked), 3)
                self.assertTrue(asked[0] == 0 < asked[1] < asked[2], asked)
                self.assertEqual([p.name for p in Path(out[0]).parent.iterdir()], ["GOPR0001.MP4"])
                await b.download(job, "100GOPRO", ["GOPR0001.MP4"])                       # already here: stays
                self.assertEqual(Path(out[0]).read_bytes(), data)
        await run.cleanup()

    def test_card(self):
        wanted = {p.relative_to(bridge.CARD): p.read_bytes() for p in bridge.CARD.rglob("*") if p.is_file()}
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "DCIM/100GOPRO").mkdir(parents=True)
            (d / "DCIM/100GOPRO/GOPR0001.JPG").write_bytes(b"mine")
            (d / "autoexec.ash").write_bytes(b"sleep 1\n")                                 # somebody else's
            self.assertTrue(bridge.describe(d)["foreign"])
            now = bridge.prepare_card(d)
            self.assertEqual((now["profile"], now["foreign"], now["app"], now["flash"]), ("std", False, True, False))
            self.assertEqual((d / "h3b/last.ash").read_bytes(), b"sleep 1\n")
            self.assertEqual({k: (d / k).read_bytes() for k in wanted}, wanted)
            shutil.copy(d / "h3b/clean.ash", d / "autoexec.ash")                           # chosen in the app
            (d / "app/index.html").write_bytes(b"old")
            for old in ("todo.ash", "view.ash", "viewb.ash", "size.txt"):                    # of 1.3 and 1.4
                (d / "h3b" / old).write_bytes(b"x")
            self.assertEqual(bridge.prepare_card(d)["profile"], "clean")
            self.assertFalse([x for x in ("todo.ash", "view.ash", "viewb.ash", "size.txt") if (d / "h3b" / x).exists()])
            self.assertEqual((d / "app/index.html").read_bytes(), wanted[Path("app/index.html")])
            self.assertEqual((d / "DCIM/100GOPRO/GOPR0001.JPG").read_bytes(), b"mine")
            (d / "update.cmd").write_bytes(b"CAMERA:1\n")
            self.assertTrue(bridge.describe(d)["flash"])


if __name__ == "__main__":
    unittest.main()
