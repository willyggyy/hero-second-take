"""Runs the camera's own exposure and picture-tuning code on the stock and on the changed image.

python firmware/tests/test_behaviour.py     (standard library only)"""
import re
import sys
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "tests")]
import build
import patches as P
from armemu import CPU, s32

HZ60, HZ50 = 1, 2
LUMA_NR = ("t0", "t1", "max", "radius", "3d", "spatial", "level")     # order in the camera's own debug line
RATES = [(24, HZ60), (30, HZ60), (48, HZ60), (60, HZ60), (100, HZ60), (120, HZ60), (25, HZ50), (30, HZ50), (50, HZ50), (60, HZ50)]
_images = {}


def image(kind):
    if not _images:
        _, stock = build.stock_firmware()
        _images["stock"] = bytes(stock.b)
        _images["new"] = bytes(P.apply(P.Image(stock.b), P.make(stock)).b)
        _images["iso1600"] = bytes(P.apply(P.Image(stock.b), P.make(stock, iso_limit=1600)).b)
    return _images[kind]


def exposure(job):
    """camera's exposure start-up (C054A50C): slowest shutter in seconds and number of steps in its light table"""
    kind, fps, hz = job
    cpu = CPU(image(kind))
    cpu.wb(P.AAA_STATIC + 0x38, hz)
    for a in (0xC010CC8C, 0xC010E504, 0xC0208C50, 0):
        cpu.hooks[a] = lambda c: 0
    cpu.call(0xC0162D24)
    cpu.call(0xC0209A60, P.AAA_LIVE, P.AAA_STATIC, 0x3974)

    def sensor_status(c):
        c.put(c.r[0], bytes(0x20))
        c.wh(c.r[0] + 4, fps)
        return 0
    cpu.hooks[0xC01318F0] = sensor_status
    cpu.call(0xC054A50C, limit=6_000_000)
    return job, cpu.rh(0xC07FC9C8 + 0x24), cpu.rh(0xC0D89684 + 0xE)


def picture(job):
    """camera's video tuning function (C0512B34) with its own debug print switched on"""
    kind, setname, table, stop = job
    cpu, lines = CPU(image(kind)), []
    cpu.wb(0xC0D2875C, 1)
    cpu.wb(0xC0D2875D, 1)

    def show(c):
        n = iter(range(1, 99))
        lines.append(re.sub(r"%(\d*)d", lambda m: ("%" + m.group(1) + "d") % s32((lambda i: c.r[i] if i < 4 else c.rw(c.r[13] + 4 * (i - 4)))(next(n))), c.cstr(c.r[0])))
        return 0
    cpu.hooks[0xC010CC8C], cpu.hooks[0xC010E504] = show, lambda c: 0
    cpu.call(0xC0512B34, 1024 * stop, 0x1000, 0x1000, 0x1000, 0, P.TUNE_SETS[setname] + P.TUNE_HEAD + P.TUNE_TABLE * table, limit=6_000_000)
    got = {}
    for text in lines:
        m = re.match(r"\s*nf_index:\s*\d+, (\w+?):\s*(.*)", text)
        if m:
            got.setdefault(m.group(1), [int(x) for x in re.findall(r"-?\d+", m.group(2))])
    return job, got


class Exposure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        jobs = [(k, *r) for k in ("stock", "new") for r in RATES] + [("iso1600", 30, HZ60), ("iso1600", 60, HZ60)]
        with ProcessPoolExecutor(6) as ex:
            cls.r = {j: (s, n) for j, s, n in ex.map(exposure, jobs)}

    def test_slowest_shutter_is_one_stop_faster_up_to_60_fps(self):
        print()
        for r in RATES:
            a, b = self.r[("stock", *r)][0], self.r[("new", *r)][0]
            print(f"   {r[0]:3d} fps, {'60' if r[1] == HZ60 else '50'} Hz light: slowest shutter {(b - a) / 128:+.2f} stop")
            if r[0] <= 60:
                self.assertEqual(abs(a - b), 128, r)

    def test_iso_limit_shortens_the_light_table(self):
        for fps in (30, 60):
            self.assertEqual(self.r[("new", fps, HZ60)][1] - self.r[("iso1600", fps, HZ60)][1], 256)
            self.assertEqual(self.r[("new", fps, HZ60)][0], self.r[("iso1600", fps, HZ60)][0])


