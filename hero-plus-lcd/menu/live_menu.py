"""a settings page of the camera that answers to touches: open(page), then press and release"""
from try_pages import *
import more_pictures as N
def open_page(a,prepare=None):
    s=page(a,prepare=prepare); c=s.c; s.sent=[]
    c.hooks[0xc0379ea0]=lambda c:(s.sent.append((c.r[0],c.r[1],c.r[2])),0)[1]
    c.hooks[0xc03d210a]=lambda c:0                       # click and light
    c.ww(0xc082b2c8,0xc0774908); c.ww(0xc082b2c0,0xc02aadf5); c.ww(0xc082b2e4,a); return s               # the key functions of the settings, set by the original at 0xC04156D6
def message(s,m,p=0): return s.run(0xc04158b8,m,1,p,limit=300000)
def rows(s):
    o=[]
    for e,p in s.shown():
        if p in N.ENGLISH and e<330 or p in N.ENGLISH and e<1474: o.append((EL.box(e)[1],N.ENGLISH[p]))
        if e in (350,353,356,384,387) and p in (632,629): o.append(('chosen',EL.box(e)[1]))
    return o
if __name__=='__main__':
    for a in (0xc0776c94,0xc0777570):
        s=open_page(a); print(hex(a),rows(s))
        for m in (4,4,4,4,5,5):
            k=len(s.said); message(s,0xd8800000|m); message(s,0xd8800300|m); print({4:'down',5:'up'}[m],rows(s),[x[:60] for x in s.said[k:] if 'STOP' in x])
