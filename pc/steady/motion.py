"""How did the camera turn?  Tracks points through the video and solves the 3D rotation between frames.

Works for a fisheye because positions are turned into directions first.  The sensor is read line by line
(rolling shutter); `readout` seconds pass between the first and the last line and are taken into account.
"""
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.linalg import solveh_banded
from scipy.ndimage import gaussian_filter1d
from . import rot
from .lens import Lens

WIDTH = 960
KEEP = 260


def _features(g):
    """corners spread over the picture"""
    p = cv2.goodFeaturesToTrack(g, 700, 0.006, WIDTH // 48, blockSize=5)
    return p if p is not None else np.zeros((0, 1, 2), np.float32)


def _spread(m, h, w, n):
    """n of the points, taken in turn from every part of the picture: one busy object must not outvote all the rest"""
    m = m[np.random.default_rng(len(m)).permutation(len(m))]
    cell = (m[:, 0] * 12 / w).astype(int) + 12 * (m[:, 1] * 9 / h).astype(int)
    s = np.argsort(cell, kind="stable")
    i = np.arange(len(m))
    turn = np.empty(len(m), int)
    turn[s] = i - np.maximum.accumulate(np.where(np.r_[True, np.diff(cell[s]) > 0], i, 0))
    return m[np.argsort(turn, kind="stable")[:n]]


def _match(a, b, pa):
    if len(pa) < 12:
        return np.zeros((0, 4), np.float32)
    o = dict(winSize=(21, 21), maxLevel=4, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 24, 0.01))
    pb, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, pa, None, **o)
    pc, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, pb, None, **o)
    ok = (s1[:, 0] == 1) & (s2[:, 0] == 1) & (np.linalg.norm(pa - pc, axis=-1)[:, 0] < 0.4)
    m = np.concatenate([pa[ok, 0], pb[ok, 0]], 1)
    h, w = a.shape
    e = 6
    m = m[(m[:, 2] > e) & (m[:, 2] < w - e) & (m[:, 3] > e) & (m[:, 3] < h - e)]
    return m if len(m) <= KEEP else _spread(m, h, w, KEEP)


def track(frames, workers=6, progress=None):
    """list of point pairs, one entry per step from frame i to frame i+1; positions in units of the width, centre 0"""
    out, prev, pend, n = [], None, [], 0
    with ThreadPoolExecutor(workers) as ex:
        for g in frames:
            g = g.copy()
            pts = ex.submit(_features, g)
            if prev is not None:
                pend.append(ex.submit(lambda a, b, p: _match(a, b, p.result()), prev[0], g, prev[1]))
            prev = (g, pts)
            h, w = g.shape
            while len(pend) > workers * 3:
                out.append(pend.pop(0).result())
            n += 1
            if progress and n % 15 == 0:
                progress(n)
        out += [p.result() for p in pend]
    return [((m - [(w - 1) / 2, (h - 1) / 2] * 2) / w).astype(np.float32) for m in out] if out else []


def _pack(steps, rng):
    """same number of points for every step, so that all steps are solved together"""
    p, m = np.zeros((len(steps), KEEP, 4), np.float32), np.zeros((len(steps), KEEP), bool)
    for i, s in enumerate(steps):
        if len(s) > KEEP:
            s = s[rng.permutation(len(s))[:KEEP]]
        if len(s) >= 12:
            p[i, :len(s)], m[i, :len(s)] = s, True
    return p, m


def _peak(e2, h):
    """how closely points gather around an answer, from their squared errors: points spread evenly add nothing.
    Things far away all turn alike; something near spreads out, because each part of it is at its own distance"""
    x, y = np.maximum(1 - e2 / (h * h), 0), np.maximum(1 - e2 / (6.25 * h * h), 0)
    return x * x - y * y / 6.25


def _sharp(e, m, h):
    """do clearly more points lie within h than an even spread over twice that distance would put there?"""
    n, even = (m & (e < h)).sum(1), (m & (e < 2 * h)).sum(1) / 4
    return n - even > 4.5 * np.sqrt(np.maximum(even, 1))


