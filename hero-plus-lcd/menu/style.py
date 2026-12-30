"""look A: how the new pictures are drawn.  Everything is drawn four times as large, made smaller, and then turned into the camera's colour
numbers.  Only colour numbers that no original picture uses get a new colour, so pictures that are not redrawn stay as they are.
Words are put on at the end, in the size of the screen: see letters.py"""
import math,struct
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from screen import RGB as RGB0,ALPHA as ALPHA0
import letters
S=4; FONT=letters.FONT
BLACK=(0,0,0); CARD=(35,35,35); CARD2=(63,63,63); WHITE=(255,255,255); GREY=(193,193,193); BLUE=(0,122,255); DEEP=(0,88,190); RED=(255,0,0)
def mix(a,b,t): return tuple(round(x+(y-x)*t) for x,y in zip(a,b))
# number -> new colour and see-through (0..15).  The numbers were chosen so that the look stays usable (orange, grey) if the table is not changed
NEW={61:(BLUE,15),58:(DEEP,15),54:(BLUE,8),
     248:(mix(BLUE,BLACK,.35),15),225:(CARD,15),229:(mix(BLUE,CARD,.3),15),230:(mix(BLUE,CARD,.7),15),214:(mix(BLUE,CARD,.5),15),
     252:(mix(BLUE,BLACK,.7),15),159:(mix(BLUE,WHITE,.5),15),93:(mix(BLUE,WHITE,.7),15),90:(mix(BLUE,WHITE,.85),15),91:(mix(BLUE,WHITE,.3),15),92:(mix(BLUE,WHITE,.15),15),
     73:(GREY,12),70:(GREY,7),74:(GREY,2),10:(GREY,5),                   # 4, 9, 14 are there already
     17:(BLACK,12),6:(BLACK,2),
     # white, see-through, for the edges of what lies on the live picture.  4, 7, 9, 12, 14 are there already.  The orange ones are used by no picture any more
     9:(WHITE,1),5:(WHITE,2),55:(WHITE,3),65:(WHITE,5),63:(WHITE,6),57:(WHITE,8),59:(WHITE,10),60:(WHITE,11),62:(WHITE,13),
     69:(mix(BLUE,GREY,.5),15),34:(CARD,13),26:(CARD,10),30:(CARD,6),1:(CARD,3)}
def tables():
    rgb,al=bytearray(RGB0),bytearray(ALPHA0)
    for n,(c,a) in NEW.items(): rgb[3*n:3*n+3]=bytes(c); al[n]=a
    return bytes(rgb),bytes(al)
RGB,ALPHA=tables()
AVOID={2,7,11,12,13,18,19,20,21,41,45,49,50,88,250,253,254}       # free, but left alone (some are the program's own named colours)
_n=np.array([i for i in range(256) if i not in AVOID]); _a=np.array([ALPHA[i]/15 for i in _n]); _c=np.array([[RGB[3*i+k] for k in range(3)] for i in _n],float)
tint=lambda c:np.stack([c[...,0]-c[...,1],c[...,1]-c[...,2]],-1)*2        # a wrong tint is seen sooner than a wrong brightness: grey stays grey
_p=np.concatenate([_c*_a[:,None],_a[:,None]*255*1.2,tint(_c*_a[:,None])],1); _seen={}
def numbers(im):
    """the picture as colour numbers, nearest colour with see-through taken into account"""
    d=np.ascontiguousarray(np.asarray(im.convert('RGBA'))).view('<u4').reshape(-1); u,inv=np.unique(d,return_inverse=True); out=np.zeros(len(u),np.uint8)
    for i,q in enumerate(u):
        q=int(q); k=q&255,q>>8&255,q>>16&255,q>>24
        if k not in _seen:
            a=k[3]/255; q=np.array(k[:3])*a; v=np.array([*q,a*255*1.2,*tint(q)]); _seen[k]=0 if k[3]<9 else int(_n[np.argmin(((_p-v)**2).sum(1))])
        out[i]=_seen[k]
    return out[inv.reshape(-1)].reshape(im.height,im.width)
def pack(px,wd,ht):
    """the only way of packing that the camera's chip reads (seen on the real camera on 2026-12-30): pairs of count - 1 (0..127) and colour, and no
    run goes on into the next line.  All 1,380 original pictures packed like this give GoPro's bytes again"""
    out=bytearray()
    for y in range(0,wd*ht,wd):
        i=y
        while i<y+wd:
            j=i+1
            while j<y+wd and j-i<128 and px[j]==px[i]: j+=1
            out+=bytes([j-i-1,px[i]]); i=j
    return struct.pack('<BBHHHII',0x81,8,wd,ht,0,0,len(out))+out
def raw(im):
    """picture as the user sees it -> packed picture for the card (turned back)"""
    n=np.rot90(numbers(im),-1); return pack(n.tobytes(),n.shape[1],n.shape[0])
def size_for(t,size,weight,room):
    """the largest size up to `size` with which the words fit into `room` points"""
    while letters.width(t,size,weight)>room and size>9: size-=1
    return size
