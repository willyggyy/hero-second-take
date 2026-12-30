# what must happen (and must not) around filming.  Small moving picture parts are enough here, no picture is made anew each time
from host import *
w = world(2); pics = [put(k, shot(w, 3 * (k % 3), 2 * (k % 2))) for k in range(6)]; bad = []
def ok(n, v): print('ok  ' if v else 'BAD ', n); v or bad.append(n)
hosts = []
class Host(Host):
    def __init__(s): super().__init__(); hosts.append(s)
class Film:
    """time, picture number and film counter go on from call to call"""
    def __init__(s, h): s.h, s.t, s.ms, s.f = h, 100, 100000., 0
    def run(s, n, grow=True, **k):
        c = len(s.h.sent)
        for i in range(n): s.t += 1; s.ms += 33.367; s.f += grow; s.h.report(s.t, pics[s.t % 6], s.ms, s.f, **k)
        return len(s.h.sent) - c
    def still(s, secs): s.ms = s.h.still(s.ms, secs)
    def stop(s, n=70): s.h.standby(); return s.run(n, False, pitch=448, mode=2)
    def start(s, n=100, **k): s.h.film(); return s.run(n, **k)
h = Host(); F = Film(h); ok('nothing is sent before the camera itself has set up filming', F.run(40) == 0 and h['OPEN'] == 0)
h.stock(flags=0x100); ok('the block of another picture path is not taken', F.run(40) == 0 and h['BLOCKS'] == 0)
h = Host(); F = Film(h); h.film(); ok('set up but not filming yet: nothing is sent', F.run(60, False) == 0)
n = F.run(30); ok('filming: sent for each picture from the tenth on (%d of 30)' % n, n == 21 and h['FILMS'] == 1); F.stop()
for name, k, y in (('720 lines', dict(size=0x2D00500), 3), ('camera zoomed in by the user', dict(zoom=0x18000), 4), ('1080p with 1902 lines (not a multiple of 4)', dict(zoomy=int(1080 / 1902 * 65536), size=1902 << 16 | 1920), 3)):
    h = Host(); F = Film(h); h.stock(**k); ok('%s: nothing is sent, reason noted' % name, F.run(40) == 0 and h[E['WHY'] + y] > 20)
