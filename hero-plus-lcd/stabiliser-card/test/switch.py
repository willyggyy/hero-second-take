# the menu's switch, the file d:\stab.set that remembers it, and the way with 60 pictures a second.   python test/switch.py
from host import *
w = world(2); pics = [put(k, shot(w, 3 * (k % 3), 2 * (k % 2))) for k in range(6)]; bad = []; SET = 'd:\\stab.set'
def ok(n, v): print('ok  ' if v else 'BAD ', n); v or bad.append(n)
class Film:
    def __init__(s, h, step=33.367): s.h, s.t, s.ms, s.f, s.step = h, 100, 100000., 0, step
    def run(s, n, grow=True, **k):
        c = len(s.h.sent)
        for i in range(n): s.t += 1; s.ms += s.step; s.f += grow; s.h.report(s.t, pics[s.t % 6], s.ms, s.f, **k)
        return len(s.h.sent) - c
    def stop(s, n=70): s.h.standby(); return s.run(n, False, pitch=448, mode=2)
    def start(s, n=100): s.h.film(); return s.run(n)
    def still(s, secs): s.ms = s.h.still(s.ms, secs)
shown = lambda: {E['ISON']: 1, E['ISON'] - 1: 0}.get(word(E['SWITCH'])); ints = lambda b: struct.unpack('<8i', b); logs = lambda h: sorted(k for k in h.files if k.endswith('.log'))
print('--- the switch')
h = Host(); F = Film(h); ok('without the file: on, and the menu can see it', shown() == 1 and h['CHOICE'] == 1); F.stop(); ok('  nothing is written as long as nothing is new', h.files == {})
n = F.start(120); F.stop(); ok('on: corrected (%d commands), own log' % n, n > 100 and logs(h) == ['d:\\stab1.log'])
h.switch(0); F.stop(3); ok('switched off: remembered on the card at once, %d bytes' % len(h.files[SET]), ints(h.files[SET])[0] == E['ISON'] - 1 and len(h.files[SET]) == 32 and len([x for x in h.writes if x[0] == SET]) == 1)
b0 = word(E['PIC']); n = F.start(300); before = struct.unpack('<20I', h.setup); ok('off: nothing at all is sent for 10 seconds of film', n == 0 and h['FILMING'] == 1 and h['ON'] == 0 and h[E['WHY'] + 10] > 280)
ok("  the camera's own set-up is untouched (1920x1824, not moved)", before[17] == 1920 | 1824 << 16 and before[9] == before[10] == 0); F.stop(); ok('  no log, the count of corrected films stays', logs(h) == ['d:\\stab1.log'] and h['FILMS'] == 1 and h['FILMING'] == 0)
h.switch(1); F.stop(3); n = F.start(120); F.stop(); ok('on again: the next film is corrected (%d commands), log 2' % n, n > 100 and logs(h) == ['d:\\stab1.log', 'd:\\stab2.log'] and ints(h.files[SET])[0] == E['ISON'])
F.start(100); h.switch(0); k = len(h.writes); n = F.run(60); ok('switched off while filming: this film goes on as it began (%d commands), nothing written yet' % n, n >= 60 and len(h.writes) == k and h['ON'] == 1); F.stop(); ok('  after it: written', ints(h.files[SET])[0] == E['ISON'] - 1); n = F.start(60); F.stop(); ok('  the next film is without', n == 0)
n = F.start(100); h.switch(1); n = F.run(60); ok('switched on while filming: this film stays without', n == 0); F.stop(); n = F.start(60); F.stop(); ok('  the next one is corrected', n > 40)
k = len(h.writes); [(h.switch(i & 1), F.stop(2)) for i in range(6)]; ok('six times to and fro: each time one short file, the last one counts', len(h.writes) - k in (5, 6) and ints(h.files[SET])[0] == E['ISON'])
k = len(h.writes); F.stop(400); ok('  and then nothing more', len(h.writes) == k)
word(E['SWITCH'], 0x12345678); n = F.start(60); F.stop(); ok('another number in the word: the last choice stands', n > 40)
print('--- after switching the camera off and on')
for on in (0, 1):
    g = Host(); g.switch(on); G = Film(g); G.stop(3); d = {SET: g.files.get(SET, b'')} if SET in g.files else {}; g = Host(d); ok('%s is remembered' % ('on' if on else 'off'), shown() == on); G = Film(g); n = G.start(60); G.stop(); ok('  and counts for the first film', (n > 40) == bool(on))
