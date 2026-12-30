"""Runs stab.c itself on the PC, at the camera's own addresses, with made-up pictures.  The same program as ARM code is tested in arm.py.
The camera and its chip are a model here, made from what was read in the firmware and in the logs: a picture report comes, commands wait in a
batch, some milliseconds later the batch goes to the chip.  A whole command sizes the next picture that is prepared, a quick one changes the one
that is prepared already, which must have the enlarged size and must exist, otherwise the real chip would stop: `dead` says so then."""
import ctypes, struct, sys, time
from pathlib import Path
import cv2, numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent / 'src'))
import build, os, llvmlite.binding as llvm
if os.environ.get('STAB_TRY'):          # only to compare: 'old=>new' pieces of the source, never used by build.py for the card
    plain = build.source
    def source():
        t = plain()
        for x in os.environ['STAB_TRY'].split('||'): a, b = x.split('=>'); assert a in t, a; t = t.replace(a, b)
        return t
    build.source = source
E = {}
def names():
    from pycparser import c_parser
    c = build.cc.Compiler(c_parser.CParser().parse(build.source())); return c.enums
E = names()
k32 = ctypes.windll.kernel32; k32.VirtualAlloc.restype = ctypes.c_void_p; k32.VirtualAlloc.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32)
def area(a, n):
    p = k32.VirtualAlloc(a, n, 0x3000, 4); assert p == a, 'no memory at %x' % a
    return np.frombuffer((ctypes.c_ubyte * n).from_address(a), np.uint8)
CAMERA = area(0xC0100000, 0x1000000); PICS = area(0xC6000000, 0x1800000); HEAP = area(0xC1200000, 0x100000)
CAMERA[:7233540] = np.frombuffer((HERE.parents[2] / 'firmware-stock' / 'hero-plus-lcd' / 'unpacked' / 'main.bin').read_bytes(), np.uint8)
def word(a, v=None):
    p = ctypes.c_uint32.from_address(a)
    if v is None: return p.value
    p.value = v & 0xFFFFFFFF
