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
from camshell import FROM_LINUX, JOB_SIZE, Shell

CUBE, NOW = look.CUBE, "d:\\h3b\\now.txt"
STOCK_CUBES = {f"z:\\a5s_cc_3d_color_0_{kind}_{i}.bin": bytes([first + i]) * CUBE for kind, first in (("still", 0x10), ("hiiso", 0x20)) for i in range(5)}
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


def camera(chosen=None, cubes=MINE, early=False):
    """switched on with our card in it.  early: the script is faster than the camera, which has not read its own cubes yet"""
    files = {f"d:\\h3b\\{n}": t.encode() for n, t in look.files(stock()).items()}
    files.update({"d:\\autoexec.ash": b"sleep 1\nd:\\h3b\\live.ash\nd:\\h3b\\look.ash\n", **STOCK_CUBES, **{"d:\\h3b\\" + n: b for n, b in cubes.items()}})
    if chosen:
        files["d:\\h3b\\look.ash"] = chosen.encode()
    sh = Shell(bytes(stock().b), files)
    if not early:
        set_up(sh)
    return sh.boot()


def set_up(sh):
    """what the camera does when it begins to film: C02FC2CC and others call this for the low and the high ISO"""
    for high in (0, 1):
        sh.cpu.call(0xC04240E4, 0xFE, high, limit=1_000_000)


def cubes(sh):
    """first and last byte of the ten cubes in use"""
    return [sh.cpu.mem(a + i * CUBE, 1) + sh.cpu.mem(a + (i + 1) * CUBE - 1, 1) for a in (look.CUBES, look.CUBES_HIGH_ISO) for i in range(5)]


def same(*numbers):
    return [bytes([n, n]) for n in numbers]


SAVED = b"".join(STOCK_CUBES[f"z:\\a5s_cc_3d_color_0_still_{i}.bin"] for i in range(5)), STOCK_CUBES["z:\\a5s_cc_3d_color_0_hiiso_1.bin"]
STOCK, OWN = same(0x10, 0x11, 0x12, 0x13, 0x14, 0x20, 0x21, 0x22, 0x23, 0x24), same(0x41, 0x42, 0x42, 0x43, 0x43, 0x20, 0x44, 0x44, 0x23, 0x24)


class SwitchingOn(unittest.TestCase):
    def test_every_mode_takes_its_colours_from_these_cubes(self):
        """films, Protune and photos: the camera itself hands out the addresses"""
        c = CPU(bytes(stock().b))
        c.hooks[0xC010CC8C] = lambda c: self.fail(c.cstr(c.r[0]))
        c.call(0xC0423710)
        blocks = [(a + i * 0xA990 + 0x9A4, look.CUBES) for a in (0xC06A1264, 0xC0661904) for i in range(6)] + [(0xC06E1074 + i * 0xAE40 + 0xE56, look.CUBES) for i in range(6)]
        blocks += [(a + i * 0xA060 + 0x9D4, look.CUBES) for a in (FAST, LOW) for i in range(2)] + [(a + i * WIDE + 0x9D4, look.CUBES_HIGH_ISO) for a in (HIGH_A, HIGH_B) for i in range(2)]
        for at, first in blocks:
            got = [int.from_bytes(c.mem(at + 26 * i, 4), "little") for i in range(5)]
            self.assertEqual([hex(x) for x in got], [hex(first + i * CUBE) for i in range(5)], hex(at))

    def test_without_a_look(self):
        """the camera's cubes are saved for the app, and nothing else happens"""
        for early in (False, True):
            sh = camera(early=early)
            self.assertEqual((sh.files["d:\\h3b\\new"], sh.files["d:\\h3b\\newh"]), SAVED)
            self.assertEqual((sh.files[NOW], cubes(sh)), (b"none\n", STOCK))
            set_up(sh)
            self.assertEqual(cubes(sh), STOCK)

    def test_with_a_look(self):
        """it is there from the start, and what the app gets as the camera's own cubes are still those"""
        for early in (False, True):
            sh = camera(script("own", (6, 3, 3)), early=early)
            self.assertEqual((sh.files[NOW], cubes(sh)), (b"film.100\n", OWN))
            self.assertEqual(set(sh.effects), {("picture", 0xC5001068, 0)})
            self.assertEqual((sh.files["d:\\h3b\\new"], sh.files["d:\\h3b\\newh"]), SAVED)
            tuned = lambda: (sh.cpu.rh(look.LIGHT_AT), [sh.cpu.rh(a) for a in look.SHARP_AT], [sh.cpu.rb(a) for a in look.RECALCULATE])
            self.assertEqual(tuned(), (look.LIGHT[6], list(look.SHARP[3]), [3, 3]))
            set_up(sh)                                                                            # and the camera's own start does not take it away
            for a in (0xC050A748, 0xC0512B00):
                sh.cpu.call(a, limit=100000)
            self.assertEqual((cubes(sh), tuned()), (OWN, (look.LIGHT[6], list(look.SHARP[3]), [3, 3])))


