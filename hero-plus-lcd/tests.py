"""All checks of the HERO+ LCD part, a few at a time:   python hero-plus-lcd/tests.py [how many at once, 4]        (after build.py)
They run the camera's own firmware in an emulator, no camera is needed.  About three minutes."""
import os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent
ALL = '''
stabiliser-card/test/switch.py|stabiliser-card/test/other.py|stabiliser-card/test/guard.py|stabiliser-card/test/start.py|stabiliser-card/test/script.py|stabiliser-card/test/look.py
stabiliser-card/test/measure.py|stabiliser-card/test/catch.py|stabiliser-card/test/real.py 2 30|stabiliser-card/test/case.py late2
check.py card before|check.py card after|check.py card nostab|check.py card nomenu|check.py card-arrows before|check.py card-arrows after|check.py card-arrows nostab|check.py card-arrows nomenu
menu/check_card.py card before|menu/check_card.py card after|menu/check_card.py card bad|menu/check_card.py card-arrows before
menu/check_follow.py taps|menu/check_follow.py frame|menu/check_follow.py pages0|menu/check_follow.py ends0|menu/check_follow.py others|menu/check_follow.py 7
menu/check_gestures.py walk0|menu/check_gestures.py back0|menu/check_gestures.py taps0|menu/check_gestures.py trouble|menu/check_gestures.py memory|menu/check_gestures.py real
menu/check_switch.py tap|menu/check_switch.py off|menu/check_switch.py ways|menu/check_switch.py copy|menu/check_switch.py tiles
menu/check_filter.py tap|menu/check_filter.py start|menu/check_filter.py bad|menu/check_filter.py ways|menu/check_filter.py loop|menu/check_filter.py chip|menu/check_filter.py camera|menu/check_sheet.py 1
'''.replace('\n', '|').split('|')


def run(what):
    t = time.time()
    try: r = subprocess.run([sys.executable, *what.split()], cwd=HERE, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600, env=dict(os.environ, PYTHONUTF8='1')); text, bad = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired: text, bad = 'took longer than ten minutes', 1
    return what, bad or bool(re.search(r'^BAD(?!: 0\b)', text, re.M)), time.time() - t, text


if __name__ == '__main__':
    if not (HERE / 'card').exists(): sys.exit('Run hero-plus-lcd/build.py first.')
    subprocess.run([sys.executable, str(HERE / 'reading-tools' / 'run' / 'prepare.py')], check=True, stdout=subprocess.DEVNULL); failed = 0
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool:
        for what, bad, secs, text in pool.map(run, [x for x in ALL if x]):
            print('FAIL' if bad else 'ok  ', '%3.0f s' % secs, what, flush=True)
            if bad: failed += 1; print(text[-3000:])
    print('%d failed' % failed); sys.exit(bool(failed))
