"""Makes a program for the camera's Linux out of a C file:  python firmware/src/cc.py firmware/src/live.c app/live

This is a compiler for the part of C that live.c uses: int, unsigned, unsigned char, pointers, arrays, enum.  pycparser reads the file, this
one puts it into LLVM's language, llvmlite makes ARMv6 code of it and link() a program file that needs no library.  Nothing has to be installed
that is not a Python package.  Any other compiler does it too:
    arm-linux-gnueabi-gcc -march=armv6 -marm -Os -static -nostdlib -ffreestanding live.c sys.s -o live
"""
import struct
import sys
from pathlib import Path

INT, UINT, BYTE, VOID = ("i32", True), ("i32", False), ("i8", False), ("void", False)
BASE = 0x10000
# sys.s: the first instructions, which call main(argc, argv) and end the program with what it returns, and int sys(number, a, b, c, d, e, f)
START = (0xE59D0000, 0xE28D1004, 0xE3CDD007, 0xEB000000, 0xE3A07001, 0xEF000000)
SYS = (0xE92D00F0, 0xE1A07000, 0xE1A00001, 0xE1A01002, 0xE1A02003, 0xE59D3010, 0xE59D4014, 0xE59D5018, 0xEF000000, 0xE8BD00F0, 0xE12FFF1E)


def pointer(t):
    return ("ptr", t)


def array(t, n):
    return ("array", t, n)


def size(t):
    return {"i32": 4, "i8": 1, "ptr": 4}[t[0]] if t[0] != "array" else t[2] * size(t[1])


def name(t):
    return t[0] if t[0] != "array" else "[%d x %s]" % (t[2], name(t[1]))


