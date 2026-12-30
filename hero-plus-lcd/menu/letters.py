"""letters for a screen of 320 x 240 points.  A sign is drawn 16 times as large; then the lines between the points are moved by less than a
point, column by column and row by row, so that the strokes fall on whole points instead of between two of them (that is what looks blurred).
The best places are found exactly (dynamic programming): few half filled points, against little stretching and little moving.
Letters: Noto Sans TC (SIL Open Font License 1.1)"""
import functools
import numpy as np
from PIL import Image,ImageDraw,ImageFont
FONT='C:/Windows/Fonts/NotoSansTC-VF.ttf'; K=16
SHIFT=np.arange(-10,11,2); STRETCH,MOVE=25,1.5      # how far a line may move (in 1/16 points); price of stretching and of moving
@functools.lru_cache(None)
def big(size,weight):
    f=ImageFont.truetype(FONT,size*K,layout_engine=ImageFont.Layout.BASIC); f.set_variation_by_axes([weight]); return f
def settle(a,fine,fixed={}):
    """a: ink 0..1, K times as fine, columns along the second side; fine: rows for one point -> ink of the points.  fixed: line -> its place in 1/K points"""
    n=a.shape[1]//K; c=np.concatenate([np.zeros((a.shape[0],1)),np.cumsum(a,1)],1); m=len(SHIFT); top=a.shape[1]
    at=[np.clip([fixed[i]]*m if i in fixed else i*K+SHIFT,0,top) for i in range(n+1)]; cost=MOVE*(SHIFT/K)**2; back=[]; ink=a.any(0)
    for i in range(n):
        p,q=at[i],at[i+1]; wide=np.maximum(q[None]-p[:,None],1); v=(c[:,q][:,None]-c[:,p][:,:,None])/wide; grey=np.abs(v*(1-v)).sum(0)/fine
        full=1. if ink[i*K:(i+1)*K].any() else .3
        t=cost[:,None]+grey+full*STRETCH*(wide/K-1)**2+MOVE*((q-(i+1)*K)/K)[None]**2+np.where(q[None]-p[:,None]<K//3,1e6,0); back.append(t.argmin(0)); cost=t.min(0)
    j=int(cost.argmin()); e=[int(at[n][j])]
    for i in range(n-1,-1,-1): j=int(back[i][j]); e.append(int(at[i][j]))
    e=np.array(e[::-1]); return (c[:,e[1:]]-c[:,e[:-1]])/np.maximum(np.diff(e),1)
@functools.lru_cache(None)
def tall(size,weight,ch):
    b=big(size,weight).getbbox(ch,anchor='ls'); return -b[1]
@functools.lru_cache(None)
def sign(ch,size,weight,part=0):
    """ink of the points, how far its left and top edge are from the pen and the base line.  part: the pen stands so many quarters of a point further right"""
    f=big(size,weight); b=f.getbbox(ch,anchor='ls')
    if b[2]<=b[0] or b[3]<=b[1]: return None,0,0
    off=part*K//4; x0=(b[0]+off)//K-2; y0=b[1]//K-2; w=-(-(b[2]+off)//K)+2-x0; h=-(-b[3]//K)+2-y0
    im=Image.new('L',(w*K,h*K)); ImageDraw.Draw(im).text((off-x0*K,-y0*K),ch,255,font=f,anchor='ls'); a=(np.asarray(im)>127).astype(float); fixed={}
    if ch.isascii() and ch.isalnum():        # letters and figures: same foot and same height for all
        like=tall(size,weight,'x') if ch in 'acegmnopqrsuvwxyz' else tall(size,weight,'H'); up=round(like/K); fixed[-y0-up]=b[1]-y0*K; fixed[-y0]=(b[3] if b[3]<.09*size*K else 0)-y0*K
    r=settle(a,K); return np.clip(settle(r.T,1,fixed).T,0,1),x0,y0
def steps(t,size,weight):
    """where the pen stands before each sign, and at the end"""
    f=big(size,weight); x=0.; o=[]
    for ch in t:
        if not ch.isascii(): x=float(np.ceil(x-.3))
        o.append(x); x+=f.getlength(ch)/K
    return o,x
def width(t,size,weight): return steps(t,size,weight)[1]
def middle(size,weight):
    """from the base line to the middle of a figure, whole points"""
    return round(tall(size,weight,'H')/K)/2
def ink(w,h,x,y,t,size,weight,anchor='l'):
    """x: left, middle or right end; y: middle of the line -> ink of w x h points"""
    o,wide=steps(t,size,weight); x=x-{'l':0,'m':wide/2,'r':wide}[anchor]; x=round(x) if not t[:1].isascii() or anchor!='l' else x; base=int(np.floor(y+middle(size,weight)+.5)); im=np.zeros((h,w))
    for ch,p in zip(t,o):
        q=round((x+p)*4); s,l,u=sign(ch,size,weight,q%4)
        if s is None: continue
        l+=q//4; u+=base; a,b,c,d=max(l,0),max(u,0),min(l+s.shape[1],w),min(u+s.shape[0],h)
        if c>a and d>b: im[b:d,a:c]=np.maximum(im[b:d,a:c],s[b-u:d-u,a-l:c-l])
    return im
