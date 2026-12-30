"""runs the parts side by side: python pc/tests/run_all.py"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = [
    ("test_bridge.py", "Camera"),
    ("test_bridge.py", "Alone.test_cancel"),
    ("test_bridge.py", "Alone.test_many_photos"),
    ("test_steady.py", "Clips"),
    ("test_steady.py", "Files"),
    ("test_steady.py", "Near"),
    ("test_steady.py", "Geometry"),
    ("test_steady.py", "Picture"),
    ("test_bridge.py", "Alone.test_chosen_files"),
    ("test_bridge.py", "Alone.test_who_may_ask"),
    ("test_bridge.py", "Alone.test_what_is_refused"),
    ("test_bridge.py", "Alone.test_failure_is_explained"),
    ("test_bridge.py", "Pieces"),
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