def _start(a, b, m, limit, rng, tries=128):
    """which points turn together: the best of many rotations made from two points each"""
    n, k = m.shape
    c = np.maximum(m.sum(1), 1)[:, None]
    i, j = (rng.random((n, tries)) * c).astype(int), (rng.random((n, tries)) * c).astype(int)
    row = np.arange(n)[:, None]

    def frame(p, q):
        x, z = p + q, np.cross(p, q)
        x = x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)
        far = np.linalg.norm(z, axis=-1, keepdims=True)
        z = z / np.maximum(far, 1e-9)
        return np.stack([x, np.cross(z, x), z], -1), far[..., 0] > 0.15
    fa, ok = frame(a[row, i], a[row, j])
    r = frame(b[row, i], b[row, j])[0] @ np.swapaxes(fa, -1, -2)
    pair = np.einsum("nki,nkj->nijk", b, a).reshape(n, 9, k).astype(np.float32)
    e = np.maximum(2 - 2 * (r.reshape(n, tries, 9).astype(np.float32) @ pair), 0)
    gain = (_peak(e, np.float32(2 * limit)) * m[:, None]).sum(2) - np.where(ok, 0, 1e9)
    best = e[np.arange(n), np.argmax(gain, 1)]
    return (best < limit * limit) & m


def _error(a, b, r):
    return np.sqrt(np.maximum(2 - 2 * np.einsum("nki,nki->nk", b, a @ np.swapaxes(r, 1, 2)), 0))


