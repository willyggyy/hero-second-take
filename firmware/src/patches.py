"""H3B-Renew: every change made to the stock HD3.03.03.00 main image, as data.

One definition feeds both products: the flashable image and the SD-card script.
All addresses are run-time addresses; file offset in the main image = address - BASE.
"""
import struct
from dataclasses import dataclass

BASE = 0xC0100000
BITRATE = 0xC0624EB8
AAA_STATIC, AAA_LIVE = 0xC062B53C, 0xC0C8B1A8
TUNE_SETS = {"standard": 0xC0661904, "protune": 0xC06A1264}
TUNE_HEAD, TUNE_TABLE, TUNE_REC, TUNE_COPY = 0x4BA, 0xA990, 0x30, 0x4B0
TABLES = (0, 1, 2, 3)
ISO = tuple(100 << i for i in range(10))

VIDEO_MODES = {
    1: "1080p60", 2: "1080p30", 3: "1080i60", 4: "1440x1080p60", 5: "1440x1080p30", 6: "1440x1080i60",
    7: "720p60", 8: "720p30", 9: "848x480p60", 13: "960p30", 30: "960p100", 31: "720p120", 32: "848x480p240",
    33: "2.7K30", 34: "2.7K24", 35: "4K15", 36: "4K12", 37: "1440p30", 38: "1080p24", 39: "1080p48",
    40: "1080p30 (alt)", 41: "1440p24", 42: "1440p48", 43: "960p48",
}
ISO_CAP_DB = {6400: 36, 3200: 30, 1600: 24, 800: 18, 400: 12}
# standard: ordinary modes get the rate Protune already uses on this camera; experimental: Protune goes beyond stock
BITRATE_LEVELS = {"stock": None, "standard": {35: 35, 45: 45}, "experimental": {35: 50, 45: 60}}
# The coder has two parts, and no more than 18 pictures can wait between them: one more, and the whole camera hangs ("msg queue full" in d:\\dsp1.log).
# The quicker they come the less time that is.  Measured on a real camera on 2026-12-27, how far the second part falls behind, in ms:
#   240 a second   75 allowed   25 to 40 at the original's 30 Mb/s; at 45 it hung after 0.9 s in one film of three.  The table has 45 there for Protune,
#                               but the camera has no Protune in this mode, so its maker never used that number
#   120, 100       150, 180     90 at the start and 50 later, 70 and 30, at Protune's 45 Mb/s.  They get no more than that
#   60 and slower  300 and up   110 in 1080p60, 1440p48 and 2.7K30, 200 at the start of 2.7K30, all at 60 Mb/s
BITRATE_KEPT, BITRATE_PROTUNE = (32,), (30, 31)
PROTUNE_SHARPNESS = ("off", "medium", "high")

SHARP = {"up": 0x594E, "down": 0x5950}
STRENGTH = {"radius": (0, 8, 16), "3d": (2, 10, 18), "level": (6, 14, 22)}
CHROMA_SPATIAL = (12, 20)
STOPS_BACK = 2       # best of six settings filmed with a real HERO3, see README


@dataclass(frozen=True)
class Patch:
    group: str
    note: str
    addr: int
    data: bytes
    live: int = 0


class Image:
    def __init__(self, body):
        self.b = bytearray(body)

    def off(self, a):
        return a - BASE

    def bytes(self, a, n):
        return bytes(self.b[self.off(a):self.off(a) + n])

    def f32(self, a):
        return struct.unpack("<f", self.bytes(a, 4))[0]

    def s16(self, a):
        return struct.unpack("<h", self.bytes(a, 2))[0]

    def put(self, a, data):
        self.b[self.off(a):self.off(a) + len(data)] = data


def bitrate_addr(mode, slot):
    return BITRATE + mode * 0x40 + {"normal": 0, "protune": 3}[slot] * 0x10 + 4


def record(setname, table, stop):
    return TUNE_SETS[setname] + TUNE_HEAD + TUNE_TABLE * table + TUNE_REC * stop


