"""ffmpeg in and out"""
import json
import os
import subprocess
from fractions import Fraction
import numpy as np

QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}


class MediaError(Exception):
    pass


class Info:
    def __init__(self, path):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path], capture_output=True, **QUIET)
        if r.returncode:
            raise MediaError("打不開 %s，檔案可能沒有錄完整，或不是影片" % path)
        d = json.loads(r.stdout.decode("utf-8", "replace"))
        v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
        if not v:
            raise MediaError("裡面沒有影像：" + path)
        self.path, self.width, self.height = path, v["width"], v["height"]
        rate = v.get("avg_frame_rate", "0/0")
        self.fps = Fraction(rate if not rate.startswith("0/") and not rate.endswith("/0") else v["r_frame_rate"])
        self.duration = float(v.get("duration") or d["format"].get("duration") or 0)
        self.frames = int(v.get("nb_frames") or round(self.duration * self.fps))
        self.bitrate = int(v.get("bit_rate") or d["format"].get("bit_rate") or 0)
        self.audio = any(s["codec_type"] == "audio" for s in d["streams"])
        self.full_range = v.get("color_range") == "pc" or v.get("pix_fmt", "").startswith("yuvj")
        self.created = d["format"].get("tags", {}).get("creation_time")


def _source(info, start, length):
    a = ["ffmpeg", "-v", "error", "-nostdin"]
    if start:
        a += ["-ss", "%.6f" % start]
    a += ["-i", info.path]
    if length:
        a += ["-t", "%.6f" % length]
    return a


def read(info, pix_fmt, width=None, height=None, start=0, length=0, every=1):
    """yields frames as arrays: 'gray' -> (h, w); 'nv12' -> (y plane, uv plane)"""
    w, h = width or info.width, height or info.height
    r = "full" if info.full_range else "limited"
    f = "scale=%d:%d:flags=area:in_range=%s:out_range=%s,format=%s" % (w, h, r, r, pix_fmt)
    if every > 1:
        f = "select='not(mod(n\\,%d))'," % every + f
    p = subprocess.Popen(_source(info, start, length) + ["-map", "0:v:0", "-vf", f, "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, **QUIET)
    n = w * h * (3 if pix_fmt == "nv12" else 2) // 2
    try:
        while True:
            b = bytearray(n)
            m, got = memoryview(b), 0
            while got < n:
                k = p.stdout.readinto(m[got:])
                if not k:
                    break
                got += k
            if got < n:
                if got:
                    raise MediaError("影片檔最後不完整")
                break
            a = np.frombuffer(b, np.uint8)
            yield a.reshape(h, w) if pix_fmt == "gray" else (a[:w * h].reshape(h, w), a[w * h:].reshape(h // 2, w // 2, 2))
    finally:
        p.stdout.close()
        p.kill() if p.poll() is None else None
        p.wait()
        p.stderr.close()


class Writer:
    """raw nv12 frames in, finished file out; sound comes straight from the original"""

    def __init__(self, path, width, height, fps, info, filters="", quality=17, preset="medium", start=0, length=0, sound=True, encoder="libx264"):
        r = "pc" if info.full_range else "tv"
        a = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "nv12", "-s", "%dx%d" % (width, height), "-r", str(fps), "-color_range", r, "-i", "-"]
        sound = sound and info.audio
        if sound:
            a += _source(info, start, length)[4:]
        chain = [x for x in (filters, "setparams=range=%s:color_primaries=bt709:color_trc=bt709:colorspace=bt709" % r, "format=yuv420p") if x]
        a += ["-map", "0:v"] + (["-map", "1:a:0", "-c:a", "copy"] if sound else []) + ["-vf", ",".join(chain)]
        if encoder == "libx264":
            a += ["-c:v", "libx264", "-preset", preset, "-crf", str(quality)]
        else:
            a += ["-c:v", encoder, "-b:v", "0", "-cq" if "nvenc" in encoder else "-global_quality", str(quality + 4)]
        if info.created:
            a += ["-metadata", "creation_time=" + info.created]
        self.tmp = path + ".part.mp4"
        self.path = path
        self.p = subprocess.Popen(a + ["-movflags", "+faststart", self.tmp], stdin=subprocess.PIPE, stderr=subprocess.PIPE, **QUIET)

    def write(self, y, uv):
        try:
            self.p.stdin.write(y.tobytes() if not y.flags.c_contiguous else memoryview(y).cast("B"))
            self.p.stdin.write(uv.tobytes() if not uv.flags.c_contiguous else memoryview(uv).cast("B"))
        except (BrokenPipeError, OSError):
            raise MediaError(self.p.stderr.read().decode("utf-8", "replace").strip() or "ffmpeg 停掉了")

    def close(self, keep=True):
        err = b""
        try:
            self.p.stdin.close()
            err = self.p.stderr.read()
        except OSError:
            pass
        code = self.p.wait()
        self.p.stderr.close()
        if keep and code == 0:
            os.replace(self.tmp, self.path)
        elif os.path.exists(self.tmp):
            os.remove(self.tmp)
        if keep and code:
            raise MediaError(err.decode("utf-8", "replace").strip() or "ffmpeg 沒有完成")


def run(args):
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-nostdin"] + args, capture_output=True, **QUIET)
    if r.returncode:
        raise MediaError(r.stderr.decode("utf-8", "replace").strip())