h = Host(); F = Film(h); F.start(); ok('other line length: nothing is sent', F.run(20, pitch=1280) == 0)
old = pics[:]; pics[:] = [0xC1200000 + 32 * k for k in range(6)]; ok('address outside the picture memory: nothing is sent', F.run(20) == 0)
pics[:] = [a + 4 for a in old]; ok('address not on a cache line: nothing is sent', F.run(20) == 0); pics[:] = old
h = Host(); F = Film(h); h['KNOWN'] = 0; h.stock(); F.run(270); ok('nothing known about the lateness: three tries that fail, then it stops trying', h['STATE'] == 4 and h['FAILS'] == 3)
s = F.run(200); a = {decode(b)[1:] for b in h.sent[-200:]}; ok('  after that the picture stands still', s == 200 and a == {(0., 0.)})
h.stock(); F.run(5); ok('  a new set-up of the camera starts it again', h['STATE'] == 1 and h['FAILS'] == 0); F.run(260)
ok('always the same enlargement; sizes the same or left out', len({b[28:36] for b in h.sent}) == 1 and len({b[64:72] for b in h.sent}) == 2 and not any(stops(b) for b in h.sent))
ok('shifts stay inside the picture', max(abs(decode(b)[1]) for b in h.sent) <= 92 and max(abs(decode(b)[2]) for b in h.sent) <= 52)
h = Host(); F = Film(h); on = []
for k in range(4): F.start(); on.append(len(h.sent) and h['ON']); a = h['FILMING']; F.stop(); ok('film %d: noticed, over, own file' % (k + 1), a == 1 and h['FILMING'] == 0 and h['FILMS'] == k + 1 and 'd:\\stab%d.log' % (k + 1) in h.files)
ok('every film is corrected', on == [1, 1, 1, 1]); F.start(5); F.stop(); ok('five jumps of the counter are not a film', h['FILMS'] == 4)
for k in range(4): F.start(14); F.stop(65)
ok('files are numbered 1 to 6 and used again', sorted(k for k in h.files) == ['d:\\stab%d.log' % k for k in range(1, 7)])
for gap in (.4, 1.2, 1.8, 2.8): h = Host(); F = Film(h); F.start(60); F.still(gap); F.stop(); ok('camera needs %.1f s to stop filming: a normal end, not a freeze' % gap, h['FREEZES'] == 0 and h['FILMS'] == 1 and 'd:\\stab1.log' in h.files and h['WAY'] == 0)
print('--- the picture freezes after our command')
h = Host(); F = Film(h); F.start(12); n = h['SENT']; t0 = F.ms; F.still(2.9); a = h['FREEZES']; F.still(.3); b = h.files.get('d:\\stab7.log')
ok('noticed after 3 seconds, log written while it stands', a == 0 and h['FREEZES'] == 1 and b is not None and struct.unpack_from('<i', b, 4 * E['HOT'])[0] == 1 and struct.unpack_from('<i', b, 4 * E['SENT'])[0] == n)
F.still(5); ok('  not counted as a film, correction still on', h['FILMS'] == 0 and h['ON'] == 1 and h['WAY'] == 1); s = F.stop(100)
ok('  stopped: nothing sent', s == 0 and h['FROZE'] == 0)
h.film(); v = struct.unpack('<20I', h.setup); k = len(h.sent); n = F.run(60); ok("second way (as version 3): the camera's own set-up stays, only whole commands", v[17] == 1920 | 1824 << 16 and n == 51 and not any(quick(b) for b in h.sent[k:]))
F.still(3.2); ok('second way frozen: noticed too, own log', h['FREEZES'] == 2 and 'd:\\stab8.log' in h.files and h['WAY'] == 2 and h['FILMS'] == 0); F.stop(100)
h.film(); v = struct.unpack('<20I', h.setup); ok("third way: the camera's own set-up is already enlarged", v[17] == 1728 | 1648 << 16 and v[16] == v[17] and v[9] == v[10] == 0 and not stops(h.setup))
n = F.run(60); ok('  then corrected as before, film 1', n == 51 and h['FILMS'] == 1); F.stop(); ok('  and ends normally', h['FREEZES'] == 2 and 'd:\\stab1.log' in h.files); h.standby(); v = struct.unpack('<20I', h.setup); ok('  the standby picture is left alone', v[17] == 0x1560260 and v[7] == 0x7333)
h.film(); F.still(3.2); ok('third way frozen before the first picture: noticed too, the menu now says off', h['FREEZES'] == 3 and word(E['SWITCH']) == E['ISON'] - 1 and 'd:\\stab9.log' in h.files and h['WAY'] == 3 and h['FILMS'] == 1); F.stop()
h.film(); v = struct.unpack('<20I', h.setup); n = F.run(100); ok('after that nothing is sent any more, the camera films as it came', n == 0 and v[17] == 1920 | 1824 << 16 and h[E['WHY'] + 10] == 91); F.still(4); ok('  and a later standstill is not taken for ours', h['FREEZES'] == 3)
if len(sys.argv) > 1: h = Host(); F = Film(h); F.start(4200); ok('film of 140 seconds: notes stop at %d of %d, memory behind them untouched' % (h['COUNT'], E['RECORDS']), h['COUNT'] == E['RECORDS'] and not any(h[E['STACK'] + i] for i in range(4096)))
print('--- quick commands')
def forms(h, n=0): return ''.join('q' if quick(b) else 'W' for b in h.sent[n:])
h = Host(); h['KNOWN'] = 0; F = Film(h); F.start(160); ok('12 whole commands first, then only quick ones: %s...' % forms(h)[:16], forms(h) == 'W' * 12 + 'q' * 139); ok('  a newer picture is measured after 30 pictures', h['EARLY'] == 1)
F.stop(); F.start(40); ok('  the same again in the next film', forms(h, 151) == 'W' * 12 + 'q' * 19)
for ms, name in ((5, 'before our command'), (20, 'behind our command'), (28, 'after the batch has gone')):
    for mark in (1, 0):
        h = Host(); h['KNOWN'] = 0; F = Film(h); F.start(100); h.marker = mark; n = len(h.sent); h.other.append([ms, 0x1008]); F.run(1); a = forms(h, n); k = len(h.sent); F.run(1); b = forms(h, k); k = len(h.sent); F.run(30); c = forms(h, k)
        if mark: ok('the camera changes what the chip does, %s: sent %s, next %s, then %s' % (name, a or 'nothing', b or 'nothing', c), not h.dead and a == ('' if ms == 5 else 'q') and b == {5: 'W', 20: '', 28: ''}[ms] and c.count('W') in (11, 12) and c.endswith('q' * 15))
        elif ms != 20: ok('  the same without the mark that the camera sets: seen in the waiting commands', not h.dead)
        else: hosts.remove(h); ok('  the same without the mark: only then the chip would stop (%s)' % h.dead[0], len(h.dead) > 0)
