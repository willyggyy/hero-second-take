"""noise reduction by merging: neighbouring frames are drawn from the same viewpoint and averaged where they agree"""
import cv2
import numpy as np

LEVELS = {"light": (1, False, 0.35), "medium": (2, True, 0.55), "strong": (3, True, 0.8)}      # neighbours each side, follow movement, smoothing where nothing agrees


def w0(e, sigma):
    """1 where two frames differ by no more than their noise, 0 where they show different things"""
    return np.clip((3.0 * sigma - e) * (1 / (1.4 * sigma)), 0, 1)


class Merger:
    """wraps a Painter; is called with the frames around frame i"""

    def __init__(self, painter, level):
        self.p, (self.reach, self.follow, self.smooth) = painter, LEVELS[level]
        self.r = painter.m.r
        h, w = painter.h, painter.w
        self.half = (w // 2, h // 2)
        self.spot = np.stack(np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32)), -1)

    def windows(self, frames):
        """i, [(index, y, uv), ...] with the wanted frame first"""
        keep, i, last = {}, 0, -1
        frames = enumerate(frames)
        done = False
        while True:
            while not done and last < i + self.reach:
                n = next(frames, None)
                if n is None:
                    done = True
                else:
                    last = n[0]
                    keep[last] = n[1]
            if i > last:
                return
            yield i, [(j,) + keep[j] for j in [i] + [j for j in range(i - self.reach, i + self.reach + 1) if j != i and j in keep]]
            keep.pop(i - self.reach, None)
            i += 1

    def _flow(self, a, b):
        f = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_ULTRAFAST)
        f.setUseSpatialPropagation(True)
        return f.calc(a, b, None)

    def __call__(self, i, group):
        p, n = self.p, len(self.r)
        i = min(i, n - 1)
        y0, uv0 = p.draw(i, group[0][1], group[0][2])
        small0 = cv2.resize(y0, self.half, interpolation=cv2.INTER_AREA)
        ya, uva = y0.astype(np.float32), uv0.astype(np.float32)
        wa, wb = np.ones(y0.shape, np.float32), np.ones(uv0.shape[:2], np.float32)
        sigma = None
        for j, y, uv in group[1:]:
            if j >= n:
                continue
            c = self.r[j].T @ self.r[i] @ p.c[i]
            m = p.map(j, 1, y, c, p.zoom[i])
            if self.follow:
                tiny = cv2.remap(y, cv2.resize(m, self.half, interpolation=cv2.INTER_AREA), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
                f = self._flow(cv2.GaussianBlur(small0, (0, 0), 1.0), cv2.GaussianBlur(tiny, (0, 0), 1.0))
                f = cv2.resize(cv2.blur(f, (9, 9)), (p.w, p.h), interpolation=cv2.INTER_LINEAR) * 2
                m = cv2.remap(m, self.spot + f, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            yj = cv2.remap(y, m, None, p.how, borderMode=cv2.BORDER_REPLICATE)
            hm = cv2.resize(m, self.half, interpolation=cv2.INTER_AREA)
            uvj = cv2.remap(uv, (hm + 0.5) / 2 - 0.5, None, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            d = cv2.resize(yj, self.half, interpolation=cv2.INTER_NEAREST).astype(np.float32) - cv2.resize(y0, self.half, interpolation=cv2.INTER_NEAREST)
            e = cv2.blur(d * d, (7, 7)) + 6 * cv2.blur(d, (7, 7)) ** 2
            if sigma is None:                                 # noise = how much the calmest parts still differ
                sigma = max(0.6, float(np.percentile(e[::6, ::6], 15)) / 1.05)
                same = w0(e, sigma)[::3, ::3] > 0.5
                t = np.abs(uvj[::3, ::3].astype(np.float32) - uv0[::3, ::3])[same]
                tint = max(0.4, float(np.median(t)) / 0.95) if t.size else 0.4
            w = w0(e, sigma)
            wf = cv2.resize(w, (p.w, p.h), interpolation=cv2.INTER_LINEAR)
            ya += yj * wf
            wa += wf
            uva += uvj * w[..., None]
            wb += w
        ya /= wa
        uva /= wb[..., None]
        if self.smooth and sigma:
            s = np.sqrt(sigma / 2)
            most = len(group)
            left = np.clip((most - wa) / max(most - 1, 1), 0, 1) * self.smooth
            soft = cv2.bilateralFilter(ya, 5, 2.6 * s, 1.6)
            ya += (soft - ya) * left
            # colour: neighbours count only while both the colour and the brightness stay within the noise
            guide = (cv2.resize(ya, self.half, interpolation=cv2.INTER_AREA) * (0.5 * tint / s)).astype(np.float32)
            soft = cv2.bilateralFilter(cv2.merge([uva[..., 0], uva[..., 1], guide]), 5, 2.4 * tint, 1.6)[..., :2]
            uva = uva + (soft - uva) * (np.clip((most - wb) / max(most - 1, 1), 0, 1) * self.smooth)[..., None]
        return np.clip(ya + 0.5, 0, 255).astype(np.uint8), np.clip(uva + 0.5, 0, 255).astype(np.uint8)