def _bitrates(img, level):
    table = BITRATE_LEVELS[level]
    if table is None:
        return
    for mode, name in VIDEO_MODES.items():
        if mode in BITRATE_KEPT:
            continue
        n, p = bitrate_addr(mode, "normal"), bitrate_addr(mode, "protune")
        stock_n, stock_p = img.f32(n), img.f32(p)
        most = stock_p if mode in BITRATE_PROTUNE else float(table[int(stock_p)])
        for slot, a, old, new in (("normal", n, stock_n, max(stock_n, stock_p)), ("protune", p, stock_p, most)):
            if new != old:
                yield Patch("bitrate", f"{name} {slot} {old:g} -> {new:g} Mb/s", a, struct.pack("<f", new))


def _anti_blur(img, on):
    if on:
        yield Patch("anti-blur", "slowest shutter one stop faster", AAA_STATIC + 0x39, b"\x01", AAA_LIVE + 0x39)


def _iso_cap(img, iso):
    db = ISO_CAP_DB[iso]
    for i in range(30):
        a = AAA_STATIC + 0x40 + 2 * i
        if img.s16(a) > db:
            yield Patch("iso-limit", f"gain limit {img.s16(a)} -> {db} dB (row {i // 6}, column {i % 6})", a, struct.pack("<h", db), AAA_LIVE + 0x40 + 2 * i)


def _sharpening(img, table, stop, field):
    """limit of the sharpening at STOPS_BACK ISO stops less; tables 1 and 2 have less than table 0 and get what that has"""
    value = lambda t: img.s16(record("standard", t, max(0, stop - STOPS_BACK)) + SHARP[field])
    return max(value(table), value(0)) if table in (1, 2) else value(table)


def _standard_sharpness(img, on):
    if not on:
        return
    for t in TABLES:
        for s in range(10):
            for f in ("up", "down"):
                a, new = record("standard", t, s) + SHARP[f], _sharpening(img, t, s, f)
                if img.s16(a) != new:
                    yield Patch("sharpness", f"standard table {t} ISO {ISO[s]} {f} {img.s16(a)} -> {new}", a, struct.pack("<h", new))


def _protune_sharpness(img, level):
    if level == "off":
        return
    for t in TABLES:
        for s in range(10):
            for f in ("up", "down"):
                ref = _sharpening(img, 0, s, f)
                new = ref if level == "high" else (ref + 1) // 2
                a = record("protune", t, s) + SHARP[f]
                if img.s16(a) != new:
                    yield Patch("sharpness", f"protune table {t} ISO {ISO[s]} {f} {img.s16(a)} -> {new}", a, struct.pack("<h", new))


def _detail(img, on):
    """The faster shutter costs an ISO stop, and in low light the stock camera answers with smoothing that wipes out fine
    detail.  Smoothing within a picture is therefore that of STOPS_BACK stops less; averaging over time stays stock."""
    if not on:
        return
    fields = [0x387A + o for v in STRENGTH.values() for o in v] + [0x387A + o for o in CHROMA_SPATIAL]
    for setname in TUNE_SETS:
        for t in TABLES:
            for s in range(STOPS_BACK, 9):
                for o in fields:
                    for copy in (0, TUNE_COPY):
                        a = record(setname, t, s) + o + copy
                        old, new = img.s16(a), img.s16(a - STOPS_BACK * TUNE_REC)
                        if new != old:
                            yield Patch("detail", f"{setname} table {t} ISO {ISO[s]} +{o:X} {old} -> {new}", a, struct.pack("<h", new))


DEFAULT = {"bitrate": "standard", "anti_blur": True, "iso_limit": 6400, "sharpness": True, "protune_sharpness": "medium", "detail": True}


def make(img, **options):
    o = {**DEFAULT, **options}
    unknown = set(o) - set(DEFAULT)
    if unknown:
        raise ValueError(f"unknown option {sorted(unknown)}")
    out = [*_bitrates(img, o["bitrate"]), *_anti_blur(img, o["anti_blur"]), *_iso_cap(img, o["iso_limit"]),
           *_standard_sharpness(img, o["sharpness"]), *_protune_sharpness(img, o["protune_sharpness"]), *_detail(img, o["detail"])]
    seen = {}
    for p in out:
        for i in range(len(p.data)):
            if p.addr + i in seen:
                raise ValueError(f"two changes touch {p.addr + i:08X}: {seen[p.addr + i]} / {p.note}")
            seen[p.addr + i] = p.note
    return out


def apply(img, patches):
    for p in patches:
        img.put(p.addr, p.data)
    return img
