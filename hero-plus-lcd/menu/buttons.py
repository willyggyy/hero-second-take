"""the buttons of the touch screen: 64 bytes each.  word 0 picture (mostly the words), 1 its place, 2 place of the ground, 3 to 6 pictures of the
ground, 12 flags, 13 touch area of its own (four halfwords), 14 number, 15 list of further picture and place pairs"""
from pics import *
from elements import *
SIZE=[head(p)[2:4] for p in RAW]
inside=lambda a:0xC0550000<=a<B+len(MAIN)-64 and a%4==0
def button(a):
    w=struct.unpack_from('<16I',MAIN,a-B); p,e,g=w[:3]; st=w[3:7]
    if not(p<1380 and 0<e<=NONE and 0<g<=NONE and all(0<=x<1380 for x in st)): return None
    if g<NONE and not any(x and SIZE[x]==size(g) for x in st): return None
    if e<NONE and p and SIZE[p]!=size(e): return None
    if e==NONE and g==NONE or w[13] and not inside(w[13]) or w[15] and not inside(w[15]) or w[12]>>16: return None
    more=[]
    if w[15]:
        for i in range(12):
            q=word(w[15]+4*i)
            if not inside(q): break
            more.append((word(q),word(q+4)))
    area=struct.unpack_from('<4h',MAIN,w[13]-B) if w[13] else None
    return dict(at=a,pic=p,place=e,ground=g,states=st,alt=w[7:12],flags=w[12],area=area,id=w[14],more=more)
def tables():
    a=0xC0770000; out=[]
    while a<0xC07C9000:
        b=button(a)
        if b:
            if out and a-out[-1][-1]['at']==64: out[-1].append(b)
            else: out.append([b])
            a+=64
        else: a+=4
    return out
if __name__=='__main__':
    T=tables(); print(len(T),sum(map(len,T)))
    for t in T: print(hex(t[0]['at']),len(t),[(b['pic'],b['place'],b['ground'],b['states'][0],b['id'],len(b['more'])) for b in t][:7])
