"""runs the parts side by side: python firmware/tests/run_all.py"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = [
    ("test_card_and_flash.py", "CardAllOptions"),
    ("test_card_and_flash.py", "Card"),
    ("test_card_and_flash.py", "Profiles.test_night2"),
    ("test_card_and_flash.py", "Profiles.test_night8"),
    ("test_card_and_flash.py", "Profiles.test_max"),
    ("test_card_and_flash.py", "Profiles.test_clean"),
    ("test_card_and_flash.py", "Profiles.test_crisp"),
    ("test_card_and_flash.py", "Profiles.test_wide"),
    ("test_card_and_flash.py", "Profiles.test_names"),
    ("test_card_and_flash.py", "Profiles.test_plain"),
    ("test_card_and_flash.py", "Profiles.test_looks_do_not_interfere"),
    ("test_card_and_flash.py", "Compare"),
    ("test_card_and_flash.py", "RealCamera"),
    ("test_card_and_flash.py", "Flash"),
    ("test_behaviour.py", "Exposure"),
    ("test_behaviour.py", "Picture"),
    ("test_behaviour.py", "Reload"),
    ("test_start.py", "Start.test_every_profile"),
    ("test_start.py", "Start.test_something_new"),
    ("test_start.py", "Start.test_a_camera_that_does_not_bear_it"),
    ("test_start.py", "TooLate"),
    ("test_view.py", "Tables"),
    ("test_live.py", "Questions"),
    ("test_live.py", "Memory"),
    ("test_live.py", "Pictures"),
    ("test_view.py", "Battery"),
    ("test_view.py", "Hang"),
    ("test_look.py", "SwitchingOn"),
    ("test_look.py", "BrokenFiles"),
    ("test_look.py", "Noise.test_films"),
    ("test_look.py", "Noise.test_photos"),
    ("test_look.py", "Noise.test_beyond_the_highest_iso"),
    ("test_look.py", "Sharpness"),
    ("test_look.py", "Light"),
]


def part(x):
    r = subprocess.run([sys.executable, os.path.join(HERE, x[0]), x[1]], capture_output=True)
    return x[1], r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").strip().splitlines()


if __name__ == "__main__":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    bad = 0
    with ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 2)) as pool:
        for name, code, out in pool.map(part, PARTS):
            bad += code != 0
            print("%-34s %s" % (name, " ".join(out[-3:]).strip("- ") if code == 0 else "\n" + "\n".join(out[-40:])), flush=True)
    sys.exit(bad)
