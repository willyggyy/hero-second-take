"""Colour looks from the card (firmware/src/look.py), run by the camera's own code.

python firmware/tests/test_look.py     (standard library only, about half a minute)"""
import struct
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "tests")]
import build
import look
import patches as P
from armemu import BASE, CPU
from camshell import Shell

CUBE, NOW, HIGH = look.CUBE, "d:\\h3b\\now.txt", 0xC0AA2000          # HIGH: the five for photos at high ISO
SCENES = {0: 0xFE, 1: 18, 2: 22}                                          # one that uses this set (C0423B24).  The user's HERO3 films with set 1
STOCK_CUBES = {f"z:\\a5s_cc_3d_color_{n}_{kind}_{i}.bin": bytes([first + 0x40 * n + i]) * CUBE for n in SCENES for kind, first in (("still", 0x10), ("hiiso", 0x20)) for i in range(5)}
MINE = {n: bytes([0x41 + i]) * CUBE for i, n in enumerate(look.CARD_CUBES)}
_stock = []


def stock():
    if not _stock:
        _stock.append(build.stock_firmware()[1])
    return _stock[0]


def script(source, levels=(4, 4, 2), name="film.100"):
    """what app/api.sh makes out of fine.txt"""
    lines = [x.split(" ", 1) for x in look.fine(stock()).splitlines()]
    keys = [source, *(k + str(v) for k, v in zip(("light", "sharp", "noise"), levels)), "end"]
    return "".join(c + "\n" for k in keys for n, c in lines if n == k) + f"echo {name} > {NOW}\n"


def camera(chosen=None, cubes=MINE, early=False, scene=0xFE):
    """switched on with our card in it.  early: the script is faster than the camera, which has not read its own cubes yet"""
    files = {f"d:\\h3b\\{n}": t.encode() for n, t in look.files(stock()).items()}
    files.update({"d:\\autoexec.ash": b"sleep 1\nd:\\h3b\\live.ash\nd:\\h3b\\look.ash\n", **STOCK_CUBES, **{"d:\\h3b\\" + n: b for n, b in cubes.items()}})
    if chosen:
        files["d:\\h3b\\look.ash"] = chosen.encode()
    sh = Shell(bytes(stock().b), files)
    if not early:
        set_up(sh, scene)
    return sh.boot()


def set_up(sh, scene=0xFE):
    """what the camera does when it begins to film: C02FC2CC and others call this for the low and the high ISO"""
    if not sh.cpu.rw(0xC0A771C0):
        sh.cpu.call(0xC0423B24, limit=1_000_000)
    for high in (0, 1):
        sh.cpu.call(0xC04240E4, scene, high, limit=1_000_000)


def cubes(sh):
    """first and last byte of the ten cubes in use"""
    return [sh.cpu.mem(a + i * CUBE, 1) + sh.cpu.mem(a + (i + 1) * CUBE - 1, 1) for a in (look.CUBES, HIGH) for i in range(5)]


def same(*numbers):
    return [bytes([n, n]) for n in numbers]


def own(n=0):
    """our cubes, and for photos at high ISO the camera's of this set"""
    return same(*([0x41, 0x42, 0x42, 0x43, 0x43] if n < 2 else [0x43] * 5), *(0x20 + 0x40 * n + i for i in range(5)))


SAVED = b"".join(STOCK_CUBES[f"z:\\a5s_cc_3d_color_0_still_{i}.bin"] for i in range(5))
STOCK, OWN = same(0x10, 0x11, 0x12, 0x13, 0x14, 0x20, 0x21, 0x22, 0x23, 0x24), own()


