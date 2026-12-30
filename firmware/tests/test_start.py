"""A whole start of the camera, with its own rules for tasks, and why nothing is begun later.

python firmware/tests/test_start.py     (standard library only, about half a minute)"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "tests")]
import build
import look
from camshell import Running, Starved
from test_look import OWN, STOCK, STOCK_CUBES, MINE, cubes, script, set_up

SHELL, CARD = "the camera's own shell", build.card_files({}, {})
H = "d:\\h3b\\"


def camera(profile="std", seconds=60, **more):
    """switched on with our card in it, for so long.  more: files in h3b"""
    files = {"d:\\" + k.replace("/", "\\"): v for k, v in CARD.items()} | {H + k.replace("_", "."): v for k, v in more.items()}
    files["d:\\autoexec.ash"] = CARD[f"h3b/{profile}.ash"]
    sh = Running(bytes(build.stock_firmware()[1].b), files | STOCK_CUBES)
    sh.stubs["ver"] = lambda av: None
    set_up(sh)
    return sh.power_on(seconds)


class Start(unittest.TestCase):
    def test_every_profile(self):
        """the script comes to its end, every job gives its memory back, and then the camera's own shell waits for keys"""
        for p in json.loads(CARD["h3b/profiles.json"]):
            sh = camera(p["id"])
            self.assertEqual([x.name for x in sh.waiting.values()], [SHELL], p["id"])
            self.assertEqual((sh.history[-1][1:], sh.history[-2][1:]), (("begins", SHELL), ("ends", "d:\\autoexec.ash")), p["id"])
            self.assertEqual(len(sh.jobs) - len(set(sh.freed) & set(sh.jobs)), 1, p["id"])
            self.assertEqual((sh.refused, sh.files[H + "now.txt"]), (0, b"none\n"), p["id"])
            self.assertLess(sh.history[-2][0], 45_000, p["id"])                                   # ms
            self.assertFalse([w for w in ("Usage", "not found") if w in "".join(sh.console).replace("d:\\h3b\\look.ash: command not found!", "")], p["id"])
            self.assertLess(sh.most, 900_000, p["id"])                                            # bytes of the camera's heap at a time.  880754 have run on a real one

    def test_something_new(self):
        """what app/api.sh writes when a look is chosen.  It is in use and has first taken itself away.  After half a minute it stays"""
        own = script("own", (6, 3, 3), "film.100").encode()
        new = {"look_on": own, **MINE,
               "look_ash": b"echo sleep 0 > d:\\h3b\\look.ash\n" + own + b"echo cp d:\\h3b\\look.on d:\\h3b\\look.ash > d:\\h3b\\good.ash\n"}
        for seconds, lasts in ((20, False), (60, True)):
            sh = camera(seconds=seconds, **new)
            self.assertEqual((sh.files[H + "now.txt"], cubes(sh), sh.refused, sh.files[H + "look.ash"] == own), (b"film.100\n", OWN, 0, lasts))
            after = camera(**{k.replace(".", "_"): bytes(v) for k, v in ((k[len(H):], v) for k, v in sh.files.items() if k.startswith(H))})
            self.assertEqual((after.files[H + "now.txt"], cubes(after)), (b"film.100\n", OWN) if lasts else (b"none\n", STOCK))
            self.assertEqual((after.files[H + "good.ash"], after.files[H + "look.ash"] == own), (b"sleep 0\n", lasts))

    def test_a_camera_that_does_not_bear_it(self):
        """it stops in the middle of our script: the next start is without what was new"""
        sh = camera(look_ash=b"echo sleep 0 > d:\\h3b\\look.ash\nsleep 9999\n")
        self.assertNotIn(SHELL, [x[2] for x in sh.history])
        after = camera(look_ash=bytes(sh.files[H + "look.ash"]))
        self.assertEqual((after.history[-1][2], after.files[H + "now.txt"]), (SHELL, b"none\n"))


class TooLate(unittest.TestCase):
    """1.2 and 1.3 let the camera run a script when something was chosen in the app: it froze and restarted itself (26 December 2026)"""

    def test_a_script_begun_later(self):
        sh = camera()
        sh.files[H + "later.ash"] = b"echo hello > d:\\h3b\\later.txt\n"
        sh.script(H + "later.ash")
        turns = sh.linux
        with self.assertRaises(Starved):
            sh.go(20)
        self.assertEqual((sh.linux, sh.files.get(H + "later.txt", b"")), (turns, b""))
        self.assertGreater(sh.refused, 1000)

    def test_the_same_during_the_start(self):
        sh = Running(bytes(build.stock_firmware()[1].b), {H + "later.ash": b"echo hello > d:\\h3b\\later.txt\n"})
        sh.script(H + "later.ash")
        self.assertEqual((sh.go(5).files[H + "later.txt"], sh.refused), (b"hello\n", 0))

    def test_nothing_does_it(self):
        """/usr/bin/SendToItron is the way from Linux to the main system, and no script of ours changes the code that listens there"""
        for f in ("api.sh", "start.sh", "index.html"):
            self.assertNotIn("SendToItron", (ROOT / "app" / f).read_text(encoding="utf-8"), f)
        for name, text in CARD.items():
            for line in text.decode().splitlines() if name.endswith((".ash", ".txt")) else ():
                at = next((int(x, 16) for x in line.split() if x.startswith("0x") and "write" in line), 0)
                self.assertFalse(0xC0334000 <= at < 0xC0335000, (name, line))


if __name__ == "__main__":
    unittest.main(verbosity=2)