s16 = lambda v: v - 65536 if v & 0x8000 else v
s32 = lambda v: v - (1 << 32) if v >> 31 else v
class Host:
    def __init__(s, disk={}, full=False):          # disk: what is on the card at the start; full: nothing can be written to it
        s.sent, s.files, s.open = [], {}, {}; s.ms = 0; s.disk = dict(disk); s.full = full; s.writes = []; word(E['SWITCH'], 0x4F4C204F)      # a piece of an old text stands where the switch will be
        s.work, s.publish, s.other, s.handed, s.dead, s.count = 8, 25, [], [], [], 0      # other: [ms after the report, command] of the camera; handed: (report, quick?, block)
        s.due = []; s.marker = True; s.delay = 0; s.batch, s.later, s.size, s.next, s.has, s.wait, s.fresh, s.done, s.shut = [], [], None, None, True, 0, False, False, True
        word(E['BATCH'] + 28, 0xC0F10000); word(0xC0F10000 + 0xF80 + 20, 0xC0F12000); assert word(E['FIRST']) == 8; s.fill(); word(E['PUBLISH'], 25); word(E['PUBLISH'] + 4, 0); word(E['CHIPMODE'], 1); word(E['CHANGE'], 0); word(E['DOES'], 1); word(E['INTER'], 0)
        P = ctypes.CFUNCTYPE(ctypes.c_int, *[ctypes.c_uint32] * 7); s.cb = P(s.sys)
        llvm.initialize_native_target(); llvm.initialize_native_asmprinter(); llvm.add_symbol('sys', ctypes.cast(s.cb, ctypes.c_void_p).value)
        tm = llvm.Target.from_default_triple().create_target_machine(opt=2, jit=True)
        mod = llvm.parse_assembly(build.ir(build.source(), llvm.get_process_triple(), tm.target_data)); mod.verify()
        pb = llvm.create_pass_builder(tm, llvm.create_pipeline_tuning_options(speed_level=2)); pb.getModulePassManager().run(mod, pb)
        s.jit = llvm.create_mcjit_compiler(mod, tm); s.jit.finalize_object()
        f = lambda n, *a: ctypes.CFUNCTYPE(ctypes.c_int, *a)(s.jit.get_function_address(n))
        i = ctypes.c_uint32; s.main, s.turn, s.hook = f('main', i), f('turn'), f('hook', i, i, i); s.divide = f('divide', ctypes.c_int, ctypes.c_int); s.sums = f('sums', i, i, i)
        s.base = 0xC1000000 - 0x100000 + 0xE0000  # inside CAMERA
        HEAP[:] = 0
        for k, v in enumerate((0, 0x1111, 0x2222, 0x3333)): word(s.base + 4 * k, v)
        assert s.main(s.base) == 0; s.m = 0xC1200000
    def sys(s, fn, a, b, c, d, e, f):
        if fn == E['F_COPY']: ctypes.memmove(a, b, c); return 0
        if fn == E['F_GET']: word(a, 0xC1200000); assert c <= 0x100000 and d == 32 and e == 1; return 0
        if fn == E['F_TASK']: s.task = [word(a + 4 * k) for k in range(6)]; return 5
        if fn == E['F_SEND']:
            assert a == s.m + 4 * E['OWN']; blk = ctypes.string_at(a, 80); s.hook(0xC0F00000, a, 76); s.sent.append(blk); s.add(0x2129, blk); return 0
        if fn == E['F_SLEEP']: assert 0 < a < 40; s.clock(s.ms + a); return 0
        if fn == E['F_LOAD']:
            d = s.disk.get(ctypes.string_at(a).decode())
            if d is None: return -1
            if len(d) < b: return -2
            ctypes.memmove(c, d[:b], b); return 0
        if fn == E['F_OPEN']:
            if s.full: s.writes.append(None); return 0
            n = ctypes.string_at(a); s.open[77] = [n.decode(), b'']; return 77
        if fn == E['F_WRITE']: s.open[d][1] += ctypes.string_at(a, b * c); return c
        if fn == E['F_CLOSE']: n, v = s.open.pop(a); s.files[n] = s.disk[n] = v; s.writes.append((n, s.ms)); return 0
        if fn == s.base + 32:
            if s.fresh: s.fresh = False; s.clock(s.ms + s.work)
            return 0
        if fn == s.base + 64: return 0
        raise Exception('call %x' % fn)
    def __getitem__(s, n): return s32(word(s.m + 4 * (E[n] if isinstance(n, str) else n)))
    def __setitem__(s, n, v): word(s.m + 4 * E[n], v)
    def switch(s, on):                  # what the menu's program does: only the lowest bit, and only when the rest is right
        v = word(E['SWITCH']); assert v >> 1 == E['ISON'] >> 1, hex(v); word(E['SWITCH'], v & ~1 | on)
    def fill(s):                        # the batch as it stands in memory
        word(0xC0F12004, len(s.batch))
        for i, (c, b) in enumerate(s.batch): word(0xC0F12008 + 128 * i, 0x5000000 | c)
    def add(s, c, b=None):
        (s.later if s.done else s.batch).append((c, b)); s.fill()
        if c == 0x1008 and s.marker: word(E['CHANGE'], 4 << 24)      # the camera notes it at once ...
    def clock(s, ms):                   # time goes on: commands of the camera, then the batch goes to the chip
        t0 = word(E['INTER'])
        for w, c in sorted(s.due):
            if w <= ms - t0 and (w < s.publish or not s.done and s.close() or True): s.due.remove([w, c]); s.add(c)
        if ms - t0 >= s.publish and not s.done: s.close()
        s.ms = int(ms); word(E['CLOCK'], s.ms)
    def close(s):
        if s.done: return
        s.done = True; word(E['PUBLISH'] + 4, 0x100)
        for c, b in s.batch:
            if c == 0x1008: s.has, s.wait = False, 4
            if c != 0x2129 or b is None: continue
            v = struct.unpack('<20I', b)
            if v[16] == v[17] == 0:
                if not s.has: s.dead.append('no picture prepared, report %d' % s.count)
                if s.size not in (1648 << 16 | 1728, 976 << 16 | 1728): s.dead.append('prepared picture has another size: %s, report %d' % (s.size and hex(s.size), s.count))
                s.handed.append((s.count, True, b))
            else:
                if stops(b): s.dead.append('first step enlarges, report %d' % s.count)
                s.next = v[17]; s.handed.append((s.count, False, b))
        s.batch = []
    def film(s): s.stock(zoomy=0x9794, size=0x7200780)       # as the real camera did on 2026-12-28
    def standby(s): s.stock(zoom=0x7333, zoomy=0x42ed, size=0x1560260)
    def stock(s, zoom=0x10000, flags=0, size=0x4380780, zoomy=None):     # the camera sets up filming: its own block goes through the hook
        b = struct.pack('<20I', 0, 0, 0xC08EAFCC, 0, 0, 1920 << 16, (size >> 16) << 16, zoom, zoom if zoomy is None else zoomy, 0, 0, 0, 0x2231E01, 1, 0, 0, 0, size, 0, flags)
        ctypes.memmove(0xC0F01000, b, 80); s.hook(0xC0F02000, 0xC0F01000, 76); q = ctypes.string_at(0xC0F02000, 76); assert s['WAY'] == 2 and word(E['SWITCH']) & 1 or q == b[:76]; s.setup = q + bytes(4); s.next = struct.unpack_from('<I', q, 68)[0]
    def report(s, tick, adr, ms, films, pitch=1920, mode=1):
        s.clock(ms); s.close(); s.due, s.other = s.other, []; s.batch, s.later = s.later, []; s.done = False; s.fill(); word(E['PUBLISH'], s.publish); word(E['PUBLISH'] + 4, 0); word(E['INTER'], int(ms)); s.count += 1; s.size = s.next; s.fresh = True
        s.wait = max(0, s.wait - 1); s.has = s.has or not s.wait
        if s.has and not any(c == 0x1008 for c, b in s.batch): word(E['CHANGE'], 0)          # ... until the chip has done it
        for k, v in ((1, tick), (18, adr), (20, pitch), (24, films), (29, mode)): word(E['PIC'] + 4 * k, v)
        s.idle(ms + s.delay)            # the task does not wake up at once
    def idle(s, ms):                    # one turn of the task, with a new picture or without
        s.clock(ms); s.turn()
    def still(s, ms, secs):             # the chip reports nothing for a while
        for k in range(int(secs * 50)): s.idle(ms + 20 * k)
        return ms + secs * 1000