class SwitchingOn(unittest.TestCase):
    def test_every_mode_takes_its_colours_from_these_cubes(self):
        """films, Protune and photos: the camera itself hands out the addresses"""
        c = CPU(bytes(stock().b))
        c.hooks[0xC010CC8C] = lambda c: self.fail(c.cstr(c.r[0]))
        c.call(0xC0423710)
        blocks = [(a + i * 0xA990 + 0x9A4, look.CUBES) for a in (0xC06A1264, 0xC0661904) for i in range(6)] + [(0xC06E1074 + i * 0xAE40 + 0xE56, look.CUBES) for i in range(6)]
        blocks += [(a + i * 0xA060 + 0x9D4, look.CUBES) for a in (FAST, LOW) for i in range(2)] + [(a + i * WIDE + 0x9D4, HIGH) for a in (HIGH_A, HIGH_B) for i in range(2)]
        for at, first in blocks:
            got = [int.from_bytes(c.mem(at + 26 * i, 4), "little") for i in range(5)]
            self.assertEqual([hex(x) for x in got], [hex(first + i * CUBE) for i in range(5)], hex(at))

    def test_without_a_look(self):
        """the camera's own cubes are there, for the app too, and nothing else happens"""
        for early in (False, True):
            sh = camera(early=early)
            self.assertEqual(sh.files[NOW], b"none\n")
            set_up(sh)
            self.assertEqual(cubes(sh), STOCK)

    def test_with_a_look(self):
        """it is there from the start"""
        for early in (False, True):
            sh = camera(script("own", (6, 3, 3)), early=early)
            self.assertEqual((sh.files[NOW], cubes(sh)[:5]), (b"film.100\n", OWN[:5]))
            self.assertEqual(set(sh.effects), {("picture", 0xC5001068, 0)})
            tuned = lambda: (sh.cpu.rw(look.LIGHT_AT), [sh.cpu.rh(a) for a in look.SHARP_AT], [sh.cpu.rb(a) for a in look.RECALCULATE])
            self.assertEqual(tuned(), (look.LIGHT_CODE | look.LIGHT[6], list(look.SHARP[3]), [3, 3]))
            set_up(sh)                                                                            # and the camera's own start does not take it away
            for a in (0xC050A748, 0xC0512B00):
                sh.cpu.call(a, limit=100000)
            self.assertEqual((cubes(sh), tuned()), (OWN, (look.LIGHT_CODE | look.LIGHT[6], list(look.SHARP[3]), [3, 3])))

    def test_in_every_set(self):
        """the camera has three of them and changes between them with the mode.  Each time it reads our cubes, and its own for high ISO"""
        for first in SCENES:
            sh = camera(script("own"), scene=SCENES[first])
            self.assertEqual((sh.cpu.rw(look.LOADED), cubes(sh)), (first, own(first)))
            for n in (1, 0, 2, first):
                set_up(sh, SCENES[n])
                self.assertEqual((sh.cpu.rw(look.LOADED), cubes(sh)), (n, own(n)))

    def test_the_levels_in_the_middle(self):
        """the camera's own values: while it runs another level may have been there before"""
        self.assertEqual(script("own", (4, 4, 2)).split("\n")[0], "d:\\h3b\\own.ash")
        for key in ("light4", "sharp4", "noise2"):
            size = {"writel": 4, "writew": 2, "writeb": 1}
            for how, a, v in writes(key):
                self.assertEqual(int.from_bytes(stock().bytes(a, size[how]), "little"), v, (key, hex(a)))
            other = {a for n in ("light0", "light8", "sharp0", "sharp8", "noise0", "noise4") if n[:5] == key[:5] for _, a, _ in writes(n)}
            self.assertEqual({a for _, a, _ in writes(key)} >= other, True, key)


class BrokenFiles(unittest.TestCase):
    def test_what_is_missing_stays_as_it_was(self):
        for broken, second in (({}, 0x11), ({"t1": b""}, 0x11), ({"t1": MINE["t1"] + bytes(9000)}, 0x42)):
            files = {k: v for k, v in {**MINE, "t1": None, **broken}.items() if v is not None}
            sh = camera(script("own"), files)
            self.assertEqual(sh.files[NOW], b"film.100\n")
            self.assertEqual([c[0] for c in cubes(sh)], [0x41, second, second + (second == 0x11), 0x43, 0x43, 0x20, 0x21, 0x22, 0x23, 0x24])
            self.assertEqual(sh.cpu.mem(HIGH + 5 * CUBE, 64), bytes(64))                               # nothing behind them was touched
        half = camera(script("own"), {**MINE, "t1": MINE["t1"][:5000]})
        self.assertEqual(half.cpu.mem(look.CUBES + CUBE, CUBE), MINE["t1"][:5000] + bytes([0x11]) * (CUBE - 5000))


# ---- the fine tuning
LOW, FAST, HIGH_A, HIGH_B, WIDE = 0xC0737040, 0xC0722F80, 0xC074B100, 0xC077A278, 0x178BC      # filter tables for photos
FILTERS = (0xC0CD7308, 0x3000), (0xC0D28800, 0x9000)                                           # what the filter functions work out


def writes(key):
    return [(c.split()[0], int(c.split()[1], 16), int(c.split()[2], 0)) for c in (x.split(" ", 1)[1] for x in look.fine(stock()).splitlines() if x.split()[0] == key)]


def tuned(*keys):
    c = CPU(bytes(stock().b))
    for a in (0xC010CC8C, 0xC010E504):
        c.hooks[a] = lambda c: 0
    for key in keys:
        for how, a, v in writes(key):
            {"writeb": c.wb, "writew": c.wh, "writel": c.ww}[how](a, v)
    return c


def film(job):
    iso, setname, keys = job
    c = tuned(*keys)
    c.hooks[0xC02EBFCC] = lambda c: 0
    for _ in range(3):
        c.call(0xC0512B34, iso, 1024, 1024, 1024, 0, P.TUNE_SETS[setname] + P.TUNE_HEAD, limit=6_000_000)
    return b"".join(c.mem(*x) for x in FILTERS), c.rw(0xC0D28880) * c.rb(0xC0D2884D)              # the last: strength x limit in medium light


