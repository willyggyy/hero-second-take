from db import *
f2=os.path.join(HERE,'refs.pkl')
def make():
    N=(CODE_END-B)//2; a=np.frombuffer(new[:N*2],'<u2').astype(np.int64); pc=B+np.arange(N)*2; st=np.array(S); kind=np.array([F[s]=='T' for s in S])
    own=np.searchsorted(st,pc,'right')-1; T_=kind[np.clip(own,0,None)]&(own>=0)
    C=collections.defaultdict(list); X=collections.defaultdict(list)
    i=np.where((a>>11==9)&T_)[0]; q=((pc[i]+4)&~3)+(a[i]&255)*4; i=i[q<B+len(new)-4]; q=q[q<B+len(new)-4]
    words=np.frombuffer(new[:len(new)&~3],'<u4').astype(np.int64)
    for s,o,v in zip(pc[i].tolist(),own[i].tolist(),words[(q-B)//4].tolist()): C[S[o]].append((s,v))
    i=np.where((a>>11==20)&T_)[0]; q=((pc[i]+4)&~3)+(a[i]&255)*4
    for s,o,v in zip(pc[i].tolist(),own[i].tolist(),q.tolist()):
        if text(v): X[S[o]].append((s,v))
    n=np.arange(N//2); aw=B+n*4; ow=np.searchsorted(st,aw,'right')-1; A_=~kind[np.clip(ow,0,None)]&(ow>=0); qw=words[:N//2]
    m=np.where(A_&((qw>>16&0x0f7f)==0x051f))[0]; im=qw[m]&4095; im=np.where(qw[m]>>23&1,im,-im); q=aw[m]+8+im; ok=(q&3==0)&(q>=B)&(q<B+len(new)-4)
    for s,o,v in zip(aw[m][ok].tolist(),ow[m][ok].tolist(),words[(q[ok]-B)//4].tolist()): C[S[o]].append((s,v))
    for op,sg in ((0x028f,1),(0x024f,-1)):
        m=np.where(A_&((qw>>16&0x0fff)==op))[0]
        for s,o,v in zip(aw[m].tolist(),ow[m].tolist(),qw[m].tolist()):
            r=v>>7&30; im=((v&255)>>r|(v&255)<<(32-r))&0xffffffff if r else v&255; t=s+8+sg*im
            if text(t): X[S[o]].append((s,t))
    for f_,l in C.items():
        for s,v in l:
            if text(v): X[f_].append((s,v))
    CE=collections.defaultdict(list); CR=collections.defaultdict(list)
    for s,d,k,l in calls:
        o=at(s)
        if o is not None and F[o]==k and F.get(d)==l: CE[o].append((s,d)); CR[d].append(s)
    return dict(C),{k:sorted(v) for k,v in X.items()},dict(CE),dict(CR)
if not os.path.exists(f2): pickle.dump(make(),open(f2,'wb'))
C,X,CE,CR=pickle.load(open(f2,'rb'))
def texts(f): return [text(v) for s,v in X.get(f,[])]
