"""The numbers for the live picture (firmware/src/view.py), the battery level in percent (look.BATTERY) and what becomes of a
camera that hangs (look.HANG).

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
from armemu import CPU, Stop
from camshell import Shell

STOCK = build.stock_firmware()[1]


def after(*level):
    """the camera's memory once the scripts of these levels have run in its own shell, one after the other"""
    files = {"d:\\h3b\\" + n: t.encode() for n, t in view.files(STOCK).items()} | {"d:\\autoexec.ash": b"".join(b"d:\\h3b\\view%d.ash\n" % v for v in level)}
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
        self.assertEqual(struct.unpack("<5I", STOCK.bytes(view.GROUP[0] - 12, 20)), (0x0102000A, 1, 1, 8, 8))

    def test_the_makers_own_command_writes_to_the_same_places(self):
        """`t app 720pvf`, run from the image"""
        sh = Shell(bytes(STOCK.b), {"d:\\autoexec.ash": b"t app 720pvf\n"}).boot()
        places = set(view.numbers(STOCK, 3))
        changed = {a for a in range(0xC0624100, 0xC0628000, 4) if sh.cpu.mem(a, 4) != STOCK.bytes(a, 4)}
        self.assertEqual({a for a in changed if a > 0xC0625000}, {a for a in places for m in (0x30, 0x31) if a in (
            *(t + 20 * m + o for t in view.SIZES for o in (4, 8)), *(t + 8 * m for t in view.SMALL), P.BITRATE + 0x40 * m + 4)})
        for m in (0x30, 0x31):
            for table in view.SIZES:
                self.assertEqual(struct.unpack("<2I", sh.cpu.mem(table + 20 * m + 4, 8)), view.SHAPES["16:9"][2])

    def test_sizes(self):
        """whole blocks of 16 pixels, and the same field of view: twice and three times as many lines"""
        for shape, ((w, h), two, three) in view.SHAPES.items():
            self.assertEqual(two, (2 * w, 2 * h))
            self.assertEqual(three[1], 3 * h)
            self.assertLess(abs(three[0] / three[1] - w / h), .03, shape)
            self.assertTrue(all(x % 16 == 0 for s in (two, three) for x in s))

    def test_scripts(self):
        """each takes the place of the one before, and 0 is the camera as it was"""
        for levels in ((1,), (4, 2), (3, 4), (2, 1), (4, 0)):
            c, want = after(*levels), view.numbers(STOCK, levels[-1])
            self.assertEqual({a: c.rw(a) for a in want}, want, levels)
        self.assertEqual({a: c.rw(a) for a in want}, {a: struct.unpack("<I", STOCK.bytes(a, 4))[0] for a in want})
        self.assertEqual({frozenset(view.numbers(STOCK, n)) for n in (0, *view.LEVELS)}, {frozenset(want)})

    def test_as_quick_as_they_say(self):
        """the sensor is read as in a film with the same view: what the way for that mode leads to, and the rate that stands in both tables"""
        word = lambda a: struct.unpack("<I", STOCK.bytes(a, 4))[0]
        for level, pace in ((2, 60), (4, 120)):
            new = view.numbers(STOCK, level)
            for mode, film in view.QUICK[pace].items():
                self.assertIn(film, P.VIDEO_MODES)
                self.assertEqual(new[view.SENSOR + 4 * mode], word(view.SENSOR + 4 * film))
                self.assertEqual([new[t + 20 * mode + 16] for t in view.SIZES], [word(t + 20 * film + 16) for t in view.SIZES])

    def test_the_buffer(self):
        """three instructions of the camera that make a size in bits: 0x1F00000 in the original"""
        def size(words):
            c = CPU(bytes(STOCK.b))
            for a, w in words.items():
                c.ww(a, w)
            c.r[0] = c.r[1] = 0
            for a in view.BUFFER:
                c.r[15] = a
                c.step()
            return c.r[1], c.r[0]
        self.assertEqual(size({}), size(view.numbers(STOCK, 0)))
        for level, (_, _, _, _, room) in view.LEVELS.items():
            self.assertEqual(size(view.numbers(STOCK, level))[0], room)

    def test_much_moves(self):
        """the files that the camera packs the live picture into have 512 kB of room.  One write too many was a broken card to it, and it began again"""
        def pack(words, times=17, size=36096):
            c, room, said, copied = CPU(bytes(STOCK.b)), 0xC4000000, [], []
            for a, w in words.items():
                c.ww(a, w)
            c.hooks[0xC010CC8C] = lambda c: said.append(c.cstr(c.r[0])) or 0
            c.hooks[0xC0209A60] = lambda c: copied.append((c.r[0] - room, c.r[2])) or c.r[0]        # memcpy
            c.ww(0xC091235C, room)
            for i, v in enumerate((7, 0, room)):                                                    # the open file, its length, where the next bytes go
                c.ww(0xC0912368 + 4 * i, v)
            wrote = [c.call(0xC02B0B9C, 0xC4100000, 1, size, 7) for _ in range(times)]
            self.assertLessEqual(max(a + n for a, n in copied), 0x80000)
            return wrote, c.rw(0xC091236C), len(said)
        self.assertEqual(pack({}), ([36096] * 14 + [18944, 0, 0], 0x80000, 3))                      # just what its log says
        for level in view.LEVELS:
            self.assertEqual(pack(view.numbers(STOCK, level)), ([36096] * 17, 0x80000, 0))
        self.assertEqual(pack(view.numbers(STOCK, 0)), pack({}))

    def test_recordings_stay_as_they_are(self):
        """no table entry of a mode that films are recorded in"""
        films = {P.BITRATE + 0x40 * m + i for m in P.VIDEO_MODES for i in range(0x40)}
        for table, size in ((t, n) for ts, n in ((view.SIZES, 20), (view.SMALL, 8)) for t in ts):
            films |= {table + size * m + i for m in P.VIDEO_MODES for i in range(size)}
        self.assertFalse({a + i for a in view.numbers(STOCK, 4) for i in range(4)} & films)
        self.assertFalse(set(view.MODES) & set(P.VIDEO_MODES))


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


