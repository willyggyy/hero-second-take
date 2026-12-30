# the camera's own script reader and its own commands work through autoexec.ash; then the task and the call are in place
from arm import *
c = camera(); pool(c); c.wb(0xC07EC514, 1)       # set by the camera's first task, long before it reads scripts
# where the C library keeps its error number and its table of blanks (set up by the start code)
c.put(0xC9600000, struct.pack('<4I', 0, 0xC9600100, 0, 0)); c.put(0xC9600100, bytes(1 if chr(i) in ' \t\n\v\f\r' else 0 for i in range(256)))
c.hooks[0xC04AEE5C] = lambda c: 0xC9600000; c.hooks[0xC04D7208] = lambda c: 0xC9600004
TXT = FILES['autoexec.ash']; c.disk['d:\\autoexec.ash'] = TXT; c.said = []; c.freed = 0
HANDLES = {}
def stat(c):
    b = c.disk.get(c.cstr(c.r[0]).lower())
    if b is None: return M
    c.put(c.r[1], bytes(88)); c.ww(c.r[1] + 40, len(b)); return 0
def op(c):
    n = c.cstr(c.r[0]).lower(); h = 0xC9400000 + 256 * (len(HANDLES) + 1); HANDLES[h] = [n, 0]; return h if n in c.disk else 0
def rd(c):
    h = HANDLES[c.r[3]]; n = c.r[1] * c.r[2]; b = c.disk[h[0]][h[1]:h[1] + n]; c.put(c.r[0], b); h[1] += len(b); return len(b) // c.r[1] if c.r[1] else 0
c.hooks[0xC029A90E], c.hooks[0xC0299658], c.hooks[0xC0299AA0], c.hooks[0xC0299808] = stat, op, rd, lambda c: 0
c.hooks[0xC028EEB4] = lambda c: 0
c.hooks[0xC0298EBC] = lambda c: (c.said.append(c.cstr(c.r[1]) if c.r[1] >= 0xC0000000 else ''), 0)[1]
c.put(0xC9500000, b'd:\\autoexec.ash\0')
tree = c.call(0xC049A020, 0xC9500000, limit=5000000); print('tree', hex(tree), 'steps', c.count, 'said', c.said[:4], 'memory asked', sum(x[1] for x in c.asked))
stock = {a: c.rw(a) for a in range(0xC0100000, 0xC07E6400, 4)}
handler = {}                                                       # name -> where the camera keeps the address
for a in range(0xC05BED00, 0xC05BF800, 4):
    if c.rw(a) == 0x2315679F: handler[c.cstr(c.rw(a + 4))] = a + 8
n = 0; codes = []; node = tree
while node:
    argc = c.rw(node + 0xC04); argv = node + 0xC08; words = [c.cstr(c.rw(argv + 4 * i)) for i in range(argc)]; n += 1
    assert c.rw(node) == 0 and words[0] in handler, words
    codes.append(c.call(c.rw(handler[words[0]]), 0xC9000000, argc, argv, limit=9000000)); 
    if words[0] == 'true': print('line', n, words, '->', codes[-1])
    node = c.rw(node + 0xDF4)
print([s32(x) for x in codes], c.out[:3]); print('lines', n, 'of', TXT.count(b'\n') - 1, 'all answered 0:', set(codes) == {0}, '| tasks', len(c.tasks), 'text', c.out[-2:])
after = [a for a in stock if c.rw(a) != stock[a]]; own = lambda a: 0xC0403140 <= a < 0xC0404264
print('changed outside the unused area:', [(hex(a), hex(stock[a]), hex(c.rw(a))) for a in after if not own(a)])
print('the menu\'s switch:', hex(c.rw(E['SWITCH'])), c.rw(E['SWITCH']) == E['ISON'])
print('command `true` is back to stock:', c.rw(build.TRUE) == build.STOCK)
