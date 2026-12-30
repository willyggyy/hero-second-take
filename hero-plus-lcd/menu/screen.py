"""the touch screen without the camera: runs the camera's own drawing functions in the emulator, notes which picture they put where, and
puts the screen together from the pictures, the places and the colour table"""
import sys,struct
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent)); sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'tools'))
from pics import *
import elements as EL
from PIL import Image
RGB=EL.MAIN[0xC05C5F3A-EL.B:][:768]; ALPHA=EL.MAIN[0xC05C623A-EL.B:][:256]
SETTINGS=0xC0950000
import functools
@functools.lru_cache(4000)
def picture(p,rgb=RGB,alpha=ALPHA):
    w,h,d=unpack(p); o=Image.new('RGBA',(w,h)); o.putdata([(rgb[k*3],rgb[k*3+1],rgb[k*3+2],alpha[k]*17) for k in d]); return o.transpose(Image.ROTATE_90)
class Screen:
    def __init__(self):
        from emulator import T,image
        class Easy(T):          # memory and registers of the chip that are not there read as nothing
            def _pg(self,a):
                k=a>>self.PG
                if k not in self.pages and not any(lo<=a<hi for lo,hi in self.maps): self.maps=list(self.maps)+[(k<<self.PG,(k+1)<<self.PG)]; lost.add(k<<self.PG)
                return T._pg(self,a)
            def step(self):
                pc=self.r[15]
                if not 0xC0100000<=pc<0xC0800000 and not 0xC9000000<=pc<0xC9010000 and pc not in self.hooks:       # a call through a pointer that nobody has set: comes back with 0
                    away.append((self.r[14]-1,pc)); self.r[0]=0; self.jump(self.r[14]); return
                T.step(self)
        lost=self.lost=set(); away=self.away=[]; self.c=c=Easy(image()); self.on={}; self.pic={}; self.log=[]; self.said=[]; self.text={}
        def setp(c):
            self.pic[c.r[1]]=c.r[2]; self.log.append(('set',c.r[1],c.r[2])); return 0
        def show(c): self.on[c.r[1]]=1; self.log.append(('show',c.r[1])); return 0
        def hide(c): self.on.pop(c.r[1],0); self.log.append(('hide',c.r[1])); return 0
        def clear(c): self.on.clear(); self.log.append(('hide all',)); return 0
        for f,k in ((0xc037726c,setp),(0xc037702c,show),(0xc0377076,hide),(0xc03770ca,clear)): c.hooks[f]=k
        def say(c): self.said.append(c.cstr(c.r[0])); return 0
        def log(c): self.said.append(c.cstr(c.r[1])); return 0
        c.hooks[0xc028d24c]=say; c.hooks[0xc028e864]=log
        for f in (0xc0296ab4,0xc02c7e3c,0xc02c7e9c,0xc02be51a,0xc028d1b4,0xc028ecac,0xc028d0e4,0xc0379ea0,0xc01f3de6,0xc037815c,0xc043f6fa): c.hooks[f]=lambda c:0
        c.ww(0xc082f6ac,SETTINGS)
    def run(self,f,*a,limit=300000):
        try: return self.c.call(f|1,*a,limit=limit)
        except Exception as e: self.said.append('STOP %r at %08X'%(e,self.c.r[15])); return None
    def shown(self): return [(e,self.pic.get(e,EL.NONE)) for e in layers(self.on,lambda e:self.c.rw(EL.ADDRESS[e])) if e<EL.NONE]
    def box(self,e):
        """where a place is right now: the program moves the places of the rows itself while it runs (0xC0369AA0)"""
        a=EL.ADDRESS[e]+16; x,y,w,h=struct.unpack('<4h',self.c.mem(a,8)); return y,240-x-w,h,w
    def places(self): return {e:self.box(e) for e,_ in self.shown()}
layers=lambda q,first=lambda e:EL.REC[e][0]:sorted(q,key=lambda e:first(e)>>8&15 if e<EL.NONE else 0)       # 0x4L04: L is the layer; inside a layer in the order in which the places were shown (0xC0331F38), not by number
@functools.lru_cache(4000)
def points(p):
    """the colour numbers of a picture in the user's view"""
    import numpy as np
    w,h,d=unpack(p); return np.rot90(np.frombuffer(d,np.uint8).reshape(h,w))
def numbers_on_screen(shown,raw=RAW,places=None):
    """as the camera does it (0xC03FA2F8, 0xC03CD8C6): a point of a picture takes the place of the point that was there, nothing is mixed; only colour number 0
    leaves the point below as it is.  A picture starts at the lower left corner of its place and is cut off where the place ends"""
    import numpy as np
    s=np.zeros((240,320),np.uint8)
    for e,p in shown:
        if p>=len(raw): continue
        x,y,w,h=(places or {}).get(e) or EL.box(e); q=points(raw[p]); H,W=q.shape; t=y+h-H; l=x
        a,b,c,d=max(x,0),max(y,t,0),min(x+w,l+W,320),min(y+h,240)
        if c>a and d>b: q=q[b-t:d-t,a-l:c-l]; v=s[b:d,a:c]; v[q>0]=q[q>0]
    return s
def put_together(shown,raw=RAW,rgb=RGB,alpha=ALPHA,ground=(74,98,114),places=None,back=None):
    """what the eye sees: the points above, and through every point that is not solid the camera's live picture"""
    import numpy as np
    n=numbers_on_screen(shown,raw,places); c=np.frombuffer(bytes(rgb),np.uint8).reshape(256,3)[n].astype(float); a=(np.frombuffer(bytes(alpha),np.uint8)[n]*17/255)[...,None]
    g=np.asarray(back.convert('RGB'),float) if back else np.full((240,320,3),ground,float)
    return Image.fromarray((c*a+g*(1-a)).round().astype(np.uint8))
