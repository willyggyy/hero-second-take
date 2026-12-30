"""Small ARMv6 (A32) interpreter used to run functions of the stock image on the PC.
Unknown instructions raise, they are never skipped silently."""
import struct
M = 0xFFFFFFFF
BASE = 0xC0100000
class Undefined(Exception): pass
class Stop(Exception): pass
def s32(v): return v - (1 << 32) if v & 0x80000000 else v
def ror(v, n):
    n &= 31
    return ((v >> n) | (v << (32 - n))) & M if n else v & M

def _memcmp(c):
    a, b = c.mem(c.r[0], c.r[2]), c.mem(c.r[1], c.r[2]); return 0 if a == b else (1 if a > b else M)
def _atoi(c):
    import re
    m = re.match(r'\s*[-+]?\d+', c.cstr(c.r[0])); return int(m.group()) if m else 0
THUMB = {0xC0209A08: _memcmp, 0xC0208DAE: _atoi}

FAST = {}
def fast(w):
    """The same as CPU.step does with this word, with everything that can be known beforehand worked out once.  None: step does it itself"""
    c = w >> 28; k = w >> 25 & 7; rn, rd, rm = w >> 16 & 15, w >> 12 & 15, w & 15; do = None
    if c == 15: return None
    if k == 5:
        o = w & 0xFFFFFF; o = 8 + 4 * (o - (1 << 24) if o & 0x800000 else o)
        if w >> 24 & 1:
            def do(s, r, pc): r[14] = pc + 4; r[15] = (pc + o) & M
        else:
            def do(s, r, pc): r[15] = (pc + o) & M
    elif k == 1 or k == 0 and not w & 0x10:                     # data processing with a constant, or a register shifted by a constant
        op, S = w >> 21 & 15, w >> 20 & 1
        if op in (8, 9, 10, 11) and not S or rd == 15 or k == 0 and rm == 15: return None
        turn = (w >> 8 & 15) * 2; const = ror(w & 0xFF, turn); plain = k == 0 and not w & 0xFF0; sh = w >> 7 & 31; lsl, lsr = k == 0 and sh and not w & 0x60, k == 0 and sh and w & 0x60 == 0x20
        if S or not (k == 1 or plain or lsl or lsr) or op in (5, 6, 7):
            if op not in (10, 11, 2, 4, 8, 13, 0, 12, 14, 3): return None
            def do(s, r, pc):
                if k == 1: b = const; C = b >> 31 if turn else s.c
                elif plain: b = r[rm]; C = s.c
                else: b, C = s.shift(w)
                a = pc + 8 if rn == 15 else r[rn]; V = s.v
                if op == 10 or op == 2: b ^= M; u = a + b + 1; v = u & M; C = u >> 32; V = ~(a ^ b) & (a ^ v) & 0x80000000 and 1
                elif op == 11 or op == 4: u = a + b; v = u & M; C = u >> 32; V = ~(a ^ b) & (a ^ v) & 0x80000000 and 1
                elif op == 3: x = a ^ M; u = b + x + 1; v = u & M; C = u >> 32; V = ~(b ^ x) & (b ^ v) & 0x80000000 and 1
                elif op == 8 or op == 0: v = a & b
                elif op == 13: v = b
                elif op == 12: v = a | b
                else: v = a & ~b & M
                if S: s.n = v >> 31; s.z = int(v == 0); s.c = C; s.v = V
                if op < 8 or op > 11: r[rd] = v
                r[15] = pc + 4
        else:
            get = (lambda r: const) if k == 1 else (lambda r: r[rm]) if plain else (lambda r: r[rm] << sh & M) if lsl else (lambda r: r[rm] >> sh)
            if op == 13:
                if k == 1:
                    def do(s, r, pc): r[rd] = const; r[15] = pc + 4
                elif plain:
                    def do(s, r, pc): r[rd] = r[rm]; r[15] = pc + 4
                else:
                    def do(s, r, pc): r[rd] = get(r); r[15] = pc + 4
            elif rn == 15: return None
            elif op == 4:
                def do(s, r, pc): r[rd] = (r[rn] + get(r)) & M; r[15] = pc + 4
            elif op == 2:
                def do(s, r, pc): r[rd] = (r[rn] - get(r)) & M; r[15] = pc + 4
            elif op == 3:
                def do(s, r, pc): r[rd] = (get(r) - r[rn]) & M; r[15] = pc + 4
            elif op == 0:
                def do(s, r, pc): r[rd] = r[rn] & get(r); r[15] = pc + 4
            elif op == 12:
                def do(s, r, pc): r[rd] = r[rn] | get(r); r[15] = pc + 4
            elif op == 14:
                def do(s, r, pc): r[rd] = r[rn] & ~get(r) & M; r[15] = pc + 4
            elif op == 1:
                def do(s, r, pc): r[rd] = r[rn] ^ get(r); r[15] = pc + 4
            else: return None
    elif k == 2:                                                # ldr / str with a constant
        off = w & 0xFFF if w >> 23 & 1 else -(w & 0xFFF); pre, load, byte = w >> 24 & 1, w >> 20 & 1, w >> 22 & 1; keep = not pre or w >> 21 & 1
        if rd == 15 or rn == 15 and keep: return None
        def do(s, r, pc):
            b = pc + 8 if rn == 15 else r[rn]; e = (b + off) & M; a = e if pre else b
            if load: v = s.rb(a) if byte else s.rw(a)
            elif byte: s.wb(a, r[rd])
            else: s.ww(a, r[rd])
            if keep: r[rn] = e
            if load: r[rd] = v
            r[15] = pc + 4
    elif k == 4:                                                # ldm / stm
        lst = [i for i in range(16) if w >> i & 1]; n = len(lst) * 4; load, up, pre, keep = w >> 20 & 1, w >> 23 & 1, w >> 24 & 1, w >> 21 & 1
        first = (0 if up else -n) + (4 if pre == up else 0); step = n if up else -n
        def do(s, r, pc):
            b = r[rn]; a = b + first
            if load:
                vals = [s.rw(a + 4 * i) for i in range(len(lst))]
                if keep: r[rn] = (b + step) & M
                r[15] = pc + 4
                for i, v in zip(lst, vals): r[i] = v
                if r[15] & 1: raise Undefined("thumb return %08X from %08X" % (r[15], pc))
            else:
                for i in lst: s.ww(a, b if i == rn else pc + 8 if i == 15 else r[i]); a += 4
                if keep: r[rn] = (b + step) & M
                r[15] = pc + 4
    if do is None or c == 14: return do
    test = {0: lambda s: s.z, 1: lambda s: not s.z, 2: lambda s: s.c, 3: lambda s: not s.c}.get(c) or (lambda s: s.cond(c))
    def maybe(s, r, pc):
        if test(s): do(s, r, pc)
        else: r[15] = pc + 4
    return maybe

