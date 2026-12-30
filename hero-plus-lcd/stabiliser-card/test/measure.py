# how exact is the measuring?
from host import *
h = Host(); w = world(); r = np.random.default_rng(1); err = []; t0 = time.time()
h.stock(); h['PERIOD'] = 33 * 16; x = y = 0.; prev = None; tick = 100
for i in range(60):
    q = i % 6; big = (3, 12, 45)[i // 20]; nx, ny = x + r.uniform(-big, big), y + r.uniform(-big, big)
    p = shot(w, nx, ny, noise=3, rng=r); a = put(q, p); n = len(h.sent); h['STATE'] = 1; h['TRIES'] = 0; h['NEW'] = 0; h['FILMING'] = h['ON'] = 1; tick += 1; h.report(tick, a, tick * 33.4, tick)
    if i:
        dx, dy = h[E['CX'] + (tick & 63) * 2], h[E['CX'] + (tick & 63) * 2 + 1]
        err.append((x - nx, dx / 16 if dx != 0x7FFF else np.nan, y - ny, dy / 16 if dy != 0x7FFF else np.nan))
    x, y = nx * .5, ny * .5 if False else ny
    x = nx
    if abs(x) > 300: x = 0; h['LASTADR'] = 0
e = np.array(err)
for k, n in enumerate(('small ±6', 'medium ±24', 'large ±90')):
    q = e[max(0, k * 20 - 1):k * 20 + 19]; bad = np.isnan(q).any(1); g = q[~bad]
    print(n, 'not seen %d of %d' % (bad.sum(), len(q)), 'error sideways %.2f up/down %.2f points (rms), worst %.2f' % (np.sqrt(((g[:, 0] - g[:, 1]) ** 2).mean()), np.sqrt(((g[:, 2] - g[:, 3]) ** 2).mean()), np.abs(np.r_[g[:, 0] - g[:, 1], g[:, 2] - g[:, 3]]).max()))
print('first', e[:3].round(2).tolist(), 'seconds %.1f' % (time.time() - t0))
