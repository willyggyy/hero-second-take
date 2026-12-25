"""The I pictures of the live view, decoded by the module's own code, against ffmpeg: every single sample must match."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rv32  # noqa: E402

SRC = HERE.parent / "hero3_screen"
# like the camera: CAVLC, no B pictures, an I picture every 8 frames, IDR every 32, 600 kbit/s
CAMERA = "cabac=0:bframes=0:open-gop=1:scenecut=0:keyint=32:min-keyint=1:8x8dct=0:weightp=0"


def clip(path, size, source, rate="600k", x264=CAMERA, profile="main", frames=33):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source.format(size=size), "-frames:v", str(frames), "-c:v", "libx264", "-preset", "medium", "-profile:v", profile, "-pix_fmt", "yuv420p", "-b:v", rate, "-maxrate", rate, "-bufsize", rate,
           "-force_key_frames", "expr:not(mod(n,8))", "-x264-params", x264, "-f", "mpegts", str(path)]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)


def reference(path, w, h):
    """what ffmpeg makes of the I pictures without the smoothing at the block edges"""
    out = subprocess.run(["ffmpeg", "-v", "error", "-skip_loop_filter", "all", "-i", str(path), "-vf", "select=eq(pict_type\\,I)", "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], check=True, capture_output=True, stdin=subprocess.DEVNULL).stdout
    size = w * h * 3 // 2
    assert out and len(out) % size == 0, len(out)
    return [np.frombuffer(out, np.uint8, size, i) for i in range(0, len(out), size)]


def decode(elf, data):
    """-> pictures as (width, height, Y, Cb, Cr with whole macroblocks), notes, instructions used"""
    pictures, notes, rows, at = [], [], [], [0]

    def read(m, to, n):
        d = data[at[0]:at[0] + n]
        m.m[to:to + len(d)] = np.frombuffer(d, np.uint8)
        at[0] += len(d)
        return len(d)

    def row(m, y, l, cb, cr, s, h, *_):
        rows.append((y, m.data(l, 16 * s).reshape(16, s)[:, :s - 16].copy(), *(m.data(c, 8 * h).reshape(8, h)[:, :h - 16].copy() for c in (cb, cr))))
        return 0

    def picture(m, w, h, *_):
        got = sorted(rows[-((h + 15) // 16):], key=lambda r: r[0])
        rows.clear()
        pictures.append((w, h, *(np.concatenate([r[i] for r in got]) for i in (1, 2, 3))))
        return 0

    def note(m, s, *_):
        notes.append(m.text(s))
        return 0

    m = rv32.Machine(elf, {10: lambda m, to, n, *_: read(m, to, n), 11: row, 12: picture, 13: note})
    m.go()
    assert not m.blocks, m.blocks                             # everything given back, nothing written behind it
    return pictures, notes, m.steps


class Decoder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="screen")
        cls.dir = Path(cls.tmp.name)
        cls.elf = rv32.build([HERE / "decode.cpp", SRC / "h264.cpp"], cls.dir / "decode.elf")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def same(self, size, source="testsrc2=s={size}:r=30000/1001", want=5, **k):
        w, h = map(int, size.split("x"))
        f = self.dir / (self.id().rsplit(".", 1)[1] + ".ts")
        clip(f, size, source, **k)
        ref = reference(f, w, h)
        got, notes, steps = decode(self.elf, f.read_bytes())
        self.assertEqual(notes, [])
        self.assertEqual((len(ref), len(got)), (want, want))
        for i, (r, g) in enumerate(zip(ref, got)):
            self.assertEqual(g[:2], (w, h))
            planes = r[:w * h].reshape(h, w), r[w * h:w * h * 5 // 4].reshape(h // 2, w // 2), r[w * h * 5 // 4:].reshape(h // 2, w // 2)
            for name, p, q in zip(("Y", "Cb", "Cr"), planes, g[2:]):
                bad = np.argwhere(p != q[:p.shape[0], :p.shape[1]])
                self.assertEqual(len(bad), 0, "picture %d, %s: %d wrong, first at line %d column %d" % (i, name, len(bad), *(bad[0] if len(bad) else (0, 0))))
        return steps / want / 1e6

    def test_like_the_camera(self):
        steps = self.same("432x240")
        self.assertLess(steps, 25)                            # million instructions for one picture

    def test_4_to_3(self):
        self.same("320x240", "mandelbrot=s={size}:r=30:start_scale=0.4")

    def test_noise_at_a_high_rate(self):
        """long codes, large levels, plain samples"""
        self.same("432x240", "nullsrc=s={size}:r=30,geq=lum='random(1)*255':cb='random(2)*255':cr='random(3)*255'", rate="40M", x264=CAMERA + ":qpmin=0", frames=17, want=3)

    def test_other_settings(self):
        """should another camera use them: 8x8 transform, own scaling lists, several slices, a cropped size"""
        self.same("318x182", "mandelbrot=s={size}:r=30:start_scale=0.3", rate="900k", profile="high", x264=CAMERA.replace("8x8dct=0", "8x8dct=1") + ":cqm=jvt:slices=3:chroma-qp-offset=-3")

    def test_large_picture(self):
        """720p120 has a preview of 1280x720"""
        self.same("1280x720", frames=9, want=2)

    def test_damaged_data(self):
        """bits flipped at random must neither stop the program nor write outside its memory"""
        f = self.dir / "damaged.ts"
        clip(f, "432x240", "mandelbrot=s={size}:r=30:start_scale=0.4")
        d, rng = np.frombuffer(f.read_bytes(), np.uint8).copy(), np.random.default_rng(3)
        at = rng.integers(188 * 6, len(d), len(d) // 400)
        d[at] ^= 1 << rng.integers(0, 8, len(at), dtype=np.uint8)
        got, notes, _ = decode(self.elf, d.tobytes())
        self.assertTrue(notes)


if __name__ == "__main__":
    unittest.main()
