"""Four films, the menu's switch is on for 1 and 3 and off for 2 and 4, with the formats the real camera showed on 2026-12-28 (standby 432x240, film 1920x1824 -> 1920x1080).
python real.py LATE MODE [seconds]:  what is left of the shake, the files"""
from loop import *
def films(late, mode, secs=12, seed=3, fps=30):
    h = Host(); w = world(seed); r = np.random.default_rng(seed); ms = 5000.; tick = 100; nf = 0; res = []; t = 0
    n = 4 * int(secs * fps); d = walk(n + 1, seed, fps); g = np.tile(np.r_[np.full(5 * fps, .12), np.linspace(.12, 1, fps), np.ones(int(secs * fps) - 6 * fps)], 4); d = d[:n] * g[:, None]
    for k in range(4):
        h.standby(); h.switch(not k & 1)
        for i in range(70): ms += 33.4; tick += 1; h.report(tick, 0xC6000000, ms, nf, pitch=448, mode=2)      # waiting
        h.film(); nf = 1
        for i in range(65): ms += 5; tick += 1; h.report(tick, 0xC6000000, ms, 0 if i > 3 else 1, mode=mode)      # the camera sets up: quick reports, one false jump
        P = np.vstack([[0, 0], np.cumsum(d[k * int(secs * fps):(k + 1) * int(secs * fps)], 0)]); P -= P[5 * fps:].mean(0); last = (1., 0., 0.); o = []; made = []; h.close(); h.handed.clear(); c0 = h.count + 1
        for i in range(int(secs * fps)):
            h.close()
            for u in range(len(made), min(i + 2, int(secs * fps))):          # the next picture is there one report earlier
                for c, q, b in h.handed:
                    if c - c0 + late + (not q) == u: last = decode(b)
                put(u % 6, shot(w, *P[u], last, 3, r)); made.append(last)
            a, now = 0xC6000000 + i % 6 * 0x200000, made[i]; ms += 33.4; tick += 1; nf += 2
            o.append((P[i, 0] + now[1], P[i, 1] + now[2])); h.report(tick, a, ms, nf, mode=mode)
        o = np.array(o); j = slice(7 * fps, None); res.append(rest(o[j], fps) / rest(P[:len(o)][j], fps)); st = (h['LATE'], h['EARLY'], h['STATE'], h['GAINX'], h['GAINY'], h['OPEN'], h['WAY'], h.dead)
        for i in range(60): ms += 33.4; tick += 1; h.report(tick, 0xC6000000, ms, nf, pitch=448, mode=2)
        print('late %d mode %d film %d: left %3.0f%%' % (late, mode, k + 1, 100 * res[-1]), 'learned, early, state, gains, open, way, dead', st, 'films', h['FILMS'], 'on', h['ON'], 'files', sorted(h.files), flush=True)
    return h
if __name__ == '__main__':
    h = films(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 12)
    if len(sys.argv) > 4:
        out = Path(sys.argv[4]); out.mkdir(exist_ok=True); [(out / k[3:]).write_bytes(v) for k, v in h.files.items()]
