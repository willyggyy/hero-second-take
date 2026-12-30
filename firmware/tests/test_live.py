"""The program that hands out the live picture (firmware/src/live.c, app/live), instruction by instruction, with a little Linux
and a little coder around it: python firmware/tests/test_live.py     (pycparser and llvmlite only for the first test)

Its memory and that of the camera's main system are one here: what it maps from /dev/mem lies where the main system has it.
"""
import random
import struct
import sys
import unittest
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "firmware" / "src"), str(ROOT / "firmware" / "tests")]
import build
import cc
import look
import view
from armemu import CPU

STOCK = build.stock_firmware()[1]
PROGRAM = (ROOT / "app" / "live").read_bytes()
STREAM, KEY = 0xC08E5F44, "0123456789abcdef"
READ, WRITE, OPEN, CLOSE, IOCTL, MMAP, CLOCK, POLL, SOCKET, CONNECT, ACCEPT, SEND, RECV = 3, 4, 5, 6, 54, 192, 263, 168, 281, 283, 285, 289, 291


class Over(Exception):
    pass


class Line:
    """a connection: what comes in, what has gone out, and how much more it takes just now"""

    def __init__(self, coming=b"", takes=1 << 30, ends=False):
        self.coming, self.gone, self.takes, self.ends, self.closed = coming, b"", takes, ends, False


class Coder:
    """writes pictures into a ring and their list, as the camera's does: 64 bytes an entry"""

    def __init__(self, c, table=0xC31E2B80, entries=60, ring=0xDF75F300, size=0x20000):
        self.c, self.table, self.entries, self.ring, self.size = c, table, entries, ring, size
        self.n, self.at, self.made, self.wipe, self.r = 0, 0, [], False, random.Random(7)
        c.put(table, bytes(64 * entries))
        o = [4, 0, ring, ring + size - 1, 0, 0, 0, 0, 0, table, table + 64 * entries - 1] + [0] * 6 + [1]
        c.put(STREAM, struct.pack("<18I", *o))

    def picture(self, t, kind=0x1100, whole=None, size=None):
        whole = self.n % 10 == 0 if whole is None else whole
        body = bytes(self.r.randrange(1, 256) for _ in range(size or self.r.randrange(200, 900) * (4 if whole else 1)))
        data = b"\0\0\0\1" + body
        for i in range(0, len(data), 1):
            self.c.wb(self.ring + (self.at + i) % self.size, data[i])
        room = len(data) + 63 & ~63
        for i in range(len(data), room):
            self.c.wb(self.ring + (self.at + i) % self.size, 0)
        self.n += 1
        entry = self.table + 64 * ((self.n - 1) % self.entries)
        self.c.put(entry + 8, struct.pack("<4I", t & 0xFFFFFFFF, 0, self.ring + self.at, (0 if self.wipe else len(data)) << 8 | 0x40 | (1 if whole else 3)))
        self.c.put(entry, struct.pack("<2I", kind, self.n))
        self.at = (self.at + room) % self.size
        self.made.append((kind, whole, t & 0xFFFFFFFF, data))


