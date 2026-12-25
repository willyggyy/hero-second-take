"""Makes hero3_screen/font.h: only the characters that the module really shows, the camera's own seven-segment
digits and the symbols of the app. Run it again after changing a text in module.cpp.

python screen/tests/make_font.py [NotoSansTC-VF.ttf]
Noto Sans TC: Copyright 2014-2021 Adobe, SIL Open Font License 1.1
"""
import math
import re
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "hero3_screen"
FONT = "C:/Windows/Fonts/NotoSansTC-VF.ttf"
# the same shapes as in app/index.html
SYMBOLS = {
    "v": "M2 5h19v18H2zM22.5 12l9-6v16l-9-6zM6 9h4v3H6z", "p": "M2 8h7l3-4h9l3 4h8v17H2zM17 21.5a5.5 5.5 0 1 0 0-11 5.5 5.5 0 0 0 0 11z",
    "b": "M11 10h20v15H11zM7 6h20v2.5H9.5V21H7zM3 2h20v2.5H5.5V17H3z", "l": "M16 2a12 12 0 1 0 0 24 12 12 0 0 0 0-24zm-1.5 4h3v7.3l4.8 3.3-1.7 2.5-6.1-4.2z",
    "<": "M12 3l2.6 2.6L6.2 14l8.4 8.4L12 25 1 14z", ">": "M4 3L1.4 5.6 9.8 14l-8.4 8.4L4 25l11-11z",
    "o": "M12.3 3h3.4v12h-3.4zM8 6.5l2 2.6a7.2 7.2 0 1 0 8 0l2-2.6a10.5 10.5 0 1 1-12 0z", "c": "M10 0 2 7.5h5l-2 6.5 8-7.5H8z",
}


def path(d):
    """SVG path (straight lines and circular arcs) -> list of polygons"""
    out, cur, x, y, sx, sy = [], [], 0.0, 0.0, 0.0, 0.0
    tokens = re.findall(r"[A-Za-z]|-?\d*\.?\d+", d)
    i, cmd = 0, ""
    size = {"M": 2, "L": 2, "H": 1, "V": 1, "A": 7, "Z": 0}
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        up = cmd.upper()
        n = size[up]
        a = [float(t) for t in tokens[i:i + n]]
        i += n
        rel = cmd.islower()
        if up == "Z":
            out.append(cur)
            cur, x, y = [], sx, sy
            continue
        nx = a[-2] + (x if rel else 0) if up in "MLA" else a[0] + (x if rel else 0) if up == "H" else x
        ny = a[-1] + (y if rel else 0) if up in "MLA" else a[0] + (y if rel else 0) if up == "V" else y
        if up == "M":
            if cur:
                out.append(cur)
            cur, sx, sy = [(nx, ny)], nx, ny
            cmd = "l" if rel else "L"
        elif up == "A":
            r, large, sweep = a[0], a[3], a[4]
            dx, dy = nx - x, ny - y
            q = math.hypot(dx, dy)
            r = max(r, q / 2)
            h = math.sqrt(max(0, r * r - q * q / 4)) * (1 if bool(large) != bool(sweep) else -1)
            cx, cy = (x + nx) / 2 - h * dy / q, (y + ny) / 2 + h * dx / q
            t0, t1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
            if sweep and t1 < t0:
                t1 += 2 * math.pi
            if not sweep and t1 > t0:
                t1 -= 2 * math.pi
            for k in range(1, 33):
                t = t0 + (t1 - t0) * k / 32
                cur.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        else:
            cur.append((nx, ny))
        x, y = nx, ny
    if cur:
        out.append(cur)
    return out