good = h.files[SET]
for name, b in (('empty', b''), ('cut short', good[:20]), ('zeros', bytes(32)), ('one bit wrong', good[:9] + bytes([good[9] ^ 4]) + good[10:]), ('text', b'hello, this is not the file at all')): g = Host({SET: b}); ok('file is %s: on, nothing breaks' % name, shown() == 1 and g['WAY'] == 0 and g['KNOWN'] == 3)
g = Host(full=True); G = Film(g); g.switch(0); G.stop(60); a = len(g.writes); G.stop(3000); ok('nothing can be written: %d try at once, %d in the 100 seconds after it, and the switch still works' % (a, len(g.writes) - a), a == 1 and 5 <= len(g.writes) - a <= 10 and G.start(60) == 0)
print('--- frozen pictures')
g = Host(); G = Film(g); G.start(60); G.still(3.2); G.stop(100); v = ints(g.files[SET]); ok('one freeze: the slower way, remembered (%s)' % (v[1:4],), g['WAY'] == 1 and v[1:3] == (1, 3) and shown() == 1)
g = Host({SET: g.files[SET]}); ok('  next time it starts with the slower way, one more late', g['WAY'] == 1 and g['KNOWN'] == 4 and g['FREEZES'] == 1); G = Film(g); n = G.start(100); ok('  and corrects with whole commands only', n > 80 and not any(quick(b) for b in g.sent)); G.stop()
g.switch(0); G.stop(3); g.switch(1); G.stop(3); ok('switched off and on by the user: everything from the beginning', g['WAY'] == 0 and g['KNOWN'] == 3 and g['FREEZES'] == 0 and ints(g.files[SET])[1:3] == (0, 3)); n = G.start(100); ok('  quick commands again', any(quick(b) for b in g.sent)); G.stop()
for k in range(3): G.start(60); G.still(3.2); G.stop(100)
ok('three freezes: switched off, the menu shows it, remembered', g['WAY'] == 3 and shown() == 0 and ints(g.files[SET])[:2] == (E['ISON'] - 1, 3)); n = G.start(60); G.stop(); ok('  films as from the factory', n == 0)
g = Host({SET: g.files[SET]}); ok('  the same after switching the camera off and on', shown() == 0 and g['WAY'] == 3); G = Film(g); g.switch(1); G.stop(3); n = G.start(60); G.stop(); ok('  switched on by the user: tries again', n > 40 and g['WAY'] == 0 and shown() == 1)
print('--- 60 pictures a second')
g = Host(); g.publish = 8; g.work = 6; G = Film(g, 16.683); n = G.start(80); ok('not known yet: it still shakes to learn (state %d)' % g['STATE'], n > 60 and g['STATE'] == 2 and not any(quick(b) for b in g.sent)); G.still(3.2); G.stop(100); v = ints(g.files[SET])
ok('freezes there: films with 60 are left alone from now on, 30 stays as it was %s' % (v[:4],), v[1:4] == (0, 3, -1) and g['WAY'] == 0 and shown() == 1 and 'd:\\stab7.log' in g.files)
n = G.start(100); ok('  nothing sent with 60', n == 0 and g[E['WHY'] + 11] > 80); G.stop(); G.step = 33.367; g.publish = 25; G.stop(30); n = G.start(100); ok('  corrected with 30', n > 80 and any(quick(b) for b in g.sent[-20:])); G.stop()
G.step = 16.683; G.stop(30); g.publish = 8; n = G.start(100); ok('  and again nothing with 60, right after a film with 30', n == 0); G.stop()
g = Host({SET: g.files[SET]}); ok('  remembered', g['KNOWN'] == 3 and g[E['KNOWN'] + 1] == -1); G = Film(g); g.switch(0); G.stop(3); g.switch(1); G.stop(3); ok('  off and on: tried again', g[E['KNOWN'] + 1] == 0)
b = bytearray(struct.pack('<8i', E['ISON'], 0, 3, 5, 0, 0, 0, 0)); struct.pack_into('<i', b, 28, E['ISON'] + 8); g = Host({SET: bytes(b)}); g.publish = 8; g.work = 6; G = Film(g, 16.683); G.start(70); ok('known from an earlier time: no shaking', g['STATE'] == 3 and {decode(x)[1:] for x in g.sent[:40]} == {(0., 0.)})
print('--- no shaking at the start of a film')
g = Host(); G = Film(g); G.start(52); s = {decode(x)[1:] for x in g.sent}; ok('30 pictures a second: the picture stands still until the correction begins, %.1f s after the start' % (52 / 30), s == {(0., 0.)} and g['STATE'] in (2, 3)); G.run(4); ok('  then it corrects', g['STATE'] == 3)
ok('the chip was never stopped', not h.dead and not g.dead); print('BAD: %d' % len(bad))
