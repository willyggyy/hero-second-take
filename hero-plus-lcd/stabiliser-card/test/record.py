# keeps the pictures and the results of the PC run for pictures.py.   python record.py [film] [shake]      shake: the lateness is not known yet; without: known, so no shaking, and later the check of it
from host import *
from design import walk
import pickle
import tempfile; shake = 'shake' in sys.argv; KEEP = (30, 60, 88, 89, 100) if shake else (45, 52, 60, 116, 148)
out = Path(tempfile.gettempdir()) / ('hero_plus_stab_arm%s%s.pkl' % ('_film' if 'film' in sys.argv else '', '_shake' if shake else ''))
h = Host(); w = world(4); r = np.random.default_rng(4); h.work = 0; h.turn = ctypes.CFUNCTYPE(ctypes.c_int)(h.jit.get_function_address('picture')); h.film() if 'film' in sys.argv else h.stock(); h['KNOWN'] = 0 if shake else 3; d = walk(200, 4, 30); P = np.vstack([[0, 0], np.cumsum(d, 0)]); P -= P.mean(0); rec = []; last = (1., 0., 0.); made = 0; look = lambda k: PICS[k * 0x200000:k * 0x200000 + 1920 * 1080].tobytes()
state = lambda: ctypes.string_at(h.m, 4 * E['LOG'])
for t in range(KEEP[-1] + 2):          # filming from picture 9 on, 39: small shake, 88: learned; without shake 53: correction, 116, 148: is the lateness right?
    h.close()
    while made <= t + 1:            # the next picture stands in its memory already
        for i, q, b in h.handed:
            if i - 1 + 3 + (not q) == made: last = decode(b)
        put(made % 6, shot(w, *P[made], last, 3, r)); made += 1
    a = 0xC6000000 + t % 6 * 0x200000
    keep = t in KEEP
    if keep: s0 = state(); n = len(h.sent)
    h.report(500 + t, a, (500 + t) * 33.367, t + 1)
    if keep: rec.append((t, a, int((500 + t) * 33.367), {0xC6000000 + k * 0x200000: look(k) for k in (t % 6, (t + 1) % 6)}, s0, state(), h.sent[-1])); print(t, 'state', h['STATE'], 'late', h['LATE'], 'doubt', h['DOUBT'], 'shift', h['SX'], h['SY'], 'seen', h[E['CX'] + ((500 + t) & 63) * 2], h[E['CX'] + ((500 + t) & 63) * 2 + 1])
pickle.dump(rec, open(out, 'wb'))
