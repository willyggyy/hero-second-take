# who reads or writes one byte of the settings: follow registers in straight code after each load of the settings' address
from index import *
import collections,sys
P_=0xc082f6ac; H=collections.defaultdict(set)
starts=set()
for lit_ in WORD[P_]:
    for a in range(max(B,(lit_&~1)-1024),lit_,2):
        if h(a)>>11==9 and (a+4&~3)+(h(a)&255)*4==lit_: starts.add(a)
for s in starts:
    R={h(s)>>8&7:('p',0)}; a=s+2
    for _ in range(140):
        x=h(a)
        if x>>8 in(0xbd,) or x==0x4770: break
        if x>>11==30: 
            for r in (0,1,2,3): R.pop(r,None)
            a+=4; continue
        t=x>>11; rd=x&7; rs=x>>3&7; im=x>>6&31
        if t in(13,15,17,12,14,16):     # ldr ldrb ldrh str strb strh
            sz={13:4,12:4,15:1,14:1,17:2,16:2}[t]; o=im*sz; b=R.get(rs)
            if b and b[0]=='s': H[b[1]+o].add((hex(a),'read' if t&1 else 'write',hex(head(a))))
            if t&1: R[rd]=('s',0) if b==('p',0) and t==13 and o==0 else None
        elif t==6: R[x>>8&7]=(R[x>>8&7][0],R[x>>8&7][1]+(x&255)) if R.get(x>>8&7) else None
        elif t==7: R[x>>8&7]=(R[x>>8&7][0],R[x>>8&7][1]-(x&255)) if R.get(x>>8&7) else None
        elif x>>9==14: R[rd]=(R[rs][0],R[rs][1]+(im&7)) if R.get(rs) else None
        elif x>>6==0 : R[rd]=R.get(rs)
        elif t==4: R[x>>8&7]=('c',x&255)
        elif t==9:
            v=w((a+4&~3)+(x&255)*4); R[x>>8&7]=('p',0) if v==P_ else ('c',v)
        elif x>>9==12:
            p,q=R.get(rs),R.get(im&7); R[rd]=('s',p[1]+q[1]) if p and q and {p[0],q[0]}=={'s','c'} else None
        elif t==0 and R.get(rs) and R[rs][0]=='c': R[rd]=('c',R[rs][1]<<im)
        elif x>>8==0x46:
            d=(x&7)|(x>>4&8); s2=x>>3&15
            if d==15: break
            R[d]=R.get(s2)
        elif t in(0,1,2,3) or x>>10==16: R[rd]=None
        elif x>>11==28: break
        a+=2
for off in map(int,sys.argv[1:]):
    f=collections.defaultdict(set)
    for a,k,fn_ in H.get(off,()): f[fn_].add((k,a))
    print(off,{(NM.get(int(k,16)) or k):sorted(v)[:3] for k,v in f.items()})
