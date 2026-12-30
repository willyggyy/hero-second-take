"""Makes the program for the camera out of stab.c and loader.c.
Uses the project's own small compiler firmware/src/cc.py (only read, not changed)."""
import re, struct, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'firmware' / 'src'))
import cc
import llvmlite.binding as llvm
from pycparser import c_parser

# int sys(address, a, b, c, d, e, f): calls a function of the camera with a..d in r0-r3 and e, f on the stack
SYS = (0xE92D4010, 0xE1A0C000, 0xE1A00001, 0xE1A01002, 0xE1A02003, 0xE59D3008, 0xE59D4010, 0xE59DE00C, 0xE24DD008, 0xE58D4004, 0xE58DE000, 0xE12FFF3C, 0xE28DD008, 0xE8BD8010)
DROP = (0xEE070F3E, 0xE0800002, 0xE2511001, 0x1AFFFFFB, 0xE3A00000, 0xEE070F9A, 0xE12FFF1E)          # r1 cache lines, r2 bytes from each other: write back and forget; wait
FRESH = (0xE3A01000, 0xEE071F9A, 0xEE070F35, 0xEE071FD5, 0xEE071F9A, 0xEE071F95, 0xE12FFF1E)        # one changed instruction: forget the old one everywhere


def table():
    w = np.load(HERE / 'fir.npy', allow_pickle=True).item()
    pack = lambda v: ', '.join('0x%X' % (a & 0xFFFF | (b & 0xFFFF) << 16) for a, b in zip(v[::2], v[1::2])); keys = [(fps, 24, l) for fps in (30, 60, 'rough') for l in range(1, 7)]
    v = [int(x) for k in keys for axis in (0, 1) for x in w[k][axis][1:]]; h = [int(w[k][axis][0]) for k in keys for axis in (0, 1)]; assert max(map(abs, v + h)) < 32768          # the first factor belongs to the held place
    return pack(v), pack(h)


def source():
    return cc.plain((HERE / 'stab.c').read_text(encoding='utf-8').replace('FIR_TABLE', table()[0]).replace('KEEP_TABLE', table()[1]))


def ir(text, triple, layout):
    lines = cc.Compiler(c_parser.CParser().parse(text)).out
    text = 'target triple = "%s"\ntarget datalayout = "%s"\ndeclare i32 @sys(i32, i32, i32, i32, i32, i32, i32)\n%s\nattributes #0 = { nounwind "no-builtins" }\n' % (triple, layout, '\n'.join(lines))
    return re.sub(r'define internal (\w+ @(hook|task|sums|moved|learn|picture|divide|save|send|end|choice|remember|doubt|look|shape|froze|turn|band|strips|odd|after|ring|guessed|intime|rule|follow|round|rough)\()', r'define \1', text)


# single instructions of the camera's processor (ARMv6) for the small functions of the same names in stab.c, which say what they do
FASTER = dict(four='%r = call i32 @llvm.arm.usada8(i32 %a1, i32 0, i32 %a0)\n  ret i32 %r', even='%r = call i32 @llvm.arm.uxtab16(i32 %a0, i32 %a1)\n  ret i32 %r',
              odds='%t = call i32 @llvm.fshr.i32(i32 %a1, i32 %a1, i32 8)\n  %r = call i32 @llvm.arm.uxtab16(i32 %a0, i32 %t)\n  ret i32 %r',
              soon='%p = inttoptr i32 %a0 to ptr\n  call void @llvm.prefetch.p0(ptr %p, i32 0, i32 3, i32 1)\n  ret void')
def faster(text):
    n = 0
    for k, v in FASTER.items(): text, i = re.subn(r'(define internal \w+ @%s\([^)]*\) #0 \{\n).*?\n\}' % k, lambda m: m[1] + '  ' + v + '\n}', text, flags=re.S); n += i
    return text + ('declare i32 @llvm.arm.usada8(i32, i32, i32)\ndeclare i32 @llvm.arm.uxtab16(i32, i32)\ndeclare i32 @llvm.fshr.i32(i32, i32, i32)\ndeclare void @llvm.prefetch.p0(ptr, i32 immarg, i32 immarg, i32 immarg)\n' if n else '')


def compiled(text, size):
    llvm.initialize_all_targets(); llvm.initialize_all_asmprinters()
    t = 'armv6-unknown-linux-gnueabi'
    tm = llvm.Target.from_triple(t).create_target_machine(cpu='arm1136jf-s', features='+strict-align,+soft-float,-vfp2,-vfp2sp', opt=2, reloc='static', codemodel='small')
    mod = llvm.parse_assembly(faster(ir(text, t, tm.target_data)).replace('{ nounwind "no', '{ nounwind %s"no' % ('optsize ' if size else ''))); mod.verify()
    tune = llvm.create_pipeline_tuning_options(speed_level=2)
    if size: tune.loop_unrolling = tune.loop_vectorization = tune.slp_vectorization = False
    pb = llvm.create_pass_builder(tm, tune); pb.getModulePassManager().run(mod, pb)
    return tm.emit_object(mod)