def fit(a, b, m, start=None, steps=6, most=np.inf):
    """robust rotations b = A a for all steps; with the typical error (rad) and the share of points that agree

    most: largest typical error to believe.  Without it, points on something near that almost fit widen the search
    step by step until nothing fits any more."""
    w = (m if start is None else start).astype(float)
    r = rot.between(a, b, w)
    s = np.full(len(a), 1e-3)
    for _ in range(steps):
        e = _error(a, b, r)
        used = w > 0
        order = np.sort(np.where(used, e, np.inf), 1)
        s = np.maximum(1.5 * order[np.arange(len(a)), np.minimum(used.sum(1) // 2, order.shape[1] - 1)], 1.5e-4)
        s = np.minimum(np.where(np.isfinite(s), s, 1.0), most)
        w = np.maximum(1 - (e / (4 * s[:, None])) ** 2, 0) ** 2 * m
        r = rot.between(a, b, w)
    return r, s, (w > 0).sum(1) / np.maximum(m.sum(1), 1)


GROUPS = 3                                                    # how many things that turn differently are told apart in one picture


def _follow(w, fit, jerk=0.6):
    """one answer per step out of several: the ones that points gather around and that turn on like their neighbours.

    w: (steps, groups, 3) turns; fit: (steps, groups) how well each does, 0 = no answer.  Something near slides about as the
    camera moves; for a few steps it may do better than the room behind it, and jumping to it and back would show."""
    n, g = fit.shape
    s = fit / np.maximum(fit.max(1, keepdims=True), 1e-9)
    back, total = np.zeros((n, g), int), -s[0]
    for i in range(1, n):
        d = np.linalg.norm(w[i][None] - w[i - 1][:, None], axis=2)
        least = d.min()
        c = total[:, None] + jerk * np.minimum((d - least) / (4e-3 + least), 1) + np.where(fit[i] > 0, 0.0, 3.0)
        back[i] = np.argmin(c, 0)
        total = c[back[i], np.arange(g)] - s[i]
    best = np.zeros(n, int)
    best[-1] = np.argmin(total)
    for i in range(n - 1, 0, -1):
        best[i - 1] = back[i, best[i]]
    return best


PER_FRAME, REACH = 4, 3                                       # orientation samples per frame, and how many on each side a frame's lines can touch


def _weights(u):
    """cubic interpolation between the samples -REACH..REACH around a frame; u: time in samples"""
    b = np.clip(np.floor(u), -2, 1).astype(int)
    s = u - b
    return b, np.stack([(-s ** 3 + 2 * s ** 2 - s) / 2, (3 * s ** 3 - 5 * s ** 2 + 2) / 2, (-3 * s ** 3 + 4 * s ** 2 + s) / 2, (s ** 3 - s ** 2) / 2], -1)


class Motion:
    """turn of the camera for every frame of a clip, and during the readout of every frame

    r[i]: camera axes -> world at the middle line of frame i
    local[i]: rotation vectors from there to the samples -REACH..REACH, PER_FRAME samples per frame
    """

    def __init__(self, steps, fps, width, height, crop=None, readout=None, log=None):
        self.fps, self.size = float(fps), (width, height)
        self.rng = np.random.default_rng(1)
        self.p, self.m = _pack(steps, self.rng)
        self.crop, self.readout = crop or 1.0, readout or 0.0
        self.local = None
        a, q = self._solve(4e-3)
        if crop is None or readout is None:
            a, q = self._calibrate(a, q, crop, readout, log)
        for limit in (2.5e-3, 1.2e-3, 1.0e-3):
            self.local = self._bend(a, calm=limit > 1e-3)
            a, q = self._solve(limit)
        self.quality = q
        a = self._bridge(a)
        r = [np.eye(3)]
        for x in a:
            r.append(rot.clean(r[-1] @ x.T))
        self.r = np.array(r)
        self.local = self._bend(a)
        if self.readout:
            self._lines()

    def lens(self, crop=None):
        return Lens(*self.size, crop or self.crop)

    def _bend(self, a, calm=False):
        """first guess of the turning within a frame, from its neighbours"""
        w = rot.log(np.swapaxes(a, 1, 2))
        if calm and len(w) > 4:                               # single wrong steps must not bend their neighbours
            m = np.median([w[:-2], w[1:-1], w[2:]], 0)
            far = np.linalg.norm(w[1:-1] - m, axis=1) > np.linalg.norm(m, axis=1) * 0.8 + 0.3 / self.fps
            w[1:-1][far] = m[far]
        path = np.concatenate([np.zeros((1, 3)), np.cumsum(w, 0)])
        i = np.arange(len(path))
        t = i[:, None] + np.arange(-REACH, REACH + 1) / PER_FRAME
        return CubicSpline(i, path)(np.clip(t, -0.75, len(path) - 0.25)) - path[:, None]

    def during(self, frames, line):
        """turn between the middle of the frame and the moment `line` (-0.5..0.5 of the height) is read"""
        return bend(self.local[frames], line * self.readout * self.fps * PER_FRAME)

    def _pairs(self, k, lens):
        m = self.p[k].astype(float)
        a, b = lens.rays(m[..., :2]), lens.rays(m[..., 2:])
        if self.readout and self.local is not None:
            a = rot.turn(self.during(k, m[..., 1] / lens.aspect), a)
            b = rot.turn(self.during(k + 1, m[..., 3] / lens.aspect), b)
        return a, b

    def _solve(self, limit):
        lens, narrow, parts = self.lens(), 0.6 * limit, []
        for i in range(0, len(self.p), 200):
            k = np.arange(i, min(i + 200, len(self.p)))
            a, b = self._pairs(k, lens)
            m = self.m[k]
            many = np.maximum(m.sum(1), 1)
            r, good, share, width = np.tile(np.eye(3), (len(k), GROUPS, 1, 1)), *np.zeros((2, len(k), GROUPS)), np.full((len(k), GROUPS), narrow)
            left, on = m.copy(), np.arange(len(k))
            for g in range(GROUPS):                           # later groups: what the ones before leave over, if that is much
                near = _start(a[on], b[on], left[on], max(limit / self.crop, 6e-4), self.rng)
                x, _, n = fit(a[on], b[on], m[on], near, most=narrow)
                e, j = _error(a[on], b[on], x), np.arange(len(on))
                for wide in (2, 4):                           # fast turns blur the picture: nothing gathers closely, so look wider
                    j = j[~_sharp(e[j], m[on[j]], narrow * wide)]
                    if not len(j):
                        break
                    c = on[j]
                    x[j], _, n[j] = fit(a[c], b[c], m[c], near[j], most=narrow * wide)
                    e[j], width[c, g] = _error(a[c], b[c], x[j]), narrow * wide
                ok = (many[on] >= 12) & (near.sum(1) >= (6 if g == 0 else 10))
                r[on[ok], g] = x[ok]
                good[on, g] = np.maximum((_peak(e * e, 2 * narrow / self.crop) * m[on]).sum(1), 1) / many[on] * ok
                share[on, g] = n * ok
                left[on] &= e > 2 * limit
                on = on[left[on].sum(1) > 0.25 * many[on]]
                if not len(on):
                    break
            parts.append((r, good, share, width))
        r, good, share, width = (np.concatenate(x) for x in zip(*parts))
        i, best = np.arange(len(r)), _follow(rot.log(r), good)
        self.width = width[i, best]
        return r[i, best], share[i, best]

    def _calibrate(self, a, q, crop, readout, log):
        """picks the field of view and the readout time under which the whole picture turns as one"""
        size = np.linalg.norm(rot.log(a), axis=1) * (q > 0.3)
        size[:1] = size[-1:] = 0
        pick = np.argsort(-size)[:max(8, min(60, len(size) // 3))]
        pick = pick[size[pick] > np.radians(0.25)]
        self.certain = len(pick) >= 8
        if not self.certain:
            return a, q
        first = self.crop

        def cost(c, t):
            self.local, self.readout = self._bend(rot.exp(rot.log(a) * (first / c)), True), t
            x, y = self._pairs(pick, self.lens(c))
            near = _start(x, y, self.m[pick], 4e-3 / c, np.random.default_rng(2))
            e = np.sort(fit(x, y, self.m[pick], near, 5)[1] * c)
            return float(np.mean(e[:max(4, int(len(e) * 0.8))]))
        crops = [crop] if crop else [1.0, 1.13, 1.283, 1.5, 1.72, 1.925, 2.2]
        times = [readout] if readout is not None else [x * min(1 / self.fps, 1 / 24) for x in (0, 0.25, 0.5, 0.75, 1.0)]
        best = min((cost(c, t), c, t) for c in crops for t in times)
        dc, dt = 0.12, times[1] - times[0] if len(times) > 1 else 0
        for _ in range(4):
            dc, dt = dc / 2, dt / 2
            c0, t0 = best[1], best[2]
            tries = [(c, t) for c in ({c0 * (1 - dc), c0, c0 * (1 + dc)} if crop is None else {c0}) for t in ({max(0, t0 - dt), t0, t0 + dt} if readout is None else {t0}) if (c, t) != (c0, t0)]
            best = min([best] + [(cost(c, t), c, t) for c, t in tries])
        still = cost(best[1], 0.0)
        self.crop, self.readout = best[1], best[2] if best[0] < 0.97 * still else 0.0
        self.local = None
        if log:
            log("field of view x%.2f, readout %.1f ms, error %.4f (%.4f without rolling shutter)" % (self.crop, self.readout * 1000, best[0] * 1000, still * 1000))
        return self._solve(4e-3)

    def _bridge(self, a):
        """steps without a usable answer (flash, black frame, water on the lens) keep turning like their neighbours"""
        bad = self.quality <= 0
        if bad.any() and not bad.all():
            w, t = rot.log(a), np.arange(len(bad))
            for i in range(3):
                w[bad, i] = np.interp(t[bad], t[~bad], w[~bad, i])
            a = rot.exp(w)
        return a

    def _gaps(self, k, lens):
        """for the steps k: directions, what the current solution leaves unexplained, weights"""
        a, b = self._pairs(k, lens)
        a = a @ np.swapaxes(np.swapaxes(self.r[k + 1], 1, 2) @ self.r[k], 1, 2)
        gap = b - a
        e = np.linalg.norm(gap, axis=2)
        ok = self.m[k] & (e < 4e-3 / self.crop)
        s = np.clip(1.5 * np.nan_to_num(_median(e, ok), nan=1e-3), 2e-4, self.width[k])[:, None]
        w = np.maximum(1 - (e / (4 * s)) ** 2, 0) ** 2 * ok * (self.quality[k] > 0)[:, None]
        return a, gap, w, self.p[k, :, 1].astype(float) / lens.aspect, self.p[k, :, 3].astype(float) / lens.aspect

    def _drift(self, lens, chunks, bands=8):
        """near ground slides through the picture as the camera moves on.  Unlike vibration this changes slowly,
        so what each height of the picture does on average over about a second is not a turn of the camera"""
        n = len(self.p)
        info, pull = np.zeros((n, bands, 3, 3)), np.zeros((n, bands, 3))
        for k in chunks:
            a, gap, w, _, y = self._gaps(k, lens)
            m = (np.eye(3) - a[..., None] * a[..., None, :]) * w[..., None, None]
            g = np.cross(a, gap) * w[..., None]
            b = np.clip(((y + 0.5) * bands).astype(int), 0, bands - 1)
            for c in range(bands):
                on = (b == c)[..., None]
                info[k, c], pull[k, c] = (m * on[..., None]).sum(1), (g * on).sum(1)
        t = max(2.0, 0.35 * self.fps)
        info, pull = gaussian_filter1d(info, t, 0) + 2.0 * np.eye(3), gaussian_filter1d(pull, t, 0)
        return np.linalg.solve(info, pull[..., None])[..., 0]

    def _lines(self, rounds=3, stiff=3.0):
        """every line is read at its own moment, so the points also tell how the camera turned within a frame:
        one least-squares problem over the whole clip for PER_FRAME orientations per frame"""
        n, lens, bands = len(self.r), self.lens(), 8
        near = np.clip(np.round((np.arange((n - 1) * PER_FRAME + 2 * REACH + 1) - REACH) / PER_FRAME).astype(int), 0, n - 1)
        at = np.arange(len(near)) - near * PER_FRAME          # 0 = the first sample that the nearest frame touches
        q = self.r[near] @ rot.exp(self.local[near, np.clip(at, 0, 2 * REACH)])
        own = np.arange(n)[:, None] * PER_FRAME + np.arange(2 * REACH + 1)
        wide = 2 * REACH + 1 + PER_FRAME                      # samples touched by one step
        size, scale = 3 * wide, self.readout * self.fps * PER_FRAME
        chunks = [np.arange(i, min(i + 150, n - 1)) for i in range(0, n - 1, 150)]
        for _ in range(rounds):
            slide = self._drift(lens, chunks, bands)
            band, rhs = np.zeros((size, 3 * len(q))), np.zeros((len(q), 3))
            for k in chunks:
                a, gap, w, y0, y1 = self._gaps(k, lens)
                h = np.clip((y1 + 0.5) * bands - 0.5, 0, bands - 1.001)
                g, f = h.astype(int), (h % 1)[..., None]
                sl = slide[k]
                gap = gap - np.cross(np.take_along_axis(sl, g[..., None], 1) * (1 - f) + np.take_along_axis(sl, g[..., None] + 1, 1) * f, a)
                d = np.zeros(gap.shape[:2] + (wide,))
                for col, y, sign in ((0, y0, 1), (PER_FRAME, y1, -1)):
                    g, f = _weights(y * scale)
                    for j in range(4):
                        x = (g + REACH - 1 + j + col)[..., None]
                        np.put_along_axis(d, x, np.take_along_axis(d, x, 2) + sign * f[..., j:j + 1], 2)
                info = (np.eye(3) - a[..., None] * a[..., None, :]) * w[..., None, None]
                h = np.swapaxes((d[..., None] * d[..., None, :]).reshape(len(k), -1, wide * wide), 1, 2) @ info.reshape(len(k), -1, 9)
                h = h.reshape(len(k), wide, wide, 3, 3).transpose(0, 1, 3, 2, 4).reshape(len(k), size, size)
                v = np.swapaxes(d, 1, 2) @ (np.cross(a, gap) * w[..., None])
                for c in range(wide):
                    rhs[k * PER_FRAME + c] += v[:, c]
                for c in range(size):
                    for r in range(c, size):
                        band[r - c, 3 * PER_FRAME * k + c] += h[:, r, c]
            for i, x in enumerate((1.0, -2.0, 1.0)):
                for j in range(i + 1):
                    band[3 * (i - j), 3 * j:band.shape[1] - 6 + 3 * j] += stiff * x * (1.0, -2.0, 1.0)[j]
            band[0] += 1e-3
            x = solveh_banded(band, rhs.ravel(), lower=True).reshape(-1, 3)
            q = rot.clean(q @ rot.exp(x))
            self.r = q[own[:, REACH]]
            self.local = rot.log(np.swapaxes(self.r, 1, 2)[:, None] @ q[own])

    def pick(self, frames, fps):
        """the same camera motion seen only at some frames, e.g. for a sped-up clip"""
        return Picked(self.r[frames], self.local[frames], self.readout * self.fps * PER_FRAME, self.readout, self.lens(), fps)


class Picked:
    def __init__(self, r, local, scale, readout, lens, fps):
        self.r, self.local, self.readout, self.fps, self.lens = r, local, readout, float(fps), lambda: lens
        self.during = lambda frames, line: bend(local[frames], line * scale)


def bend(local, u):
    """local: (..., 7, 3) with u: (..., k), or (7, 3) with any u"""
    g, f = _weights(u)
    if local.ndim == 2:
        return sum(local[g + REACH - 1 + j] * f[..., j:j + 1] for j in range(4))
    return sum(np.take_along_axis(local, (g + REACH - 1 + j)[..., None], 1) * f[..., j:j + 1] for j in range(4))


def _median(e, ok):
    o = np.sort(np.where(ok, e, np.inf), 1)
    v = o[np.arange(len(e)), np.minimum(ok.sum(1) // 2, e.shape[1] - 1)]
    return np.where(np.isfinite(v), v, np.nan)