h = Host(); h['KNOWN'] = 0; F = Film(h); F.start(100); word(E['CHIPMODE'], 2); n = len(h.sent); F.run(1); ok('the chip has another task than before: no quick one', forms(h, n) == '' and h['DENIED'] == 1); F.run(30); ok('  12 whole ones, then quick again', forms(h, n) == 'W' * 12 + 'q' * 18)
h = Host(); F = Film(h); word(E['BATCH'] + 28, 0); F.start(100); ok('the waiting commands cannot be found: whole commands only, way of version 3', set(forms(h)) == {'W'} and h['WAY'] == 1)
h = Host(); F = Film(h); h.publish = 0; F.start(100); ok('the moment of handing over is not known: whole commands only', set(forms(h)) == {'W'} and h['WAY'] == 0 and len(h.sent) > 80)
h = Host(); h['KNOWN'] = 0; F = Film(h); F.start(100); n = len(h.sent); h.work = 26; F.run(20); ok('work that takes too long: nothing is sent, nothing breaks', len(h.sent) == n and h['TOOLATE'] >= 20); h.work = 8; F.run(5); ok('  and it goes on afterwards', len(h.sent) == n + 5)
print('--- the same while it corrects: a rough command and the exact one for each picture')
h = Host(); F = Film(h); F.start(100); f = forms(h); ok('12 whole commands first, then only quick ones; %d for the last 40 pictures' % (len(forms(h, 0)) - 0), f[:12] == 'W' * 12 and set(f[12:]) == {'q'} and h['ROUGH'] > 40 and h['STATE'] == 3)
for ms, name, x in ((5, 'after the rough command', 'q'), (20, 'behind both', 'qq'), (28, 'after the batch has gone', 'qq')):
    h = Host(); F = Film(h); F.start(100); n = len(h.sent); h.other.append([ms, 0x1008]); F.run(1); a = forms(h, n); k = len(h.sent); F.run(1); b = forms(h, k); k = len(h.sent); F.run(30); c = forms(h, k)
    ok('the camera changes what the chip does, %s: sent %s, next %s, then %d whole and only quick ones' % (name, a, b, c.count('W')), not h.dead and a in (x, 'q') and b == 'W' and c.startswith('W' * 11) and set(c[11:]) == {'q'})
h = Host(); F = Film(h); F.start(100); word(E['CHIPMODE'], 2); n = len(h.sent); F.run(1); a = forms(h, n); F.run(30); f = forms(h, n); ok('the chip has another task than before: no quick one (%s), 12 whole ones, then quick again' % a, a == 'W' and f[:12] == 'W' * 12 and set(f[12:]) == {'q'} and h['DENIED'] == 1)
h = Host(); F = Film(h); F.start(100); n = len(h.sent); r = h['ROUGH']; h.work = 26; F.run(20); ok('work that takes too long: only the rough commands go, nothing breaks', len(h.sent) - n == h['ROUGH'] - r == 20 and h['TOOLATE'] >= 10); h.work = 8; F.run(5); ok('  and it goes on afterwards', h['HOW'] == 1)
old = pics[:]; o6 = [0xC6000000 + 0x100000 * k for k in range(16)]
for n in (3, 4, 9, 15): h = Host(); F = Film(h); h.film(); [setattr(F, 't', F.t + 1) or setattr(F, 'ms', F.ms + 33.367) or setattr(F, 'f', F.f + 1) or h.report(F.t, o6[F.t % n], F.ms, F.f) for i in range(60)]; ok('%d picture memories in turn: %s' % (n, 'next one known' if h['EARLY'] else 'next one not known, the reported one is used'), h['EARLY'] == (n < 15))
R = np.random.default_rng(1); h = Host(); F = Film(h); h.film(); a = 0
for i in range(200): F.t += 1; F.ms += 33.367; F.f += 1; a = (a + int(R.integers(1, 6))) % 6; h.report(F.t, pics[a], F.ms, F.f)
ok('picture memories in no order: the reported picture is used', h['EARLY'] == 0 and len(h.sent) > 180)
h = Host(); F = Film(h); F.start(130); a = h['LATE'], h['EARLY']; F.t += 0
for i in range(60): F.t += 1; F.ms += 33.367; F.f += 1; h.report(F.t, pics[int(R.integers(0, 6))], F.ms, F.f)
ok('order lost in the middle of a film: back to the reported picture (%d wrong)' % h['WRONG'], h['EARLY'] == 0 and h['WRONG'] == 9 and h['STATE'] >= 1)
ok('in all of these the chip never got a quick command that would stop it', not any(x.dead for x in hosts))
print('BAD: %d' % len(bad))
