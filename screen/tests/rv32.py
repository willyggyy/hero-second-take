"""Runs the module's C++ code on the PC: built for a small RISC-V processor by the compiler that comes with the
Arduino ESP32 core, then interpreted here. Every `ecall` goes to a Python function, which plays screen, Wi-Fi and clock.
"""
import os
import struct
import subprocess
from pathlib import Path
import numba as nb
import numpy as np

OPS = {n: i for i, n in enumerate("""bad lui auipc jal jalr beq bne blt bge bltu bgeu lb lh lw lbu lhu sb sh sw addi slti sltiu xori ori andi slli srli srai
add sub sll slt sltu xor srl sra or and mul mulh mulhsu mulhu div divu rem remu fence ecall ebreak""".split())}


def compiler():
    base = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".arduino15")) / "Arduino15" / "packages" / "esp32" / "tools" / "riscv32-esp-elf-gcc"
    found = sorted(base.glob("*/bin/riscv32-esp-elf-g++*"))
    return found[-1] if found else None


def build(sources, out, *flags):
    """compiles and links; returns the path of the program"""
    cmd = [str(compiler()), "-march=rv32im", "-mabi=ilp32", "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter", "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics", "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-ffunction-sections", "-Wl,--gc-sections", "-nostartfiles",
           "-Wl,-Ttext-segment=0x10000", "-Wl,--no-relax", "-Wl,-z,muldefs", *map(str, flags), *map(str, sources), "-o", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-4000:])
    return Path(out)


def decode(words):
    """instruction words -> arrays of operation, registers, immediate"""
    n = len(words)
    op, rd, a, b, imm = (np.zeros(n, np.int32) for _ in range(5))
    F = {0x03: ("lb", "lh", "lw", 0, "lbu", "lhu"), 0x23: ("sb", "sh", "sw"), 0x63: ("beq", "bne", 0, 0, "blt", "bge", "bltu", "bgeu"),
         0x13: ("addi", 0, "slti", "sltiu", "xori", 0, "ori", "andi"), 0x33: ("add", "sll", "slt", "sltu", "xor", "srl", "or", "and"),
         1: ("mul", "mulh", "mulhsu", "mulhu", "div", "divu", "rem", "remu")}
    for i, w in enumerate(words.tolist()):
        o, f3, f7 = w & 127, w >> 12 & 7, w >> 25
        s = w - (1 << 32) if w >> 31 else w
        name, im = "bad", s >> 20
        if o == 0x37 or o == 0x17:
            name, im = ("lui" if o == 0x37 else "auipc"), (w & 0xFFFFF000) - ((w >> 31) << 32)
        elif o == 0x6F:
            name, im = "jal", (s >> 31) * (1 << 20) | (w >> 12 & 255) << 12 | (w >> 20 & 1) << 11 | (w >> 21 & 1023) << 1
        elif o == 0x67:
            name = "jalr"
        elif o == 0x63 and F[o][f3]:
            name, im = F[o][f3], (s >> 31) * (1 << 12) | (w >> 7 & 1) << 11 | (w >> 25 & 63) << 5 | (w >> 8 & 15) << 1
        elif o == 0x03 and f3 < 6 and F[o][f3]:
            name = F[o][f3]
        elif o == 0x23 and f3 < 3:
            name, im = F[o][f3], (s >> 25) << 5 | (w >> 7 & 31)
        elif o == 0x13:
            name = F[o][f3] or ("slli" if f3 == 1 else "srai" if f7 & 32 else "srli")
            if f3 in (1, 5):
                im = w >> 20 & 31
        elif o == 0x33 and f7 == 1:
            name = F[1][f3]
        elif o == 0x33 and f7 in (0, 32):
            name = {(0, 32): "sub", (5, 32): "sra"}.get((f3, f7), F[o][f3])
        elif o == 0x0F:
            name = "fence"
        elif o == 0x73:
            name = "ecall" if w >> 20 == 0 else "ebreak"
        op[i], rd[i], a[i], b[i], imm[i] = OPS[name], w >> 7 & 31, w >> 15 & 31, w >> 20 & 31, im
    return op, rd, a, b, imm


