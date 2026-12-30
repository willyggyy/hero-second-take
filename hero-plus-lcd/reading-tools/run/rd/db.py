# the whole program as a list of functions: start, kind (T Thumb / A ARM), size, callers, callees, texts, constants
import numpy as np,pickle,bisect,collections,os,re
HERE=os.path.dirname(os.path.abspath(__file__)); B=0xC0100000
new=open(os.path.join(HERE,'..','lcd','sec_0054000_c0100000.bin'),'rb').read()
CODE_END=0xC0552C00
def build():
    N=(CODE_END-B)//2; a=np.frombuffer(new[:N*2],'<u2').astype(np.int64); pc=B+np.arange(N)*2
    q=np.frombuffer(new[:N//2*4],'<u4').astype(np.int64); pq=B+np.arange(len(q))*4
    calls=[]  # source, target, kind of source, kind of target
    i=np.where((a[:-1]>>11==30)&(a[1:]>>11>=29)&(a[1:]>>11!=30))[0]
    hi=a[i]&2047; hi=np.where(hi>=1024,hi-2048,hi); lo=a[i+1]&2047; t=pc[i]+4+(hi<<12)+(lo<<1); x=a[i+1]>>11==29
    ok=(t>=B)&(t<CODE_END)&~(x&(lo&1==1)); t=np.where(x,t&~3,t)
    for s,d,k in zip(pc[i][ok].tolist(),t[ok].tolist(),x[ok].tolist()): calls.append((s,d,'T','A' if k else 'T'))
    o=q&0xffffff; o=np.where(o>=1<<23,o-(1<<24),o); t=pq+8+o*4
    m=(q>>24==0xeb)&(t>=B)&(t<CODE_END)
    for s,d in zip(pq[m].tolist(),t[m].tolist()): calls.append((s,d,'A','A'))
    m=(q>>25==0x7d)&(t>=B)&(t<CODE_END)
    for s,d,v in zip(pq[m].tolist(),t[m].tolist(),(q>>24&1)[m].tolist()): calls.append((s,d+2*v,'A','T'))
    # votes for kind of code by region: a real call comes from code of its own kind; use prologues to judge
    push=set((pc[(a>>9==0x5a)&(a&0x100==0x100)]).tolist()); armpush=set(pq[(q>>16==0xe92d)&(q&0x4000!=0)].tolist())
    tgt=collections.Counter(); 
    for s,d,k,l in calls: tgt[d,l]+=1
    # pointers to functions in data and in literal pools
    qa=np.frombuffer(new[:len(new)&~3],'<u4').astype(np.int64); m=(qa>=B)&(qa<CODE_END); ptr=collections.defaultdict(list)
    for s,v in zip((B+np.where(m)[0]*4).tolist(),qa[m].tolist()): ptr[v].append(s)
    F={}
    for (d,l),n in tgt.items():
        good=(d in push or d+2 in push or d+4 in push) if l=='T' else (d in armpush or d+4 in armpush or d+8 in armpush)
        if n>=2 or good: F[d]=l if d not in F or good else F[d]
    for v,ss in ptr.items():
        if v&1 and (v-1 in push or v+1 in push or v+3 in push): F.setdefault(v-1,'T')
        elif not v&3 and v in armpush: F.setdefault(v,'A')
    S=sorted(F); return S,F,calls,dict(ptr)
f=os.path.join(HERE,'db.pkl')
if not os.path.exists(f): pickle.dump(build(),open(f,'wb'))
S,F,calls,ptr=pickle.load(open(f,'rb'))
def at(a): i=bisect.bisect_right(S,a)-1; return S[i] if i>=0 else None
def h(a): return int.from_bytes(new[a-B:a-B+2],'little')
def w(a): return int.from_bytes(new[a-B:a-B+4],'little')
def text(v):
    if not(B<=v<B+len(new)): return None
    t=new[v-B:v-B+300].split(b'\0')[0]
    return t.decode() if len(t)>3 and all(c in(9,10,13) or 32<=c<127 for c in t) else None
