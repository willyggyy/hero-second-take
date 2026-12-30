# the ARM program gets the same pictures and the same state as the PC run: same result, word for word?  python pictures.py 0..4 [fresh] [film] [shake]   after record.py with the same words
from arm import *
import pickle
rec = pickle.load(open(Path(__import__('tempfile').gettempdir()) / ('hero_plus_stab_arm%s%s.pkl' % ('_film' if 'film' in sys.argv else '', '_shake' if 'shake' in sys.argv else '')), 'rb'))
t, adr, ms, pic, s0, s1, cmd = rec[int(sys.argv[1])]
c = camera(); pool(c); assert install(c) == 0; base = c.rw(0xC04041F0); m = c.rw(base + 16); H = 0xC1200000
c.put(m, s0); [c.put(a, p) for a, p in pic.items()]; PICW = E['PIC']
for k, v in ((1, 500 + t), (18, adr), (20, 1920), (24, t + 1), (29, 1)): c.ww(PICW + 4 * k, v)
def around():         # when the batch goes to the chip, and what waits in it
    for a, v in ((E['CLOCK'], ms), (E['INTER'], ms), (E['PUBLISH'], 25), (E['PUBLISH'] + 4, 0), (E['CHIPMODE'], 1), (E['CHANGE'], 0), (E['DOES'], 1), (E['BATCH'] + 28, 0xC0F10000), (0xC0F10F94, 0xC0F12000), (0xC0F12004, 0)): c.ww(a, v)
around(); c.cmd = []; c.cache = []; c.count = 0; t0 = time.time()
c.call(base + S['picture'], limit=20000000, sp=m + 4 * E['SNAP'] - 16)
got = c.mem(m, 4 * E['LOG']); bad = [i for i in range(E['LOG']) if got[4 * i:4 * i + 4] != s1[4 * i:4 * i + 4]]
name = {v: k for k, v in E.items() if v < 60 and k.isupper()}
print('picture', t, 'instructions %.2f million' % (c.count / 1e6), 'different words', [(i, s32(struct.unpack_from('<I', got, 4 * i)[0]), s32(struct.unpack_from('<I', s1, 4 * i)[0])) for i in bad][:8], len(bad), 'commands', len(c.cmd), 'cache lines', len(c.cache), '%.0f s' % (time.time() - t0))
print('   command fields equal', bytes.fromhex(c.cmd[-1][2])[4:80] == cmd[:76])
if 'fresh' in sys.argv:              # every point that is read: was its cache line dropped before?
    c.put(m, s0); around(); c.cache = []; fresh = [0, 0]; seen = set(); old = c.rw
    def rw(a):
        if 0xC6000000 <= a < 0xC6C00000: fresh[(a & ~31) in seen] += 1
        return old(a)
    class Q(list):
        def append(s, x):
            if x[0] != 'all' and x[0] & 0xFFF0FFF == 0xE070F3E: seen.add(x[1] & ~31)
    c.cache = Q(); c.rw = rw; armemu.FAST = {}; FAST = armemu.FAST
    import arm; arm.FAST = {}; c.count = 0
    class Slow(dict):
        def __missing__(s, k): return None
    arm.FAST = Slow(); c.call(base + S['picture'], limit=20000000, sp=m + 4 * E['SNAP'] - 16)
    print('   words read from the picture: %d fresh, %d perhaps old' % (fresh[1], fresh[0]))
