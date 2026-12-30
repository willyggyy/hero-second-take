"""python firmware/tests/test_card_and_flash.py     (standard library only, about half a minute)"""
import json
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "tests")]
import build
import look
import package
import patches as P
import sdcard
import view
from camshell import LAMPS, Shell


CUBES = {f"z:\\a5s_cc_3d_color_0_{kind}_{i}.bin": bytes([first + i]) * look.CUBE for kind, first in (("still", 0x10), ("hiiso", 0x20)) for i in range(5)}


OWN_NOTES = {0xC07BE2E8, look.LOADED + 4, 0xC07BE2FC}      # written by the camera itself whenever it reads its colours


def for_the_app():
    """what only the card brings: it reads the colours once more to save them for the app, tells the battery level, and starts again when it hangs (test_look.py, test_view.py)"""
    return {look.LOADED} | {look.BATTERY + 4 * i for i in range(4)} | {look.HANG}


def shell(stock, files):
    sh = Shell(bytes(stock.b), {**CUBES, **{"d:\\" + k.replace("/", "\\"): v for k, v in files.items()}})
    sh.stubs["ver"] = lambda av: None
    return sh


def run_card(stock, files):
    """run autoexec.ash in the camera's own shell and return the shell"""
    return shell(stock, files).boot()


def complaints(sh):
    """what the shell did not like; that no look was chosen yet is all right"""
    text = "".join(sh.console).replace("-ambsh: d:\\h3b\\look.ash: command not found!\n", "")
    said = {s for k, s in sh.log if k == "parser" and not s.startswith("Z:\\A5S_CC_3d_color_0_")}      # those are names of files that it reads
    return [w for w in ("Usage", "not found") if w in text] + sorted(said - {"ok", "cannot load file 'd:\\h3b\\look.ash'!"})


def commands(sh):
    return [" ".join(av) for k, av in sh.log if k == "cmd"]


def lamp_changes(sh):
    return [LAMPS[e[1:]] for e in sh.effects if e[0] == "pin" and e[1:] in LAMPS]


def image_differences(sh, image):
    out = []
    for k, page in sh.cpu.pages.items():
        a = k << 12
        if P.BASE <= a < P.BASE + len(image):
            o = a - P.BASE
            part = image[o:o + 4096]
            out += [a + i for i in range(len(part)) if part[i] != page[i]]
    return out


class Flash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.stock = build.stock_firmware()
        cls.files, cls.changes = build.flash_files()
        cls.new = cls.files[package.NAME]

    def test_every_section_checksum(self):
        s = package.sections(self.new)
        self.assertEqual(len(s), 9)
        for x in s:
            self.assertEqual(zlib.crc32(self.new[x.body:x.body + x.length]), x.crc)

    def test_only_intended_bytes_differ(self):
        self.assertEqual(len(self.new), len(self.data))
        m = package.main_section(self.data)
        allowed = {m.body + p.addr - P.BASE + i for p in self.changes for i in range(len(p.data))} | set(range(m.offset, m.offset + 4))
        differ = [i for i in range(0, len(self.data), 4096) if self.data[i:i + 4096] != self.new[i:i + 4096]]
        differ = {j for i in differ for j in range(i, min(i + 4096, len(self.data))) if self.data[j] != self.new[j]}
        self.assertTrue(differ <= allowed)
        for p in self.changes:
            o = m.body + p.addr - P.BASE
            self.assertEqual(self.new[o:o + len(p.data)], p.data, p.note)

    def test_changes_are_data_not_code(self):
        for p in self.changes:
            self.assertGreaterEqual(p.addr, 0xC0600000, p.note)

    def test_what_keeps_its_bitrate(self):
        """the small streams, and 240 pictures a second: with more the coder does not keep up and the camera hangs"""
        a, b = P.Image(self.stock.b), P.apply(P.Image(self.stock.b), self.changes)
        named = lambda *rate: [k for k, v in P.VIDEO_MODES.items() if v.endswith(rate)]
        self.assertEqual((named("p240"), named("p100", "p120")), (list(P.BITRATE_KEPT), list(P.BITRATE_PROTUNE)))
        for mode in P.BITRATE_PROTUNE:
            self.assertEqual({b.f32(P.bitrate_addr(mode, slot)) for slot in ("normal", "protune")}, {a.f32(P.bitrate_addr(mode, "protune"))})
        for mode in (*range(15, 19), *range(44, 54), *P.BITRATE_KEPT):
            at = P.BITRATE + 0x40 * mode
            self.assertEqual(a.bytes(at, 0x40), b.bytes(at, 0x40))


