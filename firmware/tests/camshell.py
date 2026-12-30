"""The camera's own command shell, running on the PC.

The script parser, the job runner and the command handlers are the original machine code from the
firmware image, executed by armemu.  Only the operating system underneath (memory, tasks, files, delays)
is replaced, by the small hooks below: here every job is done at once, in Running they take turns as in the camera.  `t app ...` and `t cal ...` run the original code too; what they do to the
outside (lamps, button messages, mode changes, messages to the picture processor) is collected in `effects`.
`t ia2 ...` is only recorded.
"""
import re
import struct
import armemu
from armemu import CPU, BASE

NODE_MAGIC, HEAD = 0x2315679F, 0xC0616870
JOB = 0xC0232854
JOB_SIZE = 0xADB4
TEST_NODE, TEST_APP, TEST_CAL, SETTINGS = 0x9385671A, 0xC0293774, 0xC053D8F0, 0xC09E0140
LAMPS = {(0x2D, 1): "front", (0x66, 0): "back", (0x26, 1): "top and bottom"}      # pin and level that light it, as while recording
BUTTONS = {0xD801000A: "power down", 0xD801080A: "power up", 0xD801000C: "shutter down", 0xD801080C: "shutter up"}
MODES = {0: "video", 1: "photo", 2: "burst", 3: "time lapse"}
BOOT_DONE = 0xC0812B8C      # set by the init task C01000F0; the memory commands refuse to work while it is 0


def _strlen(c):
    n = 0
    while c.rb(c.r[0] + n):
        n += 1
    return n


def _strcpy(c):
    d, s, i = c.r[0], c.r[1], 0
    while True:
        b = c.rb(s + i)
        c.wb(d + i, b)
        i += 1
        if not b:
            return d


def _strtoul(c, base):
    """C0208D34: base 0 recognises 0x (16), a leading 0 (8) and plain decimal; the result keeps all 32 bits"""
    m = re.match(r"\s*([-+]?)(0[xX][0-9a-fA-F]+|\d+)", c.cstr(c.r[0]))
    v = 0
    if m:
        s = m.group(2)
        v = int(s, 16) if s[:2].lower() == "0x" else int(s, base or (8 if s[0] == "0" else 10))
        v = -v if m.group(1) == "-" else v
    if c.r[1]:
        c.ww(c.r[1], c.r[0] + (m.end() if m else 0))
    return v & 0xFFFFFFFF


def _memset(c):
    c.put(c.r[0], bytes([c.r[1] & 255]) * c.r[2])
    return c.r[0]


def _memcpy(c):
    c.put(c.r[0], c.mem(c.r[1], c.r[2]))
    return c.r[0]


def _strcmp(c):
    a, b = c.cstr(c.r[0]), c.cstr(c.r[1])
    return 0 if a == b else (1 if a > b else 0xFFFFFFFF)


def _strncat(c):
    d, s, n = c.r[0], c.r[1], c.r[2]
    e = d
    while c.rb(e):
        e += 1
    for i in range(n):
        b = c.rb(s + i)
        if not b:
            break
        c.wb(e, b)
        e += 1
    c.wb(e, 0)
    return d


def _strcat(c):
    c.put(c.r[0] + len(c.cstr(c.r[0])), c.cstr(c.r[1]).encode("latin1") + b"\0")
    return c.r[0]