def world(seed=0):
    # a made-up room: patches of all sizes with sharp edges, light and dark
    r = np.random.default_rng(77); g = np.full((425, 750), 128, np.uint8)
    for size in (260, 120, 60, 28, 12):
        for k in range(30000 // size): x, y, w, h = r.integers(-20, 750), r.integers(-20, 425), *r.integers(size // 3, size, 2); cv2.rectangle(g, (int(x), int(y)), (int(x + w), int(y + h)), int(r.integers(30, 226)), -1)
    g = cv2.resize(g, (3000, 1700), interpolation=cv2.INTER_CUBIC).astype(np.float32); r = np.random.default_rng(seed); n = cv2.GaussianBlur(r.normal(0, 1, g.shape).astype(np.float32), (0, 0), 2) * 12
    return np.clip(g + n, 0, 255)
GRAIN = []
def shot(w, x, y, cmd=None, noise=0, rng=None, turn=0.):
    """the finished picture: camera pointed at x, y (points), the window of the command (offset, zoom) cut out and enlarged"""
    z, ox, oy = cmd or (1., 0., 0.); cx, cy = w.shape[1] / 2 + x + ox, w.shape[0] / 2 + y + oy; co, si = np.cos(turn) / z, np.sin(turn) / z
    A = np.array([[co, -si, cx - co * 959.5 + si * 539.5], [si, co, cy - si * 959.5 - co * 539.5]], np.float32)
    p = cv2.warpAffine(w, A, (1920, 1080), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    if noise:
        if not len(GRAIN): GRAIN.append(np.random.default_rng(7).normal(0, 1, (1080 + 256, 1920 + 256)).astype(np.float32))
        i, j = rng.integers(0, 256, 2); p = p + GRAIN[0][i:i + 1080, j:j + 1920] * np.float32(noise)
    return np.clip(p, 0, 255).astype(np.uint8)
def put(k, p): a = k * 0x200000; PICS[a:a + 1920 * 1080] = p.ravel(); return 0xC6000000 + a
def stops(b):       # what froze the real chip: its first step has to enlarge; also one empty size alone (a picture of 0 x 0)
    v = struct.unpack('<20I', b); return (v[16] == 0) != (v[17] == 0) or v[17] & 0xFFFF > v[16] & 0xFFFF or v[17] >> 16 > v[16] >> 16
def quick(b): return not any(b[64:72])
def decode(b): v = struct.unpack('<20I', b); assert not stops(b); h = min((1824, 1080), key=lambda h: abs(v[8] * h / 1080 - v[7])); assert abs(v[8] * h / 1080 - v[7]) < 400 and (not v[17] or v[17] >> 16 == {1824: 1648, 1080: 976}[h]); return v[7] / 65536, s32(v[9]) / 65536, s32(v[10]) / 65536 * 1080 / h
