"""one finished video from one GoPro clip"""
import os
from fractions import Fraction
import numpy as np
from . import media, merge, motion, path, render
from .lens import View, FOV

STRENGTH = {"light": (0.5, 0.06, 0.15), "standard": (1.0, 0.10, 0.25), "boost": (2.2, 0.20, 0.34)}
DENOISE = ("off",) + tuple(merge.LEVELS)
SHARPEN = {"off": "", "light": "cas=0.35", "medium": "cas=0.6", "strong": "cas=0.85"}
ASPECT = {"16:9": 9 / 16, "4:3": 3 / 4, "9:16": 16 / 9, "1:1": 1.0}


def output_size(info, aspect, height=None):
    w = info.width if aspect <= 1 else info.width * 9 // 16
    if height:
        w = height / aspect
    w = int(round(w / 4)) * 4
    return w, int(round(w * aspect / 4)) * 4


def analyse(info, start=0, length=0, crop=None, readout=None, progress=None, log=None):
    h = 2 * round(motion.WIDTH * info.height / info.width / 2)
    n = max(1, round(length * info.fps) if length else info.frames)
    steps = motion.track(media.read(info, "gray", motion.WIDTH, h, start, length), progress=lambda i: progress and progress(min(1, i / n)))
    if len(steps) < 4:
        raise media.MediaError("影片太短了")
    return motion.Motion(steps, info.fps, info.width, info.height, crop, readout, log)


def make(src, dst, view="wide", strength="standard", aspect="16:9", height=None, fov=None, lens=None, readout=None, speed=1, slow=1,
         denoise="off", sharpen="light", quality=17, preset="veryfast", resample="normal", encoder="libx264", start=0, length=0,
         crop=None, most=None, level=False, progress=None, log=None):
    say = progress or (lambda f, what: None)
    info = media.Info(src)
    turn = analyse(info, start, length, FOV.get(lens, lens), readout, lambda f: say(0.35 * f, "analysing"), log)
    s, c0, c1 = STRENGTH[strength] if isinstance(strength, str) else (strength, 0.10, 0.25)
    fps = info.fps
    if speed > 1:
        turn = turn.pick(np.arange(0, len(turn.r), speed), fps)
        s, sound = s * 1.5, False
    else:
        sound = slow == 1
    look = View(view, turn.lens(), ASPECT[aspect], fov)
    c, zoom, facts = path.plan(turn, look, s, c0 if crop is None else crop, c1 if most is None else most, level)
    if log:
        log("path: zoom %.2f-%.2f, picture always filled: %s" % (*facts["zoom"], "yes" if facts["held"] == 1 else "no"))
    w, h = output_size(info, ASPECT[aspect], height)
    paint = render.Painter(turn, look, c, zoom, w, h, resample)
    if denoise != "off":
        paint = merge.Merger(paint, denoise)
    extra = [SHARPEN[sharpen]]
    rate = fps
    if slow > 1:
        extra.append("setpts=%d*PTS,minterpolate=fps=%s:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1" % (slow, fps))
    out = media.Writer(dst, w, h, rate, info, ",".join(x for x in extra if x), quality, preset, start, length, sound, encoder)
    done = False
    try:
        for i, (y, uv) in enumerate(render.ordered(paint, paint.windows(media.read(info, "nv12", start=start, length=length, every=speed)))):
            if i >= len(turn.r):
                break
            out.write(y, uv)
            if i % 10 == 0:
                say(0.35 + 0.65 * i / len(turn.r), "writing")
        done = True
    finally:
        out.close(done)
    say(1.0, "done")
    return {"file": dst, "size": (w, h), "fps": float(Fraction(rate)), "frames": len(turn.r), "field_of_view": getattr(turn, "crop", None), "readout": turn.readout, **facts}
