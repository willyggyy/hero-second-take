"""The files for the card as the camera's processor runs them, in the emulator, with the camera's own functions around them:
loader words -> d:\\stab.bin -> task -> the camera's own block caught -> pictures -> commands.  python arm.py start | pictures | other"""
import os, struct, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; RUN = HERE.parents[1] / 'reading-tools' / 'run'
sys.path[:0] = [str(HERE.parent / 'src'), str(RUN)]; os.chdir(RUN)
from n6 import *
import armemu, build
FAST = armemu.FAST
class Cam(Tr):
    """32-bit code in the quick way, the rest as before; cache instructions are noted"""
    def step(s):
        if not s.t and not s.r[15] & 3 and s.r[15] not in s.hooks:
            w = s.rw(s.r[15])
            if w >> 28 == 14 and (w & 0x0FF000F0 == 0x07800010 or w & 0x0FF003F0 == 0x06C00070): media(w)(s, s.r, s.r[15]); s.count += 1; return
            if w & 0x0F000010 == 0x0E000010: s.cache.append((w, s.r[w >> 12 & 15]))
        super().step()
    def run(s, end, limit):
        r, hooks, words, known, most = s.r, s.hooks, s.words, FAST.get, s.count + limit
        while (pc := r[15]) != end:
            p = words.get(pc >> 12)
            if s.t or p is None or pc in hooks or not (do := known(p[(pc & 0xFFF) >> 2])): s.step()
            else: s.count += 1; do(s, r, pc)
            if s.count > most: raise Stop('limit at %08X' % r[15])
def media(w):
    """two instructions of ARMv6 that armemu does not know, after the ARM Architecture Reference Manual: USAD8 / USADA8 and UXTB16 / UXTAB16"""
    rd, rn, rs, rm = (w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15) if w & 0x0F000000 == 0x07000000 else (w >> 12 & 15, w >> 16 & 15, None, w & 15); assert 15 not in (rd, rm, rs)
    if rs is not None:
        def do(s, r, pc): a, b = r[rm], r[rs]; r[rd] = (sum(abs((a >> k & 255) - (b >> k & 255)) for k in (0, 8, 16, 24)) + (0 if rn == 15 else r[rn])) & M; r[15] = pc + 4
    else:
        turn = (w >> 10 & 3) * 8
        def do(s, r, pc): v = (r[rm] >> turn | r[rm] << 32 - turn) & 0xFF00FF; n = 0 if rn == 15 else r[rn]; r[rd] = (v + n & 0xFFFF) | (v & 0xFFFF0000) + (n & 0xFFFF0000) & 0xFFFF0000; r[15] = pc + 4
    return do
FILES, S, LS = build.files(); P, L = FILES['stab2.bin'], FILES['stab1.bin']; E = None
import host_names; E = host_names.names()
def card(c): return P
def camera():
    c = boot(); c.__class__ = Cam; c.cache = []; c.disk = {'d:\\stab1.bin': L, 'd:\\stab2.bin': P}; c.files = {}; c.tasks = []
    for a in (0xC02960B0, 0xC02960C0, 0xC028CD8C): c.hooks[a] = lambda c: 0          # interrupts off, on, change of task
    def rd(c):
        b = c.disk.get(c.cstr(c.r[0]).lower())
        if b is None: return M
        if len(b) < c.r[1]: return M - 1
        c.put(c.r[2], b[:c.r[1]]); return 0
    c.hooks[0xC028FEE0] = rd
    c.hooks[0xC02C7950] = lambda c: c.cache.append(('all', c.r[0], c.r[1]))
    def op(c): c.files[77] = [c.cstr(c.r[0]), c.cstr(c.r[1]), b'']; return 77
    def wr(c): c.files[c.r[3]][2] += c.mem(c.r[0], c.r[1] * c.r[2]); return c.r[2]
    def cl(c): f = c.files.pop(c.r[0]); c.disk[f[0]] = f[2]; return 0
    c.hooks[0xC0299658], c.hooks[0xC0299A56], c.hooks[0xC0299808] = op, wr, cl
    for i in range(96): c.ww(0xC07E6BF4 + 48 * i + 44, 0xC9300000 + 32 * i); c.wh(0xC07E6BF4 + 48 * i + 8, 0x1010 if i < 60 else 0)     # 60 tasks are there
    c.hooks[0xC01E20F4] = lambda c: 0
    c.hooks[0xC014D768] = lambda c: c.tasks.append(c.r[1])                            # the list of tasks that are ready
    return c
def install(c, words=('true', 'd:\\stab1.bin', 'd:\\stab2.bin')):
    for i, w in enumerate(build.stub()): c.ww(build.STUB + 4 * i, w)                   # what the script does with writel
    for i, n in enumerate(words): c.ww(0xC9200000 + 4 * i, 0xC9200100 + 128 * i); c.put(0xC9200100 + 128 * i, n.encode() + b'\0')
    return c.call(build.STUB, 0xC9000000, len(words), 0xC9200000)
def pool(c, at=0xC1000018, room=18 << 20):                                            # only the innermost step of asking for memory is a stand-in
    c.asked = []
    def get(c):
        n = c.r[1] + 7 & ~7
        if sum(x[1] for x in c.asked) + n > room: return M
        c.ww(c.r[2], at + sum(x[1] for x in c.asked)); c.asked.append((c.r[0], n)); return 0
    c.hooks[0xC028ED04] = get
