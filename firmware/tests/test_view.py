"""The sharper live picture (firmware/src/view.py) and the battery level in percent (look.BATTERY).

python firmware/tests/test_view.py     (standard library only, some seconds)"""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "tests")]
import build
import look
import patches as P
import view
from armemu import CPU
from camshell import Shell

STOCK = build.stock_firmware()[1]


def after(level):
    """the camera's memory once the script has run in its own shell"""
    files = {"d:\\h3b\\" + n: t.encode() for n, t in view.files(STOCK).items()} | {"d:\\autoexec.ash": b"d:\\h3b\\view.ash\n"}
    if level is not None:
        files["d:\\h3b\\view.ash"] = b"d:\\h3b\\view%d.ash\n" % level
    return Shell(bytes(STOCK.b), files).boot().cpu


class Tables(unittest.TestCase):
    def test_the_places_are_the_right_ones(self):
        """what stands there in the original is what a HERO3 Black sends: 432 or 448 x 240, 320 x 240 in the modes with 4:3"""
        for mode, shape in view.MODES.items():
            w, h = view.SHAPES[shape][0]
            for table in view.SIZES:
                self.assertEqual(struct.unpack("<3I", STOCK.bytes(table + 20 * mode, 12)), (1, w, h), hex(mode))
            for table in view.SMALL:
                self.assertEqual(struct.unpack("<2H", STOCK.bytes(table + 8 * mode, 4)), (w, h), hex(mode))
            for slot in range(4):
                kind, rate, low, high = struct.unpack("<I3f", STOCK.bytes(P.BITRATE + 0x40 * mode + 0x10 * slot, 16))
                self.assertTrue(kind == 1 and .49 < rate < .71 and (low, high) == (.75, 1.125), hex(mode))
        self.assertEqual(struct.unpack("<5I", STOCK.bytes(view.GROUP - 12, 20)), (0x0102000A, 1, 1, 8, 8))

    def test_the_makers_own_command_writes_to_the_same_places(self):
        """`t app 720pvf`, run from the image"""
        sh = Shell(bytes(STOCK.b), {"d:\\autoexec.ash": b"t app 720pvf\n"}).boot()
        places = set(view.numbers(STOCK, 2))
        changed = {a for a in range(0xC0624100, 0xC0628000, 4) if sh.cpu.mem(a, 4) != STOCK.bytes(a, 4)}
        self.assertEqual({a for a in changed if a > 0xC0625000}, {a for a in places for m in (0x30, 0x31) if a in (
            *(t + 20 * m + o for t in view.SIZES for o in (4, 8)), *(t + 8 * m for t in view.SMALL), P.BITRATE + 0x40 * m + 4)})
        for m in (0x30, 0x31):
            for table in view.SIZES:
                self.assertEqual(struct.unpack("<2I", sh.cpu.mem(table + 20 * m + 4, 8)), view.SHAPES["16:9"][2])

    def test_sizes(self):
        """whole blocks of 16 pixels, and the same field of view: twice and three times as many pixels"""
        for shape, ((w, h), two, three) in view.SHAPES.items():
            self.assertEqual(two, (2 * w, 2 * h))
            self.assertEqual(three[1], 3 * h)
            self.assertLess(abs(three[0] / three[1] - w / h), .03, shape)
            self.assertTrue(all(x % 16 == 0 for s in (two, three) for x in s))

    def test_scripts(self):
        for level in range(3):
            c = after(level)
            for a, v in view.numbers(STOCK, level).items():
                self.assertEqual(c.rw(a), v, hex(a))
        self.assertTrue(all(c.rw(a) == struct.unpack("<I", STOCK.bytes(a, 4))[0] for c in [after(0)] for a in view.numbers(STOCK, 1)))
        usual = after(None)
        self.assertTrue(all(usual.rw(a) == v for a, v in view.numbers(STOCK, view.USUAL).items()))

    def test_recordings_stay_as_they_are(self):
        """no table entry of a mode that films are recorded in"""
        films = {P.BITRATE + 0x40 * m + i for m in P.VIDEO_MODES for i in range(0x40)}
        for table, size in ((t, n) for ts, n in ((view.SIZES, 20), (view.SMALL, 8)) for t in ts):
            films |= {table + size * m + i for m in P.VIDEO_MODES for i in range(size)}
        self.assertFalse({a + i for a in view.numbers(STOCK, 1) for i in range(4)} & films)


class Battery(unittest.TestCase):
    def ask(self, percent, charging, steps=4):
        """the answer to camera/sx from the original's own code, after so many of the four new instructions"""
        c = CPU(bytes(STOCK.b))
        for i in (3, 2, 1, 0)[:steps]:
            c.ww(look.BATTERY + 4 * i, look.BATTERY_CODE[i])
        settings, state, out = 0xC4000000, 0xC08E6660, 0xC4200000
        c.put(settings, bytes(0x400))
        c.ww(0xC09E0140, settings)
        c.ww(0xC09E0174, percent)
        c.wb(state + 0x74, charging)
        c.wb(state + 0x44, 2)
        for a in (0xC010CC8C, 0xC033065C, 0xC01AC6AC, 0xC01AC74C, 0xC01ABA3C, 0xC0330674, 0xC0308514, 0xC030D2F4, 0xC013BE04, 0xC013E2B0, 0xC01749E0):
            c.hooks[a] = lambda c: 1
        c.call(0xC01381C4, out, limit=100000)
        return [c.rh(out + 2 + 2 * i) & 255 for i in range(56)]

    def test_percent(self):
        plain = self.ask(57, 0, 0)
        self.assertEqual((plain[19], plain[20]), (2, 0))
        for percent, bars in ((0, 0), (11, 0), (12, 1), (41, 1), (42, 2), (57, 2), (70, 2), (71, 3), (100, 3)):
            got, was = self.ask(percent, 0), self.ask(percent, 0, 0)
            self.assertEqual((got[19], got[20]), (bars, percent))
            self.assertEqual(got[:20] + [0] + got[21:], was)
        self.assertEqual(self.ask(80, 1)[19:21], [4, 80])

    def test_asked_while_it_is_being_written(self):
        """the four words are written one by one, and a phone may ask in between"""
        for steps in range(5):
            got = self.ask(57, 0, steps)
            self.assertIn(got[19], (0, 2))
            self.assertIn(got[20], (0, 57))
            self.assertEqual(got[21:], self.ask(57, 0, 0)[21:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
