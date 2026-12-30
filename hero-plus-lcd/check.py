"""python hero-plus-lcd/check.py card|card-arrows before|after|nostab|nomenu        (after build.py)
The joined card through the camera's own script reader, compared with each half alone.  before/after: does the menu start later or earlier"""
import sys
from pathlib import Path
ROOTDIR = Path(__file__).resolve().parent; KIND, CASE = sys.argv[1:3]; sys.argv = ['x', KIND, 'x']
sys.path.insert(0, str(ROOTDIR / 'menu'))
import check_card as K
from check_card import *
load = lambda p: {('d:\\' + str(q.relative_to(p)).replace('/', '\\')).lower(): q.read_bytes() for q in p.rglob('*') if q.is_file()}
BOTH = load(ROOTDIR / KIND); MENU = load(ROOTDIR / 'menu' / KIND); STAB = load(ROOTDIR / 'stabiliser-card' / 'card')
def cam(disk):
    c = K.camera(disk); c.tasks = []
    c.hooks[0xC028CD8C] = lambda c: 0; c.hooks[0xC01E20F4] = lambda c: 0; c.hooks[0xC014D768] = lambda c: c.tasks.append(c.r[1])
    for i in range(96): c.ww(0xC07E6BF4 + 48 * i + 44, 0xC9300000 + 32 * i); c.put(0xC07E6BF4 + 48 * i + 8, struct.pack('<H', 0x1010 if i < 60 else 0))
    return c
def go(disk):
    c = cam(disk)
    if CASE == 'after': K.menu(c)
    old = {k: bytes(p) for k, p in c.pages.items()}; r = K.script(c)
    if CASE != 'after': K.menu(c)
    return c, r
def run(name, disk):
    c, r = go(disk); a = [x for w, x in r if w[0] == 'true']; ch = {x: c.rw(x) for x in K.changed(c)}
    print(name, len(r), 'lines, answers of `true`', a, 'others 0:', all(x == 0 for w, x in r if w[0] != 'true'), 'memory asked', c.asked, sum(c.asked), 'tasks', len(c.tasks), 'pictures from', sorted({x[:2] for x in c.opened if 'bitmaps' in x})); return c, ch
own = lambda x: 0xC0403140 <= x < 0xC0404264 or 0xC0377360 <= x < 0xC0377660; low = lambda x: 0xC07E0000 <= x        # low: the camera's data
if CASE in ('before', 'after'):
    c, both = run('joined', BOTH); m, menu = run('menu alone', MENU); s, stab = run('stabiliser alone', STAB); n, none = run('nothing', {'d:\\autoexec.ash': b'# nothing\n'})
    code = lambda d: {x for x in d if not low(x)} - {x for x in none if not low(x)}
    print('code words changed: joined', len(code(both)), '= menu', len(code(menu)), '+ stabiliser', len(code(stab)), '| both touch', [hex(x) for x in code(menu) & code(stab)], '| missing or extra', [hex(x) for x in code(both) ^ (code(menu) | code(stab))])
    print('call for the picture commands', hex(both.get(0xC02F062C, 0)), hex(stab.get(0xC02F062C, 0)), '| touch', hex(both.get(0xC03BAAA8, 0)), hex(menu.get(0xC03BAAA8, 0)), '| `true` back to stock', c.rw(C.TRUE) == C.STOCK)
    print('the switch: joined', hex(c.rw(0xC0404260)), 'menu alone leaves it', m.rw(0xC0404260) == n.rw(0xC0404260), 'the tile', [c.rw(0xC07A2F08 + 4 * i) for i in range(10)], 'its area', hex(c.rw(0xC077B700)), hex(c.rw(0xC077B704)))
    raw = K.file_pictures(BOTH['d:\\resource\\bitmaps.bin']); print('pictures of the new menu read right: %d of 1380' % K.all_pictures(c, raw)[0])
else:
    d = dict(BOTH); d.pop('d:\\stab2.bin' if CASE == 'nostab' else 'd:\\menu2.bin'); c, ch = run('one half missing', d); print('stabiliser in place', c.rw(0xC02F062C) != K.C.firmware(0xC02F062C), '| new pictures', c.opened and 'd:' in {x[:2] for x in c.opened if 'bitmaps' in x}, '| `true` back to stock', c.rw(C.TRUE) == C.STOCK)