class CPU:
    PG = 12
    def __init__(self, image, base=BASE, strict_low=0xC0000000):
        self.pages = {}; self.words = {}; self.img = image; self.base = base; self.end = base + len(image)
        self.r = [0] * 16; self.n = self.z = self.c = self.v = 0
        self.hooks = {}; self.count = 0; self.trace = None; self.writes = None; self.reads = None
        self.low = strict_low; self.maps = [(0xC0000000, 0xD0000000)]
    # ---- memory
    def _pg(self, a):
        k = a >> self.PG; p = self.pages.get(k)
        if p is None:
            if not any(lo <= a < hi for lo, hi in self.maps): raise MemoryError("access to unmapped %08X at pc %08X" % (a, self.r[15]))
            p = bytearray(1 << self.PG); s = k << self.PG
            lo, hi = max(s, self.base), min(s + len(p), self.end)
            if lo < hi: p[lo - s:hi - s] = self.img[lo - self.base:hi - self.base]
            self.pages[k] = p; self.words[k] = memoryview(p).cast("I")
        return p
    def rb(self, a): a &= M; return self._pg(a)[a & 0xFFF]
    def wb(self, a, v):
        a &= M
        if self.writes is not None: self.writes.append((self.r[15], a, 1, v & 0xFF))
        self._pg(a)[a & 0xFFF] = v & 0xFF
    def rh(self, a):
        a &= M
        if a & 1: raise MemoryError("unaligned ldrh %08X at %08X" % (a, self.r[15]))
        p = self._pg(a); o = a & 0xFFF; return p[o] | p[o + 1] << 8
    def wh(self, a, v):
        a &= M
        if a & 1: raise MemoryError("unaligned strh %08X at %08X" % (a, self.r[15]))
        if self.writes is not None: self.writes.append((self.r[15], a, 2, v & 0xFFFF))
        p = self._pg(a); o = a & 0xFFF; p[o] = v & 0xFF; p[o + 1] = v >> 8 & 0xFF
    def rw(self, a):
        a &= M
        if a & 3: raise MemoryError("unaligned ldr %08X at %08X" % (a, self.r[15]))
        p = self.words.get(a >> 12)
        if p is None: self._pg(a); p = self.words[a >> 12]
        return p[(a & 0xFFF) >> 2]
    def ww(self, a, v):
        a &= M
        if a & 3: raise MemoryError("unaligned str %08X at %08X" % (a, self.r[15]))
        if self.writes is not None: self.writes.append((self.r[15], a, 4, v & M))
        p = self.words.get(a >> 12)
        if p is None: self._pg(a); p = self.words[a >> 12]
        p[(a & 0xFFF) >> 2] = v & M
    def rs(self, a): return s32(self.rw(a))
    def mem(self, a, n):
        out = bytearray()
        while n > 0:
            o = a & 0xFFF; k = min(n, 0x1000 - o); out += self._pg(a)[o:o + k]; a += k; n -= k
        return bytes(out)
    def put(self, a, b):
        i = 0
        while i < len(b):
            o = a & 0xFFF; k = min(len(b) - i, 0x1000 - o); self._pg(a)[o:o + k] = b[i:i + k]; a += k; i += k
    def cstr(self, a):
        o = bytearray()
        while (x := self.rb(a)) and len(o) < 500: o.append(x); a += 1
        return o.decode("latin1")
    # ---- helpers
    def g(self, i): return (self.r[15] + 8) & M if i == 15 else self.r[i]
    def cond(self, c):
        n, z, cc, v = self.n, self.z, self.c, self.v
        return (z, not z, cc, not cc, n, not n, v, not v, cc and not z, not cc or z, n == v, n != v, not z and n == v, z or n != v, True, True)[c]
    def shift(self, w):
        """operand2 (register form) -> value, carry"""
        rm = self.g(w & 15); t = w >> 5 & 3
        if w & 16:
            n = self.r[w >> 8 & 15] & 0xFF
            if (w & 15) == 15: rm = (rm + 4) & M
            if n == 0: return rm, self.c
        else:
            n = w >> 7 & 31
            if n == 0:
                if t == 0: return rm, self.c
                if t == 3: return (self.c << 31 | rm >> 1) & M, rm & 1
                n = 32
        if t == 0: return ((rm << n) & M if n < 32 else 0), ((rm >> (32 - n)) & 1 if n <= 32 else 0)
        if t == 1: return (rm >> n if n < 32 else 0), ((rm >> (n - 1)) & 1 if n <= 32 else 0)
        if t == 2:
            if n >= 32: return (M if rm >> 31 else 0), rm >> 31
            return (s32(rm) >> n) & M, (rm >> (n - 1)) & 1
        n &= 31; q = ror(rm, n); return q, q >> 31
    def adc(self, a, b, c):
        u = a + b + c; r = u & M
        return r, int(u > M), ((~(a ^ b) & (a ^ r)) >> 31) & 1
    # ---- one instruction
    def step(self):
        r = self.r; pc = r[15]; h = self.hooks.get(pc)
        if h is not None:
            q = h(self)
            if q is not None: r[0] = q & M
            if r[15] == pc: r[15] = r[14] & ~1
            return
        w = self.rw(pc); self.count += 1
        if self.trace: self.trace(self, pc, w)
        try: do = FAST[w]
        except KeyError: do = FAST[w] = fast(w)
        if do: return do(self, r, pc)
        c = w >> 28
        if c == 15:
            if (w & 0xFD70F000) == 0xF550F000 or (w & 0xFFF1FE20) == 0xF1000000: r[15] = pc + 4; return   # pld / cps
            if (w >> 25) == 0x7D:                                   # blx imm: thumb library routine, only through a hook
                o = w & 0xFFFFFF; o = o - (1 << 24) if o & 0x800000 else o
                t = (pc + 8 + o * 4 + (w >> 23 & 2)) & M; h = self.hooks.get(t) or THUMB.get(t)
                if h is None: raise Undefined("blx thumb %08X from %08X" % (t, pc))
                q = h(self)
                if q is not None: r[0] = q & M
                r[15] = pc + 4; return
            raise Undefined("%08X: %08X" % (pc, w))
        if not self.cond(c): r[15] = pc + 4; return
        npc = pc + 4; k = w >> 25 & 7
        if k == 5:                                              # b / bl
            o = w & 0xFFFFFF; o = o - (1 << 24) if o & 0x800000 else o
            if w >> 24 & 1: r[14] = npc
            r[15] = (pc + 8 + o * 4) & M; return
        if k == 0 and (w & 0x0FFFFFD0) == 0x012FFF10:           # bx / blx reg
            t = self.g(w & 15)
            if w & 0x20: r[14] = npc
            if t & 1: raise Undefined("thumb target %08X from %08X" % (t, pc))
            r[15] = t; return
        if k == 0 and (w & 0x0FFF0FF0) == 0x016F0F10:           # clz
            r[w >> 12 & 15] = 32 - r[w & 15].bit_length(); r[15] = npc; return
        if k == 0 and (w & 0x0FC000F0) == 0x00000090:           # mul / mla
            v = r[w & 15] * r[w >> 8 & 15]
            if w >> 21 & 1: v += r[w >> 12 & 15]
            v &= M; r[w >> 16 & 15] = v
            if w >> 20 & 1: self.n = v >> 31; self.z = int(v == 0)
            r[15] = npc; return
        if k == 0 and (w & 0x0F8000F0) == 0x00800090:           # long multiplies
            a, b = r[w & 15], r[w >> 8 & 15]
            if w >> 22 & 1: a, b = s32(a), s32(b)
            v = a * b; lo, hi = w >> 12 & 15, w >> 16 & 15
            if w >> 21 & 1: v += (r[hi] << 32 | r[lo])
            v &= (1 << 64) - 1; r[lo] = v & M; r[hi] = v >> 32
            if w >> 20 & 1: self.n = v >> 63; self.z = int(v == 0)
            r[15] = npc; return
        if k == 0 and (w & 0x0F900090) == 0x01000080:           # halfword multiplies
            a, b = r[w & 15], r[w >> 8 & 15]; op = w >> 21 & 3
            hw = lambda v, t: ((v >> 16 if t else v) & 0xFFFF) - (0x10000 if (v >> 16 if t else v) & 0x8000 else 0)
            if op == 0: v = hw(a, w & 0x20) * hw(b, w & 0x40) + s32(r[w >> 12 & 15])
            elif op == 3: v = hw(a, w & 0x20) * hw(b, w & 0x40)
            elif op == 1:
                v = s32(a) * hw(b, w & 0x40) >> 16
                if not w & 0x20: v += s32(r[w >> 12 & 15])
            else: raise Undefined("%08X: %08X" % (pc, w))
            r[w >> 16 & 15] = v & M; r[15] = npc; return
        if k == 0 and (w & 0x90) == 0x90:                       # extra load/store, ldrex, strex, swp
            if (w & 0x60) == 0:
                if (w & 0x0FF00FFF) == 0x01900F9F: r[w >> 12 & 15] = self.rw(r[w >> 16 & 15]); r[15] = npc; return
                if (w & 0x0FF00FF0) == 0x01800F90: self.ww(r[w >> 16 & 15], r[w & 15]); r[w >> 12 & 15] = 0; r[15] = npc; return
                raise Undefined("%08X: %08X" % (pc, w))
            rn = w >> 16 & 15; rd = w >> 12 & 15; off = (w >> 4 & 0xF0 | w & 15) if w >> 22 & 1 else r[w & 15]
            b = self.g(rn); e = (b + off if w >> 23 & 1 else b - off) & M; a = e if w >> 24 & 1 else b; t = w >> 5 & 3
            if w >> 20 & 1:
                v = self.rh(a) if t == 1 else self.rb(a) if t == 2 else self.rh(a)
                if t == 2 and v & 0x80: v |= 0xFFFFFF00
                if t == 3 and v & 0x8000: v |= 0xFFFF0000
                wbk = v
            elif t == 1: self.wh(a, self.g(rd)); wbk = None
            elif t == 2:
                if a & 7 and a & 3: raise MemoryError("unaligned ldrd %08X" % a)
                r[rd], r[rd + 1] = self.rw(a), self.rw(a + 4); wbk = None
            else: self.ww(a, r[rd]); self.ww(a + 4, r[rd + 1]); wbk = None
            if not w >> 24 & 1 or w >> 21 & 1: r[rn] = e
            if wbk is not None: r[rd] = wbk
            r[15] = npc; return
        if k in (0, 1):                                         # data processing / msr / mrs
            op = w >> 21 & 15; S = w >> 20 & 1
            if op in (8, 9, 10, 11) and not S:
                if (w & 0x0FBF0FFF) == 0x010F0000:
                    r[w >> 12 & 15] = self.n << 31 | self.z << 30 | self.c << 29 | self.v << 28 | 0x13; r[15] = npc; return
                if (w & 0x0DB0F000) == 0x0120F000:
                    if w >> 19 & 1:
                        x = r[w & 15] if k == 0 else ror(w & 0xFF, (w >> 8 & 15) * 2)
                        self.n, self.z, self.c, self.v = x >> 31, x >> 30 & 1, x >> 29 & 1, x >> 28 & 1
                    r[15] = npc; return
                raise Undefined("%08X: %08X" % (pc, w))
            if k == 1:
                n = (w >> 8 & 15) * 2; b = ror(w & 0xFF, n); sc = b >> 31 if n else self.c
            else: b, sc = self.shift(w)
            rn = w >> 16 & 15; a = self.g(rn); rd = w >> 12 & 15
            if k == 0 and w & 16 and rn == 15: a = (a + 4) & M
            C, V = sc, self.v
            if op in (0, 8): v = a & b
            elif op in (1, 9): v = a ^ b
            elif op in (2, 10): v, C, V = self.adc(a, ~b & M, 1)
            elif op == 3: v, C, V = self.adc(b, ~a & M, 1)
            elif op in (4, 11): v, C, V = self.adc(a, b, 0)
            elif op == 5: v, C, V = self.adc(a, b, self.c)
            elif op == 6: v, C, V = self.adc(a, ~b & M, self.c)
            elif op == 7: v, C, V = self.adc(b, ~a & M, self.c)
            elif op == 12: v = a | b
            elif op == 13: v = b
            elif op == 14: v = a & ~b & M
            else: v = ~b & M
            if S: self.n = v >> 31; self.z = int(v == 0); self.c = C; self.v = V
            if op in (8, 9, 10, 11): r[15] = npc; return
            r[rd] = v
            if rd == 15:
                if v & 1: raise Undefined("thumb target from %08X" % pc)
            else: r[15] = npc
            return
        if k == 3 and w & 16:                                   # media
            rd = w >> 12 & 15; rm = r[w & 15]; x = w & 0x0FF000F0
            if x in (0x06A00070, 0x06B00070, 0x06E00070, 0x06F00070):
                v = ror(rm, (w >> 10 & 3) * 8); rn = w >> 16 & 15
                if x == 0x06A00070: v &= 0xFF; v |= 0xFFFFFF00 if v & 0x80 else 0
                elif x == 0x06B00070: v &= 0xFFFF; v |= 0xFFFF0000 if v & 0x8000 else 0
                elif x == 0x06E00070: v &= 0xFF
                else: v &= 0xFFFF
                if rn != 15: v += r[rn]
                r[rd] = v & M; r[15] = npc; return
            if (w & 0x0FA00030) == 0x06A00010:                  # ssat / usat
                a = s32(rm); n = w >> 7 & 31; a = a >> (n or 32) if w & 0x40 else s32((rm << n) & M); sat = w >> 16 & 31
                if w >> 22 & 1: v = max(0, min((1 << sat) - 1, a))
                else: v = max(-(1 << sat), min((1 << sat) - 1, a))
                r[rd] = v & M; r[15] = npc; return
            if (w & 0x0FFF0FF0) == 0x06BF0F30: r[rd] = int.from_bytes(rm.to_bytes(4, "little"), "big"); r[15] = npc; return
            if (w & 0x0FF00070) == 0x06800010:                  # pkhbt
                n = w >> 7 & 31; r[rd] = (r[w >> 16 & 15] & 0xFFFF) | ((rm << n) & 0xFFFF0000); r[15] = npc; return
            if (w & 0x0FF00070) == 0x06800050:
                n = w >> 7 & 31 or 32; r[rd] = (r[w >> 16 & 15] & 0xFFFF0000) | ((s32(rm) >> n) & 0xFFFF); r[15] = npc; return
            if (w & 0x0FF000D0) == 0x07500010:                      # smmul, smmla
                v = s32(r[w & 15]) * s32(r[w >> 8 & 15]) + (s32(r[w >> 12 & 15]) << 32 if (w >> 12 & 15) != 15 else 0) + (w >> 5 & 1) * (1 << 31)
                r[w >> 16 & 15] = v >> 32 & M; r[15] = npc; return
            raise Undefined("%08X: %08X" % (pc, w))
        if k in (2, 3):                                         # ldr / str
            rn = w >> 16 & 15; rd = w >> 12 & 15; off = w & 0xFFF if k == 2 else self.shift(w)[0]
            b = self.g(rn); e = (b + off if w >> 23 & 1 else b - off) & M; a = e if w >> 24 & 1 else b
            byte = w >> 22 & 1
            if w >> 20 & 1: v = self.rb(a) if byte else self.rw(a)
            else:
                v = self.g(rd)
                (self.wb if byte else self.ww)(a, v)
            if not w >> 24 & 1 or w >> 21 & 1: r[rn] = e
            if w >> 20 & 1:
                r[rd] = v
                if rd == 15:
                    if v & 1: raise Undefined("thumb return %08X from %08X" % (v, pc))
                    return
            r[15] = npc; return
        if k == 4:                                              # ldm / stm
            rn = w >> 16 & 15; L = w >> 20 & 1; up = w >> 23 & 1; pre = w >> 24 & 1
            lst = [i for i in range(16) if w >> i & 1]; b = r[rn]; n = len(lst) * 4
            a = b if up else b - n
            if pre == up: a += 4
            jump = False; vals = []
            for i in lst:
                if L:
                    vals.append((i, self.rw(a)))
                else: self.ww(a, self.g(i) if i != rn else b)
                a += 4
            if w >> 21 & 1: r[rn] = (b + n if up else b - n) & M
            for i, v in vals:
                r[i] = v
                if i == 15:
                    if v & 1: raise Undefined("thumb return %08X from %08X" % (v, pc))
                    jump = True
            if not jump: r[15] = npc
            return
        if k == 7 and (w & 0x0F000010) == 0x0E000010:           # mcr / mrc: cache maintenance, treated as no-op
            if w >> 20 & 1 and (w >> 12 & 15) != 15: r[w >> 12 & 15] = 0
            r[15] = npc; return
        raise Undefined("%08X: %08X" % (pc, w))
    def run(self, end, limit):
        """goes on until it comes to the address `end`"""
        r, hooks, words, known, most = self.r, self.hooks, self.words, FAST.get, self.count + limit
        while (pc := r[15]) != end:
            p = words.get(pc >> 12)
            if p is None or pc & 3 or pc in hooks or self.trace or not (do := known(p[(pc & 0xFFF) >> 2])): self.step()
            else: self.count += 1; do(self, r, pc)
            if self.count > most: raise Stop("instruction limit at %08X" % r[15])
    # ---- call a function
    def call(self, addr, *args, sp=0xCF000000, limit=5_000_000, stack=()):
        r = self.r; r[13] = sp
        for i, x in enumerate(args[:4]): r[i] = x & M
        for i, x in enumerate(tuple(args[4:]) + tuple(stack)): self.ww(sp + i * 4, x)
        r[14] = 0xFFFFFFF0; r[15] = addr
        self.run(0xFFFFFFF0, limit)
        return r[0]
def load(path): return open(path, "rb").read()
