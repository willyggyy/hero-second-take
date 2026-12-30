"""The camera's own command and ours, both made by ARM code in the emulator.  Before 2026-12-28 this test had a fixed answer in the place of the
camera's function 0xC01DDA78 (size of what the chip's first step makes), so it missed what froze the real camera.  Now that function runs itself."""
from arm import *
from host import Host, stops, word, ctypes, np
def stock(c, z=0x10000, x=0, y=0):
    c.cmd = []
    try: move(c, x, y, z)
    except Div: pass
    return [k[2] for k in c.cmd]
def shape(c, ih):
    state(c, 1920, 1080, 1920, ih); c.hooks.pop(0xC01DDA78, None); c.ww(0xC05CF5F0 + 24, ih + 80); c.wh(0xC05CF5F0 + 28, 30000); c.wh(0xC05CF5F0 + 30, 1001)     # lines and pictures per second of the sensor
    c.hooks[0xC02951B4] = lambda c: 216000000; c.hooks[0xC0260786] = lambda c: 0; c.hooks[0xC0364722] = lambda c: 14; return c                                   # speed of the chip, mode 1080p30
v = lambda t: [int.from_bytes(bytes.fromhex(t[i * 8:i * 8 + 8]), 'little') for i in range(1, 21)]; bad = []
def ok(n, x): print('ok  ' if x else 'BAD ', n); x or bad.append(n)
a = camera(); A = stock(a); c = camera(); pool(c); assert install(c) == 0; base = c.rw(0xC04041F0); m = c.rw(base + 16); w = lambda n: c.rw(m + 4 * (E[n] if isinstance(n, str) else n))
ok("the camera's command with our copy in between is the same", stock(c) == A and w('BLOCKS') == 1 and w('NEW') == 1)
c.cmd = []; c.call(base + S['send'], 0, 0, limit=20000); ok('while the camera sets up anew nothing is sent', c.cmd == [])
h = Host(); pc = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_int)(h.jit.get_function_address('send'))
for ih, zy in ((1080, 0x10000), (1824, 0x9794)):
    g = v(stock(shape(camera(), ih), 0x11C72)[0]); ok("%d lines, the camera's own enlargement: first step makes %dx%d out of a window of %dx%d, never more" % (ih, g[17] & 0xFFFF, g[17] >> 16, g[16] & 0xFFFF, g[16] >> 16), g[17] == g[16])
    b = [0] * 20; b[2] = 0xC08EAFCC; b[5:9] = 1920 << 16, ih << 16, 0x10000, zy; b[12:14] = 0x2231E01, 1; b[17] = ih << 16 | 1920; block = struct.pack('<20I', *b)
    c.put(0xC9100000, block); c.call(base + S['hook'], 0xC9100100, 0xC9100000, 76); ok('  our copy catches it and leaves it as it is', c.mem(0xC9100100, 76) == block[:76] and c.mem(m + 4 * E['BLOCK'], 80) == block)
    h.stock(zoomy=zy, size=ih << 16 | 1920); same = near = 0; most = 0; R = np.random.default_rng(ih)
    for a, z in ((E["PUBLISH"], 25), (E["PUBLISH"] + 4, 0), (E["CHIPMODE"], 1), (E["CHANGE"], 0), (E["DOES"], 1), (E["BATCH"] + 28, 0xC0F10000), (0xC0F10F94, 0xC0F12000), (0xC0F12004, 0)): c.ww(a, z)
    for n, x in (('PERIOD', 33 * 16), ('MODE', 0x10100), ('FULL', 0)): c.ww(m + 4 * E[n], x); h[n] = x
    fastest = 0
    P = [(0, 0), (92 * 16, 51 * 16), (-92 * 16, -51 * 16), (-7, 799), (16, 16), (-1, 1)] + [(int(R.integers(-1472, 1473)), int(R.integers(-816, 817))) for k in range(14)]
    for x, y in P:
        c.ww(m + 4 * E['NEW'], 0); word(h.m + 4 * E['NEW'], 0); c.ww(m + 4 * E['WAY'], 0); h['WAY'] = 0; c.cmd = []; h.batch.clear(); h.fill(); c.call(base + S['send'], x & M, y & M, limit=20000); pc(x, y); short = v(c.cmd[0][2]); fastest += struct.pack('<20I', *short)[:76] == h.sent[-1][:76] and short[16] == short[17] == 0
        c.ww(m + 4 * E['WAY'], 1); h['WAY'] = 1; c.cmd = []; r0 = c.count; c.call(base + S['send'], x & M, y & M, limit=20000); most = max(most, c.count - r0); pc(x, y)
        q = v(c.cmd[0][2]); fastest += short[:16] + short[18:] == q[:16] + q[18:]; same += struct.pack('<20I', *q)[:76] == h.sent[-1][:76]; own = v(stock(shape(camera(), ih), 0x11C72, x << 12 & M, y * (4096 * ih // 1080) & M)[0])
        near += q[16] == q[17] and own[16] == own[17] and all(abs(s32(q[i]) - s32(own[i])) <= 5 << 16 for i in (3, 4, 5, 6)) and all(abs(q[i] / own[i] - 1) < .006 for i in (7, 8))
    ok('  %d shifts: ARM and PC program make the same command' % len(P), same == len(P)); ok('  the quick command: ARM = PC, and it is the whole one without the two sizes', fastest == 2 * len(P)); ok("  and it is the camera's own one within 5 points and 0.6 %% (at most %d instructions)" % most, near == len(P))
c.ww(m + 4 * E['WAY'], 2); c.put(0xC9100000, block); c.call(base + S['hook'], 0xC9100100, 0xC9100000, 76); word(h.m + 4 * E['WAY'], 2); h.film(); q = c.mem(0xC9100100, 76)
ok("third way: the camera's own set-up leaves enlarged, ARM = PC", q == h.setup[:76] and q != block[:76] and not stops(q + bytes(4)) and c.mem(m + 4 * E['BLOCK'], 80) == block)
ok('nothing refused, no command taken for one of the camera', w('REFUSED') == 0 and w('BLOCKS') == 4); print('BAD: %d' % len(bad))