class Card(unittest.TestCase):
    options, extras = {}, {}

    @classmethod
    def setUpClass(cls):
        _, cls.stock = build.stock_firmware()
        cls.files = build.card_files(cls.options, cls.extras)
        cls.changes = P.make(cls.stock, **cls.options)
        cls.sh = run_card(cls.stock, cls.files)

    def test_text_rules(self):
        for name, data in self.files.items():
            if not name.endswith(".ash"):
                continue
            self.assertNotIn(b"\r", data, name)
            self.assertLessEqual(data.count(b"\n"), 200, name)
            self.assertEqual(name, name.lower())
            self.assertTrue(all(len(x) <= n for x, n in zip(name.split("/")[-1].split("."), (8, 3))), name)

    def test_same_memory_as_flash_version(self):
        new = P.apply(P.Image(self.stock.b), self.changes)
        self.sh.cpu.ww(0xC0616870, self.stock.bytes(0xC0616870, 4)[0])
        diff = [a for a in image_differences(self.sh, bytes(new.b)) if not self.shell_state(a)]
        self.assertEqual({a & ~3 for a in diff} - for_the_app() - OWN_NOTES, set())

    @staticmethod
    def shell_state(a):
        """the shell's own list of commands and script reader variables"""
        return 0xC0620140 <= a < 0xC0620700 or a in range(0xC0616870, 0xC0616874)

    def test_live_exposure_values(self):
        for p in self.changes:
            if p.live:
                self.assertEqual(self.sh.cpu.mem(p.live, len(p.data)), p.data, p.note)

    def test_no_complaints_from_the_camera(self):
        self.assertEqual(complaints(self.sh), [])

    def test_the_mode_is_left_alone(self):
        """a recording loads the new values by itself; only the night photos need another mode"""
        self.assertEqual([e[1] for e in self.sh.effects if e[0] == "mode"], ["photo"] if "night" in self.extras else [])

    def test_every_test_command_does_something(self):
        """the light for "applied" was once a lamp that this camera cannot switch: the command was accepted, nothing lit up"""
        app = {c for c in commands(self.sh) if c.startswith("t app ")}
        for line in sorted(app):
            sh = Shell(bytes(self.stock.b), {"d:\\autoexec.ash": (line + "\n").encode()}).boot()
            self.assertTrue(sh.effects or sh.console, line)
            self.assertNotIn("Usage", "".join(sh.console), line)

    def test_lights_flash_when_done(self):
        self.assertEqual(lamp_changes(self.sh)[:12], ["front", "back"] * 6)
        cmds = commands(self.sh)
        first = cmds.index("t app led red_front on 200")
        self.assertIn("d:\\h3b\\log.ash", cmds[:first])
        self.assertFalse([c for c in cmds[first:] if c.startswith("write")])

    def test_log_says_what_the_app_expects(self):
        log = self.sh.files["d:\\h3b\\log.txt"].decode().split("\n")
        ident = next(x[8:] for x in log if x.startswith("profile "))
        self.assertEqual(ident, "own" if self.options else "std")
        want = next(p for p in json.loads(self.files["h3b/profiles.json"]) if p["id"] == ident)["check"]
        for text, value in want.items():
            if "in use" not in text:              # the camera fills these at its start, which the test cannot play
                self.assertEqual(log[log.index(text) + 1], value, text)


class CardAllOptions(Card):
    options = {"bitrate": "experimental", "iso_limit": 1600, "protune_sharpness": "high"}
    extras = {"superview": {}, "night": {"seconds": 4, "iso": 400}, "autorec": {"delay": 30, "seconds": 90}}

    def test_extras_run_after_the_log(self):
        cmds = commands(self.sh)
        tail = cmds[len(cmds) - cmds[::-1].index("t app led red_back on 200"):]
        self.assertEqual(tail, ["t ia2 -warp 1", "t app appmode photo", "sleep 2", "t ia2 -ae still_exp 400 128 0",
                                "sleep 30", "t app button shutter PR", "sleep 90", "t app button shutter PR", "sleep 5", "t app button power P", "sleep 4", "t app button power R",
                                "sleep 30", "d:\\h3b\\good.ash", "sleep 0"])


class RealCamera(unittest.TestCase):
    """what a HERO3 Black wrote on its card (copied from it on 2026-12-25; its own clock said 2013)"""

    def test_standard_profile_was_applied(self):
        real = ROOT / "firmware" / "tests" / "real"
        self.assertIn('"HD3.03.03.00"', (real / "version.txt").read_text())
        log = (real / "std_log.txt").read_text().split("\n")
        want = next(p for p in json.loads(build.card_files({}, {})["h3b/profiles.json"]) if p["id"] == "std")["check"]
        self.assertEqual(len(want), 9)
        for text, value in want.items():
            if not text.startswith(("sharpness, standard", "smoothing")):          # tuned again after this log was written
                self.assertEqual(log[log.index(text) + 1], value, text)
        self.assertIn("profile std", log)