class Hang(unittest.TestCase):
    def watch(self, alive, ours=True, seconds=200):
        """the camera's own watchman, second by second -> what it does, and when"""
        c, did, now = CPU(bytes(STOCK.b)), [], [0]
        c.maps.append((0xF100C000, 0xF100D000))
        if ours:
            for line in look.live_script().splitlines():
                if line.startswith("writel"):
                    c.ww(*(int(x, 16) for x in line.split()[1:]))

        def wait(c):
            now[0] += c.r[0] == 1000
            if now[0] > seconds:
                raise Stop
            return 0

        def end(what):
            def do(c):
                did.append(what)
                raise Stop
            return do

        def asks(c):
            if c.r[0] == 0xE808000C and alive:
                c.call(0xC02A0EF4, sp=0xCE000000)                                    # what the main program does with this message
            return 0

        def pause(c):
            if c.rw(0xF100C008) == 0x4755:                                                      # the clock in the chip was told to count from the new number
                did.append("reset after %g ms" % (c.rw(0xF100C004) / 27000))
                raise Stop
            return wait(c)

        for a in (0xC010CC8C, 0xC010E504, 0xC010E588, 0xC011A228):
            c.hooks[a] = lambda c: 0
        c.hooks.update({0xC010B950: pause, 0xC02F23C4: asks, 0xC0323DAC: lambda c: did.append((now[0], "film ended")), 0xC01AA330: lambda c: did.append(c.cstr(c.r[0]).strip()),
                        0xC0338AD4: lambda c: did.append("%d flashes" % c.r[0]), 0xC01ACBA4: end("off"), 0xC012EE14: lambda c: 27000000})
        c.call(0xC02A1054)
        self.assertEqual(struct.unpack("<2I", c.mem(0xC0621164, 8)), (1, 60))
        try:
            c.call(0xC02A0D24, limit=10_000_000)
        except Stop:
            pass
        return did

    def test_it_starts_again(self):
        self.assertEqual(self.watch(False, ours=False), [(60, "film ended"), "date >>d:\\swdg.log", "7 flashes", "off"])
        self.assertEqual(self.watch(False), [(60, "film ended"), "date >>d:\\swdg.log", "7 flashes", "reset after 1 ms"])

    def test_a_camera_that_answers_is_left_alone(self):
        self.assertEqual(self.watch(True), [])

    def test_the_place_is_the_right_one(self):
        bl = lambda to: struct.pack("<I", 0xEB << 24 | (to - look.HANG - 8 >> 2) & 0xFFFFFF)
        self.assertEqual(STOCK.bytes(look.HANG, 4), bl(0xC01ACBA4))
        self.assertEqual(struct.pack("<I", look.HANG_CODE), bl(0xC011E97C))


if __name__ == "__main__":
    unittest.main(verbosity=2)
