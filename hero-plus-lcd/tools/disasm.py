import sys,struct,re
from pathlib import Path
new=(Path(__file__).resolve().parents[2]/'firmware-stock'/'hero-plus-lcd'/'unpacked'/'main.bin').read_bytes(); B=0xC0100000
H=memoryview(new[:len(new)//4*4]).cast('H')
def h(a): return H[(a-B)//2]
def w(a): return struct.unpack_from('<I',new,a-B)[0]
def st(v):
    if B<=v<B+len(new)-4:
        s=new[v-B:v-B+70].split(b'\0')[0]
        if len(s)>1 and all(31<c<127 or c in(9,10) for c in s): return repr(s.decode())
    return ''
C='eq ne cs cc mi pl vs vc hi ls ge lt gt le'.split()
NM={}
def nm(a): return '%x%s'%(a,' <'+NM[a]+'>' if a in NM else '')
def bl(a):
    x,y=h(a),h(a+2)
    if x>>11==30 and y>>11 in(31,29):
        o=x&0x7ff; o-=0x800 if o&0x400 else 0; t=a+4+(o<<12)+((y&0x7ff)<<1); return (t&~3,'blx') if y>>11==29 else (t,'bl')
def one(a):
    x=h(a); q=bl(a)
    if q: return 4,'%s %s'%(q[1],nm(q[0]))
    op=x>>12; d=x&7; m=x>>3&7; i=x>>6&31
    if x>>11==3: return 2,'%s r%d,r%d,%s'%('sub' if x>>9&1 else 'add',d,m,('#%d' if x>>10&1 else 'r%d')%(x>>6&7))
    if op<2: return 2,'mov r%d,r%d'%(d,m) if x>>6==0 else '%s r%d,r%d,#%d'%(('lsl','lsr','asr')[x>>11],d,m,i or 32)
    if op<4: return 2,'%s r%d,#%d'%(('mov','cmp','add','sub')[x>>11&3],x>>8&7,x&255)
    if x>>10==16: return 2,'%s r%d,r%d'%('and eor lsl lsr asr adc sbc ror tst neg cmp cmn orr mul bic mvn'.split()[x>>6&15],d,m)
    if x>>10==17:
        o=x>>8&3; r=x>>3&15
        return 2,('blx r%d' if x&128 else 'bx r%d')%r if o==3 else '%s r%d,r%d'%(('add','cmp','mov')[o],d|x>>4&8,r)
    if x>>11==9: v=w((a+4&~3)+(x&255)*4); return 2,'ldr r%d,=%x %s'%(x>>8&7,v,st(v) or ('<'+NM[v&~1]+'>' if v&~1 in NM else ''))
    if op==5: return 2,'%s r%d,[r%d,r%d]'%('str strh strb ldsb ldr ldrh ldrb ldsh'.split()[x>>9&7],d,m,x>>6&7)
    if op in(6,7,8): k=4 if op==6 else 1 if op==7 else 2; return 2,'%s%s r%d,[r%d,#%d]'%('ldr' if x>>11&1 else 'str',{4:'',1:'b',2:'h'}[k],d,m,i*k)
    if op==9: return 2,'%s r%d,[sp,#%d]'%('ldr' if x>>11&1 else 'str',x>>8&7,(x&255)*4)
    if op==10:
        if x>>11&1: return 2,'add r%d,sp,#%d'%(x>>8&7,(x&255)*4)
        v=(a+4&~3)+(x&255)*4; return 2,'adr r%d,=%x %s'%(x>>8&7,v,st(v))
    if op==11:
        k=x>>8&15; l=','.join('r%d'%j for j in range(8) if x>>j&1)
        if k==0: return 2,'%s sp,#%d'%('sub' if x&128 else 'add',(x&127)*4)
        if k==2: return 2,'%s r%d,r%d'%(('sxth','sxtb','uxth','uxtb')[x>>6&3],d,m)
        if k in(4,5): return 2,'push {%s%s}'%(l,',lr' if x&256 else '')
        if k in(12,13): return 2,'pop {%s%s}'%(l,',pc' if x&256 else '')
        return 2,'%04x'%x
    if op==12: return 2,'%s r%d!,{%s}'%('ldm' if x>>11&1 else 'stm',x>>8&7,','.join('r%d'%j for j in range(8) if x>>j&1))
    if op==13 and x>>8&15<14: o=x&255; o-=256 if o>127 else 0; return 2,'b%s %x'%(C[x>>8&15] if (x>>8&15)<14 else '?',a+4+o*2)
    if x>>11==28: o=x&0x7ff; o-=0x800 if o&0x400 else 0; return 2,'b %x'%(a+4+o*2)
    return 2,'%04x'%x
def dis(a,e):
    while a<e: n,s=one(a); print('%x  %s'%(a,s)); a+=n
def head(a):
    a&=~1
    while not(h(a)>>9==0x5a and h(a)&256): a-=2
    return a
def lit(v):
    r=[]; pv=struct.pack('<I',v); i=-1
    while (i:=new.find(pv,i+1))>=0:
        if i%4==0:
            L=B+i; r+=[a for a in range(max(B,L-1026),L,2) if h(a)>>11==9 and (a+4&~3)+(h(a)&255)*4==L] or [L]
    return r
def callers(ts):
    r={t:[] for t in ts}
    for a in range(B,B+0x450000,2):
        if h(a)>>11==30:
            q=bl(a)
            if q and q[0] in r: r[q[0]].append(a)
    return r
def text(s,full=False):
    p=new.find(s)
    if p<0: return None
    while not full and new[p-1]: p-=1
    return B+p
# names: GoPro's functions give their own name to the log function; take the name from the first such text in each function
for x in re.finditer(rb'(?<=\0)((?:ccl|app|rec|lwccl|boss|gp|still|pb|menu)_[a-z0-9_]{4,60})\0',new):
    a=B+x.start(1)
    for u in lit(a):
        if u<B+0x450000 and new[u-B:u-B+4]!=struct.pack('<I',a): NM.setdefault(head(u),x.group(1).decode())