def link(obj, base, head):
    """-> bytes for the address base, {name: address}, [places of the words that are addresses]"""
    u = lambda f, o: struct.unpack_from('<' + f, obj, o)
    shoff, shn = u('I', 32)[0], u('H', 48)[0]; sec = [u('10I', shoff + 40 * i) for i in range(shn)]; names = sec[u('H', 50)[0]][4]
    text = lambda o: obj[o:obj.index(b'\0', o)].decode()
    out, where, sym, moves = bytearray(head), {}, {}, []
    sysat = base + len(out); out += struct.pack('<%dI' % len(SYS), *SYS)
    for kind in (0, 1, 2):                 # code and constants, data, empty
        for i, s in enumerate(sec):
            nm = text(names + s[0])
            if not s[2] & 2 or nm.startswith('.ARM.ex') or (2 if s[1] == 8 else s[2] & 1) != kind: continue
            out += bytes(-len(out) % max(4, s[8])); where[i] = len(out); out += bytes(s[5]) if s[1] == 8 else obj[s[4]:s[4] + s[5]]
    tab = next(s for s in sec if s[1] == 2); st = sec[tab[6]][4]
    def symbol(n):
        nm, val, _, info, _, idx = u('IIIBBH', tab[4] + 16 * n)
        if idx == 0:
            assert text(st + nm) == 'sys', text(st + nm); return sysat
        return base + where[idx] + val
    for n in range(tab[5] // 16):
        nm, _, _, info, _, idx = u('IIIBBH', tab[4] + 16 * n)
        if nm and idx in where: sym[text(st + nm)] = symbol(n)
    for s in sec:
        if s[1] != 9 or s[7] not in where: continue
        for k in range(s[5] // 8):
            place, info = u('II', s[4] + 8 * k); o = where[s[7]] + place; w, = struct.unpack_from('<I', out, o); kind = info & 255; pc = base + o
            if kind == 40: continue
            to = symbol(info >> 8)
            if kind == 2: w = w + to & 0xFFFFFFFF; moves.append(o)
            elif kind == 3: w = w + to - pc & 0xFFFFFFFF
            elif kind in (28, 29): w = w & 0xFF000000 | (to - pc >> 2) + ((w & 0xFFFFFF) - (w << 1 & 0x1000000)) & 0xFFFFFF
            else: raise ValueError(kind)
            struct.pack_into('<I', out, o, w)
    out += bytes(-len(out) % 32)
    return out, dict(sym, sys=sysat), moves


CALL, JUMP, LOADER = 0xC02F062C, 0xC0403140, 0xC0403148
firmware = lambda a: struct.unpack_from('<I', (HERE.parents[2] / 'firmware-stock' / 'hero-plus-lcd' / 'unpacked' / 'main.bin').read_bytes(), a - 0xC0100000)[0]


def program(size=0):
    """d:\\stab.bin: stands anywhere, its loader adds the address.  Words 0..3: jump to main, the task, the copy, the changed call"""
    head = bytearray(96); head[32:32 + 4 * len(DROP)] = struct.pack('<%dI' % len(DROP), *DROP); head[64:64 + 4 * len(FRESH)] = struct.pack('<%dI' % len(FRESH), *FRESH)
    out, sym, moves = link(compiled(source(), size), 0, head)
    off = JUMP - (CALL + 4 & ~3); blx = 0xF000 | off >> 12 & 0x7FF | (0xE800 | off >> 1 & 0x7FF) << 16
    struct.pack_into('<4I', out, 0, 0xEA000000 | (sym['main'] - 8 >> 2) & 0xFFFFFF, sym['task'], sym['hook'], blx)
    n = len(out); moves = [4, 8] + moves
    out += struct.pack('<%dI' % (2 + len(moves)), 0x42415453, 2 + len(moves), *moves); out += bytes(-len(out) % 32)
    return bytes(out), sym, n


def loader(size, whole):
    """d:\\stab1.bin, stands at JUMP: 512 bytes, main at JUMP + 64"""
    text = cc.plain((HERE / 'loader.c').read_text(encoding='utf-8'))
    for k, v in dict(SIZE=size, ALL=whole, WORD1=firmware(CALL), WORD2=firmware(0xC029610C)).items(): text = re.sub(r'\b%s\b' % k, '0x%X' % v, text)
    out, sym, _ = link(compiled(text, 1), JUMP, struct.pack('<2I', 0xE51FF004, 0))
    assert sym['main'] == JUMP + 64 and len(out) <= 512, (hex(sym['main']), len(out))
    return bytes(out) + bytes(512 - len(out)), sym


STUB, TRUE, STOCK = 0xC0404200, 0xC05BF124, 0xC0157089          # TRUE: where the camera keeps the address of its command `true`
def stub():
    """what the command `true` does for a moment: reads the file of its first word to JUMP and calls JUMP + 64 with the same r0, r1, r2"""
    return (0xE92D4037, 0xE5920004, 0xE3A01C02, 0xE59F4034, 0xE1A02004, 0xE59F3030, 0xE12FFF33, 0xE3500000, 0x1A000006, 0xE1A00004, 0xE3A01C02, 0xE59F301C, 0xE12FFF33,
            0xE89D0007, 0xE2843040, 0xE12FFF33, 0xE28DD00C, 0xE8BD8030, JUMP, 0xC028FEE1, 0xC02C7950)


def script():
    assert firmware(TRUE) == STOCK
    return ('# HERO+ LCD (HD3.21.02.00 only): own stabiliser, test\n' + ''.join('writel 0x%08X 0x%08X\n' % (STUB + 4 * i, w) for i, w in enumerate(stub()))
            + 'writel 0x%08X 0x%08X\ntrue d:\\stab1.bin d:\\stab2.bin\nwritel 0x%08X 0x%08X\n' % (TRUE, STUB, TRUE, STOCK))


def files(size=0):
    p, s, n = program(size); l, ls = loader(n, len(p)); return {'autoexec.ash': script().encode(), 'stab1.bin': l, 'stab2.bin': p}, s, ls


if __name__ == '__main__':
    f, s, ls = files(); print({k: len(v) for k, v in f.items()}); print(f['autoexec.ash'].decode())
    if len(sys.argv) > 1:
        for k, v in f.items(): (Path(sys.argv[1]) / k).write_bytes(v)