@nb.njit(cache=True)
def run(m, r, pc, base, op, rd, ra, rb, imm, steps):
    """-> why it stopped (0 out of steps, 1 ecall, 2 ebreak, 3 bad instruction, 4 bad address), pc, steps used"""
    size, n, left = len(m), len(op), steps
    while left > 0:
        i = (pc - base) >> 2
        if i < 0 or i >= n:
            return 3, pc, steps - left
        left -= 1
        o, d, x, y, k = op[i], rd[i], np.int64(r[ra[i]]), np.int64(r[rb[i]]), np.int64(imm[i])
        nxt = pc + 4
        v = np.int64(0)
        if o == 19: v = x + k
        elif 11 <= o <= 18:
            p = (x + k) & 0xFFFFFFFF
            if p < 0x1000 or p + 4 > size:
                return 4, pc, steps - left
            if o == 13: v = np.int64(m[p]) | np.int64(m[p + 1]) << 8 | np.int64(m[p + 2]) << 16 | np.int64(m[p + 3]) << 24
            elif o == 18:
                m[p], m[p + 1], m[p + 2], m[p + 3] = y & 255, y >> 8 & 255, y >> 16 & 255, y >> 24 & 255
                pc = nxt
                continue
            elif o == 14: v = np.int64(m[p])
            elif o == 16:
                m[p] = y & 255
                pc = nxt
                continue
            elif o == 15: v = np.int64(m[p]) | np.int64(m[p + 1]) << 8
            elif o == 12: v = np.int64(np.int16(np.int64(m[p]) | np.int64(m[p + 1]) << 8))
            elif o == 11: v = np.int64(np.int8(m[p]))
            else:
                m[p], m[p + 1] = y & 255, y >> 8 & 255
                pc = nxt
                continue
        elif 5 <= o <= 10:
            if o == 5: t = x == y
            elif o == 6: t = x != y
            elif o == 7: t = x < y
            elif o == 8: t = x >= y
            elif o == 9: t = (x & 0xFFFFFFFF) < (y & 0xFFFFFFFF)
            else: t = (x & 0xFFFFFFFF) >= (y & 0xFFFFFFFF)
            pc = pc + k if t else nxt
            continue
        elif o == 28: v = x + y
        elif o == 29: v = x - y
        elif o == 38: v = x * y
        elif o == 1: v = k
        elif o == 2: v = pc + k
        elif o == 3: v, nxt = np.int64(nxt), pc + k
        elif o == 4: v, nxt = np.int64(nxt), np.int64((x + k) & 0xFFFFFFFE)
        elif o == 25: v = x << k
        elif o == 26: v = (x & 0xFFFFFFFF) >> k
        elif o == 27: v = x >> k
        elif o == 24: v = x & k
        elif o == 23: v = x | k
        elif o == 22: v = x ^ k
        elif o == 20: v = np.int64(x < k)
        elif o == 21: v = np.int64((x & 0xFFFFFFFF) < (k & 0xFFFFFFFF))
        elif o == 37: v = x & y
        elif o == 36: v = x | y
        elif o == 33: v = x ^ y
        elif o == 30: v = x << (y & 31)
        elif o == 34: v = (x & 0xFFFFFFFF) >> (y & 31)
        elif o == 35: v = x >> (y & 31)
        elif o == 31: v = np.int64(x < y)
        elif o == 32: v = np.int64((x & 0xFFFFFFFF) < (y & 0xFFFFFFFF))
        elif o == 39: v = (x * y) >> 32
        elif o == 40: v = (x * (y & 0xFFFFFFFF)) >> 32
        elif o == 41: v = np.int64((np.uint64(x & 0xFFFFFFFF) * np.uint64(y & 0xFFFFFFFF)) >> np.uint64(32))
        elif o == 42 or o == 44:
            if y == 0: v = np.int64(-1) if o == 42 else x
            else:
                q = abs(x) // abs(y)
                if (x < 0) != (y < 0): q = -q
                v = q if o == 42 else x - q * y
        elif o == 43 or o == 45:
            p, q = x & 0xFFFFFFFF, y & 0xFFFFFFFF
            if q == 0: v = np.int64(-1) if o == 43 else p
            else: v = p // q if o == 43 else p % q
        elif o == 46: pass
        elif o == 47: return 1, nxt, steps - left
        elif o == 48: return 2, pc, steps - left
        else: return 3, pc, steps - left
        if d: r[d] = np.int32(v)
        pc = nxt
    return 0, pc, steps


