"""the finger on a settings page, in the emulator: the card files are brought in by their own stub and loader, a finger goes over the screen, the camera's own
touch and menu functions answer, and what the chip would show is kept.  Stand-ins: the clock, the time that drawing takes, reading the card, asking for memory"""
import os,sys,struct
from preview import *
from live_menu import *
import card
import numpy as np
M=0xFFFFFFFF
FB=(0xC8000000,0xC8020000); CHAN=0; ENTRY=0xC0A449A4
class Bench:
    def __init__(self,a,how=2,room=1<<20,draw=60,raw=None,slow_flips=1,quick=False,quiet=False,opener=None,steady=None):
        self.raw=raw or new_raw(); self.draw=draw; self.time=1000; self.todo=[]; self.frames=[]; self.asked=[]; self.handled=[]; self.flips=slow_flips; self.quiet=quiet; self.back=0; self.finger=None; self.cachecalls=0; self.beeps=0; self.dressing=False; self.next=0
        self.s=s=Screen(); c=self.c=s.c; c.wb(SETTINGS+160+18,1); c.wb(SETTINGS+0x124,1); c.ww(0xc05bd2d8,0xffffffff); c.ww(0xc05bd2dc,0xffffffff); c.ww(0xc05bd2e0,0xffffffff); c.ww(0xC07EEFF8,self.time)
        for i in range(2): c.ww(ENTRY+16*i+4,256 if i==CHAN else 1024)
        self.files,self.sym,_=card_files(); disk={('d:\\'+k.replace('/','\\')).lower():v for k,v in self.files.items()}
        def read(c):
            b=disk.get(c.cstr(c.r[0]).lower())
            if b is None or len(b)<c.r[1]: return M
            c.put(c.r[2],b[:c.r[1]]) if hasattr(c,'put') else [c.wb(c.r[2]+i,x) for i,x in enumerate(b[:c.r[1]])]; return 0
        def get(c):
            n=c.r[1]+31&~31
            if sum(self.asked)+n>room: return M
            c.ww(c.r[2],0xC9000000+sum(self.asked)); self.asked.append(n); return 0
        def cache(c): self.cachecalls+=1; return 0
        # the card's other side: the filter's task is made (it runs in go), files are written; which colours have been asked to be worked out anew
        self.disk=disk; self.tasks=[]; self.anew=[]; self.wrote=[]; self.open={}
        def task(c): self.tasks.append([c.rw(c.r[0]+4*i) for i in range(6)]); return 5
        def op(c): self.open[77]=c.cstr(c.r[0]).lower(); disk[self.open[77]]=b''; return 77
        def wr(c): n=c.r[1]*c.r[2]; disk[self.open[c.r[3]]]+=c.mem(c.r[0],n); self.wrote.append((self.time,self.open[c.r[3]],disk[self.open[c.r[3]]])); return c.r[2]
        for f,k in ((0xc0237748,task),(0xc0299658,op),(0xc0299a56,wr),(0xc0299808,lambda c:0),(0xc030b180,lambda c:(self.anew.append(self.time),0)[1])): c.hooks[f]=k
        def copy(c): n=c.r[2]; d=c.mem(c.r[1],n); self.put(c.r[0],d)
        for f,k in ((0xc028fee0,read),(0xc028ed04,get),(0xc02c7950,cache),(0xc029610c,copy),(0xc028d128,lambda c:0 if self.dressing else self.sleep(c.r[0])),(0xc01807cc,self.show)): c.hooks[f]=k
        # the two routines that speak to the cache cannot run here
        self.colour_calls=[]; c.hooks[0xc0370bcc]=lambda c:(self.colour_calls.append((c.r[0],hex(c.r[1]),hex(c.r[2]))),0)[1]
        for i,w in enumerate(card.stub()): c.ww(card.STUB+4*i,w)
        line=('true','d:\\menu1.bin','d:\\menu2.bin',str(how))
        for i,n in enumerate(line): c.ww(0xCA000000+4*i,0xCA000100+64*i); self.put(0xCA000100+64*i,n.encode()+b'\0')
        if steady is None and os.environ.get('STEADY'): steady=int(os.environ['STEADY'])          # so that every check can be run with the stabiliser's row in place
        if steady is not None: c.ww(0xC0404260,0x53544230|steady)          # what the stabiliser leaves for the menu
        self.guard(); self.back_from_loader=c.call(card.STUB,0xCA001000,len(line),0xCA000000,limit=3000000); self.base=c.rw(0xC0377560); self.steps=c.count
        if quick and how: c.hooks[self.base+self.sym['frame']]=self.frame; c.hooks[self.base+self.sym['sheet']]=self.sheet
        s.run(*(opener or (0xc034ee3a,a))); c.hooks[0xc0379ea0]=self.message; c.hooks[0xc03d210a]=self.beep; c.hooks[0xc0414f88]=c.hooks[0xc03d23a8]=c.hooks[0xc03d2408]=lambda c:0
        c.ww(0xc082b2c8,0xc0774908); c.ww(0xc082b2c0,0xc02aadf5); c.ww(0xc082b2e4,a); self.paint()
    def put(self,a,b):
        c=self.c
        while b:
            p=c._pg(a); 
            k=a&0xFFF; n=min(len(b),0x1000-k); self.store(a,b[:n]); a+=n; b=b[n:]
    def store(self,a,b):
        c=self.c; pg=c._pg(a); o=a&((1<<c.PG)-1); pg[o:o+len(b)]=b
    def guard(self):
        """mcr (cache) is not known to the emulator: those instructions do nothing here"""
        T_=type(self.c); old=T_.step
        def step(c):
            pc=c.r[15]
            if not c.t and pc not in c.hooks and (0xC9000000<=pc<0xC9100000 or 0xC0377300<=pc<0xC0377800) and c.rw(pc)&0x0F000010==0x0E000010: c.r[15]=pc+4; self.cachecalls+=1; return
            old(c)
        T_.step=step
    def nested(self,f):
        c=self.c; keep=(c.r[:],c.n,c.z,c.c,c.v,c.t)
        try: f()
        finally: c.r[:]=keep[0]; c.n,c.z,c.c,c.v,c.t=keep[1:]
    def beep(self,c): self.beeps+=1; return 0
    def message(self,c): self.todo.append((self.time+self.draw,c.r[0],c.r[2])); return 0
    def sleep(self,n): self.go(n); return 0
    def dress(self):
        """the filter's task has its turn: every 50 ms, on its own stack"""
        if self.dressing or not getattr(self,'tasks',0) or not getattr(self,'base',0) or self.time<self.next: return
        self.dressing=True; p=self.tasks[0][5]+self.tasks[0][4]-60
        if not self.next: self.nested(lambda:self.c.call(self.base+self.sym['remember'],sp=p,limit=100000))
        self.nested(lambda:self.c.call(self.base+self.sym['change'],sp=p,limit=100000)); self.next=self.time+50; self.dressing=False
    def go(self,n):
        end=self.time+n; self.dress()
        while getattr(self,'tasks',0) and not self.dressing and end>self.next>self.time: self.pass_(self.next-self.time); self.dress()
        self.pass_(end-self.time)
    def pass_(self,n):
        end=self.time+n
        while self.todo and self.todo[0][0]<=end:
            t,m,p=self.todo.pop(0); self.time=max(self.time,t); self.c.ww(0xC07EEFF8,self.time); self.handled.append((self.time,hex(m)))
            if self.quiet and m&255 in (0,1,2,6): continue        # what a row does needs parts of the camera that are not here
            self.nested(lambda:self.deliver(m,p))
            if not self.todo or self.todo[0][0]>self.time: self.nested(self.paint)
        self.time=end; self.c.ww(0xC07EEFF8,end)
    def deliver(self,m,p): self.c.call(0xc04158b8|1,m,1,p,sp=0xCE000000,limit=400000)
    def paint(self):
        """the drawing half of the graphics service: the page goes into the picture that is not on the screen, then the camera's own call brings it there"""
        n=np.rot90(numbers_on_screen(self.s.shown(),self.raw,self.s.places()),-1); buf=np.full((320,256),255,np.uint8); buf[:,:240]=n
        self.back^=1; self.put(FB[self.back],buf.tobytes()); self.picture=n; self.c.call(0xc043f7c8|1,0,FB[self.back],CHAN,sp=0xCE000000-0x1000)
    def show(self,c):
        a=c.r[1]; assert c.r[2]==CHAN; self.at=a; d=np.frombuffer(b''.join(c.mem(a+i,4096) for i in range(0,81920,4096)),np.uint8).reshape(320,256)[:,:240].copy(); self.frames.append((self.time,d,a,self.finger,self.var('off'))); return 0
    def frame(self,c):
        """frame() of follow.c done quickly; check_follow.py frame compares the two"""
        v=self.var; s=v('slot')+1 if v('slot')+1<v('frames') else 1; c.ww(self.base+self.sym['slot'],s); m=v('memory')&M; get=lambda a:np.frombuffer(c.mem(a,81920),np.uint8).reshape(320,256)
        A=get(m); d=v('off'); B_=get(v('last')&M)[:,:198] if v('more') and v('flips')!=v('first') else np.full((320,198),A[0,198],np.uint8); t=get(m+s*81920).copy(); q=np.hstack((B_,A[:,:198])) if d>=0 else np.hstack((A[:,:198],B_)); k=198-d if d>=0 else -d
        t[:,:198]=q[:,k:k+198]; t[:,198:240]=A[:,198:240]; c.put(m+s*81920,t.tobytes()); r=c.r[14]; keep=c.r[:]; c.r[1]=m+s*81920; c.r[2]=v('screen'); self.show(c); c.r[:]=keep; return 0
    def sheet(self,c):
        """sheet() of follow.c done quickly: a whole page over another one"""
        v=self.var; s=v('slot')+1 if v('slot')+1<v('frames') else 1; c.ww(self.base+self.sym['slot'],s); m=v('memory')&M; get=lambda a:np.frombuffer(c.mem(a,81920),np.uint8).reshape(320,256)
        A=get(m)[:,:240]; d=v('off'); w=v('dir'); L_=320; shade=np.array(card.SHADOW,np.uint8)
        if v('fresh'): P=get(v('fresh')&M)[:,:240]
        elif v('cover')<0 or not v('covers'): P=np.full((320,240),0 if v('cover')<0 else 255,np.uint8)
        else:
            if not hasattr(self,'pages'): import covers; self.pages=[np.rot90(q,-1) for q in covers.unpacked(self.files['menu3.bin'])]
            P=self.pages[v('cover')]
        t=get(m+s*81920).copy(); o=np.zeros((320,240),np.uint8); q=d//4; r=(L_-d)//4; edge=lambda z,h:np.where(z==0,h,z)
        if w==3:
            o[:,:d]=P[:,240-d:]; o[:,d:]=A[:,d-q:240-q]; k=min(8,240-d) if d else 0; o[:,d:d+k]=edge(o[:,d:d+k],shade[None,:k])
        elif w==4:
            o[:,240-d:]=P[:,:d]; o[:,:240-d]=A[:,q:240-d+q]; k=min(8,240-d) if d else 0
            for i in range(k): o[:,239-d-i]=edge(o[:,239-d-i],shade[i])
        elif w==1:
            o[320-d:]=P[:d]; o[:320-d]=A[q:320-d+q]; k=min(8,320-d) if d else 0
            for i in range(k): o[319-d-i]=edge(o[319-d-i],shade[i])
        elif w==2:
            o[:d]=P[320-d:]; o[d:]=A[d-q:320-q]; k=min(8,320-d) if d else 0; o[d:d+k]=edge(o[d:d+k],shade[:k,None])
        elif w==5:
            o[:d]=P[r:r+d]; o[d:]=A[:320-d]; k=min(8,d) if d<320 else 0
            for i in range(k): o[d-1-i]=edge(o[d-1-i],shade[i])
        else:
            o[320-d:]=P[320-d-r:320-r]; o[:320-d]=A[d:]; k=min(8,d) if d<320 else 0; o[320-d:320-d+k]=edge(o[320-d:320-d+k],shade[:k,None])
        t[:,:240]=o; c.put(m+s*81920,t.tobytes()); r=c.r[14]; keep=c.r[:]; c.r[1]=m+s*81920; c.r[2]=v('screen'); self.show(c); c.r[:]=keep; return 0
    def var(self,n):
        v=self.c.rw(self.base+self.sym[n]) if getattr(self,'base',0) else 0; return v-(1<<32) if v>>31 else v
    def touch(self,kind,x,y):
        """through the changed call in the camera's touch reader"""
        c=self.c; self.finger=None if kind==4 else (x,y); c.r[13]=0xCF000000; c.ww(0xCF000000,y); c.r[0],c.r[1],c.r[2],c.r[3]=0,kind,0,x; c.jump(0xC03BAAAA|1); c.run(0xC03BAAAE,6000000)
    def swipe(self,x,ys,ms=16):
        self.touch(1,x,ys[0])
        for y in ys[1:]: self.go(ms); self.touch(2,x,y)
        self.go(ms); self.touch(4,x,ys[-1]); self.go(600)
    def tap(self,x,y,ms=70): self.touch(1,x,y); self.go(ms); self.touch(4,x,y); self.go(300)
    def image(self,d,ground=None):
        """a picture of colour numbers as the eye sees it, with the camera's live picture behind"""
        d=np.rot90(d,1); a=(np.array(list(Y.ALPHA))[d]/15)[...,None]; g=np.zeros((240,320,3)) if ground is None else np.asarray(ground.convert('RGB'),float); return Image.fromarray((np.frombuffer(bytes(Y.RGB),np.uint8).reshape(256,3)[d]*a+g*(1-a)).round().astype(np.uint8))
    def look(self): return [self.s.shown(),self.s.places()]
_f=[]
def card_files():
    if not _f: _f.append(card.files())
    return _f[0]
if __name__=='__main__':
    import time; t=time.time(); b=Bench(0xc0776c1c); print('loader says',b.back_from_loader,'steps',b.steps,'memory asked',b.asked,'colours registered',b.colour_calls,'vars',{k:b.var(k) for k in ('want','frames','memory','last','flips')},hex(b.c.rw(0xC03BAAA8)),hex(b.c.rw(0xC03BAAAC)),'%.1f s'%(time.time()-t))
    b.swipe(160,list(range(200,60,-9))); print('messages',b.handled); print('frames',[(f[0],f[4],'%x'%f[2]) for f in b.frames]); print('state',{k:b.var(k) for k in ('state','hold','flips','off')},'%.1f s'%(time.time()-t)); print([x for x in b.s.said if 'STOP' in x])
