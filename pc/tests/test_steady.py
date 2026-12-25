"""python pc/tests/test_steady.py  -- every number is compared with a scene whose answer is known"""
import atexit
import os
import subprocess
import sys
import tempfile
import unittest
import cv2
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import scene
from steady import extras, job, media, merge, motion, path, render, rot
import gopro
from steady.lens import Lens, View, border

TMP = tempfile.TemporaryDirectory(prefix="steady")
atexit.register(TMP.cleanup)
F = lambda n: os.path.join(TMP.name, n)
WORLD = {}
_world = scene.world
scene.world = lambda seed=0, w=4096: WORLD.setdefault(seed, _world(seed, w)) if seed in WORLD else WORLD.setdefault(seed, _world(seed, w))
deg = lambda r: np.degrees(np.linalg.norm(rot.log(r), axis=-1))
step = lambda r: np.swapaxes(r[1:], 1, 2) @ r[:-1]


def jerk(r):
    w = rot.log(np.swapaxes(r[:-1], 1, 2) @ r[1:])
    return float(np.sqrt((np.diff(w, axis=0) ** 2).sum(1).mean()))


def frames(f):
    c, out = cv2.VideoCapture(f), []
    while True:
        ok, im = c.read()
        if not ok:
            return out
        out.append(im)


class Geometry(unittest.TestCase):
    def test_published_fields_of_view(self):
        for (w, h), want in (((1920, 1080), (118.2, 69.5, 133.6)), ((1920, 1440), (122.6, 94.4, 149.2))):
            lens = Lens(w, h)
            a = lens.aspect / 2
            got = [2 * np.degrees(np.arccos(lens.rays(np.array(p))[2])) for p in ((0.5, 0), (0, a), (0.5, a))]
            np.testing.assert_allclose(got, want, atol=0.6)

    def test_there_and_back(self):
        p = np.random.default_rng(0).random((500, 2)) - 0.5
        for c in (1, 1.283, 1.925):
            lens = Lens(1920, 1440, c)
            np.testing.assert_allclose(lens.points(lens.rays(p)), p, atol=1e-9)
        w = np.random.default_rng(0).uniform(-1.7, 1.7, (300, 3))
        np.testing.assert_allclose(rot.log(rot.exp(w)), w, atol=1e-9)
        v = np.random.default_rng(1).normal(size=(300, 3))
        w *= 0.03 / np.linalg.norm(w, axis=1, keepdims=True)
        np.testing.assert_allclose(rot.turn(w, v), np.einsum("nij,nj->ni", rot.exp(w), v), atol=2e-5)

    def test_views_stay_inside(self):
        for size in ((1920, 1080), (1920, 1440)):
            lens = Lens(*size)
            for kind in ("wide", "linear", "superview"):
                for aspect in (9 / 16, 1.0, 16 / 9):
                    p = lens.points(View(kind, lens, aspect).rays(border(aspect)))
                    self.assertLessEqual(np.abs(p[:, 0]).max(), 0.5 + 1e-6, (kind, aspect))
                    self.assertLessEqual(np.abs(p[:, 1]).max(), lens.aspect / 2 + 1e-6, (kind, aspect))


    def test_big_swings(self):
        """a quick look to the side goes far beyond what cropping can hide: the view must swing along without a jolt"""
        t, rng = np.arange(600) / 60, np.random.default_rng(1)
        w = sum(np.radians(0.5) * np.sin(2 * np.pi * f * t[:, None] + rng.uniform(0, 7, 3)) for f in rng.uniform(2, 9, 12))
        w[:, 1] += np.radians(110) * (np.tanh((t - 4) * 3) - np.tanh((t - 6.5) * 4))
        r, lens = rot.exp(w), Lens(1920, 1440)
        cam = motion.Picked(r, None, 0.0, 0.0, lens, 60)
        left = {}
        for name, (s, c0, c1) in job.STRENGTH.items():
            c, _, facts = path.plan(cam, View("wide", lens, 9 / 16), s, c0, c1)
            self.assertEqual((facts["held"], facts["limited"]), (1.0, 0.0), name)
            left[name] = jerk(r @ c) / jerk(r)
        self.assertLess(left["standard"], 0.10)
        self.assertLess(left["boost"], left["standard"])

    def test_level_horizon(self):
        """leaning into curves: the finished picture stays upright although the camera does not"""
        t = np.arange(900) / 30
        z = np.zeros((900, 3))
        r = rot.exp(z + [[0, 1, 0]] * np.radians(20 * np.sin(t / 3))[:, None]) @ rot.exp(z + [[0, 0, 1]] * np.radians(7 * np.sin(2 * np.pi * t / 6) + 1.0 * np.sin(2 * np.pi * 2.1 * t))[:, None])
        lens = Lens(1920, 1440)
        cam = motion.Picked(r, None, 0.0, 0.0, lens, 30)
        tilt = lambda c: np.degrees(np.sqrt(np.mean((r @ c)[:, 1, 0] ** 2)))
        plain, level = (path.plan(cam, View("wide", lens, 9 / 16), 1.0, 0.1, 0.25, k) for k in (False, True))
        self.assertGreater(tilt(plain[0]), 2.5)
        self.assertLess(tilt(level[0]), 0.8)
        self.assertEqual(level[2]["held"], 1.0)


