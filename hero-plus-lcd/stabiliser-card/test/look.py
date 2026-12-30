# ARM program while filming in the real format: the copy of the picture for the file, against the PC run
from arm import *
import host
from host import Host, put, shot, world
import cv2, numpy as np
w = world(4); p = shot(w, 0, 0); a = put(1, p); h = Host(); h.film()
c = camera(); pool(c); assert install(c) == 0; base = c.rw(0xC04041F0); m = c.rw(base + 16); H = 0xC1200000
for k in range(20): c.ww(m + 4 * (E['BLOCK'] + k), h[E['BLOCK'] + k] & M)
for k, v in ((1, 77), (18, a), (20, 1920), (24, 9), (29, 5)): c.ww(E['PIC'] + 4 * k, v)
c.put(a, p.tobytes()); c.call(base + S['look'], E['PIC'], a, 1920, 0, limit=3000000, sp=m + 4 * E['SNAP'] - 16)
got = np.frombuffer(c.mem(m + 4 * (E['SNAP'] + 96), 4 * E['THUMB']), np.uint8).reshape(68, 120); print('small picture right:', (got == p[np.minimum(np.arange(68) * 16, 1079)][:, ::16]).all())
