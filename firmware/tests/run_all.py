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
    ("test_card_and_flash.py", "Compare"),
    ("test_card_and_flash.py", "RealCamera"),
    ("test_card_and_flash.py", "Flash"),
    ("test_behaviour.py", "Exposure"),
    ("test_behaviour.py", "Picture"),
    ("test_behaviour.py", "Reload"),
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