class Compare(unittest.TestCase):
    """two starts by hand: the first keeps the original picture, the second one uses the standard profile"""

    @classmethod
    def setUpClass(cls):
        cls.stock = build.stock_firmware()[1]
        cls.files = build.card_files({}, {})
        cls.std = cls.files["autoexec.ash"]
        cls.files["autoexec.ash"] = cls.files["h3b/compare.ash"]
        cls.first = run_card(cls.stock, cls.files)
        cls.second = shell(cls.stock, {})
        cls.second.files = {k: bytearray(v) for k, v in cls.first.files.items()}
        cls.second.boot()

    def test_no_complaints(self):
        for sh in (self.first, self.second):
            self.assertEqual(complaints(sh), [])

    def test_the_first_start_changes_nothing(self):
        self.assertEqual(self.files["autoexec.ash"].split(b"\n")[1], b"# profile compare")
        self.assertEqual(self.first.effects, [])
        self.assertEqual([a for a in image_differences(self.first, bytes(self.stock.b)) if not Card.shell_state(a)], [])
        self.assertNotIn("d:\\h3b\\live.ash", commands(self.first))

    def test_the_second_start_is_the_standard_profile(self):
        self.assertEqual(bytes(self.first.files["d:\\autoexec.ash"]), self.std)
        self.assertEqual(bytes(self.second.files["d:\\autoexec.ash"]), self.std)
        new = P.apply(P.Image(self.stock.b), P.make(self.stock))
        for p in P.make(self.stock):
            self.assertEqual(self.second.cpu.mem(p.addr, len(p.data)), new.bytes(p.addr, len(p.data)), p.note)
        self.assertEqual(lamp_changes(self.second), ["front", "back"] * 6)
        self.assertFalse([e for e in self.second.effects if e[0] in ("mode", "button")])

    def test_the_log_tells_the_two_starts_apart(self):
        checks = {p["id"]: p["check"] for p in json.loads(self.files["h3b/profiles.json"])}
        for sh, ident in ((self.first, "compare"), (self.second, "std")):
            log = sh.files["d:\\h3b\\log.txt"].decode().split("\n")
            self.assertEqual([x for x in log if x.startswith("profile ")], ["profile " + ident])
            for text, value in checks[ident].items():
                if "in use" not in text:
                    self.assertEqual(log[log.index(text) + 1], value, text)
        self.assertNotEqual(checks["compare"], checks["std"])


class Profiles(unittest.TestCase):
    """every profile that can be chosen in the app, run in the camera's own shell"""

    def run_profile(self, ident):
        stock = build.stock_firmware()[1]
        files = build.card_files({}, {})
        profile = next(p for p in json.loads(files["h3b/profiles.json"]) if p["id"] == ident)
        files["autoexec.ash"] = files["h3b/%s.ash" % ident]
        sh = run_card(stock, files)
        self.assertEqual(complaints(sh), [])
        log = sh.files["d:\\h3b\\log.txt"].decode().split("\n")
        self.assertIn("profile " + ident, log)
        for text, value in profile["check"].items():
            if "in use" not in text:
                self.assertEqual(log[log.index(text) + 1], value, text)
        return sh

    def test_names(self):
        self.assertEqual([p["id"] for p in json.loads(build.card_files({}, {})["h3b/profiles.json"])], ["std", "clean", "crisp", "max", "night2", "night8", "plain", "wide", "compare"])

    def test_clean(self): self.run_profile("clean")
    def test_crisp(self): self.run_profile("crisp")
    def test_max(self): self.run_profile("max")

    def test_night2(self): self.assertIn("t ia2 -ae still_exp 400 256 0", commands(self.run_profile("night2")))
    def test_night8(self): self.assertIn("t ia2 -ae still_exp 200 1 0", commands(self.run_profile("night8")))

    def test_wide(self): self.assertIn("t ia2 -warp 1", commands(self.run_profile("wide")))

    def test_plain(self):
        """nothing is changed but the battery level: colours and live picture stay as they are until another one is chosen in the app"""
        stock = build.stock_firmware()[1]
        diff = [a for a in image_differences(self.run_profile("plain"), bytes(stock.b)) if not Card.shell_state(a)]
        self.assertEqual({a & ~3 for a in diff} - OWN_NOTES - {look.LOADED}, for_the_app() - {look.LOADED})

    def test_looks_do_not_interfere(self):
        """no profile changes a place that belongs to the app's looks"""
        files = build.card_files({}, {})
        places = lambda names: {int(x.split()[1], 16) & ~3 for n in names for x in files[n].decode().splitlines() if x.startswith("write")}
        looks = places(["h3b/live.ash", "h3b/own.ash"]) | {int(x.split()[2], 16) & ~3 for x in files["h3b/fine.txt"].decode().splitlines() if " write" in x}
        views = [places([f"h3b/view{n}.ash"]) for n in range(6)]
        self.assertEqual(views, [views[0]] * len(views))
        others = places([n for n in files if n.endswith(".ash") and n.split("/")[-1] not in ("live.ash", "own.ash") and "/view" not in n])
        self.assertGreater(min(len(looks), len(others), len(views[0])), 30)
        self.assertFalse(looks & others or looks & views[0] or others & views[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