class Shell:
    def __init__(self, image, files):
        self.files = {k.lower(): bytearray(v) for k, v in files.items()}
        self.log, self.console, self.slept_ms, self.depth = [], [], 0, 0
        self.heap, self.next_id, self.fds = 0xC3000000, 0x40, {}
        self.jobs, self.freed = [], []
        cpu = self.cpu = CPU(image)
        self._link_commands(image)
        cpu.wb(BOOT_DONE, 1)
        t = armemu.THUMB
        t.update({0xC0209F20: _strlen, 0xC0209E10: _strcpy, 0xC020A0B2: _strncat, 0xC020A05A: _strcat, 0xC0208DD0: armemu._atoi, 0xC0208D34: lambda c: _strtoul(c, c.r[2])})
        t[0xC0208C50] = self._sprintf
        t[0xC0208C7C], t[0xC0208B7C] = self._snprintf, self._vsprintf                 # used by the message log that `dmesg rtos` shows
        t[0xC020821C] = lambda c: c.r[0] + 32 if 65 <= c.r[0] <= 90 else c.r[0]        # tolower
        h = cpu.hooks
        h[0xC011AB40] = self._allocate
        h[0xC011ACD8] = lambda c: (self.freed.append(c.r[1]), 0)[1]
        h[0xC0142014] = h[0xC011EDFC] = lambda c: 0                                    # close; a letter on the serial port
        h[0xC013F204] = lambda c: (c.wb(c.r[1], 1), 0)[1]                              # is the card there? (savebin asks)
        for a in (0xC010B9C8, 0xC010BA3C, 0xC0144E90, 0xC0144EC8, 0xC011AD58, 0xC011B128, 0xC011A514, 0xC011A6F4, 0xC010E588, 0xC0141D10, 0xC0100AE8,
                  0xC011A800, 0xC011A804, 0xC011A9DC, 0xC011AE4C, 0xC011AF44, 0xC011AFB8, 0xC010C8B4):
            h[a] = lambda c: 0
        h[0xC011A038] = h[0xC011A130] = self._new_task
        h[0xC010B950] = self._delay
        h[0xC010BA38] = lambda c: (c.wh(c.r[1], 0x10), 0)[1]
        h[0xC011A228] = self._new_task
        h[0xC011A2A4] = self._start
        h[0xC0143800], h[0xC0141EC8], h[0xC0142284], h[0xC0142208] = self._stat, self._open, self._read, self._write
        h[0xC0230F88] = self._print
        h[0xC0209A80], h[0xC0209A60], h[0xC0209F68] = _memset, _memcpy, _strcmp
        h[0xC01424AC], h[0xC0142354] = self._find, lambda c: -1 & 0xFFFFFFFF
        clock = self.alloc(32)
        cpu.put(clock, b"Thu Jan 31 05:40:47 2013\0")
        h[0xC0130BFC], h[0xC0130668] = lambda c: 0, lambda c: clock
        self.stubs, self.effects = {}, []
        self._link_test_commands()

    def _link_test_commands(self):
        c, h = self.cpu, self.cpu.hooks
        after = 0
        for name, fn in (("", 0), ("cal", TEST_CAL), ("ia2", TEST_APP - 4), ("app", TEST_APP)):
            text, node = self.alloc(8), self.alloc(16)
            c.put(text, name.encode() + b"\0")
            for i, v in enumerate((TEST_NODE, text, fn, after)):
                c.ww(node + 4 * i, v)
            after = node
        h[TEST_APP - 4] = lambda c: 0
        h[0xC010FA54] = lambda c, node=after: node
        settings, page = self.alloc(0x400), self.alloc(64)
        c.put(settings, bytes(0x400))
        c.put(page, bytes(64))
        c.ww(SETTINGS, settings)
        h[0xC02EF9C4] = lambda c: (c.ww(c.r[0], page), 0)[1]
        h[0xC016EC1C], h[0xC016EC28] = lambda c: 1, lambda c: 5                       # board version, chooses the wiring of the back lamp
        h[0xC030BF28] = h[0xC030C04C] = h[0xC032F5F4] = lambda c: 0                    # timers
        h[0xC011E9F0] = lambda c: 1                                                    # restart reason: 0 = the watchdog, 1 = switched on
        h[0xC012110C] = lambda c: self._effect("pin", c.r[0], 1)
        h[0xC01211DC] = lambda c: self._effect("pin", c.r[0], 0)
        h[0xC02F23C4] = lambda c: self._effect("button", BUTTONS.get(c.r[0], hex(c.r[0])))
        h[0xC01AB5C0] = lambda c: self._effect("mode", MODES.get(c.r[0], c.r[0]))
        h[0xC0144E64] = lambda c: 0
        h[0xC013F144] = lambda c: (c.wb(c.r[1] + 4, ord("Z")), 0)[1]                   # drive letter of the built-in files
        h[0xC02EC074] = lambda c: self._effect("picture", c.r[0], c.r[1])

    def _effect(self, *what):
        self.effects.append(what)
        return 0

    def _link_commands(self, image):
        nodes, i = [], image.find(struct.pack("<I", NODE_MAGIC))
        while i >= 0:
            if i % 4 == 0:
                name, fn = struct.unpack_from("<2I", image, i + 4)
                if BASE <= name < BASE + len(image) and BASE <= fn < BASE + len(image):
                    nodes.append(BASE + i)
            i = image.find(struct.pack("<I", NODE_MAGIC), i + 4)
        for a, b in zip(nodes, nodes[1:] + [0]):
            self.cpu.ww(a + 12, b)
        self.cpu.ww(HEAD, nodes[0])
        self.commands = {self.cpu.cstr(self.cpu.rw(a + 4)): self.cpu.rw(a + 8) for a in nodes}

    def _allocate(self, c):
        a = self.alloc(c.r[1])
        if c.r[1] == JOB_SIZE:
            self.jobs.append(a)
        c.ww(c.r[2], a)
        return 0

    def alloc(self, n):
        a = self.heap
        self.heap += (n + 63) & ~63
        return a

    def message(self, text, *numbers):
        """a line in the camera's own message log, written by its own print function"""
        p = self.alloc(len(text) + 1)
        self.cpu.put(p, text.encode("latin1") + b"\0")
        self.cpu.call(0xC010CC8C, p, *numbers)

    def _args(self, c, first):
        """arguments from the registers and the stack on; None: from the list that r2 points to"""
        i = first
        while first is None:
            yield c.rw(c.r[2])
            c.r[2] += 4
        while True:
            yield c.r[i] if i < 4 else c.rw(c.r[13] + 4 * (i - 4))
            i += 1

    def _format(self, c, fmt, first):
        args = self._args(c, first)

        def one(m):
            if m.group(0) == "%%":
                return "%"
            flags, k = re.sub(r"\*", lambda _: str(next(args)), m.group(1)), m.group(3)
            v = next(args)
            if k == "s":
                return ("%" + flags + "s") % (c.cstr(v) if v else "(null)")
            if k in "di":
                return ("%" + flags + "d") % armemu.s32(v)
            if k == "c":
                return chr(v & 255)
            return ("%" + flags + {"u": "d", "p": "X"}.get(k, k)) % v
        return re.sub(r"%([-0 #+.\d*]*)(l?)([sdiuxXpc%])", one, c.cstr(fmt))

    def _sprintf(self, c):
        s = self._format(c, c.r[1], 2)
        self.log.append(("parser", s))
        c.put(c.r[0], s.encode("latin1") + b"\0")
        return len(s)

    def _snprintf(self, c):
        s = self._format(c, c.r[2], 3)[:max(c.r[1] - 1, 0)]
        c.put(c.r[0], s.encode("latin1") + b"\0")
        return len(s)

    def _vsprintf(self, c):
        s = self._format(c, c.r[1], None)
        c.put(c.r[0], s.encode("latin1") + b"\0")
        return len(s)

    def _print(self, c):
        """format in Python, then continue in the camera's own output routine so that > and >> are the real thing"""
        s = self._format(c, c.r[1], 2)
        self.console.append(s)
        data = s.encode("latin1") + b"\0"
        p = self.alloc(len(data))
        c.put(p, data)
        c.r[1], c.r[2], c.r[15] = p, len(data), 0xC0230E0C

    def _delay(self, c):
        self.slept_ms += c.r[0]
        if c.r[0] >= 100:
            self.log.append(("sleep", c.r[0]))
        return 0

    def _stat(self, c):
        n = c.cstr(c.r[0]).lower()
        if n not in self.files:
            return -1 & 0xFFFFFFFF
        c.put(c.r[1], bytes(0x4C))
        c.ww(c.r[1] + 0x28, len(self.files[n]))
        return 0

    def _find(self, c):
        n, into = c.cstr(c.r[0]).lower(), c.r[2]
        if n not in self.files:
            return -1 & 0xFFFFFFFF
        c.put(into + 0xCC4, n.split("\\")[-1].encode() + b"\0")
        c.wb(into + 0xECC, 0x20)
        return 0

    def _text(self, a):
        """file names come in bytes, or in 16 bit characters from the parts that switch to those"""
        c, step = self.cpu, 1 if self.cpu.rb(a + 1) else 2
        return bytes(iter(lambda i=iter(range(a, a + 1000, step)): c.rb(next(i)), 0)).decode("latin1") if step == 2 else c.cstr(a)

    def _open(self, c):
        n, mode = self._text(c.r[0]).lower(), self._text(c.r[1])
        if "r" in mode and n not in self.files:
            return 0
        if "w" in mode:
            self.files[n] = bytearray()
        self.files.setdefault(n, bytearray())
        h = self.alloc(64)
        self.fds[h] = [n, 0]
        return h

    def _read(self, c):
        f = self.fds[c.r[3]]
        d = self.files[f[0]][f[1]:f[1] + c.r[1] * c.r[2]]
        f[1] += len(d)
        c.put(c.r[0], bytes(d))
        return len(d) // max(c.r[1], 1)

    def _write(self, c):
        n = c.r[1] * c.r[2]
        self.files[self.fds[c.r[3]][0]] += c.mem(c.r[0], n)
        return c.r[2]

    def _new_task(self, c):
        self.next_id += 1
        return self.next_id

    def _start(self, c):
        self.run_job(next(j for j in reversed(self.jobs) if self.cpu.rh(j + 0x8000) == c.r[0] & 0xFFFF))
        return 0

    def argv(self, job):
        c = self.cpu
        return [c.cstr(c.rw(job + 0x8C1C + 4 * i)) for i in range(c.rw(job + 0x8C18))]

    def run_job(self, job):
        c = self.cpu
        av = self.argv(job)
        self.log.append(("cmd", av))
        if av and av[0] in self.stubs and not self.stubs[av[0]](av):      # a stand-in that says True lets the original run
            return
        saved, flags = list(c.r), (c.n, c.z, c.c, c.v)
        self.depth += 1
        c.r[0], c.r[13], c.r[14], c.r[15] = job, 0xCF000000 - 0x100000 * self.depth, 0xFFFFFFF0, JOB
        c.run(0xFFFFFFF0, self.limit)
        self.depth -= 1
        c.r[:] = saved
        c.n, c.z, c.c, c.v = flags

    def boot(self, path="d:\\autoexec.ash", limit=60_000_000):
        """what the firmware does for autoexec.ash: a job whose first word is the script's path"""
        self.limit = limit
        c = self.cpu
        job, name = self.alloc(0xADB4), self.alloc(64)
        c.put(name, path.encode() + b"\0")
        c.put(job, bytes(0xADB4))
        c.ww(job + 0x8000, 0x33)
        c.ww(job + 0x8C18, 1)
        c.ww(job + 0x8C1C, name)
        c.r[13] = 0xCF000000
        self.run_job(job)
        return self