class Clips(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.true = scene.clip(F("walk.mp4"), "walk", 1280, 960, 30, 4, readout=0.02)
        cls.turn = job.analyse(media.Info(F("walk.mp4")))

    def test_finds_the_true_motion(self):
        m, n = self.turn, len(self.true)
        self.assertEqual(len(m.r), n)
        e = deg(np.swapaxes(step(self.true), 1, 2) @ step(m.r))
        self.assertLess(e.mean(), 0.012)
        self.assertLess(e.max(), 0.05)
        self.assertAlmostEqual(m.crop, 1.0, delta=0.03)
        self.assertAlmostEqual(m.readout, 0.020, delta=0.002)

    def test_smooth_and_filled(self):
        for kind in ("wide", "linear", "superview"):
            for name, (s, c0, c1) in job.STRENGTH.items():
                c, z, facts = path.plan(self.turn, View(kind, self.turn.lens(), 9 / 16), s, c0, c1)
                self.assertEqual(facts["held"], 1.0, (kind, name))
                self.assertLessEqual(z.max(), 1 / (1 - c1) + 1e-6)
                self.assertGreater(jerk(self.true) / jerk(self.true @ c), 15 if name != "light" else 6, (kind, name))

    def test_finished_file(self):
        r = job.make(F("walk.mp4"), F("walk_out.mp4"), view="linear", preset="ultrafast")
        i = media.Info(F("walk_out.mp4"))
        self.assertEqual((i.width, i.height, i.frames, i.fps, i.audio, i.full_range), (1280, 720, len(self.true), 30, True, True))
        self.assertEqual(r["held"], 1.0)
        moves = []
        for f in ("walk.mp4", "walk_out.mp4"):
            g = [cv2.cvtColor(cv2.resize(x, (640, 640 * x.shape[0] // x.shape[1])), cv2.COLOR_BGR2GRAY) for x in frames(F(f))[:60]]
            t = []
            for a, b in zip(g, g[1:]):
                p = cv2.goodFeaturesToTrack(a[:260], 300, 0.01, 8)
                q, s, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None)
                t.append(np.median((q - p)[s == 1], 0))
            moves.append(np.sqrt((np.diff(t, axis=0) ** 2).sum(1).mean()))
        self.assertGreater(moves[0] / moves[1], 8)

    def test_faster_and_slower(self):
        job.make(F("walk.mp4"), F("fast.mp4"), speed=5, preset="ultrafast")
        self.assertEqual(media.Info(F("fast.mp4")).frames, len(self.true) // 5)
        job.make(F("walk.mp4"), F("slow.mp4"), slow=2, length=0.5, height=240, preset="ultrafast")
        self.assertAlmostEqual(media.Info(F("slow.mp4")).duration, 1.0, delta=0.12)


class Near(unittest.TestCase):
    def test_the_room_tells_the_turn(self):
        """a screen right in front slides about as the hand moves and holds two thirds of the points; the rest is the room behind"""
        rng, lens, t = np.random.default_rng(3), Lens(1280, 960), np.arange(160) / 48
        wave = lambda size, f: sum(a * np.sin(2 * np.pi * q * t[:, None] + rng.uniform(0, 7, 3)) for a, q in zip(size, f))
        r = rot.exp(wave((0.05, 0.02, 0.004), (0.4, 1.3, 4.1)))
        pos = wave((0.03, 0.012, 0.003), (0.5, 1.4, 3.7))
        steps = []
        for i in range(len(t) - 1):
            room = int(90 + 57 * np.sin(i / 9))
            p = rng.uniform([-0.48, -0.36], [0.48, 0.36], (260, 2))
            p[:room, 1] = rng.uniform(-0.36, -0.24, room)
            p[room:, 1] = rng.uniform(-0.20, 0.36, 260 - room)
            v = lens.rays(p) @ r[i].T
            v[:room] *= rng.uniform(3, 4, room)[:, None]
            v[room:] *= 0.3 / np.maximum(v[room:, 2:], 0.25)
            q = lens.points((v + pos[i] - pos[i + 1]) @ r[i + 1]) + rng.normal(0, 0.15 / 960, (260, 2))
            steps.append(np.concatenate([p, q], 1).astype(np.float32))
        m = motion.Motion(steps, 48, 1280, 960, crop=1.0, readout=0.0)
        e = deg(np.swapaxes(step(r), 1, 2) @ step(m.r))
        self.assertGreater(m.quality.min(), 0)
        self.assertLess(np.median(e), 0.055)
        self.assertLess((e > 0.15).sum(), 9)


class Picture(unittest.TestCase):
    def test_still_camera_changes_nothing(self):
        """no movement, no crop: the picture must come out as it went in, colours and position included"""
        img = scene.Camera(960, 540, 30).shot(lambda t: scene.shake("calm", np.atleast_1d(t) * 0), 0)
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "960x540", "-r", "30", "-i", "-", "-vf", "scale=out_range=full:out_color_matrix=bt709,format=yuv420p",
                              "-color_range", "pc", "-colorspace", "bt709", "-c:v", "libx264", "-crf", "4", "-preset", "ultrafast", F("still.mp4")], stdin=subprocess.PIPE)
        p.communicate(img.tobytes() * 12)
        job.make(F("still.mp4"), F("still_out.mp4"), crop=0.0, most=0.0, sharpen="off", quality=4, preset="ultrafast", lens="wide", readout=0.0)
        a, b = frames(F("still.mp4"))[5].astype(float), frames(F("still_out.mp4"))[5].astype(float)
        self.assertLess(np.abs(a.mean((0, 1)) - b.mean((0, 1))).max(), 0.6)
        self.assertGreater(10 * np.log10(255 ** 2 / ((a - b) ** 2).mean()), 38)

    def test_narrower_lenses_are_recognised(self):
        for name, crop in (("medium", 1.283), ("narrow", 1.925)):
            true = scene.clip(F(name + ".mp4"), "bike", 960, 540, 60, 1.5, readout=0.014, crop=crop, sound=False)
            m = job.analyse(media.Info(F(name + ".mp4")))
            self.assertAlmostEqual(m.crop / crop, 1.0, delta=0.05, msg=name)
            self.assertLess(deg(np.swapaxes(step(true), 1, 2) @ step(m.r)).mean(), 0.03, name)

    def test_night(self):
        cam, rng = scene.Camera(1600, 1200, 30), np.random.default_rng(3)
        names, clean = [], None
        for i in range(9):
            img = cam.shot(lambda t: scene.shake("walk", np.atleast_1d(t * 0 + i * 0.05)), 0)
            clean = img if i == 4 else clean
            names.append(F("n%d.png" % i))
            extras.save(names[-1], np.clip(img * 0.4 + rng.normal(0, 12, img.shape), 0, 255).astype(np.uint8))
        self.assertEqual(extras.night(names, F("night.png")), 9)
        err = lambda f: np.sqrt(((extras.load(f)[60:560].astype(float) - np.clip(clean * 0.4, 0, 255)[60:560]) ** 2).mean())
        self.assertLess(err(F("night.png")), 0.5 * err(names[4]))

    def test_noise_reduction_keeps_detail(self):
        """merging must bring the picture closer to the noise-free one, in brightness and in colour"""
        cam, rng = scene.Camera(960, 540, 30), np.random.default_rng(5)
        true = scene.shake("walk", np.arange(7) / 30)[0]
        shots = [cam.shot(lambda t, i=i: scene.shake("walk", np.atleast_1d(t * 0 + i / 30)), 0) for i in range(7)]

        def planes(img):
            a = cv2.cvtColor(img, cv2.COLOR_BGR2YUV_I420)
            return a[:540].copy(), np.stack([a[540:675].reshape(270, 480), a[675:].reshape(270, 480)], -1)
        clean = [planes(x) for x in shots]
        noisy = [planes(np.clip(x + rng.normal(0, 9, x.shape), 0, 255).astype(np.uint8)) for x in shots]
        lens = Lens(960, 540)
        turn = motion.Picked(true, None, 0.0, 0.0, lens, 30)
        paint = render.Painter(turn, View("wide", lens, 9 / 16), np.repeat(np.eye(3)[None], 7, 0), np.full(7, 1.1), 960, 540)
        want = paint.draw(3, *clean[3])
        rms = lambda got: [float(np.sqrt(((a.astype(float) - b) ** 2).mean())) for a, b in zip(got, want)]
        before = rms(paint.draw(3, *noisy[3]))
        for level, gain in (("light", 0.82), ("medium", 0.75), ("strong", 0.72)):
            m = merge.Merger(paint, level)
            i, group = next(g for g in m.windows(iter(noisy)) if g[0] == 3)
            self.assertEqual(len(group), 2 * m.reach + 1)
            after = rms(m(i, group))
            self.assertLess(after[0], gain * before[0], level)
            self.assertLess(after[1], 1.05 * before[1], level)

    def test_straight_lines(self):
        """a wall with straight edges seen through the fisheye must come out straight"""
        lens = Lens(1600, 1200)
        x, y = np.meshgrid((np.arange(1600) - 799.5) / 1600, (np.arange(1200) - 599.5) / 1600)
        v = lens.rays(np.stack([x, y], -1))
        wall = v[..., 1] / np.maximum(v[..., 2], 1e-3)
        img = np.where((wall > -0.5) & (v[..., 2] > 0.05), 220, 30).astype(np.uint8)
        extras.save(F("wall.png"), cv2.merge([img] * 3))
        extras.straighten(F("wall.png"), F("wall_out.png"))

        def bend(f):
            g = extras.load(f)[..., 0]
            edge = np.array([np.argmax(g[:, c] > 128) for c in range(60, 1540, 40)], float)
            t = np.arange(len(edge))
            return np.abs(edge - np.polyval(np.polyfit(t, edge, 1), t)).max()
        self.assertGreater(bend(F("wall.png")), 40)
        self.assertLess(bend(F("wall_out.png")), 1.5)


class Files(unittest.TestCase):
    def test_chapters_and_photos(self):
        for n, s in (("GOPR0007.MP4", 1), ("GP010007.MP4", 2), ("GP020007.MP4", 1), ("GP010008.MP4", 1)):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:r=30:d=%d" % s, "-f", "lavfi", "-i", "sine=d=%d" % s, "-c:v", "libx264", "-preset", "ultrafast", F(n)], check=True)
        parts = extras.chapters(F("GOPR0007.MP4"))
        self.assertEqual([os.path.basename(p) for p in parts], ["GOPR0007.MP4", "GP010007.MP4", "GP020007.MP4"])
        extras.join(parts, F("joined.mp4"))
        self.assertAlmostEqual(media.Info(F("joined.mp4")).duration, 4.0, delta=0.1)
        photos = []
        for i in range(12):
            photos.append(F("G00100%02d.JPG" % i))
            extras.save(photos[-1], np.full((300, 400, 3), 60 + 6 * i, np.uint8))
        extras.photo_video(photos, F("lapse.mp4"), 30, 400)
        i = media.Info(F("lapse.mp4"))
        self.assertEqual((i.width, i.height, i.frames), (400, 300, 12))

    def test_every_command(self):
        """the command line, as a person would type it"""
        true = scene.clip(F("GOPR0042.MP4"), "walk", 640, 480, 30, 1.2)
        gopro.main(["steady", F("GOPR0042.MP4"), "--strength", "boost", "--level", "--denoise", "light", "--aspect", "9:16"])
        i = media.Info(F("GOPR0042_steady.mp4"))
        self.assertEqual((i.width, i.height, i.frames), (360, 640, len(true)))
        gopro.main(["join", F("GOPR0042.MP4"), "-o", F("one.mp4")])
        self.assertEqual(media.Info(F("one.mp4")).frames, len(true))
        cam = scene.Camera(800, 600, 30)
        for i in range(8):
            extras.save(F("G00500%02d.JPG" % i), cam.shot(lambda t, i=i: scene.shake("walk", np.atleast_1d(t * 0 + i * 0.4)), 0))
        gopro.main(["lapse", F("G00500*.JPG"), "--width", "400"])
        gopro.main(["lapse", F("G00500*.JPG"), "--width", "400", "--steady", "-o", F("moving.mp4")])
        self.assertEqual((media.Info(F("G0050000_lapse.mp4")).frames, media.Info(F("moving.mp4")).frames), (8, 8))
        gopro.main(["night", F("G00500*.JPG"), "--brighten", "1.4"])
        gopro.main(["straight", F("G0050000.JPG")])
        for n in ("G0050000_night.jpg", "G0050000_linear.jpg"):
            self.assertEqual(extras.load(F(n)).shape, (600, 800, 3))
        with self.assertRaises(SystemExit):
            gopro.main(["steady", F("missing.mp4")])

    def test_bad_input_is_explained(self):
        with open(F("broken.mp4"), "wb") as f:
            f.write(b"not a video")
        with self.assertRaises(media.MediaError):
            job.make(F("broken.mp4"), F("x.mp4"))
        self.assertFalse(os.path.exists(F("x.mp4")) or os.path.exists(F("x.mp4.part.mp4")))


if __name__ == "__main__":
    unittest.main()
