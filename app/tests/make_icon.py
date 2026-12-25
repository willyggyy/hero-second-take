"""python app/tests/make_icon.py     draws app/icon.png: the digit 3 of the camera's front screen"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

SIZE, K = 192, 8
im = Image.new("RGB", (SIZE * K, SIZE * K), "#c8d1c4")
d = ImageDraw.Draw(im)
S, X, Y = 3.55 * K, 60 * K, 32 * K


def poly(points, colour):
    d.polygon([(X + S * (x - math.tan(math.radians(5)) * (y - 18)), Y + S * y) for x, y in points], fill=colour)


def across(y):
    return [(3.4, y), (5.4, y - 2), (14.6, y - 2), (16.6, y), (14.6, y + 2), (5.4, y + 2)]


def down(x, y):
    return [(x, y), (x + 2, y + 2), (x + 2, y + 11.6), (x, y + 13.6), (x - 2, y + 11.6), (x - 2, y + 2)]


PARTS = {"a": across(2.2), "b": down(17.8, 3), "c": down(17.8, 19), "d": across(33.8), "e": down(2.2, 19), "f": down(2.2, 3), "g": across(18)}
for k, p in PARTS.items():
    poly(p, "#17211b" if k in "abgcd" else "#bbc4b7")
r = 11 * K
d.ellipse([SIZE * K - 34 * K - r, 32 * K - r, SIZE * K - 34 * K + r, 32 * K + r], fill="#d3281d")
im.resize((SIZE, SIZE), Image.LANCZOS).save(Path(__file__).resolve().parents[1] / "icon.png", optimize=True)