class Compiler:
    def __init__(self, tree):
        self.out, self.enums, self.globals, self.functions, self.texts = [], {}, {}, {"sys": (INT, [INT] * 7)}, {}
        for d in tree.ext:
            if type(d).__name__ == "FuncDef":
                self.functions[d.decl.name] = self.signature(d.decl.type)
        for d in tree.ext:
            getattr(self, "top_" + type(d).__name__)(d)
        for text, n in self.texts.items():
            self.out.append("@t%d = internal constant [%d x i8] c\"%s\"" % (n, len(text) + 1, "".join("\\%02X" % b for b in text + b"\0")))

    def fail(self, node, why):
        raise SyntaxError("%s: %s" % (node.coord, why))

    # ---- what is declared
    def type_of(self, node):
        kind = type(node).__name__
        if kind in ("TypeDecl", "Decl", "Typename"):
            return self.type_of(node.type)
        if kind == "PtrDecl":
            return pointer(self.type_of(node.type))
        if kind == "ArrayDecl":
            return array(self.type_of(node.type), self.constant(node.dim) if node.dim else 0)
        if kind == "Enum":
            return INT
        words = [w for w in node.names if w not in ("const",)]
        found = {("int",): INT, ("unsigned",): UINT, ("unsigned", "int"): UINT, ("unsigned", "char"): BYTE, ("char",): BYTE, ("void",): VOID}.get(tuple(words))
        return found or self.fail(node, "type %s" % " ".join(words))

    def signature(self, node):
        inner = [p for p in (node.args.params if node.args else [])]
        kinds = [self.type_of(p) for p in inner]
        return self.type_of(node.type), [pointer(k[1]) if k[0] == "array" else k for k in kinds if k != VOID]

    def constant(self, node):
        kind = type(node).__name__
        if kind == "Constant" and node.type != "string":
            return self.number(node)[0]
        if kind == "ID" and node.name in self.enums:
            return self.enums[node.name]
        if kind == "UnaryOp" and node.op in "-~":
            v = self.constant(node.expr)
            return -v if node.op == "-" else ~v
        if kind == "BinaryOp":
            a, b = self.constant(node.left), self.constant(node.right)
            return {"+": a + b, "-": a - b, "*": a * b, "|": a | b, "&": a & b, "<<": a << (b & 31), ">>": a >> (b & 31), "/": a // b if b else 0}[node.op]
        self.fail(node, "not a constant")

    def number(self, node):
        if node.type == "char":
            return self.bytes_of(node.value[1:-1])[0], INT
        text = node.value.lower().rstrip("ul")
        v = int(text, 8) if len(text) > 1 and text[0] == "0" and text.isdigit() else int(text, 0)
        return v, UINT if "u" in node.value.lower() or v > 0x7FFFFFFF else INT

    @staticmethod
    def bytes_of(text):
        return text.encode("latin1").decode("unicode_escape").encode("latin1")

    def top_Decl(self, d):
        if type(d.type).__name__ == "Enum":
            n = 0
            for e in d.type.values.enumerators:
                n = self.constant(e.value) if e.value else n
                self.enums[e.name] = n
                n += 1
            return
        if type(d.type).__name__ == "FuncDecl":
            return
        t, first = self.type_of(d.type), "zeroinitializer"
        if d.init is not None and type(d.init).__name__ == "InitList":
            values = [self.constant(e) for e in d.init.exprs]
            if not t[2]:
                t = array(t[1], len(values))
            values += [0] * (t[2] - len(values))
            first = "[" + ", ".join("%s %d" % (name(t[1]), v) for v in values) + "]"
        elif d.init is not None:
            first = str(self.constant(d.init))
        self.globals[d.name] = t
        self.out.append("@%s = internal global %s %s, align %d" % (d.name, name(t), first, 4 if size(t) >= 4 else 1))

    def top_FuncDef(self, d):
        back, kinds = self.functions[d.decl.name]
        self.n, self.lines, self.allocas, self.scopes, self.loops, self.ended, self.back = 0, [], [], [{}], [], False, back
        args = [p for p in (d.decl.type.args.params if d.decl.type.args else []) if p.name]
        for i, (p, t) in enumerate(zip(args, kinds)):
            self.emit("store %s %%a%d, ptr %s" % (name(t), i, self.local(p.name, t)))
        self.statement(d.body)
        if not self.ended:
            self.emit("ret void" if back == VOID else "ret %s 0" % name(back))
        head = ", ".join("%s %%a%d" % (name(t), i) for i, t in enumerate(kinds))
        self.out.append("define %s%s @%s(%s) #0 {\n%s\n}" % ("" if d.decl.name == "main" else "internal ", name(back), d.decl.name, head, "\n".join(self.allocas + self.lines)))

    # ---- lines of LLVM's language
    def emit(self, line):
        if self.ended:
            self.label(self.new("dead"))
        self.lines.append("  " + line)
        self.ended = line.split(" ", 1)[0] in ("ret", "br")

    def value(self, line):
        self.n += 1
        self.emit("%%v%d = %s" % (self.n, line))
        return "%%v%d" % self.n

    def new(self, what):
        self.n += 1
        return "%s%d" % (what, self.n)

    def label(self, l):
        if not self.ended:
            self.lines.append("  br label %%%s" % l)
        self.lines.append(l + ":")
        self.ended = False

    def local(self, n, t):
        self.n += 1
        place = "%%%s.%d" % (n, self.n)
        self.allocas.append("  %s = alloca %s, align 4" % (place, name(t)))
        self.scopes[-1][n] = (t, place)
        return place

    # ---- statements
    def statement(self, s):
        if s is not None:
            getattr(self, "do_" + type(s).__name__, self.do_expression)(s)

    def do_expression(self, s):
        self.expr(s)

    def do_EmptyStatement(self, s):
        pass

    def do_Compound(self, s):
        self.scopes.append({})
        for x in s.block_items or []:
            self.statement(x)
        self.scopes.pop()

    def do_DeclList(self, s):
        for d in s.decls:
            self.do_Decl(d)

    def do_Decl(self, d):
        t = self.type_of(d.type)
        if "static" in d.storage:
            self.fail(d, "static inside a function")
        place = self.local(d.name, t)
        if d.init is not None:
            self.store(t, place, self.expr(d.init))

    def do_Return(self, s):
        v = self.expr(s.expr) if s.expr is not None else None
        if self.back == VOID:
            return self.emit("ret void")
        t, v = self.convert(v, self.back)
        self.emit("ret %s %s" % (name(t), v))

    def do_If(self, s):
        yes, no, end = self.new("yes"), self.new("no"), self.new("end")
        self.branch(s.cond, yes, no if s.iffalse else end)
        self.label(yes)
        self.statement(s.iftrue)
        if s.iffalse:
            if not self.ended:
                self.emit("br label %%%s" % end)
            self.label(no)
            self.statement(s.iffalse)
        self.label(end)

    def loop(self, cond, step, body, first=True):
        test, go, more, end = self.new("test"), self.new("go"), self.new("more"), self.new("end")
        if not first:
            self.emit("br label %%%s" % go)
        self.label(test)
        self.branch(cond, go, end) if cond is not None else self.emit("br label %%%s" % go)
        self.label(go)
        self.loops.append((more, end))
        self.statement(body)
        self.loops.pop()
        self.label(more)
        if step is not None:
            self.expr(step)
        self.emit("br label %%%s" % test)
        self.label(end)

    def do_While(self, s):
        self.loop(s.cond, None, s.stmt)

    def do_DoWhile(self, s):
        self.loop(s.cond, None, s.stmt, False)

    def do_For(self, s):
        self.scopes.append({})
        self.statement(s.init)
        self.loop(s.cond, s.next, s.stmt)
        self.scopes.pop()

    def do_Break(self, s):
        self.emit("br label %%%s" % self.loops[-1][1])

    def do_Continue(self, s):
        self.emit("br label %%%s" % self.loops[-1][0])

    # ---- expressions: (type, value).  Bytes become int as soon as they are read
    def convert(self, tv, t):
        have, v = tv
        if have == t or t == VOID:
            return tv
        if have[0] == t[0]:
            return t, v
        if t[0] == "i8":
            return t, self.value("trunc i32 %s to i8" % self.convert(tv, INT)[1])
        if have[0] == "i8":
            return self.convert((INT, self.value("zext i8 %s to i32" % v)), t)
        if t[0] == "ptr":
            return t, self.value("inttoptr i32 %s to ptr" % v)
        return t, self.value("ptrtoint ptr %s to i32" % v)

    def store(self, t, place, tv):
        self.emit("store %s %s, ptr %s, align %d" % (name(t), self.convert(tv, t)[1], place, size(t)))

    def load(self, t, place):
        if t[0] == "array":
            return pointer(t[1]), place
        v = self.value("load %s, ptr %s, align %d" % (name(t), place, size(t)))
        return (INT, self.value("zext i8 %s to i32" % v)) if t == BYTE else (t, v)

    def place(self, e):
        kind = type(e).__name__
        if kind == "ID":
            for s in reversed(self.scopes):
                if e.name in s:
                    return s[e.name]
            if e.name in self.globals:
                return self.globals[e.name], "@" + e.name
            self.fail(e, "%s is not known" % e.name)
        if kind == "ArrayRef":
            t, p = self.expr(e.name)
            if t[0] != "ptr":
                self.fail(e, "not a pointer")
            return t[1], self.value("getelementptr %s, ptr %s, i32 %s" % (name(t[1]), p, self.expr(e.subscript)[1]))
        if kind == "UnaryOp" and e.op == "*":
            t, p = self.expr(e.expr)
            return (t[1], p) if t[0] == "ptr" else self.fail(e, "not a pointer")
        self.fail(e, "cannot be written to")

    def expr(self, e):
        return getattr(self, "ex_" + type(e).__name__, lambda e: self.fail(e, type(e).__name__))(e)

    def ex_Constant(self, e):
        if e.type == "string":
            text = b"".join(self.bytes_of(x) for x in e.value[1:-1].split('" "'))
            return pointer(BYTE), "@t%d" % self.texts.setdefault(text, len(self.texts))
        v, t = self.number(e)
        return t, self.signed(v)

    @staticmethod
    def signed(v):
        return str(v if v < 0x80000000 else v - (1 << 32))

    def ex_ID(self, e):
        return (INT, self.signed(self.enums[e.name])) if e.name in self.enums else self.load(*self.place(e))

    def ex_ArrayRef(self, e):
        return self.load(*self.place(e))

    def ex_Cast(self, e):
        return self.convert(self.expr(e.expr), self.type_of(e.to_type))

    def ex_ExprList(self, e):
        for x in e.exprs:
            last = self.expr(x)
        return last

    def ex_Assignment(self, e):
        t, place = self.place(e.lvalue)
        v = self.expr(e.rvalue)
        if e.op != "=":
            v = self.calculate(e, e.op[:-1], self.load(t, place), v)
        self.store(t, place, v)
        return self.convert(v, t) if t != BYTE else (INT, self.value("and i32 %s, 255" % self.convert(v, INT)[1]))

    def ex_UnaryOp(self, e):
        if e.op == "sizeof":
            t = self.type_of(e.expr) if type(e.expr).__name__ == "Typename" else self.place(e.expr)[0]
            return INT, str(size(t))
        if e.op == "&":
            t, p = self.place(e.expr)
            return pointer(t[1] if t[0] == "array" else t), p
        if e.op == "*":
            return self.load(*self.place(e))
        if e.op in ("++", "--", "p++", "p--"):
            t, place = self.place(e.expr)
            old = self.load(t, place)
            new = self.calculate(e, e.op[-1], old, (INT, "1"))
            self.store(t, place, new)
            return old if e.op[0] == "p" else new
        if e.op == "!":
            return INT, self.value("zext i1 %s to i32" % self.value("xor i1 %s, true" % self.truth(e.expr)))
        t, v = self.expr(e.expr)
        return t, {"-": lambda: self.value("sub i32 0, %s" % v), "~": lambda: self.value("xor i32 %s, -1" % v), "+": lambda: v}[e.op]()

    def calculate(self, e, op, a, b):
        if a[0][0] == "ptr" and op in "+-" and b[0][0] != "ptr":
            i = b[1] if op == "+" else self.value("sub i32 0, %s" % b[1])
            return a[0], self.value("getelementptr %s, ptr %s, i32 %s" % (name(a[0][1]), a[1], i))
        if b[0][0] == "ptr" and op == "+":
            return self.calculate(e, op, b, a)
        if a[0][0] == "ptr" and op == "-":
            d = self.value("sub i32 %s, %s" % (self.convert(a, INT)[1], self.convert(b, INT)[1]))
            return INT, d if size(a[0][1]) == 1 else self.value("sdiv exact i32 %s, %d" % (d, size(a[0][1])))
        signed = a[0] != UINT and b[0] != UINT if op not in ("<<", ">>") else a[0] != UINT
        what = {"+": "add", "-": "sub", "*": "mul", "&": "and", "|": "or", "^": "xor", "<<": "shl", ">>": "ashr" if signed else "lshr",
                "/": "sdiv" if signed else "udiv", "%": "srem" if signed else "urem"}.get(op) or self.fail(e, op)
        if op in "/%" and not b[1].lstrip("-").isdigit():
            self.fail(e, "the camera's processor cannot divide: only by constants")
        return INT if signed else UINT, self.value("%s i32 %s, %s" % (what, a[1], b[1]))

    def ex_BinaryOp(self, e):
        if e.op in ("&&", "||", "==", "!=", "<", ">", "<=", ">="):
            return INT, self.value("zext i1 %s to i32" % self.truth(e))
        return self.calculate(e, e.op, self.expr(e.left), self.expr(e.right))

    def truth(self, e):
        """-> i1"""
        if type(e).__name__ == "BinaryOp" and e.op in ("&&", "||"):
            yes, no, end, place = self.new("yes"), self.new("no"), self.new("end"), self.local("", INT)
            self.branch(e, yes, no)
            self.label(yes)
            self.emit("store i32 1, ptr %s" % place)
            self.emit("br label %%%s" % end)
            self.label(no)
            self.emit("store i32 0, ptr %s" % place)
            self.label(end)
            return self.value("icmp ne i32 %s, 0" % self.value("load i32, ptr %s" % place))
        if type(e).__name__ == "BinaryOp" and e.op in ("==", "!=", "<", ">", "<=", ">="):
            a, b = self.expr(e.left), self.expr(e.right)
            signed = "u" if UINT in (a[0], b[0]) or a[0][0] == "ptr" else "s"
            what = {"==": "eq", "!=": "ne", "<": signed + "lt", ">": signed + "gt", "<=": signed + "le", ">=": signed + "ge"}[e.op]
            return self.value("icmp %s i32 %s, %s" % (what, self.convert(a, INT)[1] if a[0][0] == "ptr" else a[1], self.convert(b, INT)[1] if b[0][0] == "ptr" else b[1]))
        return self.value("icmp ne i32 %s, 0" % self.convert(self.expr(e), INT)[1])

    def branch(self, e, yes, no):
        if type(e).__name__ == "BinaryOp" and e.op in ("&&", "||"):
            half = self.new("half")
            self.branch(e.left, half, no) if e.op == "&&" else self.branch(e.left, yes, half)
            self.label(half)
            return self.branch(e.right, yes, no)
        if type(e).__name__ == "UnaryOp" and e.op == "!":
            return self.branch(e.expr, no, yes)
        self.emit("br i1 %s, label %%%s, label %%%s" % (self.truth(e), yes, no))

    def ex_TernaryOp(self, e):
        yes, no, end, place = self.new("yes"), self.new("no"), self.new("end"), None
        self.branch(e.cond, yes, no)
        self.label(yes)
        a = self.expr(e.iftrue)
        t = a[0]
        place = self.local("", t)
        self.store(t, place, a)
        self.emit("br label %%%s" % end)
        self.label(no)
        self.store(t, place, self.expr(e.iffalse))
        self.label(end)
        return self.load(t, place)

    def ex_FuncCall(self, e):
        if e.name.name not in self.functions:
            self.fail(e, "%s is not known" % e.name.name)
        back, kinds = self.functions[e.name.name]
        args = [self.convert(self.expr(x), t) for x, t in zip(e.args.exprs if e.args else [], kinds)]
        if len(args) != len(kinds) or e.args and len(e.args.exprs) != len(kinds):
            self.fail(e, "%d arguments" % len(kinds))
        line = "call %s @%s(%s)" % (name(back), e.name.name, ", ".join("%s %s" % (name(t), v) for t, v in args))
        if back == VOID:
            self.emit(line)
            return INT, "0"
        return back, self.value(line)


def code(source, filename="live.c"):
    """C -> an ARM object file"""
    import llvmlite.binding as llvm
    from pycparser import c_parser
    llvm.initialize_all_targets()
    llvm.initialize_all_asmprinters()
    tm = llvm.Target.from_triple("armv6-unknown-linux-gnueabi").create_target_machine(cpu="arm1136jf-s", features="+strict-align,+soft-float,-vfp2,-vfp2sp", opt=2, reloc="static", codemodel="small")
    lines = Compiler(c_parser.CParser().parse(plain(source), filename)).out
    text = 'target triple = "armv6-unknown-linux-gnueabi"\ntarget datalayout = "%s"\ndeclare i32 @sys(i32, i32, i32, i32, i32, i32, i32)\n%s\nattributes #0 = { nounwind "no-builtins" }\n' % (tm.target_data, "\n".join(lines))
    module = llvm.parse_assembly(text)
    module.verify()
    tune = llvm.create_pipeline_tuning_options(speed_level=2)
    builder = llvm.create_pass_builder(tm, tune)
    builder.getModulePassManager().run(module, builder)
    return tm.emit_object(module)


def plain(source):
    """without comments, which pycparser does not know; the lines keep their numbers"""
    out, i = [], 0
    while i < len(source):
        if source.startswith("/*", i):
            j = source.index("*/", i) + 2
            out.append("\n" * source.count("\n", i, j) or " ")
            i = j
        elif source[i] in "\"'":
            j = i + 1
            while source[j] != source[i]:
                j += 2 if source[j] == "\\" else 1
            out.append(source[i:j + 1])
            i = j + 1
        else:
            out.append(source[i])
            i += 1
    return "".join(out)


def link(obj):
    """an object file and the few instructions above -> a program file"""
    u = lambda f, o: struct.unpack_from("<" + f, obj, o)
    shoff, shn = u("I", 0x20)[0], u("H", 0x30)[0]
    sections = [u("10I", shoff + 40 * i) for i in range(shn)]
    names = sections[u("H", 0x32)[0]][4]
    text = lambda o: obj[o:obj.index(b"\0", o)].decode()
    called = [text(names + s[0]) for s in sections]
    fixed, moving = bytearray(struct.pack("<%dI" % (len(START) + len(SYS)), *START, *SYS)), bytearray()
    where, rest = {}, []
    HEAD = 52 + 2 * 32
    for i, s in enumerate(sections):      # code and constants first, then what is written to, then what is empty at the start
        if not s[2] & 2 or called[i].startswith((".ARM.exidx", ".ARM.extab")):
            continue
        if s[1] == 8:
            rest.append(i)
        else:
            part = moving if s[2] & 1 else fixed
            part += bytes(-len(part) % max(4, s[8]))
            where[i] = (part, len(part))
            part += obj[s[4]:s[4] + s[5]]
    fixed += bytes(-len(fixed) % 4)
    data = (BASE + HEAD + len(fixed) + 0xFFF & ~0xFFF) + (HEAD + len(fixed) & 0xFFF)      # the same place within a page as in the file
    empty = len(moving) + -len(moving) % 32
    at = {i: (BASE + HEAD if part is fixed else data) + o for i, (part, o) in where.items()}
    for i in rest:
        empty += -(data + empty) % max(4, sections[i][8])
        at[i] = data + empty
        empty += sections[i][5]
    table = next(s for s in sections if s[1] == 2)
    strings, own = sections[table[6]][4], {"sys": BASE + HEAD + 4 * len(START)}

    def symbol(n):
        nm, value, _, info, _, index = u("IIIBBH", table[4] + 16 * n)
        if index == 0:
            return own[text(strings + nm)]
        return at[index] + value
    main = next(symbol(n) for n in range(table[5] // 16) if text(strings + u("I", table[4] + 16 * n)[0]) == "main")
    for i, s in enumerate(sections):
        if s[1] != 9 or s[7] not in where:
            continue
        part, o = where[s[7]]
        for k in range(s[5] // 8):
            place, info = u("II", s[4] + 8 * k)
            w, = struct.unpack_from("<I", part, o + place)
            pc, to, kind = at[s[7]] + place, symbol(info >> 8), info & 255
            if kind == 2:      # R_ARM_ABS32
                w = w + to & 0xFFFFFFFF
            elif kind == 3:
                w = w + to - pc & 0xFFFFFFFF
            elif kind in (28, 29):      # R_ARM_CALL, R_ARM_JUMP24
                add = (w & 0xFFFFFF) - (w << 1 & 0x1000000)
                w = w & 0xFF000000 | (to - pc >> 2) + add & 0xFFFFFF
            elif kind != 40:
                raise ValueError("relocation %d" % kind)
            struct.pack_into("<I", part, o + place, w)
    struct.pack_into("<I", fixed, 12, START[3] | main - (BASE + HEAD + 12) - 8 >> 2 & 0xFFFFFF)
    length = HEAD + len(fixed)
    head = struct.pack("<4s12xHHIIIIIHHHHHH", b"\x7fELF", 2, 40, 1, BASE + HEAD, 52, 0, 0x05000000, 52, 32, 2, 0, 0, 0)
    head = head[:4] + bytes((1, 1, 1)) + head[7:]
    head += struct.pack("<8I", 1, 0, BASE, BASE, length, length, 5, 0x1000)
    head += struct.pack("<8I", 1, length, data, data, len(moving), empty, 6, 0x1000)
    return bytes(head + fixed + moving)


def build(path):
    return link(code(Path(path).read_text(encoding="utf-8"), Path(path).name))


if __name__ == "__main__":
    program = build(sys.argv[1])
    Path(sys.argv[2]).write_bytes(program)
    print(sys.argv[2], len(program), "bytes")
