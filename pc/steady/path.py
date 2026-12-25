"""Chooses the smooth path the finished video follows, and how far to zoom in so that no edge ever shows.

The path is the smoothest one that stays within what the picture can give: a quadratic problem with limits,
solved exactly in a few banded steps, so even long clips take seconds.
"""
import numpy as np
from scipy.linalg import solveh_banded
from scipy.ndimage import gaussian_filter1d, maximum_filter1d, minimum_filter1d
from . import rot
from .lens import border


def _smoothest(target, room, fps, seconds):
    """path p minimising change of speed, pulled weakly to `target`, never further from it than `room`

    An interior point method, so the answer is exact.  One that is only nearly there bounces off its limits, and
    in big swings that shows more than the shake itself."""
    n = len(target)
    if n < 5:
        return np.repeat(target.mean(0, keepdims=True), n, 0)
    w = (fps * seconds / (2 * np.pi)) ** 4                    # moves slower than `seconds` are followed, faster ones ironed out
    d2 = np.array([1.0, -2.0, 1.0])
    band = np.zeros((3, n))
    for i, a in enumerate(d2):
        for j in range(i + 1):
            band[2 - (i - j), i:n - 2 + i] += w * a * d2[j]
    band[2] += 1.0

    def stiff(x):
        y, z = np.diff(x, 2), np.zeros(n)
        for i, a in enumerate(d2):
            z[i:n - 2 + i] += w * a * y
        return z

    def longest(v, dv):                                       # step after which v is still above zero
        return min(1.0, 0.995 * float(np.min(np.where(dv < 0, -v / np.where(dv < 0, dv, 1.0), np.inf))))
    out = np.empty_like(target)
    for ax in range(target.shape[1]):
        u, pull = room[:, ax], stiff(target[:, ax] - target[:, ax].mean())
        size = 1 + np.abs(pull).max()
        d, up, low = np.zeros(n), np.full(n, 0.1 * np.abs(pull).mean() + 1e-6), np.full(n, 0.1 * np.abs(pull).mean() + 1e-6)
        for _ in range(60):
            above, below = u - d, u + d
            mu = (up @ above + low @ below) / (2 * n)
            r = d + stiff(d) + pull + up - low
            if mu < 1e-9 * size * u.mean() and np.abs(r).max() < 1e-7 * size:
                break
            mu *= 0.1
            h = band.copy()
            h[2] += up / above + low / below
            q = solveh_banded(h, up - low - mu / above + mu / below - r)
            du, dl = (mu + up * q) / above - up, (mu - low * q) / below - low
            a, b = min(longest(above, -q), longest(below, q)), min(longest(up, du), longest(low, dl))
            d, up, low = d + a * q, up + b * du, low + b * dl
        out[:, ax] = target[:, ax] + d
    return out


def follow(r, fps, room, seconds):
    """smooth path for the camera turns r; `room` (n, 3): how far it may deviate per axis (rad)"""
    s = r
    for _ in range(3):
        step = rot.log(np.swapaxes(s[:-1], 1, 2) @ s[1:])
        phi = np.concatenate([np.zeros((1, 3)), np.cumsum(step, 0)])
        off = rot.log(np.swapaxes(s, 1, 2) @ r)
        s = rot.clean(s @ rot.exp(_smoothest(phi + off, room, fps, seconds) - phi))
    return s


class Framing:
    """how much of the source a view needs once it is turned by c (view -> source camera)"""

    def __init__(self, lens, view, sway=0.0):
        self.lens, self.view, self.edge = lens, view, border(view.aspect, 14)
        self.sway = sway                                      # how far lines are shifted by the readout, share of the width

    def _outside(self, c, zoom, sway=None):
        """> 0 where the border leaves the source; one value per frame"""
        n = len(c)
        v = self.view.rays(np.broadcast_to(self.edge, (n,) + self.edge.shape), np.asarray(zoom, float).reshape(-1, 1, 1))
        p = self.lens.points(np.einsum("nij,nkj->nki", c, v))
        slack = self.sway if sway is None else sway
        return np.maximum(np.abs(p[..., 0]).max(1) - 0.5, np.abs(p[..., 1]).max(1) - self.lens.aspect / 2) + slack - 1e-4

    def zoom_needed(self, c, most=4.0):
        lo, hi = np.full(len(c), 1.0), np.full(len(c), most)
        ok = self._outside(c, lo) <= 0
        for _ in range(16):
            mid = (lo + hi) / 2
            inside = self._outside(c, mid) <= 0
            hi, lo = np.where(inside, mid, hi), np.where(inside, lo, mid)
        return np.where(ok, 1.0, hi)

    def room(self, zoom):
        """largest turn about each axis alone that still fits at this zoom"""
        out = []
        for ax in range(3):
            lo, hi = 0.0, 1.0
            for _ in range(18):
                a = (lo + hi) / 2
                w = np.zeros((2, 3))
                w[:, ax] = a, -a
                fits = (self._outside(rot.exp(w), np.full(2, zoom), 0.0) <= 0).all()
                lo, hi = (a, hi) if fits else (lo, a)
            out.append(lo)
        return np.array(out)


