# the whole thing: preview, learning the lateness, then films; how much shake is left?
from host import *
from design import walk, rest, ride
PERSON = cv2.resize(np.random.default_rng(3).integers(20, 235, (88, 42)).astype(np.uint8), (420, 880), interpolation=cv2.INTER_LINEAR)
def go(late, seed=1, fps=30, films=2, secs=8, amp=1., noise=3, path=None, drop=(), turn=0., person=False, wall=False, resetup=False, ahead=True, work=8, first=None):
    """each film: 4.5 s in which the program learns the lateness, then secs that count.  late: a quick command that goes to the chip after report t
    shows in the picture of report t + late, a whole one in the next.  ahead: that picture already stands in its memory one report earlier"""
    h = Host(); h.publish = int(1000 / fps - 8); h.work = work; w = world(seed); w = w * .02 + 120 if wall else w; r = np.random.default_rng(seed); h.stock()
    n0 = int(4.5 * fps); one = n0 + int(secs * fps); gap = 3 * fps; n = films * (one + gap); d = walk(n + 1, seed, fps, amp=amp) if path is None else path; P = np.vstack([[0, 0], np.cumsum(d, 0)])
    P = P - np.c_[np.linspace(0, P[-1, 0], len(P)), np.linspace(0, P[-1, 1], len(P))]; P = np.clip(P, -400, 400); n = min(n, len(P))
    roll = turn * np.pi / 180 * np.sin(np.arange(n) * 2 * np.pi * .9 / fps + 1); nf = 0; out = []; tick = 500; last = (1., 0., 0.); done = []; assert late > 1 or not ahead
    if first: first(h)
    for t in range(n):
        k, f = divmod(t, one + gap); filming = f < one; nf += filming
        h.close()
        for u in range(len(done), min(n, t + 1 + ahead)):
            for i, q, b in h.handed:                # reports are counted from 1; of two commands for one picture the later one counts
                if i - 1 + late + (not q) == u: last = decode(b)
            p = shot(w, P[u, 0], P[u, 1], last, noise, r, roll[u])
            if person: x = int((u * 9) % 2500) - 300; p[200:1080, max(0, x):max(0, x + 420)] = PERSON[:, max(0, -x):][:, :max(0, min(1920, x + 420) - max(0, x))]
            put(u % 6, p); done.append(last)
        if resetup and t == n0: h.stock()
        a, last = 0xC6000000 + t % 6 * 0x200000, done[t]
        out.append((P[t, 0] + last[1], P[t, 1] + last[2], k if filming and f >= n0 else -1, last[0], h['STATE']))
        if t not in drop: h.report(tick + t, a, (tick + t) * 1000 / fps, nf)
        else: h.close(); h.count += 1; h.done = False
        last = done[-1]
        if h.dead: raise Exception(h.dead)
    o = np.array(out); res = []
    for k in range(films):
        i = np.where(o[:, 2] == k)[0]; res.append((rest(o[i, :2], fps), rest(P[i], fps)))
    return h, o, P, res
if __name__ == '__main__':
    for late in (2, 3, 4):
        t0 = time.time(); h, o, P, res = go(late); first = next((i for i, x in enumerate(o[:, 4]) if x == 3), None)
        print('real late', late, '| learned', h['LATE'], 'gain %.2f %.2f' % (h['GAINX'] / 256, h['GAINY'] / 256), 'running after picture', first, '| film 1 (on) left %.0f%%' % (100 * res[0][0] / res[0][1]), '| film 2 (off) %.0f%%' % (100 * res[1][0] / res[1][1]), '| shake %.1f points' % res[0][1], '| files', {k: len(v) for k, v in h.files.items()}, 'blind', h['BLIND'], 'sent', h['SENT'], '%.0f s' % (time.time() - t0), flush=True)
