"""do the touch areas lie on the drawn buttons?  Runs the camera's page functions with the new positions in place, reads the areas that they
registered, then touches the middle of every button with the camera's own touch function and looks which button answers"""
import sys
from try_pages import *
import layout as L
P=L.patches(); M=lambda e:L.new_box(e) or EL.box(e)
def areas(c):
    n=c.rw(0xc0801708); o=[]
    for i in range(n):
        a=0xc0801740+28*i; i_,_,y0,y1,x0,x1=[c.rw(a+4*k) for k in range(6)]; o.append((i_,(x0,y0,x1-x0,y1-y0)))
    return o
def ready(s):
    c=s.c
    for a,v in P.items(): c.ww(a,v)
    c.wb(SETTINGS+0x124,1); c.ww(0xc05bd2d8,0xffffffff); c.wb(0xc0a99e40+15,s.mode)
    return s
def touch(c,x,y):
    """the area that the camera finds for a press at x,y"""
    sent=[]; c.hooks[0xc0379ea0]=lambda c:(sent.append((c.r[0],c.r[1],c.r[2])),0)[1]; c.hooks[0xc0414f88]=lambda c:0; c.hooks[0xc02c7afc]=lambda c:0; c.hooks[0xc03d23a8]=lambda c:0; c.hooks[0xc03d2408]=lambda c:0
    c.ww(0xc05bd2dc,0xffffffff); c.ww(0xc05bd2e0,0xffffffff); c.call(0xc0414caa|1,0,1,0,x,y); return ' '.join('%x'%q for m in sent for q in m)
def run(name,f,*a,mode=0):
    s=Screen(); s.mode=mode; ready(s); s.run(f,*a,limit=400000); A=areas(s.c); shown=[(e,p,s.box(e)) for e,p in s.shown() if p]
    print('\n'+name,len(A),'areas',[x for x in s.said if 'STOP' in x or 'touch' in x][:3]); bad=0
    for i,b in A:
        if b[0]>=320: print('  area',i,'out of reach of the finger'); continue
        g=[(e,p) for e,p,q in shown if q[2]>30 and q[3]>30 and (all(abs(u-v)<=2 for u,v in zip(q,b)) or b[3]==42 and p in (637,638,639,640))]; t=touch(s.c,b[0]+b[2]//2,b[1]+b[3]//2)
        print('  area',i,b,'drawn there',g[:3],'a press sends',t)
    return s
if __name__=='__main__':
    run('mode menu, touch',0xc03a1594,0,0,mode=0)
    run('main screen, touch',0xc03a15e4,0,0,mode=0)
    for n,a in (('video settings',0xc07758b0),('resolution',0xc0775f60),('camera settings',0xc0776c94),('orientation',0xc07787dc),('two full rows',0xc0777f5c)): run(n,0xc034ee3a,a)