def draw(polygons, scale, skew=0.0, shift=0.0):
    """-> x offset, y offset, coverage 0 to 15; even-odd filling, 16 x 16 samples per pixel"""
    import cv2
    pts = [np.array([((px + shift + skew * py) * scale, py * scale) for px, py in p]) for p in polygons]
    lo, hi = np.floor(np.min([p.min(0) for p in pts], 0)).astype(int), np.ceil(np.max([p.max(0) for p in pts], 0)).astype(int)
    big = np.zeros(((hi - lo)[1] * 16, (hi - lo)[0] * 16), np.uint8)
    cv2.fillPoly(big, [np.round((p - lo) * 16 * 256 - 128).astype(np.int32) for p in pts], 255, cv2.LINE_8, 8)
    a = big.reshape(big.shape[0] // 16, 16, big.shape[1] // 16, 16).mean((1, 3))
    return lo[0], lo[1], np.round(a / 17).astype(np.uint8)


def letters(size, weight, chars, file):
    from PIL import Image, ImageDraw, ImageFont
    f = ImageFont.truetype(file, size)
    try:
        f.set_variation_by_axes([weight])
    except OSError:
        pass
    up = f.getmetrics()[0]
    top = up - round(size * 1.02)                                     # the line is as high as the letters, not as the font wants
    out = {}
    for c in sorted(chars):
        im = Image.new("L", (size * 2 + 8, size * 2 + 8))
        ImageDraw.Draw(im).text((4, 4), c, 255, f)
        a = np.asarray(im).astype(float) / 255
        a = np.round(a ** 0.85 * 15).astype(np.uint8)                 # thin strokes stay visible on a small panel
        ys, xs = np.nonzero(a)
        step = round(f.getlength(c))
        if len(ys):
            out[ord(c)] = (xs.min() - 4, ys.min() - 4 - top, a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], step)
        else:
            out[ord(c)] = (0, 0, np.zeros((0, 0), np.uint8), step)
    return size, out


def segments(height):
    """the digits of the app: drawn in a box of 20 x 36, leaning by 5 degrees"""
    s, skew = height / 36, -math.tan(math.radians(5))
    h = lambda y: f"M3.4 {y}l2-2h9.2l2 2-2 2H5.4z"
    v = lambda x, y: f"M{x} {y}l2 2v9.6l-2 2-2-2V{y + 2}z"
    seg = dict(zip("abcdefg", [h(2.2), v(17.8, 3), v(17.8, 19), h(33.8), v(2.2, 19), v(2.2, 3), h(18)]))
    lit = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgecd", "7": "abc", "8": "abcdefg", "9": "abfgcd", "-": "g"}
    out = {}
    for c, on in lit.items():
        out[ord(c)] = (*draw([p for k in on for p in path(seg[k])], s, skew, 3), round(23 * s))
    out[ord(".")] = (*draw(path("M-1.5 33h3.4v3.4h-3.4z"), s, skew, 3), round(3 * s))
    out[ord(":")] = (*draw(path("M1 10h3.6v3.6h-3.6zM1 23h3.6v3.6h-3.6z"), s, skew, 3), round(8 * s))
    return height, out


def symbols():
    out = {}
    for c, d in SYMBOLS.items():
        x, y, a = draw(path(d), 1.0)
        out[ord(c)] = (x, y, a, {"<": 16, ">": 16, "o": 28, "c": 15}.get(c, 34))
    return 28, out


def main():
    file = sys.argv[1] if len(sys.argv) > 1 else FONT
    source = (SRC / "module.cpp").read_text(encoding="utf-8")
    strings = "".join(re.findall(r'"((?:[^"\\\n]|\\.)*)"', source))
    wide = {c for c in strings if ord(c) > 126}
    plain = {chr(c) for c in range(32, 127)}
    fonts = {"TEXT": letters(16, 500, wide | plain, file), "LARGE": letters(22, 500, wide | plain, file), "ICONS": symbols(), "SEG28": segments(28), "SEG44": segments(44), "SEG80": segments(80)}
    out = ["// Made by tests/make_font.py. Letters: Noto Sans TC, Copyright 2014-2021 Adobe, SIL Open Font License 1.1.", "#pragma once", '#include "ui.h"', ""]
    total = 0
    for name, (height, glyphs) in fonts.items():
        data, table = bytearray(), []
        for code, (x, y, a, step) in sorted(glyphs.items()):
            h, w = a.shape
            table.append("{0x%04X, %d, %d, %d, %d, %d, %d}" % (code, x, y, w, h, step, len(data)))
            flat = a.reshape(-1)
            if len(flat) & 1:
                flat = np.append(flat, 0)
            data += (flat[::2] << 4 | flat[1::2]).astype(np.uint8).tobytes()
        total += len(data) + 12 * len(table)
        out.append("static const Glyph %s_GLYPHS[] = {" % name)
        out += ["    " + ", ".join(table[i:i + 6]) + "," for i in range(0, len(table), 6)]
        out += ["};", "static const uint8_t %s_DOTS[] = {" % name]
        out += ["    " + ",".join(map(str, data[i:i + 64])) + "," for i in range(0, len(data), 64)]
        out += ["};", "const Font %s = {%s_GLYPHS, %d, %d, %s_DOTS};" % (name, name, len(table), height, name), ""]
    (SRC / "font.h").write_text("\n".join(out), encoding="utf-8", newline="\n")
    print("%d Chinese characters, %.0f KB" % (len(wide), total / 1024))


if __name__ == "__main__":
    main()