class Pic:
    """a picture in the user's view, drawn with coordinates of the real screen"""
    def __init__(self,w,h,ground=None):
        self.w,self.h=w,h; self.im=Image.new('RGBA',(w*S,h*S),(ground+(255,)) if ground else (0,0,0,0)); self.g=ImageDraw.Draw(self.im); self.words=[]
    def _s(self,v): return [round(x*S) for x in v]
    def card(self,x,y,w,h,r,fill,line=None,width=0):
        c=lambda v:v if len(v)==4 else tuple(v)+(255,)
        x0,y0,x1,y1=self._s((x,y,x+w,y+h)); self.g.rounded_rectangle((x0,y0,x1-1,y1-1),r*S,c(fill) if fill else None,c(line) if line else None,round(width*S)); return self
    def text(self,x,y,t,size,weight=500,fill=WHITE,anchor='lm',fit=None):
        if fit: size=size_for(t,size,weight,fit)
        self.words.append((x,y,t,size,weight,anchor[0],fill)); return self
    def line(self,pts,width,fill=WHITE,closed=False):
        p=[tuple(self._s(q)) for q in pts]; q=p+[p[0]] if closed else p; f=tuple(fill)+(255,); r=width*S/2
        self.g.line(q,fill=f,width=round(width*S),joint='curve')
        for x,y in p: self.g.ellipse((x-r,y-r,x+r,y+r),fill=f)
        return self
    def poly(self,pts,fill=WHITE): self.g.polygon([tuple(self._s(q)) for q in pts],fill=tuple(fill)+(255,)); return self
    def dot(self,x,y,r,fill=WHITE,line=None,width=0):
        self.g.ellipse(self._s((x-r,y-r,x+r,y+r)),fill=tuple(fill)+(255,) if fill else None,outline=tuple(line)+(255,) if line else None,width=round(width*S)); return self
    def arc(self,x,y,r,a,b,width,fill=WHITE): self.g.arc(self._s((x-r,y-r,x+r,y+r)),a,b,tuple(fill)+(255,),round(width*S)); return self
    def done(self):
        im=self.im.convert('RGBa').resize((self.w,self.h),Image.BOX).convert('RGBA')
        for x,y,t,size,weight,anchor,fill in self.words:
            q=Image.new('RGBA',im.size,tuple(fill)+(0,)); q.putalpha(Image.fromarray((letters.ink(self.w,self.h,x,y,t,size,weight,anchor)*255).round().astype(np.uint8))); im=Image.alpha_composite(im,q)
        return im
# ---- signs, drawn around the middle x,y with a size of about 2r
def video(p,x,y,r,c=WHITE): p.card(x-r,y-.62*r,1.35*r,1.24*r,.28*r,c); p.poly([(x+.45*r,y-.1*r),(x+r,y-.5*r),(x+r,y+.5*r),(x+.45*r,y+.1*r)],c)
def photo(p,x,y,r,c=WHITE,hole=CARD):
    p.card(x-r,y-.55*r,2*r,1.3*r,.28*r,c); p.poly([(x-.45*r,y-.5*r),(x-.28*r,y-.8*r),(x+.28*r,y-.8*r),(x+.45*r,y-.5*r)],c); p.dot(x,y+.1*r,.42*r,hole); p.dot(x,y+.1*r,.24*r,c)
def burst(p,x,y,r,c=WHITE,hole=CARD):
    for k in (2,1,0): p.card(x-r+.32*r*k,y-.2*r-.3*r*(k-.5)-.1*r,1.36*r,1.05*r,.2*r,hole,c,.17*r)
def lapse(p,x,y,r,c=WHITE): p.arc(x,y,.86*r,-60,240,.2*r,c); p.line([(x,y-.42*r),(x,y),(x+.32*r,y+.2*r)],.18*r,c); p.poly([(x-.72*r,y-1.0*r),(x-.12*r,y-.8*r),(x-.62*r,y-.38*r)],c)
def play(p,x,y,r,c=WHITE): p.poly([(x-.5*r,y-.75*r),(x+.8*r,y),(x-.5*r,y+.75*r)],c); p.line([(x-.5*r,y-.75*r),(x+.8*r,y),(x-.5*r,y+.75*r)],.2*r,c,True)
def gear(p,x,y,r,c=WHITE,hole=CARD):
    for k in range(8):
        a=k*math.pi/4; u=(math.cos(a),math.sin(a)); v=(-u[1],u[0]); q=lambda d,s:(x+u[0]*d*r+v[0]*s*r,y+u[1]*d*r+v[1]*s*r)
        p.poly([q(.6,-.24),q(.98,-.16),q(.98,.16),q(.6,.24)],c)
    p.dot(x,y,.72*r,c); p.dot(x,y,.32*r,hole)
def cross(p,x,y,r,c=WHITE,w=None): p.line([(x-.6*r,y-.6*r),(x+.6*r,y+.6*r)],w or .24*r,c); p.line([(x+.6*r,y-.6*r),(x-.6*r,y+.6*r)],w or .24*r,c)
def arrow(p,x,y,r,way,c=WHITE,w=2.4):
    q={'up':[(-1,.5),(0,-.5),(1,.5)],'down':[(-1,-.5),(0,.5),(1,-.5)],'right':[(-.5,-1),(.5,0),(-.5,1)],'left':[(.5,-1),(-.5,0),(.5,1)]}[way]; p.line([(x+a*r,y+b*r) for a,b in q],w,c)
def tick(p,x,y,r,c=WHITE,w=2.6): p.line([(x-.8*r,y),(x-.2*r,y+.6*r),(x+.85*r,y-.6*r)],w,c)
def battery(p,x,y,level,c=WHITE):
    """20x11 battery with its left top at x,y; level 0..1"""
    p.card(x,y,20,11,3,None,c,2); p.card(x+21,y+4,2,3,0,c)          # whole points: half see-through ones look light on a black bar
    if level>0: p.card(x+3,y+3,max(3,round(14*level)),5,0,c)