class Picture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        jobs = [(k, s, t, n) for k in ("stock", "new") for s in P.TUNE_SETS for t in P.TABLES for n in range(8)]
        with ProcessPoolExecutor(6) as ex:
            cls.r = dict(ex.map(picture, jobs, chunksize=8))

    def pairs(self, setname):
        for t in P.TABLES:
            for n in range(8):
                yield t, n, self.r[("stock", setname, t, n)], self.r[("new", setname, t, n)]

    def test_protune_gets_half_of_the_standard_sharpening(self):
        for t, n, old, new in self.pairs("protune"):
            ref = self.r[("stock", "standard", 0, max(0, n - 2))]["sharp_max_change_a"]
            self.assertEqual(old["sharp_max_change_a"], [0, 0])
            self.assertEqual(new["sharp_max_change_a"], [(x + 1) // 2 for x in ref], (t, n))

    def test_standard_sharpening_is_that_of_two_stops_less(self):
        for t, n, old, new in self.pairs("standard"):
            own, ref = (self.r[("stock", "standard", k, max(0, n - 2))]["sharp_max_change_a"] for k in (t, 0))
            for a, b, x, r in zip(old["sharp_max_change_a"], new["sharp_max_change_a"], own, ref):
                self.assertEqual(b, max(x, r) if t in (1, 2) else x, (t, n))
                self.assertGreaterEqual(b, a, (t, n))

    def test_smoothing_is_that_of_two_stops_less(self):
        """within a picture; what is averaged over time stays stock"""
        for s in P.TUNE_SETS:
            for t in P.TABLES:
                for n in range(8):
                    new, same, less = (self.r[k]["mctf"] for k in (("new", s, t, n), ("stock", s, t, n), ("stock", s, t, max(0, n - 2))))
                    for i, name in enumerate(LUMA_NR, 1):
                        self.assertEqual(new[i], less[i] if name in ("radius", "3d", "level") else same[i], (s, t, n, name))
                        self.assertLessEqual(new[i], same[i], (s, t, n, name))

    def test_low_iso_picture_keeps_its_noise_settings(self):
        for s in P.TUNE_SETS:
            for t, n, old, new in self.pairs(s):
                if n < 2:
                    self.assertEqual(old["mctf"], new["mctf"])

    def test_everything_else_stays(self):
        for s in P.TUNE_SETS:
            for t, n, old, new in self.pairs(s):
                for k in old:
                    if k not in ("mctf", "sharp_max_change_a"):
                        self.assertEqual(old[k], new[k], (s, t, n, k))


class Reload(unittest.TestCase):
    """The picture code works on a copy of the tables.  The first step of a recording makes it anew (C0429998 ->
    C02F5CF4 -> C02FD580 -> image command C5001013 -> C04A85DC), so changes made while the camera runs are used."""
    COPY, SETS = 0xC0B834EC, {0: (0xC07BE408, "protune"), 1: (0xC07BE410, "standard")}

    def cpu(self):
        cpu = CPU(image("new"))
        for a in (0xC010CC8C, 0xC010E504):
            cpu.hooks[a] = lambda c: 0
        return cpu

    def test_a_recording_hands_the_right_set_to_the_loader(self):
        for which, (entry, _) in self.SETS.items():
            for mode in (1, 2, 43, 42, 31):
                cpu, sent = self.cpu(), []
                cpu.hooks[0xC02EC074] = lambda c: (sent.append(tuple(c.r[:3])), 0)[1]
                cpu.call(0xC02FD580, mode, which)
                self.assertEqual(sent[0], (0xC5001013, 1, entry))

    def test_the_copy_holds_every_change(self):
        for entry, name in self.SETS.values():
            cpu, base = self.cpu(), P.TUNE_SETS[name]
            self.assertEqual(cpu.call(0xC04A85DC, 1, entry, limit=3_000_000), 0)
            mine = [p for p in P.make(build.stock_firmware()[1]) if base <= p.addr < base + 6 * P.TUNE_TABLE]
            self.assertEqual({p.group for p in mine}, {"sharpness", "detail"})
            for p in mine:
                self.assertEqual(cpu.mem(self.COPY + p.addr - base, len(p.data)), p.data, p.note)
            for table in P.TABLES:
                cpu.call(0xC04AF124, table, 0xC3000000)
                self.assertEqual(cpu.rw(0xC3000000), self.COPY + table * P.TUNE_TABLE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