def photo(job):
    iso, kind, keys = job
    c, image = tuned(*keys), bytes(stock().b)
    for a in (0xC02EBFCC, 0xC050D1F8, 0xC050B348):                                             # messages, colours, black level
        c.hooks[a] = lambda c: 0
    for to, a, n in ((0xC0C18DF8, LOW, 0xA060), (0xC0C04D38, FAST, 0xA060), (0xC0C2CEB8, HIGH_A, WIDE), (0xC0C5C030, HIGH_B, WIDE)):
        c.put(to, image[a - BASE:a - BASE + 2 * n])
    for a in (0xC050A748, 0xC0512B00):
        c.call(a, limit=100000)
    for how, a, v in (w for key in keys for w in writes(key)):                                 # the two calls set some of them back
        {"writeb": c.wb, "writew": c.wh, "writel": c.ww}[how](a, v)
    for _ in range(2):
        c.call(0xC0512970, kind, 0, 3000, iso, 1024, 1024, 1024, 0, 0, 0, limit=8_000_000)
    return b"".join(c.mem(*x) for x in FILTERS)


class Noise(unittest.TestCase):
    """a level is the camera's own filter for a higher or lower ISO, nothing in between"""
    ISO = (0, 300, 1024, 2500, 4096, 6144, 7168, 8191)

    def check(self, work, kinds):
        jobs = [(i, k, (f"noise{n}",)) for i in self.ISO for k in kinds for n in range(5)]
        plain = sorted({(max(0, i + more), k, ()) for i in self.ISO for k in kinds for more in look.NOISE})
        with ProcessPoolExecutor(4) as ex:
            got = dict(zip(jobs + plain, ex.map(work, jobs + plain, chunksize=4)))
        for i, k, (key,) in jobs:
            self.assertEqual(got[i, k, (key,)], got[max(0, i + look.NOISE[int(key[-1])]), k, ()], (i, k, key))
        self.assertGreater(len({x if isinstance(x, bytes) else x[0] for x in (got[p] for p in plain)}), 8)      # it does change with the ISO

    def test_films(self):
        self.check(film, ("standard", "protune"))

    def test_photos(self):
        self.check(photo, (1, 2, 3))

    def test_beyond_the_highest_iso(self):
        """the camera's tables end at eight stops: more than that is the strongest there is"""
        for work, kind in ((film, "standard"), (film, "protune"), (photo, 2)):
            self.assertEqual(work((9216, kind, ())), work((10239, kind, ())), kind)


class Sharpness(unittest.TestCase):
    def test_films(self):
        for name in ("standard", "protune"):
            for iso in (512, 3072):
                with ThreadPoolExecutor(4) as ex:
                    all_, plain = list(ex.map(film, [(iso, name, (f"sharp{n}",)) for n in range(len(look.SHARP))])), film((iso, name, ()))
                self.assertEqual(all_[4], plain)
                power = [p for _, p in all_]
                if name == "standard":
                    self.assertEqual(power, sorted(set(power)))
                else:                                                                           # Protune has none of its own that could be taken away
                    self.assertEqual((power[:5], power[4:]), ([0] * 5, sorted(set(power[4:]))))


class Light(unittest.TestCase):
    """how much the camera lifts dark parts: the curve it calculates for its local exposure"""

    @staticmethod
    def curve(key):
        c, image, block = tuned(), stock(), P.TUNE_SETS["standard"] + P.TUNE_HEAD
        c.hooks[0xC02EBFCC], c.hooks[0xC04B2A98] = (lambda c: 0), (lambda c: 1)
        for i in range(5):
            c.put(0xC0A77300 + CUBE * i, bytes(CUBE))
            for j, b in enumerate(struct.pack("<I", 0xC0A77300 + CUBE * i)):
                c.wb(block + 0x4E4 + 6 + 26 * i + j, b)
        c.put(0xC0B813B4, image.bytes(0xC0628FB0, 0x2014))
        c.call(0xC050A774)
        c.ww(0xC0CC2198 + 0xBE8, 0xC1000000)
        for how, a, v in writes(key) if key else ():
            {"writel": c.ww, "writew": c.wh}[how](a, v)
        c.r[6] = c.r[12] = 0xC07F8770                             # the end of C050AA70, which runs for every picture: it has just calculated 128 twice
        c.r[0] = c.r[2] = 128
        c.r[15] = 0xC050AB44
        while c.r[15] != 0xC050AB68:
            c.step()
        for _ in range(6):
            c.call(0xC050C710, 2, 7168, 4096, 6100, stack=(block,), limit=40_000_000)
        return struct.unpack("<256H", c.mem(c.call(0xC04AECF4, 0) + 0x8DE, 512))

    def test_levels(self):
        with ThreadPoolExecutor(4) as ex:
            plain, *all_ = ex.map(self.curve, [None] + [f"light{n}" for n in range(len(look.LIGHT))])
        self.assertEqual(all_[4], plain)
        dark = [c[16] for c in all_]
        self.assertEqual((dark, len(set(dark))), (sorted(dark), 9))
        self.assertTrue(all(abs(x - 1024) < 8 for x in all_[0]))                                 # 1024: left as it is


if __name__ == "__main__":
    unittest.main(verbosity=2)
