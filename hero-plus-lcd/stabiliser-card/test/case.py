# one case of loop.py: python case.py name [more names]      late = a quick command shows in the picture reported so many reports later (expected on the camera: 3)
import sys, cv2; cv2.setNumThreads(2)
from loop import *
def odd(every):              # the camera adds a command of another kind to every so-many-th batch, before ours
    def f(h):
        old = h.report
        def report(*a, **k):
            if h.count % every == 0: h.other.append([5, 0x3001])
            return old(*a, **k)
        h.report = report
    return f
def slow(h):                 # every 9th picture takes too long
    old = h.report
    def report(*a, **k): h.work = 27 if h.count % 9 == 0 else 8; return old(*a, **k)
    h.report = report
def awake(h):                # when the task woke up and how long it worked on the real camera (logs of the third filming, 1 ms added to the work; the fourth one looks the same).  STAB_WORK=.7: the work takes less
    old = h.report; r = np.random.default_rng(5); less = float(os.environ.get('STAB_WORK', 1))
    def report(*a, **k): h.delay = int(r.choice([1, 3, 5, 7, 10, 13, 17, 21], p=[.08, .17, .2, .17, .18, .12, .06, .02])); h.work = round(less * r.choice([7, 8, 9, 12, 14, 20, 30], p=[.45, .25, .07, .12, .06, .04, .01])); return old(*a, **k)
    h.report = report
CASES = {
 'late2':   dict(late=2, secs=4, films=1),
 'late3':   dict(late=3, secs=4),
 'late4':   dict(late=4, secs=4, films=1),
 'late1old': dict(late=1, secs=4, films=1, ahead=False),
 'late2old': dict(late=2, secs=4, films=1, ahead=False),
 'late3old': dict(late=3, secs=4, films=1, ahead=False),
 'late4old': dict(late=4, secs=4, films=1, ahead=False),
 'turn':    dict(late=3, secs=5, films=1, turn=1.5),
 'person':  dict(late=3, secs=5, films=1, person=True),
 'wall':    dict(late=3, secs=5, films=1, wall=True),
 'still':   dict(late=3, secs=5, films=1, amp=0.02),
 'resetup': dict(late=3, secs=7, films=1, resetup=True),
 'fps60':   dict(late=3, fps=60, secs=4, films=1),
 'fps60old': dict(late=3, fps=60, secs=4, films=1, ahead=False),
 'ride':    dict(late=3, secs=5, films=1, path='ride'),
 'strong':  dict(late=3, secs=5, films=1, amp=2.2),
 'dark':    dict(late=3, secs=5, films=1, noise=14),
 'missed':  dict(late=3, secs=5, films=1, drop=set(range(170, 320, 11))),
 'slow':    dict(late=3, secs=5, films=1, first=slow),
 'awake':   dict(late=3, secs=5, films=1, first=awake),
 'awakeold': dict(late=3, secs=5, films=1, first=awake, ahead=False),
 'odd50':   dict(late=3, secs=5, films=1, first=odd(50)),
 'odd3':    dict(late=3, secs=7, films=1, first=odd(3)),
 'late9':   dict(late=9, secs=4, films=1),
}
if __name__ == '__main__':
    for n in sys.argv[1:]:
        a = dict(CASES[n]); t0 = time.time()
        if a.get('path') == 'ride': a['path'] = np.vstack([ride] * 4)[:13 * 30]
        h, o, P, res = go(seed=4, **a); g = lambda n: h[n]
        print('%-8s way %d learned %d early %d gain %.2f state %d | left %s | shake %.1f | blind %d missed %d | quick %d of %d, held back %d, too late %d, wrong guesses %d | largest shift %.0f %.0f | %.0f s' % (n, g('WAY'), g('LATE'), g('EARLY'), g('GAINX') / 256, g('STATE'),
            ' '.join('%.0f%%' % (100 * x / y) for x, y in res), res[0][1], g('BLIND'), g('MISSED'), g('QUICKS'), g('SENT'), g('DENIED'), g('TOOLATE'), g('WRONG'), np.abs(o[:, 0] - P[:len(o), 0]).max(), np.abs(o[:, 1] - P[:len(o), 1]).max(), time.time() - t0), flush=True)