class Machine:
    """one program with its memory; `calls` maps the number in a7 to a function(machine, a0, a1, ...)
    1 end, 2 print, 3 get memory, 4 give it back are served here"""

    def __init__(self, elf, calls, memory=4 << 20, heap=1 << 20):
        d = Path(elf).read_bytes()
        self.m, self.r, self.steps = np.zeros(memory, np.uint8), np.zeros(32, np.int32), 0
        self.calls = {1: lambda *a: None, 2: self.show, 3: self.alloc, 4: self.free} | calls
        self.blocks, self.used, self.peak, self.most, self.said = {}, 0, 0, heap, ""
        self.pc = struct.unpack_from("<I", d, 24)[0]
        phoff, shoff = struct.unpack_from("<II", d, 28)
        phsize, phn, shsize, shn, shstr = struct.unpack_from("<HHHHH", d, 42)
        end = 0
        code = []
        for i in range(phn):
            kind, off, va, _, size, whole, flags, _ = struct.unpack_from("<8I", d, phoff + i * phsize)
            if kind == 1:
                self.m[va:va + size] = np.frombuffer(d, np.uint8, size, off)
                end = max(end, va + whole)
                if flags & 1:
                    code.append((va, size))
        self.base, size = min(code)
        self.code = decode(np.frombuffer(self.m[self.base:self.base + size // 4 * 4].tobytes(), "<u4"))
        self.first, self.limit = (end + 15) & ~15, memory - (256 << 10)         # 256 KB for the stack
        self.r[2] = memory - 16
        self.names = {}
        sh = [struct.unpack_from("<10I", d, shoff + i * shsize) for i in range(shn)]
        for s in sh:
            if s[1] == 2:
                text = sh[s[6]][4]
                for at in range(s[4], s[4] + s[5], 16):
                    name, value = struct.unpack_from("<II", d, at)
                    self.names[value] = d[text + name:d.index(b"\0", text + name)].decode()

    def show(self, m, p, n, *_):
        self.said += bytes(self.m[p:p + n]).decode("utf-8", "replace")
        return n

    def alloc(self, m, n, *_):
        """first gap that is large enough; filled with rubbish, as on the real thing"""
        if self.used + n > self.most:
            return 0
        at = self.first
        for a in sorted(self.blocks):
            if a - at >= n + 32:
                break
            at = (a + self.blocks[a] + 31) & ~15
        assert at + n < self.limit
        self.blocks[at] = n
        self.used += n
        self.peak = max(self.peak, self.used)
        self.m[at:at + n + 16] = 0xA5
        return at

    def free(self, m, p, *_):
        if p:
            n = self.blocks.pop(p)                           # KeyError: given back twice, or never given out
            assert (self.m[p + n:p + n + 16] == 0xA5).all(), "written behind the end of a block"
            self.used -= n
        return 0

    def where(self, pc):
        best = max((a for a, n in self.names.items() if a <= pc and n), default=0)
        return "%s+%d" % (self.names.get(best, "?"), pc - best)

    def text(self, at):
        e = at
        while self.m[e]:
            e += 1
        return bytes(self.m[at:e]).decode("utf-8", "replace")

    def data(self, at, n):
        return self.m[at:at + n]

    def go(self, stop=lambda: False, most=1 << 40):
        """runs until the program ends (a call returns None) or stop() says so"""
        while self.steps < most:
            why, self.pc, used = run(self.m, self.r, self.pc, self.base, *self.code, 50_000_000)
            self.steps += used
            if why == 0:
                if stop():
                    return None
                continue
            if why != 1:
                raise RuntimeError("%s at %s (called from %s)" % ({2: "abort", 3: "bad instruction", 4: "bad address"}[why], self.where(self.pc), self.where(int(self.r[1]) & 0xFFFFFFFF)))
            v = self.calls[int(self.r[17])](self, *(int(x) & 0xFFFFFFFF for x in self.r[10:17]))
            if v is None:
                return int(self.r[10])
            self.r[10] = np.int32(np.uint32(v & 0xFFFFFFFF))
            if stop():
                return None
        raise RuntimeError("too many steps, now at " + self.where(self.pc))
