"""Does the test notice what would stop the real chip?  The same films with a guard taken out of the program: the model must say so.   python test/guard.py"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
BODY = '''
import sys; sys.path.insert(0, %r)
from host import *
w = world(2); pics = [put(k, shot(w, 3 * (k %% 3), 2 * (k %% 2))) for k in range(6)]; h = Host(); h.film(); t = 0
def run(n):
    global t
    for i in range(n): t += 1; h.report(100 + t, pics[t %% 6], 100000 + t * 33.367, t)
run(60)
for ms in (5, 20, 28): h.other.append([ms, 0x1008]); run(30)
h.film(); run(30); print(sorted(set(' '.join(x.split()[:3]) for x in h.dead)))
''' % HERE
def go(change):
    e = dict(os.environ, PYTHONIOENCODING='utf-8'); e.pop('STAB_TRY', None)
    if change: e['STAB_TRY'] = change
    return subprocess.Popen([sys.executable, '-c', BODY], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8')
runs = [('the program as it is', '', False), ('without looking at the waiting commands before sending', 'if (quick && odd()) {=>if (quick && 0) {', True), ("without looking at the camera's mark for a change", 'if (marks() != m[MODE]) {=>if (0) {', True), ('without whole commands at the beginning', '        m[FULL] = 12;\n        m[BADS] ==>        m[FULL] = 0;\n        m[MODE] = marks();\n        m[BADS] =', True)]
P = [(n, want, go(c)) for n, c, want in runs]; bad = 0
for n, want, p in P: o = p.communicate()[0].strip().split('\n')[-1]; good = (o != '[]') == want and o.startswith('['); bad += not good; print('ok  ' if good else 'BAD ', n + ':', 'the chip would stop, ' + o if o != '[]' else 'nothing that would stop the chip')
print('BAD: %d' % bad)