class WhileItRuns(unittest.TestCase):
    """the app sends its signal from Linux"""

    @classmethod
    def setUpClass(cls):
        cls.sh = camera()

    def order(self, lines):
        self.sh.files["d:\\h3b\\todo.ash"] = bytearray("".join(x + "\n" for x in lines).encode())
        self.assertEqual(self.sh.from_linux(look.SIGNAL), 0)

    def choose(self, *a, **k):
        self.sh.effects.clear()
        self.sh.files["d:\\h3b\\look.ash"] = bytearray(script(*a, **k).encode())
        self.sh.files.pop(NOW, None)
        self.order(["d:\\h3b\\look.ash"])

    def test_there_and_back(self):
        self.sh.files.pop("d:\\h3b\\todo.ash", None)
        self.assertEqual(self.sh.from_linux(look.SIGNAL), 0)                                      # nothing to do: nothing changes
        self.assertEqual(cubes(self.sh), STOCK)
        clean = self.memory()
        for n, levels in enumerate([(0, 0, 0), (8, 8, 4), (4, 4, 1), (4, 4, 2)]):
            self.choose("own", levels, f"film.{n}")
            self.assertEqual((cubes(self.sh), self.sh.files[NOW], self.sh.effects), (OWN, b"film.%d\n" % n, [("picture", 0xC5001068, 0)]))
        self.choose("stock", name="stock")
        self.assertEqual((cubes(self.sh), self.sh.files[NOW]), (STOCK, b"stock\n"))
        self.assertEqual({k for k, v in self.memory().items() if v != clean[k]}, set())           # every trace is gone
        self.assertEqual(len(set(self.sh.jobs) - set(self.sh.freed)), 1)                          # only the last job waits to be freed,
        self.assertEqual(len(self.sh.freed), len(set(self.sh.freed)))                             # and none was freed twice

    def memory(self):
        """what the looks change; not the shell's and the loader's variables, nor the two names that nobody else uses"""
        own = {look.RECEIVER + 4 * look.RECEIVER_CODE.index(look.SIGNAL) - 8, 0xC0616870, *look.LOADED} | set(look.RECALCULATE)
        c = self.sh.cpu
        spots = [a + 4 * i for a, n in ((look.ENTRY, 1), (look.RECEIVER, 55), (look.FORMAT, 3), (look.NAMES - 4, 1), (look.NAMES + look.NAME_SPACE, 1), (0xC05D58A8, 9), (0xC0512B80, 6), (0xC05129B8, 6), (0xC07F8770, 16), (0xC07F8928, 16)) for i in range(n)]
        return {a: c.rw(a) for a in spots if not any(a <= x < a + 4 for x in own)}

    def test_the_cameras_cubes_once_more(self):
        """what app/api.sh has done when the ones from the start are no good, with a look and without"""
        lines = [x.split(" ", 1)[1] for x in look.fine(stock()).splitlines() if x.startswith("base ")]
        for own in (False, True):
            if own:
                self.choose("own", name="film.1")
            for n in ("new", "newh"):
                self.sh.files["d:\\h3b\\" + n] = bytearray(CUBE)
            self.order(lines + ["d:\\h3b\\look.ash"] * own + ["echo n17 > d:\\h3b\\done.txt"])
            self.assertEqual((self.sh.files["d:\\h3b\\new"], self.sh.files["d:\\h3b\\newh"], self.sh.files.pop("d:\\h3b\\done.txt")), (*SAVED, b"n17\n"))
            self.assertEqual(cubes(self.sh), OWN if own else STOCK)
        self.choose("stock", name="stock")

    def test_other_messages_go_the_original_way(self):
        plain = Shell(bytes(stock().b), {})
        for number, kind in ((1, 0xFFFFABC0), (2, 0xFFFFABC0), (1, 0xFFFFABC1), (2, 0xFFFFABC1), (look.SIGNAL, 0xFFFFABC1), (0x99, 0xFFFFABC0)):
            for sh in (self.sh, plain):
                sh.effects.clear()
            n = len(self.sh.jobs)
            self.assertEqual(self.sh.from_linux(number, kind, 5, 6), plain.from_linux(number, kind, 5, 6))
            self.assertEqual((self.sh.effects, len(self.sh.jobs)), (plain.effects, n), (hex(number), hex(kind)))

    def test_after_a_mistake(self):
        """a script with an error leaves something behind in the original's script reader: the next one fails too, the one after that runs.
        That is why app/api.sh asks up to three times"""
        self.order(["echo done > d:\\h3b\\done.txt"])                                              # "done" is a word of the shell's own
        ran = []
        for _ in range(3):
            self.order(["echo n18 > d:\\h3b\\done.txt"])
            ran.append(self.sh.files.pop("d:\\h3b\\done.txt", None))
        self.assertEqual(ran, [None, b"n18\n", b"n18\n"])

    def test_a_busy_job_is_left_alone(self):
        """asked again while the last one still works: no second one beside it"""
        self.choose("stock", name="one")
        still = self.sh.cpu.hooks[0xC010BA38]
        self.sh.cpu.hooks[0xC010BA38] = lambda c: (c.wh(c.r[1], 4), 0)[1]
        try:
            n, freed = len(self.sh.jobs), len(self.sh.freed)
            self.choose("own", name="two")
            self.assertEqual((len(self.sh.jobs), len(self.sh.freed), NOW in self.sh.files, cubes(self.sh)), (n, freed, False, STOCK))
        finally:
            self.sh.cpu.hooks[0xC010BA38] = still
        self.choose("stock", name="three")
        self.assertEqual(self.sh.files[NOW], b"three\n")

    def test_no_memory(self):
        give = self.sh.cpu.hooks[0xC011AB40]
        self.sh.cpu.hooks[0xC011AB40] = lambda c: -1 & 0xFFFFFFFF if c.r[1] == JOB_SIZE else give(c)
        try:
            self.choose("own", name="four")
            self.assertNotIn(NOW, self.sh.files)
        finally:
            self.sh.cpu.hooks[0xC011AB40] = give


class BrokenFiles(unittest.TestCase):
    def test_what_is_missing_stays_as_it_was(self):
        for broken, second in (({}, 0x11), ({"t1": b""}, 0x11), ({"t1": MINE["t1"] + bytes(9000)}, 0x42)):
            files = {k: v for k, v in {**MINE, "t1": None, **broken}.items() if v is not None}
            sh = camera(script("own"), files)
            self.assertEqual(sh.files[NOW], b"film.100\n")
            self.assertEqual([c[0] for c in cubes(sh)], [0x41, second, second + (second == 0x11), 0x43, 0x43, 0x20, 0x44, 0x44, 0x23, 0x24])
            self.assertEqual(sh.cpu.mem(look.CUBES_HIGH_ISO + 5 * CUBE, 64), bytes(64))                # nothing behind them was touched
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
            c.wh(a, v)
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
