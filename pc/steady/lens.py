"""Lens geometry of the HERO3 Black: pixels <-> directions, and the views the result can be drawn in.

The lens is a fisheye: distance from the centre = f * a * (1 + k * a^2) for a direction `a` radians off axis.
f and k follow from GoPro's published fields of view (16:9 wide 118.2 x 69.5 x 133.6 degrees, 4:3 wide
122.6 x 94.4 x 149.2).  All lengths are in units of the frame width, so the same lens fits every resolution.
"""
import numpy as np

WIDE_16_9, WIDE_4_3 = (0.4526, 0.0668), (0.4376, 0.0594)
FOV = {"wide": 1.0, "medium": 1.283, "narrow": 1.925}


class Lens:
    def __init__(self, width, height, crop=1.0):
        f, self.k = WIDE_4_3 if width / height < 1.5 else WIDE_16_9
        self.f, self.aspect, self.crop = f * crop, height / width, crop

    def _angle(self, r):
        a = r / self.f
        for _ in range(4):
            a = a - (a * (1 + self.k * a * a) - r / self.f) / (1 + 3 * self.k * a * a)
        return a

    def rays(self, p):
        """(..., 2) image positions, centre = 0 -> (..., 3) unit directions"""
        p = np.asarray(p, float)
        r = np.maximum(np.hypot(p[..., 0], p[..., 1]), 1e-9)
        a = self._angle(r)
        s = np.sin(a) / r
        return np.stack([p[..., 0] * s, p[..., 1] * s, np.cos(a)], -1)

    def points(self, v):
        r = np.maximum(np.hypot(v[..., 0], v[..., 1]), 1e-9)
        a = np.arctan2(r, v[..., 2])
        s = self.f * a * (1 + self.k * a * a) / r
        return np.stack([v[..., 0] * s, v[..., 1] * s], -1)


class View:
    """what the finished picture looks like: `rays` turns output positions (-1..1 across, same scale down) into directions"""

    def __init__(self, kind, lens, aspect, fov=None):
        self.kind, self.lens, self.aspect = kind, lens, aspect
        self.reach = min(0.5, 0.5 * lens.aspect / aspect)       # half width of the largest upright crop of the source
        if kind == "linear":
            self.t = np.tan(np.radians(fov / 2)) if fov else self._widest_linear()
        elif kind not in ("wide", "superview"):
            raise ValueError("unknown view: " + kind)

    def _widest_linear(self):
        """largest flat view whose corners still fall inside the source, at most 100 degrees across"""
        lo, hi = 0.2, np.tan(np.radians(50))
        for _ in range(40):
            t = (lo + hi) / 2
            u = np.array([[1, 0], [0, self.aspect], [1, self.aspect]], float) * t
            p = self.lens.points(np.concatenate([u, np.ones((3, 1))], 1))
            ok = (np.abs(p[:, 0]) <= 0.5).all() and (np.abs(p[:, 1]) <= self.lens.aspect / 2).all()
            lo, hi = (t, hi) if ok else (lo, t)
        return lo

    def rays(self, u, zoom=1.0):
        u = np.asarray(u, float) / zoom
        if self.kind == "linear":
            v = np.concatenate([u * self.t, np.ones(u.shape[:-1] + (1,))], -1)
            return v / np.linalg.norm(v, axis=-1, keepdims=True)
        if self.kind == "wide":
            return self.lens.rays(u * self.reach)
        # superview: the whole tall picture, natural in the middle and stretched towards the sides
        x, y = u[..., 0], u[..., 1] / self.aspect
        k = 1 + 0.65 * (self.lens.aspect / self.aspect - 1)
        return self.lens.rays(np.stack([0.5 * (k * x + (1 - k) * x ** 3), 0.5 * self.lens.aspect * y], -1))


def border(aspect, n=24):
    t = np.linspace(-1, 1, n)
    o = np.ones(n)
    return np.concatenate([np.stack(p, -1) for p in ((t, -aspect * o), (t, aspect * o), (-o, aspect * t), (o, aspect * t))])
