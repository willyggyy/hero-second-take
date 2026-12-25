"""draws the finished frames: one single resampling step, on the video's own brightness and colour planes"""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from . import rot

CELL = 16
HOW = {"fast": cv2.INTER_LINEAR, "normal": cv2.INTER_CUBIC, "best": cv2.INTER_LANCZOS4}


class Painter:
    def __init__(self, motion, view, c, zoom, out_w, out_h, resample="normal"):
        self.m, self.view, self.c, self.zoom = motion, view, c, zoom
        self.lens = motion.lens()
        self.w, self.h, self.how = out_w, out_h, HOW[resample]
        self.nodes = {k: self._nodes(out_w // k, out_h // k) for k in (1, 2)}

    def _nodes(self, w, h):
        """output positions at the centres of CELL-sized squares, one square more on every side"""
        x, y = np.arange(-1, -(-w // CELL) + 1), np.arange(-1, -(-h // CELL) + 1)
        x, y = np.meshgrid((x + 0.5) * CELL, (y + 0.5) * CELL)
        return np.stack([(x - w / 2) / (w / 2), (y - h / 2) / (w / 2)], -1)

    def map(self, i, k, plane, c, zoom):
        """where every output pixel comes from in `plane` of source frame i; k = 2 for the colour plane"""
        h, w = plane.shape[:2]
        v = self.view.rays(self.nodes[k], zoom) @ c.T
        p = self.lens.points(v)
        if self.m.readout:
            for _ in range(2):
                p = self.lens.points(rot.turn(-self.m.during(i, p[..., 1] / self.lens.aspect), v))
        p = (p * w + [w / 2 - 0.5, h / 2 - 0.5]).astype(np.float32)
        full = cv2.resize(p, (p.shape[1] * CELL, p.shape[0] * CELL), interpolation=cv2.INTER_LINEAR)
        return np.ascontiguousarray(full[CELL:CELL + self.h // k, CELL:CELL + self.w // k])

    def draw(self, i, y, uv):
        i = min(i, len(self.c) - 1)
        c, z = self.c[i], self.zoom[i]
        return (cv2.remap(y, self.map(i, 1, y, c, z), None, self.how, borderMode=cv2.BORDER_REPLICATE),
                cv2.remap(uv, self.map(i, 2, uv, c, z), None, cv2.INTER_LINEAR if self.how == cv2.INTER_LINEAR else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))

    def windows(self, frames):
        for i, f in enumerate(frames):
            yield i, f

    def __call__(self, i, group):
        return self.draw(i, *group)


def ordered(fn, items, workers=3, ahead=8):
    """runs fn on several frames at once and hands the results back in order"""
    q = deque()
    with ThreadPoolExecutor(workers) as ex:
        for it in items:
            q.append(ex.submit(fn, *it))
            if len(q) > ahead:
                yield q.popleft().result()
        while q:
            yield q.popleft().result()
