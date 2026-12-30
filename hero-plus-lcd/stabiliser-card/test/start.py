from arm import *
c = camera(); before = {a: c.rw(a) for a in range(0xC0100000, 0xC07E6400, 4)}
pool(c)
r = install(c); print('loader returns', r, 'steps', c.count, 'cache', len(c.cache), [x for x in c.cache if x[0] == 'all'])
base = c.rw(0xC04041F0); m = c.rw(base + 16); print('program at', hex(base), 'memory at', hex(m))
print('call in the sender now', hex(c.rw(0xC02F062C)), 'jump', hex(c.rw(0xC0403140)), hex(c.rw(0xC0403144)), 'hook at', hex(base + S['hook']))
lay = [a for a in range(0xC0100000, 0xC07E6400, 4) if c.rw(a) != before[a]]
runs = []
for a in lay:
    if runs and a - runs[-1][1] <= 64: runs[-1][1] = a
    else: runs.append([a, a])
print('changed in the program area:', [(hex(a), hex(b)) for a, b in runs])
k = c.tasks[0]; sp = c.rw(k + 36); d = c.rw(k + 44); print('new task: priority', c.rb(k + 17), 'entry', hex(c.rw(sp + 48)), 'expected', hex(base + S['task']), 'first address', hex(c.rw(sp + 40)), 'state', hex(c.rw(sp + 36)), 'stack inside our memory', m + 4 * E['STACK'] <= c.rw(d + 8) - c.rw(d + 12) and c.rw(d + 8) + 12 <= m + 4 * E['WORDS'], 'top on 8 bytes', c.rw(d + 8) % 8 == 0)
print('asked for memory', c.asked, 'text printed', c.out[-3:])
print('stock wrong firmware:', end=' ')
c2 = camera(); pool(c2); c2.ww(0xC02F062C, 0x12345678); print(install(c2), 'memory asked', c2.asked, 'word kept', hex(c2.rw(0xC02F062C)))
c3 = camera(); pool(c3); print('second start:', install(c3), install(c3), len(c3.asked))
c4 = camera(); pool(c4); c4.disk = {'d:\\stab1.bin': L}; print('no file:', install(c4), hex(c4.rw(0xC02F062C)))
c5 = camera(); pool(c5); c5.disk = {'d:\\stab1.bin': L, 'd:\\stab2.bin': P[:5000]}; print('file cut short:', install(c5), hex(c5.rw(0xC02F062C)))
c6 = camera(); pool(c6); c6.disk = {'d:\\stab1.bin': L, 'd:\\stab2.bin': bytes(len(P))}; print('empty file:', install(c6), hex(c6.rw(0xC02F062C)))
c8 = camera(); pool(c8); c8.disk = {}; print('no files at all:', hex(install(c8)), hex(c8.rw(0xC02F062C)))
c7 = camera(); pool(c7, room=20000); print('no memory:', install(c7), hex(c7.rw(0xC02F062C)))

print('switch word: running', hex(c.rw(E['SWITCH'])), c.rw(E['SWITCH']) == E['ISON'], '| not running (firmware, no file, cut short, empty, no files, no memory)', [c.rw(E['SWITCH']) | 1 == E['ISON'] for c in (c2, c4, c5, c6, c8, c7)])

# the task itself: 950 turns with nothing to do, in the middle of them the menu switches off; then the camera is started again with the file from the card
class Enough(Exception): pass
def turns(c, much=950, at=None):
    b = c.rw(0xC04041F0); mem = c.rw(b + 16); n = [0]; naps = []; had = set(c.disk)
    def wait(c):
        n[0] += 1; c.ww(E['CLOCK'], n[0] * 30)
        if n[0] == at: c.ww(E['SWITCH'], c.rw(E['SWITCH']) ^ 1)
        if n[0] > much: raise Enough
        return 0 if n[0] % 2 else M
    c.hooks[0xC03803D8] = wait; c.hooks[0xC028D128] = lambda c: naps.append(c.r[0])
    try: c.call(b + S['task'], sp=mem + 4 * E['SNAP'] - 16, limit=9000000)
    except Enough: pass
    return n[0], len(naps), set(naps), {k: v.hex() for k, v in c.disk.items() if k not in had}, 'commands', len(c.cmd)
print('task, nothing changed:', turns(c)); print('task, switched off at turn 500:', turns(c, at=500)); f = c.disk['d:\\stab.set']; print('  file right:', struct.unpack('<8i', f) == (E['ISON'] - 1, 0, 3, 0, 0, 0, 0, E['ISON'] + 2))
c9 = camera(); pool(c9); c9.disk['d:\\stab.set'] = f; print('started again with that file:', install(c9), 'switch', hex(c9.rw(E['SWITCH'])), c9.rw(E['SWITCH']) == E['ISON'] - 1, turns(c9, 60))
