"""the whole way through the camera in the emulator: main screen, mode menu, settings and back.  The camera's own functions take the messages; stand-ins: the change
from one part of the camera to another (it takes `switch` milliseconds here), playback, of which only a page with places to touch is there,
the recorder (0xC037A9BC tells its parts about a change) and the clock of the small front screen (0xC03789EA)"""
from follow_bench import *
import covers as C
MAIN_ID,SET_ID,PLAY_ID=5,7,9
MODE_=0xc0a99e40+15
class Whole(Bench):
    def __init__(self,mode=0,switch=250,quick=True,**k):
        k['quick']=quick; self.app='main'; self.mode=mode; self.switch=switch; self.want=None; self.starts=[]; self.log=[]; self.recording=False; self.playback=True; super().__init__(0,opener=(0xc034f3f2,0),**k); c=self.c
        c.hooks[0xc03463b8]=lambda c:(setattr(self,'want',c.r[0]),self.log.append((self.time,'app',c.r[0])),0)[2]; c.hooks[0xc0368e3a]=self.change
        c.hooks[0xc037a9bc]=c.hooks[0xc03789ea]=c.hooks[0xc037a694]=c.hooks[0xc0379610]=c.hooks[0xc02acdd8]=c.hooks[0xc03478c2]=lambda c:0; c.hooks[0xc02c8eca]=lambda c:int(self.playback); c.hooks[0xc03ad6d0]=lambda c:2
        c.wb(STATE_+2,0); c.ww(STATE_+76,1); c.ww(0xc0801700,11<<16); c.ww(0xc0801704,12); self.alarms={}; c.hooks[0xc03d23a8]=lambda c:(self.alarms.__setitem__(c.r[0],self.time+c.r[1]),0)[1]; c.hooks[0xc03d2408]=lambda c:(self.alarms.pop(c.r[0],0),0)[1]; c.hooks.pop(0xc0414f88); c.hooks[0xc02c90c8]=c.hooks[0xc0375fca]=c.hooks[0xc02c8f4a]=lambda c:0; c.hooks[0xc0368f52]=self.change
        C.main_page(c,MAIN_ID); c.ww(0xc05c4e18,SET_ID); c.ww(0xc05c4e90,0xc082b318); c.ww(0xc0877e98,0); self.main(mode); self.frames.clear(); self.paint(); self.handled.clear(); self.beeps=0
    def own(self,f,*a): self.c.call(f|1,*a,sp=0xCD000000,limit=400000)          # on a stack of its own: this happens while a finger's call is still under way
    def clear(self): c=self.c; c.call(0xc0414c5e|1,sp=0xCD000000); self.own(0xc03770ca,2)
    def main(self,mode):
        """what the camera does when it is ready to record in a mode"""
        c=self.c; self.app='main'; c.ww(0xCB000010,MAIN_ID); c.wb(MODE_,mode); c.wb(0xc082b5d4+21,0); self.clear(); c.call(0xc03a15e4|1,MAIN_ID,mode,sp=0xCD000000,limit=400000); self.own(0xc03eb234,5,0,0); self.own(0xc03eb234,0,0,0); self.own(0xc03eb234,40,0,0); self.paint()
    def change(self,c):
        if self.app!='main': self.want=c.rb(MODE_+1)       # the settings end like this (0xC02ABECC)
        self.starts.append((self.time+self.switch,self.want)); return 0
    def start(self,n):
        c=self.c; self.log.append((self.time,'start',n))
        if n==9: self.app='settings'; c.ww(0xCB000010,SET_ID); self.which=c.rb(0xc082b2d8); self.clear(); self.paint(); c.call(0xc02aadf4|1,2,0,0,sp=0xCD000000,limit=900000); self.paint()
        elif n in (8,10):
            self.app='play'; c.ww(0xCB000010,PLAY_ID); self.clear(); c.ww(0xc05bd2d8,PLAY_ID<<16); c.ww(0xc0801708,1)
            for i,v in enumerate((3,0,0,240,0,320,0)): c.ww(0xc0801740+4*i,v)
            c.call(0xc037726c|1,2,383,1115,sp=0xCD000000); c.call(0xc037702c|1,2,383,sp=0xCD000000); self.paint()
        else: self.main(n)
    def go(self,n):
        end=self.time+n
        while 1:
            t,k=min([(t,'start') for t,_ in self.starts[:1]]+[(t,k) for k,t in self.alarms.items()],default=(end+1,0),key=lambda x:x[0])
            if t>end: break
            super().go(max(0,t-self.time))
            if k=='start': k=self.starts.pop(0)[1]; self.nested(lambda:self.start(k))
            elif self.alarms.get(k)==t: del self.alarms[k]; self.nested(lambda:self.c.call({11:0xc0414858,12:0xc04148aa}[k]|1,sp=0xCD000000-0x2000,limit=100000))          # the camera's two alarm clocks: a long press, two taps
        super().go(max(0,end-self.time))
    def deliver(self,m,p):
        if self.app=='main': self.c.call(0xc026e770|1,m,1,p,sp=0xCE000000,limit=900000)
        elif self.app=='settings' and self.c.rw(0xc082b2e4)==0xc07789d4 and m in (0xd8800301,0xd8800302): pass          # another video format: the recorder starts anew, which there is not here (the program as sold stops in the same way)
        elif self.app=='settings': self.c.ww(0xc082b2b8,0); super().deliver(m,p)          # the first thing that the camera's receiver of messages does (0xC0415092): no longer busy with leaving
    def scene(self):
        n=self.c.rw(0xc0801708); return 'main' if self.app=='main' and n==2 else 'modes' if self.app=='main' and n==8 else self.app if self.app!='settings' else 'set%d'%self.which
    def go_way(self,x,y,steps,ms=16,end=1200):
        """a finger that comes down at x,y and then moves by steps"""
        self.touch(1,x,y)
        for dx,dy in steps: x+=dx; y+=dy; self.go(ms); self.touch(2,min(319,max(0,x)),min(239,max(0,y)))
        self.go(ms); self.touch(4,min(319,max(0,x)),min(239,max(0,y))); self.go(end)
    def left(self,**k): self.go_way(280,120,[(-d,1) for d in (3,8,14,18,22,24,22,18,14)],**k)
    def right(self,**k): self.go_way(40,120,[(d,1) for d in (3,8,14,18,22,24,22,18,14)],**k)
    def up(self,**k): self.go_way(160,215,[(1,-d) for d in (3,8,14,18,20,18,14)],**k)
    def down(self,**k): self.go_way(160,25,[(1,d) for d in (3,8,14,18,20,18,14)],**k)
STATE_=0xc082b584
if __name__=='__main__':
    import time; t0=time.time(); b=Whole(int(sys.argv[1])); say=lambda n:print('%-9s'%n,b.scene(),'page %x'%b.c.rw(0xc05bd2d8),'areas',b.c.rw(0xc0801708),'depth',b.c.rw(0xc0877e98),'rest',b.var('state')==b.var('hold')==0,'clicks',b.beeps,'silent',b.var('silent')==b.var('turned'),'frames',len(b.frames),'%.0f s'%(time.time()-t0),flush=True)
    for n in ('start','left','tap','right','right','right','left','down','tap','right','right','up'):
        k=len(b.handled); j=len(b.log)
        if n=='tap': b.tap(160,150)
        elif n!='start': getattr(b,n)()
        say(n); print('     ',b.handled[k:],b.log[j:])
    print(len(b.s.said),[(i,b.s.said[max(0,i-2):i+1]) for i,x in enumerate(b.s.said) if 'STOP' in x or 'ssert' in x][:2])
