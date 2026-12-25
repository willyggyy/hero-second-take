"""Shaky fisheye clips with a known answer: a textured world, a moving camera, HERO3 lens and line-by-line readout."""
import os
import subprocess
import sys
import cv2
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from steady import rot
from steady.lens import Lens


def _noise(h, w, rng, octaves, wrap=True):
    out = np.zeros((h, w), np.float32)
    for o in octaves:
        s = rng.random((max(2, h >> o), max(2, w >> o))).astype(np.float32)
        out += cv2.resize(s, (w, h), interpolation=cv2.INTER_CUBIC) * (1.0 + 0.45 * o)
    return (out - out.min()) / (out.max() - out.min())


def world(seed=0, w=6144):
    """panorama with sky, hills, buildings and trees, and a tile of ground"""
    rng = np.random.default_rng(seed)
    h = w // 2
    pan = np.zeros((h, w, 3), np.uint8)
    v = np.linspace(0, 1, h)[:, None, None]
    pan[:] = np.clip(np.array([235, 190, 140]) * (1 - v) + np.array([245, 235, 225]) * v, 0, 255)
    clouds = _noise(h, w, rng, (5, 6, 7, 8))[..., None]
    pan = (pan + (255 - pan) * np.clip(clouds * 2.2 - 1.0, 0, 1)).astype(np.uint8)
    x = np.arange(w)
    hills = (h / 2 - 40 - 60 * np.abs(np.sin(x * 2 * np.pi * 3 / w)) - 40 * np.abs(np.sin(x * 2 * np.pi * 7 / w + 1))).astype(int)
    tex = _noise(h, w, rng, (0, 1, 2, 3, 4))
    for i in range(w):
        pan[hills[i]:, i] = (np.array([60, 95, 70]) * (0.6 + 0.8 * tex[hills[i]:, i, None])).astype(np.uint8)
    for _ in range(150):
        a, b = int(rng.integers(0, w - 260)), int(rng.integers(50, 240))
        t = int(h / 2 - rng.integers(40, 330))
        c = tuple(int(q) for q in rng.integers(50, 220, 3))
        cv2.rectangle(pan, (a, t), (a + b, h // 2 + 60), c, -1)
        for yy in range(t + 12, h // 2, 26):
            for xx in range(a + 10, a + b - 14, 24):
                cv2.rectangle(pan, (xx, yy), (xx + 11, yy + 14), tuple(int(q) for q in rng.integers(10, 250, 3)), -1)
    g = 2048
    ground = (np.array([95, 100, 105]) * (0.55 + 0.9 * _noise(g, g, rng, (0, 1, 2, 3, 5))[..., None])).clip(0, 255).astype(np.uint8)
    for _ in range(260):
        p = rng.integers(0, g, 2)
        cv2.ellipse(ground, (int(p[0]), int(p[1])), tuple(int(q) for q in rng.integers(6, 46, 2)), float(rng.integers(0, 180)), 0, 360, tuple(int(q) for q in rng.integers(20, 230, 3)), -1)
    return pan, ground


def shake(kind, t, seed=0):
    """turn of the camera (rotation vectors, radians) at the times t, and its position in metres"""
    rng = np.random.default_rng(seed + 5)
    out = np.zeros((len(t), 3))
    parts = {"walk": [(0.9, 1.3, 14), (1.9, 1.6, 6), (3.8, 0.35, 5), (7, 0.08, 5)],
             "bike": [(0.7, 1.0, 10), (2.5, 0.8, 8), (6, 0.45, 8), (11, 0.22, 8)],
             "calm": [(0.3, 0.6, 4)]}[kind]
    for f0, deg, n in parts:
        for ax in range(3):
            f, ph, a = f0 * rng.uniform(0.75, 1.3, n), rng.uniform(0, 2 * np.pi, n), rng.normal(0, 1, n)
            out[:, ax] += np.radians(deg) * (0.6 if ax == 2 else 1) * (a[:, None] * np.sin(2 * np.pi * f[:, None] * t + ph[:, None])).sum(0) / np.sqrt(n / 2) / 1.4
    pan = np.zeros((len(t), 3))
    pan[:, 1] = np.radians(12) * np.sin(2 * np.pi * t / 11) + np.radians(3) * t
    speed = {"walk": 1.4, "bike": 5.0, "calm": 0.0}[kind]
    r = rot.exp(pan) @ rot.exp(out)
    pos = np.stack([0.03 * np.sin(2 * np.pi * 0.95 * t), 0.03 * np.sin(2 * np.pi * 1.9 * t) * (speed > 0), speed * t], -1)
    return r, pos


class Camera:
    def __init__(self, width, height, fps, readout=0.0, crop=1.0, exposure=0.0, seed=0):
        self.w, self.h, self.fps, self.readout, self.exposure = width, height, fps, readout, exposure
        self.lens = Lens(width, height, crop)
        self.pan, self.ground = world(seed)
        gx, gy = np.linspace(0, width - 1, width // 12 + 1), np.linspace(0, height - 1, height // 12 + 1)
        x, y = np.meshgrid(gx, gy)
        p = np.stack([(x - (width - 1) / 2) / width, (y - (height - 1) / 2) / width], -1)
        self.v, self.line = self.lens.rays(p), p[:, 0, 1] / self.lens.aspect

    def _maps(self, m):
        n = m.shape[0], m.shape[1]
        sx, sy = (self.w - 1) / (n[1] - 1), (self.h - 1) / (n[0] - 1)
        k = np.array([[1 / sx, 0, 0], [0, 1 / sy, 0]])
        return cv2.warpAffine(m, k, (self.w, self.h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)

    def shot(self, motion, t):
        """one exposure starting its middle line at time t"""
        times = t + self.readout * self.line
        r, pos = motion(times)
        d = np.einsum("yij,yxj->yxi", r, self.v)
        ph, pw = self.pan.shape[:2]
        lon = np.arctan2(d[..., 0], d[..., 2])
        ref = lon[lon.shape[0] // 2, lon.shape[1] // 2]
        lon = ref + (lon - ref + np.pi) % (2 * np.pi) - np.pi
        lat = np.arcsin(np.clip(d[..., 1], -1, 1))
        m = self._maps(np.stack([lon / (2 * np.pi) * pw + pw / 2, lat / np.pi * ph + ph / 2], -1).astype(np.float32))
        img = cv2.remap(self.pan, m[..., 0], m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
        down = self._maps(d[..., 1].astype(np.float32))
        if (down > 0.03).any():
            rows = np.flatnonzero((down > 0.03).any(1))
            full = self._maps(d.astype(np.float32))[rows[0]:]
            z = 1.5 / np.maximum(full[..., 1], 0.03)
            py = self._maps(np.repeat(pos[:, None, :], d.shape[1], 1).astype(np.float32))[rows[0]:]
            g = cv2.remap(self.ground, ((full[..., 0] * z + py[..., 0]) * 260) % 2048, ((full[..., 2] * z + py[..., 2]) * 260) % 2048, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
            far = np.clip((full[..., 1:2] - 0.03) / 0.09, 0, 1)
            b = img[rows[0]:]
            img[rows[0]:] = (b + (g.astype(np.float32) - b) * far).astype(np.uint8)
        return img

    def frame(self, motion, t):
        if not self.exposure:
            return self.shot(motion, t)
        n = 5
        return np.mean([self.shot(motion, t + self.exposure * ((i + 0.5) / n - 0.5)) for i in range(n)], 0).astype(np.uint8)


def clip(path, kind="walk", width=1920, height=1080, fps=30, seconds=6, readout=0.0, crop=1.0, exposure=0.0, seed=0, noise=0, crf=17, sound=True):
    """writes the clip and returns the true camera turn at every frame"""
    cam = Camera(width, height, fps, readout, crop, exposure, seed)
    motion = lambda t: shake(kind, np.atleast_1d(t), seed)
    rng = np.random.default_rng(1)
    a = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (width, height), "-r", str(fps), "-i", "-"]
    if sound:
        a += ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=%g" % seconds]
    a += ["-vf", "scale=out_range=full:out_color_matrix=bt709,format=yuv420p", "-color_range", "pc", "-colorspace", "bt709", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-c:a", "aac", path]
    p = subprocess.Popen(a, stdin=subprocess.PIPE)
    n = int(seconds * fps)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        jobs = []
        for i in range(n):
            jobs.append(ex.submit(cam.frame, motion, i / fps))
            if len(jobs) > 8 or i == n - 1:
                while len(jobs) > (8 if i < n - 1 else 0):
                    f = jobs.pop(0).result()
                    if noise:
                        f = np.clip(f + rng.normal(0, noise, f.shape[:2])[..., None], 0, 255).astype(np.uint8)
                    p.stdin.write(f.tobytes())
    p.stdin.close()
    p.wait()
    return motion(np.arange(n) / fps)[0]


if __name__ == "__main__":
    r = clip(sys.argv[1], *sys.argv[2:3], seconds=2)
    print(r.shape)
