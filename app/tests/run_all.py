"""runs the parts side by side: python app/tests/run_all.py"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = [
    ("test_app.py", "Card.test_timer"),
    ("test_app.py", "Card.test_asleep"),
    ("test_app.py", "Card.test_profiles"),
    ("test_app.py", "Card.test_commands"),
    ("test_app.py", "Card.test_album"),
    ("test_app.py", "Card.test_days"),
    ("test_app.py", "Card.test_a_full_card"),
    ("test_app.py", "Card.test_a_picture_out_of_a_film"),
    ("test_app.py", "Card.test_a_busy_list"),
    ("test_app.py", "Card.test_battery"),
    ("test_app.py", "Card.test_another_live_picture"),
    ("test_app.py", "Card.test_pictures"),
    ("test_app.py", "Card.test_versions"),
    ("test_app.py", "Card.test_started_again_without_us"),
    ("test_app.py", "Card.test_the_cameras_own_colours"),
    ("test_app.py", "Card.test_diary"),
    ("test_app.py", "Card.test_looks"),
    ("test_app.py", "Card.test_looks_once_more"),
    ("test_app.py", "Card.test_looks_refused"),
    ("test_app.py", "Card.test_looks_and_profiles"),
    ("test_app.py", "Looks"),
    ("test_app.py", "Settings"),
    ("test_app.py", "Live"),
    ("test_phone.py", "Phone.test_joining"),
    ("test_phone.py", "Phone.test_wrong_address"),
    ("test_phone.py", "Phone.test_talking"),
    ("test_phone.py", "Phone.test_live_picture"),
    ("test_phone.py", "Phone.test_pushed_picture"),
    ("test_phone.py", "Phone.test_picture_of_its_own"),
    ("test_phone.py", "Phone.test_saving"),
    ("test_phone.py", "Phone.test_diary"),
    ("test_phone.py", "Phone.test_door"),
    ("test_phone.py", "Package"),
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