ILLEGAL_USE, TIMEOUT, RELEASED = -28 & 0xFFFFFFFF, -50 & 0xFFFFFFFF, -49 & 0xFFFFFFFF
READY, WAITING, DORMANT = 2, 4, 0x10
KEYS = 0xC08BB38C            # the flag that says a key was typed on the serial port
TICK = 10                    # ms.  While a command works the script that began it looks every millisecond; ten are enough to play it


class Switch(Exception):
    """the task at work waits or has ended: somebody else has a turn"""


class Starved(Exception):
    """a task does not pause any more.  Linux, the last in the row, gets no turn: no Wi-Fi, and in the end the camera restarts itself"""


class Task:
    def __init__(self, entry, arg, priority, stack, name=""):
        self.entry, self.arg, self.priority, self.stack, self.name = entry, arg, priority, stack, name
        self.state, self.until, self.flag, self.r, self.flags, self.answer = DORMANT, None, None, None, (0, 0, 0, 0), 0


class Running(Shell):
    """The shell with the camera's rules for tasks: the one with the lowest number goes first, another one gets a turn only when it waits, and the
    flag of the serial port has room for one that waits (created at C011F604, asked at C014BA44)"""

    def __init__(self, image, files):
        super().__init__(image, files)
        self.outside = self.now = Task(0, 0, 35, 0, "a task of the camera")
        self.tasks, self.row, self.waiting, self.history, self.held = {}, [], {}, [], {}
        self.time = self.refused = self.linux = self.most = 0
        h = self.cpu.hooks
        h[0xC011A228], h[0xC011A2A4], h[0xC0100AE8], h[0xC011A6F4] = self._create, self._begin, self._end, self._delete
        h[0xC010BA38], h[0xC010B950], h[0xC011B218], h[0xC011B330] = self._state, lambda c: self._wait(c.r[0]), self._key, self._key
        h[0xC011AD58], h[0xC011B128] = self._release, self._kill
        h[0xC011AAC4] = h[0xC011B2B8] = h[0xC010E304] = h[0xC0100AEC] = lambda c: 0
        h[0xC02322B0] = lambda c: c.r.__setitem__(15, 0xC023236C)       # its banner asks the boot loader for the chip's name
        give, take = h[0xC011AB40], h[0xC011ACD8]
        h[0xC011AB40] = lambda c: (self._hold(c.r[1]), give(c), self.held.__setitem__(c.rw(c.r[2]), c.r[1]), 0)[3]
        h[0xC011ACD8] = lambda c: (self.held.pop(c.r[1], None), take(c))[1]

    def _hold(self, n):
        self.most = max(self.most, sum(self.held.values()) + n)

    # ---- the system calls
    def _create(self, c):
        p, self.next_id = c.r[0], self.next_id + 1
        self.tasks[self.next_id] = Task(c.rw(p + 8), c.rw(p + 4), c.rh(p + 0xC), c.rw(p + 0x14) + c.rw(p + 0x10))
        return self.next_id

    def _begin(self, c):
        t = self.tasks[c.r[0] & 0xFFFF]
        if t.entry == JOB:
            t.name = " ".join(self.argv(t.arg)) or "the camera's own shell"
        t.state, t.r = READY, None
        self.row.append(t)
        self.history.append((self.time, "begins", t.name))
        return 0

    def _end(self, c):
        self.now.state = DORMANT
        self.history.append((self.time, "ends", self.now.name))
        raise Switch

    def _delete(self, c):
        self.tasks.pop(c.r[0] & 0xFFFF, None)
        return 0

    def _state(self, c):
        t = self.tasks.get(c.r[0] & 0xFFFF)
        c.wh(c.r[1], t.state if t else DORMANT)
        return 0

    def _key(self, c):
        """twai_flg and wai_flg: nobody types here.  The second one that wants to wait gets an error at once"""
        limit = armemu.s32(c.rw(c.r[13])) if c.r[15] == 0xC011B218 else -1
        if KEYS in self.waiting:
            self.refused += 1
            return ILLEGAL_USE
        self.waiting[KEYS] = self.now
        self.now.flag = KEYS
        return self._wait(limit, TIMEOUT)

    def _wait(self, ms, answer=0):
        t, c = self.now, self.cpu
        if t is self.outside:
            return 0
        t.state, t.until, t.r, t.flags, t.answer = WAITING, None if ms < 0 else self.time + max(ms, TICK), list(c.r), (c.n, c.z, c.c, c.v), answer
        raise Switch

    def _wake(self, t, answer=None):
        self.waiting.pop(t.flag, None)
        t.state, t.flag, t.until, t.answer = READY, None, None, t.answer if answer is None else answer
        self.row.append(t)

    def _release(self, c):
        t = self.tasks.get(c.r[0] & 0xFFFF)
        if t and t.state == WAITING:
            self._wake(t, RELEASED)
        return 0

    def _kill(self, c):
        t = self.tasks.get(c.r[0] & 0xFFFF)
        if t:
            self.waiting.pop(t.flag, None)
            self.row = [x for x in self.row if x is not t]
            t.state = DORMANT
        return 0

    # ---- who is next
    def go(self, seconds, patience=3_000_000):
        """so many seconds of the camera's time.  patience: instructions without a pause"""
        c, end = self.cpu, self.time + 1000 * seconds
        while True:
            for t in [t for t in self.tasks.values() if t.state == WAITING and t.until is not None and t.until <= self.time]:
                self._wake(t)
            if not self.row:
                self.linux += 1
                soon = min((t.until for t in self.tasks.values() if t.state == WAITING and t.until is not None), default=end + 1)
                if soon > end:
                    self.time, self.now = end, self.outside
                    return self
                self.time = soon
                continue
            t = self.now = min(self.row, key=lambda t: t.priority)
            self.row.remove(t)
            if t.r is None:
                c.r[:] = [t.arg] + [0] * 12 + [t.stack, 0xFFFFFFF0, t.entry]
            else:
                c.r[:], (c.n, c.z, c.c, c.v) = t.r, t.flags
                c.r[0], c.r[15] = t.answer & 0xFFFFFFFF, c.r[14] & ~1
            try:
                c.run(0xFFFFFFF0, patience)
                t.state = DORMANT
            except Switch:
                pass
            except armemu.Stop:
                self.now = self.outside
                raise Starved(t.name) from None

    def power_on(self, seconds=20):
        """C023399C: after a second the start script, and when that has ended the camera's own shell, which waits for keys for ever"""
        self.next_id += 1
        t = self.tasks[self.next_id] = Task(0xC023399C, 1, 100, self.alloc(0x4000) + 0x4000, "the camera starts")
        t.state = READY
        self.row.append(t)
        return self.go(seconds)

    def script(self, path):
        """begins one as the camera does it with autoexec.ash (C0233A24), at any time"""
        c = self.cpu
        c.r[13] = self.alloc(0x4000) + 0x4000
        job = c.call(0xC0232B4C, 0, 0, sp=c.r[13])
        c.put(job + 0xAC88, b"d:\\\0")
        c.ww(job + 0x8C18, 1)
        c.put(c.rw(job + 0x8C1C), path.encode() + b"\0")
        c.call(0xC011A2A4, c.rw(job + 0x8000), sp=c.r[13])
