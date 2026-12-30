"""Reads d:\\stab0.log ... stab9.log of the camera:  python readlog.py stab1.log [more]   (1..6: corrected films, 7..9: the picture stopped; 0 only up to version 5.1: preview)   Fits versions 5 to 6"""
import struct, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
from pycparser import c_parser
C = build.cc.Compiler(c_parser.CParser().parse(build.source())); E = C.enums
def read(path):
    b = Path(path).read_bytes(); h = struct.unpack_from('<%di' % E['HEADS'], b); n = E['SNAPS'] * 4; o = E['HEADS'] * 4; r = np.frombuffer(b[o + n:], '<u4').reshape(-1, 4)
    assert h[0] == 0x42415453, 'not a log of the stabiliser'
    lo = lambda v: (v & 0xFFFF).astype(np.uint16).astype(np.int16).astype(int); hi = lambda v: (v >> 16).astype(np.uint16).astype(np.int16).astype(int)
    f = r[:, 3]; return h, dict(snap=struct.unpack_from('<96i', b, o), thumb=np.frombuffer(b[o + 384:o + n], np.uint8).reshape(68, 120), tick=r[:, 0] & 0xFFFF, ms=r[:, 0] >> 16, dx=lo(r[:, 1]), dy=hi(r[:, 1]), sx=lo(r[:, 2]), sy=hi(r[:, 2]), state=f & 7, early=f >> 3 & 1, on=f >> 4 & 1, film=f >> 5 & 1, late=f >> 6 & 7, seen=f >> 9 & 15, took=f >> 17 & 127, how=f >> 24 & 3, spent=f >> 26)
if __name__ == '__main__':
    for p in sys.argv[1:]:
        h, d = read(p); g = lambda n: h[E[n]]; ok = d['dx'] != 0x7FFF
        print('%s: version %s, correction %s, pictures late %d, state %d (3 = working), films %d, blocks caught %d, commands %d refused %d, not seen %d, missed %d, period %.1f ms' % (Path(p).name, {0: '4'}.get(g('VERSION'), '%.1f' % (g('VERSION') / 10)), 'ON' if len(d['on']) and d['on'][-1] else 'off', g('LATE'), g('STATE'), g('FILMS'), g('BLOCKS'), g('SENT'), g('REFUSED'), g('BLIND'), g('MISSED'), g('PERIOD') / 16))
        if ok.sum() > 1: print('   %d notes; movement seen (rms) %.1f sideways %.1f up/down points; own shift at most %.0f %.0f; time for one picture %.1f ms, at most %d' % (len(ok), np.sqrt((d['dx'][ok] ** 2).mean()) / 16, np.sqrt((d['dy'][ok] ** 2).mean()) / 16, abs(d['sx']).max() / 16, abs(d['sy']).max() / 16, d['took'].mean(), d['took'].max()))
        w = np.bincount(d['how'], minlength=4); print('   sent: %d quick, %d whole, %d nothing, %d held back; newer picture used for %d; right guesses in a row %d, wrong %d, refused after the check %s (same %d, next %d); too late %d, held back %d, last other command 0x%X; %.1f ms after the report, at most %d; looked aside %d times' % (w[1], w[2], w[0], w[3], d['early'].sum(), g('HITS'), g('MISSES'), 'yes' if g('NOEARLY') else 'no', g('SAME'), g('NEXT'), g('TOOLATE'), g('DENIED'), g('ODD'), d['spent'].mean(), d['spent'].max(), g('TURNS')))
        if g('WAY') or g('FREEZES'): print('   way %d (0 quick, 1 as version three, 2 enlarged from the start of filming, 3 nothing sent), frozen %d times%s' % (g('WAY'), g('FREEZES'), ', THIS LOG WAS WRITTEN WHEN THE PICTURE STOPPED, last command %s' % [hex(x & 0xFFFFFFFF) for x in h[E['OWN']:E['OWN'] + 20]] if g('HOT') else ''))
        why = ('photo or standby', 'no set-up seen', 'size', 'zoom', 'address', 'line length', 'not on a cache line', 'time per picture', 'frozen three times', 'switched off', 'froze with so many pictures a second')
        print('   film %d: could be corrected %d pictures; not because of' % (g('FILMS'), g('OPEN')), {why[i - 1]: h[E['WHY'] + i] for i in range(1, 12) if h[E['WHY'] + i]} or 'nothing')
        if d['snap'][63]:
            s = d['snap']; print('   three seconds in: picture report', [hex(x & 0xFFFFFFFF) for x in s[:32] + s[64:96]]); print('   block', [hex(x & 0xFFFFFFFF) for x in s[32:52]])
            import cv2; q = str(Path(p).with_suffix('.png')); cv2.imencode('.png', cv2.resize(d['thumb'], (960, 544), interpolation=0))[1].tofile(q); print('   small picture ->', q)
        if g('VERSION') >= 60: print('   switch %s, way remembered %d, known late behind the reported picture %d and %d (short pictures), lateness changed while filming %d times; last look: roughness' % ('on' if g('CHOICE') else 'off', g('BADWAY'), g('KNOWN'), h[E['KNOWN'] + 1], g('DOUBTS')), h[E['ERRX']:E['ERRX'] + 7])
        print('   learning: differences', h[E['ERRX'] + 1:E['ERRX'] + 7], 'block', [hex(x & 0xFFFFFFFF) for x in h[E['BLOCK']:E['BLOCK'] + 20]])