def upright(r, fps):
    """roll that would put the horizon level: over half a minute the camera's `down` averages to the real one"""
    down = gaussian_filter1d(r[:, :, 1], max(1.0, fps * 8), 0, mode="nearest", truncate=3.0)
    d = np.einsum("nji,nj->ni", r, down)
    return np.arctan2(-d[:, 0], d[:, 1]) * np.clip(np.hypot(d[:, 0], d[:, 1]) * 3 - 0.5, 0, 1)


def _level(r, s, fps, room):
    held = rot.log(np.swapaxes(r, 1, 2) @ s)[:, 2]
    want = np.clip(upright(s, fps) + held, -room, room) - held
    z = np.zeros((len(s), 3))
    z[:, 2] = gaussian_filter1d(want, fps * 0.25, mode="nearest")
    return s @ rot.exp(z)


def plan(motion, view, strength=1.0, crop=0.10, most=0.25, level=False):
    """-> (c, zoom, info): turn from the finished view to the source camera and zoom, per frame

    crop: share of the picture given up in calm scenes; most: the share allowed when it gets rough.
    level: also keep the horizon straight, as far as the picture allows.
    """
    lens, fps, r = motion.lens(), motion.fps, motion.r
    sway = np.linalg.norm(motion.during(np.arange(len(r)), np.array([[-0.5, 0.5]]).repeat(len(r), 0)), axis=2).max(1) * lens.f if motion.readout else 0.0
    fr = Framing(lens, view, sway)
    zmin, zmax = 1 / (1 - crop), 1 / (1 - max(most, crop))
    room = np.repeat(fr.room(zmax)[None], len(r), 0)
    base = room * 0.92
    seconds = 2.6 * strength
    s = r
    for _ in range(5):
        s = follow(r, fps, base, seconds)
        if level:
            s = _level(r, s, fps, base[:, 2])
        c = np.swapaxes(r, 1, 2) @ s
        over = fr._outside(c, np.full(len(r), zmax)) > 0
        if not over.any():
            break
        shrink = np.where(over, 0.78, 1.0)
        shrink = minimum_filter1d(shrink, max(3, int(fps * 0.5) | 1))
        base = base * gaussian_filter1d(shrink, fps * 0.2)[:, None]
    c = np.swapaxes(r, 1, 2) @ s
    left = fr._outside(c, np.full(len(r), zmax)) > 0
    if left.any():                                            # the very last resort: follow the shake exactly as far as needed
        w = rot.log(c)
        lo, hi = np.zeros(len(r)), np.ones(len(r))
        for _ in range(14):
            m = (lo + hi) / 2
            ok = fr._outside(rot.exp(w * m[:, None]), np.full(len(r), zmax)) <= 0
            lo, hi = np.where(ok, m, lo), np.where(ok, hi, m)
        k = minimum_filter1d(np.where(left, lo, 1.0), max(3, int(fps * 0.4) | 1))
        k = np.minimum(gaussian_filter1d(k, fps * 0.12), np.where(left, lo, 1.0))
        c = rot.exp(w * k[:, None])
    need = np.maximum(fr.zoom_needed(c), zmin)
    n = max(3, int(fps * 3) | 1)
    zoom = np.maximum(gaussian_filter1d(maximum_filter1d(need, n), fps * 0.75, truncate=2.0), need)
    return c, zoom, {"held": float((fr._outside(c, zoom) <= 1e-4).mean()), "zoom": (float(zoom.min()), float(zoom.max())), "limited": float(left.mean())}
