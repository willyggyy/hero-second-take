"""the smaller tools: chapters, photo series, night shots from a burst, straight lines in photos"""
import os
import re
import shutil
import tempfile
import cv2
import numpy as np
from . import media, motion, rot
from .lens import Lens, View, FOV
from .render import CELL


def load(path):
    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise media.MediaError("打不開 " + path)
    return img


def save(path, img, quality=95):
    ext = os.path.splitext(path)[1].lower() or ".jpg"
    ok, b = cv2.imencode(ext, img, [cv2.IMWRITE_JPEG_QUALITY, quality] if ext in (".jpg", ".jpeg") else [])
    b.tofile(path)


def chapters(path):
    """GOPR1234.MP4 continues in GP011234.MP4, GP021234.MP4 ... once it reaches 4 GB"""
    d, n = os.path.split(path)
    m = re.fullmatch(r"GOPR(\d{4})\.MP4", n, re.I)
    if not m:
        return [path]
    out = [path]
    for i in range(1, 100):
        p = os.path.join(d, "GP%02d%s.MP4" % (i, m.group(1)))
        if not os.path.exists(p):
            break
        out.append(p)
    return out


def _list(files, seconds=None):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    with f:
        for p in files:
            f.write("file '%s'\n" % os.path.abspath(p).replace("\\", "/").replace("'", "'\\''"))
            if seconds:
                f.write("duration %.8f\n" % seconds)
    return f.name


def join(files, dst):
    """one file from several, without touching the picture"""
    t = _list(files)
    try:
        media.run(["-f", "concat", "-safe", "0", "-i", t, "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-movflags", "+faststart", dst])
    finally:
        os.remove(t)


def photo_video(files, dst, fps=30, width=2880, even_light=True, quality=17):
    """time-lapse photos -> video, brightness steps between photos evened out"""
    h, w = load(files[0]).shape[:2]
    height = int(round(width * h / w / 4)) * 4
    t = _list(files, 1 / fps)
    f = "scale=%d:%d:flags=lanczos:in_range=full:out_range=full:out_color_matrix=bt709" % (width, height) + (",deflicker=mode=pm:size=9" if even_light else "") + ",setparams=range=pc:color_primaries=bt709:color_trc=bt709:colorspace=bt709,format=yuv420p"
    try:
        media.run(["-r", str(fps), "-f", "concat", "-safe", "0", "-i", t, "-vf", f, "-r", str(fps), "-c:v", "libx264", "-crf", str(quality), "-preset", "fast", "-movflags", "+faststart", dst])
    finally:
        os.remove(t)


def _warp(img, lens, view, turn, size, zoom=1.0):
    h, w = img.shape[:2]
    x, y = np.meshgrid((np.arange(-1, -(-size[0] // CELL) + 1) + 0.5) * CELL, (np.arange(-1, -(-size[1] // CELL) + 1) + 0.5) * CELL)
    v = view.rays(np.stack([(x - size[0] / 2) / (size[0] / 2), (y - size[1] / 2) / (size[0] / 2)], -1), zoom) @ turn.T
    p = (lens.points(v) * w + [w / 2 - 0.5, h / 2 - 0.5]).astype(np.float32)
    m = cv2.resize(p, (p.shape[1] * CELL, p.shape[0] * CELL))[CELL:CELL + size[1], CELL:CELL + size[0]]
    return cv2.remap(img, np.ascontiguousarray(m), None, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def straighten(src, dst, fov=None, lens="wide", quality=95):
    """a photo without the fisheye bend"""
    img = load(src)
    h, w = img.shape[:2]
    model = Lens(w, h, FOV.get(lens, lens))
    save(dst, _warp(img, model, View("linear", model, h / w, fov), np.eye(3), (w, h)), quality)


def _small(img):
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (motion.WIDTH, round(motion.WIDTH * g.shape[0] / g.shape[1])), interpolation=cv2.INTER_AREA)
    return cv2.createCLAHE(3.0, (8, 8)).apply(g)


def night(files, dst, lens="wide", brighten=1.0, quality=95, progress=None):
    """one clean photo from a burst: every shot is turned onto the middle one, then averaged where they agree"""
    if len(files) < 2:
        raise media.MediaError("夜景合成至少要兩張連拍")
    mid = len(files) // 2
    base = load(files[mid])
    h, w = base.shape[:2]
    model = Lens(w, h, FOV.get(lens, lens))
    same = View("wide", model, h / w)
    g0 = _small(base)
    pts = motion._features(g0)
    f = base.astype(np.float32)
    soft0 = cv2.GaussianBlur(f, (0, 0), 3)
    fine = np.abs(f - cv2.GaussianBlur(f, (0, 0), 1.2)).mean(2)
    sigma = max(2.0, float(np.median(fine)) * 1.6)
    total, weight, used = f.copy(), np.ones((h, w, 1), np.float32), 1
    for i, name in enumerate(files):
        if progress:
            progress(i / len(files))
        if i == mid:
            continue
        img = load(name)
        if img.shape != base.shape:
            continue
        m = motion._match(g0, _small(img), pts)
        if len(m) < 20:
            continue
        gh, gw = g0.shape
        m = (m - [(gw - 1) / 2, (gh - 1) / 2] * 2) / gw
        a, b = model.rays(m[None, :, :2]), model.rays(m[None, :, 2:])
        ok = np.ones(a.shape[:2], bool)
        r, s, share = motion.fit(a, b, ok, motion._start(a, b, ok, 4e-3, np.random.default_rng(1)))
        if share[0] < 0.25:
            continue
        img = _warp(img, model, same, r[0], (w, h)).astype(np.float32)
        d = np.abs(cv2.GaussianBlur(img, (0, 0), 3) - soft0).max(2, keepdims=True) if img.ndim == 3 else None
        k = np.exp(-(d / (sigma * 1.2 + 2)) ** 2)
        total += img * k
        weight += k
        used += 1
    out = total / weight
    if brighten != 1.0:
        out = 255 * (out / 255) ** (1 / brighten)
    save(dst, np.clip(out + 0.5, 0, 255).astype(np.uint8), quality)
    return used
