# one pass over the program: who calls what (Thumb bl/blx, ARM bl/blx) and where each word stands
import struct,pickle,collections,os
from disasm import new,B,head,one,h,w,NM
import numpy as np
from pathlib import Path
HERE=Path(__file__).resolve().parent
f=str(HERE.parents[1]/'firmware-stock'/'hero-plus-lcd'/'unpacked'/'index.pkl')
if not os.path.exists(f):
    a=np.frombuffer(new[:len(new)&~1],'<u2').astype(np.int64); C=collections.defaultdict(list)
    i=np.where((a[:-1]>>11==30)&((a[1:]>>11==31)|(a[1:]>>11==29)))[0]; i=i[i<0x450000//2]
    hi=a[i]&2047; hi=np.where(hi>=1024,hi-2048,hi); lo=a[i+1]&2047; pc=B+i*2+4; t=pc+(hi<<12)+(lo<<1); x=a[i+1]>>11==29; t=np.where(x,t&~3,t)
    for s,d in zip((B+i*2).tolist(),t.tolist()): C[d].append(s)
    q=np.frombuffer(new[:len(new)&~3],'<u4').astype(np.int64); n=np.arange(len(q)); 
    m=((q>>24==0xeb)|(q>>25==0x7d))&(n<0x450000//4); o=q&0xffffff; o=np.where(o>=1<<23,o-(1<<24),o); t=B+n*4+8+o*4
    for s,d,v in zip((B+n[m]*4).tolist(),t[m].tolist(),(q>>24)[m].tolist()): C[d+(1+2*(v&1) if v>>1==0x7d else 0)].append(s)
    W=collections.defaultdict(list)
    lo_,hi_=B,B+len(new)+0x800000
    k=np.where(((q>=lo_)&(q<hi_))|(q>>16==0xb500)|(q>>16==0xb501))[0]
    for s,v in zip((B+k*4).tolist(),q[k].tolist()): W[v].append(s)
    pickle.dump((dict(C),dict(W)),open(f,'wb'))
CALL,WORD=pickle.load(open(f,'rb'))
def users(fn):
    r=[]
    for s in CALL.get(fn,[])+CALL.get(fn|1,[]): r.append(('call',hex(s),hex(head(s)),NM.get(head(s))))
    for s in WORD.get(fn|1,[])+WORD.get(fn,[]):
        r.append(('ptr',hex(s)))
    return r