class Linux:
    def __init__(self, files=None):
        self.c = CPU(bytes(STOCK.b))
        self.c.maps = [(0, 1 << 32)]
        entry = struct.unpack_from("<I", PROGRAM, 24)[0]
        for i in range(2):
            _, off, at, _, length, _, _, _ = struct.unpack_from("<8I", PROGRAM, 52 + 32 * i)
            self.c.put(at, PROGRAM[off:off + length])
        assert self.c.mem(entry + 24, 44) == struct.pack("<11I", *cc.SYS)
        self.entry, self.files, self.us = entry, {"/dev/mem": b"", **(files or {})}, 5_000_000_000
        self.c.hooks[entry + 24], self.c.hooks[entry + 20] = self.call, self.over
        self.open, self.out, self.servers, self.queue, self.then, self.lines = {}, b"", deque(), deque(), [], {}
        for i, n in enumerate((0, 1, 1, 3, 3)):                   # colour tables: two of the five are there twice
            self.c.put(look.CUBES + i * look.CUBE, own(n))

    def over(self, c):
        raise Over(c.r[0])

    def run(self, *words, until=None):
        """until: ms.  -> what the program ends with"""
        self.end = until and self.us + until * 1000
        at, places = 0x0FF00000, []
        for w in ("live", *words):
            self.c.put(at, w.encode() + b"\0")
            places.append(at)
            at += len(w) + 1
        self.c.put(0x0FE00000, struct.pack("<%dI" % (len(places) + 2), len(places), *places, 0))
        try:
            self.c.call(self.entry, sp=0x0FE00000, limit=80_000_000)
        except Over as e:
            return e.args[0]

    def pass_(self, us):
        self.us += us
        while self.then and self.then[0][0] <= self.us:
            self.then.pop(0)[1]()
        if self.end and self.us > self.end:
            raise Over("time")

    def at(self, ms, act):
        self.then.append((self.us + int(ms * 1000), act))
        self.then.sort(key=lambda x: x[0])

    def call(self, c):
        n, a, b, k, d = c.r[0], c.r[1], c.r[2], c.r[3], c.rw(c.r[13])
        line = self.lines.get(a)
        if n == CLOCK:
            self.pass_(40)
            ms = self.us // 10000 * 10                            # it ticks a hundred times a second
            c.ww(b, ms // 1000), c.ww(b + 4, ms % 1000 * 1000000)
            return 0
        if n == OPEN:
            name = c.cstr(a)
            if b & 0x40:
                self.files[name] = b""
            if name not in self.files:
                return -2
            self.open[len(self.open) + 100] = [name, 0]
            return len(self.open) + 99
        if n == READ:
            f = self.open[a]
            data = self.files[f[0]][f[1]:f[1] + k]
            f[1] += len(data)
            c.put(b, data)
            return len(data)
        if n == WRITE:
            if a == 1:
                self.out += c.mem(b, k)
            else:
                self.files[self.open[a][0]] += c.mem(b, k)
            return k
        if n == MMAP:
            return c.rw(c.r[13] + 8) << 12
        if n == SOCKET:
            self.lines[len(self.lines) + 1000] = Line()
            return len(self.lines) + 999
        if n == CONNECT:
            self.where = c.mem(b, 8)
            if not self.servers:
                return -111
            line.coming, line.ends = self.servers.popleft(), True
            return 0
        if n == ACCEPT:
            self.lines[len(self.lines) + 1000] = self.queue.popleft()
            return len(self.lines) + 999
        if n == SEND:
            if line.closed:
                return -32
            data = c.mem(b, min(k, line.takes))
            line.takes -= len(data)
            line.gone += data
            return len(data) or -11
        if n == RECV:
            data, line.coming = line.coming[:min(k, 1400)], line.coming[min(k, 1400):]
            c.put(b, data)
            return len(data) or (0 if line.ends else -11)
        if n == CLOSE and line:
            line.closed = True
        if n == POLL:
            sets, ready = [c.r[1] + 8 * i for i in range(c.r[2])], 0
            for turn in range(2):
                for s in sets:
                    fd, want = c.rw(s), c.rw(s + 4) & 0xFFFF
                    x = self.lines.get(fd)
                    if x is None:
                        got = 1 if want & 1 and self.queue and fd == 1000 else 0
                    else:
                        got = (want & 1 if x.coming or x.ends or fd == 1000 and self.queue else 0) | (want & 4 if x.takes else 0)
                    c.ww(s + 4, want | got << 16)
                    ready += got != 0
                if ready or not c.r[3]:
                    break
                self.pass_(10000 - self.us % 10000 if c.r[3] < 0x80000000 else 200000)      # a sleep ends with a tick
            return ready
        return 4242 if n == 20 else 0


def own(n):
    r = random.Random(n)
    return bytes([0xC0 + n]) * 128 + r.randbytes(16384) + bytes([0xD0 + n]) * 1024


def asked(what, body=b"", method="GET"):
    return ("%s /%s%s HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % (method, KEY, what, len(body))).encode() + body


def records(b):
    head, _, b = b.partition(b"\r\n\r\n")
    out = []
    while len(b) >= 24:
        mark, kind, lost, n, t, seen, sent, behind = struct.unpack("<2sBB5I", b[:24])
        assert mark == b"H3", b[:24]
        if len(b) < 24 + n:
            break
        out.append((kind, lost, t, b[24:24 + n], behind))
        b = b[24 + n:]
    return head, out


class Questions(unittest.TestCase):
    """live ask, live idle"""
    SECRET = b"HTTP/1.0 200 OK\r\nServer: x\r\nContent-Length: 11\r\n\r\n\0\x09go %pro+1"

    def ask(self, *answers, words=("ask", "camera/VV=%04")):
        x = Linux()
        x.servers.extend(answers)
        code = x.run(*words)
        return code, x.out, [v.gone for v in x.lines.values()]

    def test_as_built(self):
        self.assertEqual(cc.build(ROOT / "firmware/src/live.c"), PROGRAM, "python firmware/src/cc.py firmware/src/live.c app/live")

    def test_an_answer(self):
        code, out, sent = self.ask(self.SECRET, b"HTTP/1.0 200 OK\r\nContent-Length: 3\r\n\r\n\0\1\2and more")
        self.assertEqual((code, out), (0, b"\0\1\2"))
        self.assertEqual(sent, [b"GET /bacpac/sd HTTP/1.0\r\n\r\n", b"GET /camera/VV?t=go%20%25pro%2B1&p=%04 HTTP/1.0\r\n\r\n"])

    def test_refused_or_silent(self):
        for answers, code in (((self.SECRET, b"HTTP/1.0 410 Gone\r\nContent-Length: 0\r\n\r\n"), 10), ((), 104), ((self.SECRET,), 104), ((self.SECRET, b"HTTP/1.0 200 OK\r\nContent-Length: 9\r\n\r\n\0"), 104),
                              ((b"HTTP/1.0 403 No\r\nContent-Length: 0\r\n\r\n",), 3)):
            self.assertEqual(self.ask(*answers)[:2], (code, b""))

    def test_does_it_record(self):
        for state, want in ((0, 0), (1, 9)):
            body = bytes(29) + bytes([state]) + bytes(26)
            self.assertEqual(self.ask(self.SECRET, b"HTTP/1.0 200 OK\r\nContent-Length: 56\r\n\r\n" + body, words=("idle", "camera/sx"))[:2], (want, b""))
        self.assertEqual(self.ask(self.SECRET, b"HTTP/1.0 200 OK\r\nContent-Length: 1\r\n\r\n\1", words=("idle", "camera/sx"))[0], 104)


class Memory(unittest.TestCase):
    def test_scripts(self):
        """the same words that the camera's own shell would write, also through a second file"""
        files = {"/tmp/fuse_d/h3b/" + n: t.encode() for n, t in view.files(STOCK).items()} | {"/x": b"sleep 1\nd:\\h3b\\view4.ash\nwriteb 0xC4000001 0xAB\nwritew 0xC4000002 513\nd:\\h3b\\nothing.ash\n"}
        for level in (0, 1, 2, 3, 4):
            x = Linux(files)
            self.assertEqual((x.run("do", "/tmp/fuse_d/h3b/view%d.ash" % level), int(x.out)), (0, len(view.numbers(STOCK, level))))
            self.assertEqual({a: x.c.rw(a) for a in view.numbers(STOCK, level)}, view.numbers(STOCK, level))
        x = Linux(files)
        self.assertEqual((x.run("do", "/x"), int(x.out), x.c.rw(0xC4000000)), (0, len(view.numbers(STOCK, 4)) + 2, 0x0201AB00))
        self.assertEqual(Linux().run("do", "/none"), 1)

    def test_own_colours(self):
        x = Linux()
        self.assertEqual((x.run("save", "/o"), x.files["/o"]), (0, b"".join(own(n) for n in (0, 1, 1, 3, 3))))


class Pictures(unittest.TestCase):
    """live serve"""

    def start(self, **k):
        x = Linux({"/key": KEY.encode() + b"\n", "/proc/sys/net/ipv4/tcp_slow_start_after_idle": b"1\n"})
        x.coder = Coder(x.c, **k)
        return x

    def film(self, x, ms, every=16.7, **k):
        """a picture every so many ms"""
        coder, t0 = x.coder, x.coder.made[-1][2] + 1501 if x.coder.made else 5000
        for i in range(int(ms / every)):
            x.at(i * every, lambda i=i: coder.picture(t0 + int(i * every * 90), **k))

    def same(self, got, made):
        self.assertEqual([(k, t, d) for k, lost, t, d, _ in got if k < 2], [(int(w), t, d) for _, w, t, d in made])

    def test_every_one(self):
        """from the last one on that needs no other, in order, nothing left out; also when the camera has wiped out the lengths and where list and ring end"""
        for wipe in (False, True):
            x = self.start()
            x.coder.wipe = wipe
            for i in range(25):
                x.coder.picture(i * 1501)
            viewer = Line(asked(""))
            x.queue.append(viewer)
            self.film(x, 2600)
            self.assertEqual(x.run("serve", "/key", until=2700), "time")
            head, got = records(viewer.gone)
            self.assertIn(b"200 OK", head)
            made = x.coder.made
            first = next(i for i, m in enumerate(made) if m[2] == [g for g in got if g[0] < 2][0][2])
            self.assertEqual((made[first][1], first), (True, 20))
            self.same(got, made[first:len(made)])
            self.assertEqual(sum(g[1] for g in got), 0)
            self.assertGreater(len(made), 2 * x.coder.entries)
            self.assertIn(b"film 0", [g[3] for g in got if g[0] == 2][-1])
            self.assertEqual(x.files["/tmp/h3b/pid"], b"4242\n")

    def test_while_it_records(self):
        """the list moves and has two streams in it: the small one is sent.  Where there is none, nothing is"""
        for small in (True, False):
            x = self.start()
            viewer = Line(asked(""))
            x.queue.append(viewer)
            self.film(x, 500)
            normal = x.coder

            def record():
                x.coder = Coder(x.c, 0xC31E9380, 80, 0xDDF33300, 0x900000)
                for i in range(20):
                    def both(i=i, coder=x.coder):
                        coder.picture(i * 3003, 0x1100, i % 8 == 0, 3000)
                        if small:
                            coder.picture(i * 3003, 0x1200, i % 8 == 0)
                    x.at(i * 33.4, both)

            def stop():
                x.coder = Coder(x.c)
                self.film(x, 500)
            x.at(520, record), x.at(1300, stop)
            self.assertEqual(x.run("serve", "/key", until=1850), "time")
            _, got = records(viewer.gone)
            film = [m for m in got if m[0] < 2]
            times = [m[2] for m in film]
            self.assertEqual(len([m for m in film if 3000 == len(m[3]) - 4]), 0)
            meanwhile = [t for t in times if t % 3003 == 0]
            self.assertEqual(meanwhile, [i * 3003 for i in range(20)] if small else [])
            self.assertGreater(len([m for m in film if m[2] >= 5000 and m[2] % 3003]), 45)

    def test_a_jam(self):
        """what has not left is dropped when a picture comes that needs no other, and the next one says how many"""
        x = self.start()
        viewer = Line(asked(""), takes=9000)
        x.queue.append(viewer)
        self.film(x, 1500)
        x.at(900, lambda: setattr(viewer, "takes", 1 << 30))
        x.run("serve", "/key", until=1600)
        _, got = records(viewer.gone)
        got = [g for g in got if g[0] < 2]
        order = [m[2] for m in x.coder.made]
        gaps = [(order.index(b[2]) - order.index(a[2]) - 1, b[1], b[0]) for a, b in zip(got, got[1:])]
        self.assertTrue(any(g[0] for g in gaps))
        for left_out, said, whole in gaps:
            self.assertEqual((left_out, whole >= (left_out > 0)), (said, True))
        self.assertEqual(got[-1][2], order[-1])

    def test_who_may(self):
        """the key, one viewer at a time, and a look that does not fit"""
        x = self.start()
        first, second, wrong, now, other = Line(asked("")), Line(asked("")), Line(b"GET /nokey HTTP/1.1\r\n\r\n"), Line(asked("/now")), Line(asked("/look", b"a.1\n\n" + bytes(3 * look.CUBE), "POST"))
        x.queue.append(first)
        self.film(x, 900)
        for ms, line in ((300, wrong), (350, now), (400, other), (600, second)):
            x.at(ms, lambda line=line: x.queue.append(line))
        x.run("serve", "/key", until=950)
        self.assertEqual([y.gone[9:12] for y in (first, second, wrong, now, other)], [b"200", b"200", b"403", b"200", b"409"])
        self.assertEqual((first.closed, second.closed), (True, False))
        self.assertEqual([x.c.mem(look.CUBES + i * look.CUBE, look.CUBE) for i in range(5)], [own(n) for n in (0, 1, 1, 3, 3)])

    def test_looks(self):
        """used at once; the camera's own for a moment, at most eight seconds; the look again"""
        new = [own(n)[:128] + random.Random(50 + n).randbytes(16384) + own(n)[-1024:] for n in (0, 1, 3)]
        x = self.start()
        x.files["/tmp/h3b/own"] = b"".join(own(n) for n in (0, 1, 1, 3, 3))
        seen, colours = [], lambda: [x.c.mem(look.CUBES + i * look.CUBE, look.CUBE) for i in range(5)]
        dressed, bare = [new[i] for i in (0, 1, 1, 2, 2)], [own(n) for n in (0, 1, 1, 3, 3)]
        lines = [Line(asked("/look", b"film.100.5\nwritel 0xC4000010 0x12345678\n\n" + b"".join(new), "POST")), Line(asked("/plain")), Line(asked("/mine")), Line(asked("/plain"))]
        for ms, line in zip((10, 300, 600, 900), lines):
            x.at(ms, lambda line=line: x.queue.append(line))
            x.at(ms + 250, lambda: seen.append(colours()))
        x.at(9900, lambda: seen.append(colours()))
        x.run("serve", "/key", until=10000)
        self.assertEqual([y.gone[9:12] for y in lines], [b"200"] * 4)
        self.assertEqual([s == dressed for s in seen], [True, False, True, False, True])
        self.assertEqual([s == bare for s in seen], [False, True, False, True, False])
        self.assertEqual((x.c.rw(0xC4000010), x.files["/tmp/h3b/look"], x.files["/tmp/h3b/tables"]), (0x12345678, b"film.100.5\n", b"".join(new)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
