# chooses the smoothing rule: how much shake is left for each lateness
import numpy as np, sys
from pathlib import Path
R=str(Path(__file__).resolve().parents[2]/'reading-tools'/'run')+'/'
ride=np.load(R+'ride.npy')
def walk(n,seed,fps=30,f=1.9,amp=1.0,jit=2.5):
    r=np.random.default_rng(seed); t=np.arange(n)/fps; f=f*(1+.05*np.cumsum(r.normal(0,1,n))/np.sqrt(n)); ph=2*np.pi*np.cumsum(f)/fps
    j=lambda:np.convolve(r.normal(0,jit*np.sqrt(fps/30),n),np.ones(max(3,int(fps/10)))/max(3,int(fps/10)),'same')
    a=1+.25*np.convolve(r.normal(0,1,n),np.ones(15)/15,'same')*3
    x=amp*(14*np.sin(ph/2+1)+5*np.sin(ph))*a+j(); y=amp*(16*np.sin(ph)+4*np.sin(2*ph+.5))*a+j()
    return np.diff(np.c_[x,y],axis=0)
def rest(p,fps=30):
    m=fps//2; w=np.ones(2*m+1)/(2*m+1); q=np.pad(p,((m,m),(0,0)),'edge'); s=np.c_[np.convolve(q[:,0],w,'valid'),np.convolve(q[:,1],w,'valid')]; return np.sqrt(((p-s)[m:-m]**2).sum(1).mean())
def run(d,L,rule,room=(94,53),err=.3,seed=3):
    r=np.random.default_rng(seed); n=len(d); S=np.zeros((n+L+1,2)); lim=np.array(room); st=rule['new']()
    for t in range(n):                         # picture t is known: command used from picture t+L on
        S[t+L]=np.clip(rule['step'](st,d[t]+r.normal(0,err,2),L),-lim,lim)
    return S[:n]
def leaky(leak,gain):
    def step(s,m,L): s['p']=s['p']*leak+m; return s['p']+gain*m*L
    return dict(new=lambda:{'p':np.zeros(2)},step=step)
def smoothv(leak,a,gain,b=0):
    def step(s,m,L):
        s['p']=s['p']*leak+m; v0=s['v']; s['v']=v0+a*(m-v0); s['a']+=b*((s['v']-v0)-s['a']) if b else 0
        return s['p']*leak**L+gain*(s['v']*L+s['a']*L*(L+1)/2)
    return dict(new=lambda:{'p':np.zeros(2),'v':np.zeros(2),'a':np.zeros(2)},step=step)
def left(d,L,rule,fps):
    P=np.cumsum(d,0); S=run(d,L,rule); P,S=P[fps:],S[fps:]; return rest(P-S,fps)/rest(P,fps)
if __name__=='__main__':
    sets={'ride30':(ride,30),'walk30':(walk(900,1),30),'walk30b':(walk(900,5,f=1.7,jit=1.5),30),'walk60':(walk(1800,2,60),60)}
    for name,rl in (('n9 rule',leaky(.93,.5)),('leak .96',leaky(.96,.6)),('v .7',smoothv(.96,.7,.9)),('v .7 + a',smoothv(.96,.8,.9,.5)),('no predict',leaky(.96,0))):
        print('%-12s'%name,' | '.join(k+' '+' '.join('%3.0f%%'%(100*left(d,L,rl,f)) for L in (1,2,3,4)) for k,(d,f) in sets.items()))
