from pathlib import Path
exec(open(Path(__file__).resolve().parent/'try_colour.py',encoding='utf-8').read().split('# --- 1.')[0])
import pickle
o,s=F['bitmaps.bin']; orig=r[o:o+s]
# a card file with one picture changed: 720 (the text "1080") becomes another, larger one, everything after it moves
E_=[struct.unpack_from('<II',orig,0x20+16*i) for i in range(1380)]
pics=[orig[a:a+n] for a,n in E_]
def pack(px,wd,ht):       # the camera's run length code: c<80: next byte c+1 times, else c-7f bytes as they are
    out=bytearray(); i=0
    while i<len(px):
        j=i
        while j<len(px) and j-i<128 and px[j]==px[i]: j+=1
        if j-i>2: out+=bytes([j-i-1,px[i]]); i=j; continue
        k=i
        while k<len(px) and k-i<128 and not(k+2<len(px) and px[k]==px[k+1]==px[k+2]): k+=1
        out+=bytes([k-i+0x7f])+px[i:k]; i=k
    return struct.pack('<BBHHHII',0x81,8,wd,ht,0,0,len(out))+out
print('header of a picture',pics[720][:16].hex(),len(pics[720]),struct.unpack_from('<BBHHHII',pics[720]))
import random; random.seed(1)
wd,ht=struct.unpack_from('<HH',pics[720],2); newpic=pack(bytes(random.choice(b'\x00\x5e') for _ in range(wd*ht)),wd,ht)
P2=list(pics); P2[720]=newpic
def build(P2):
    out=bytearray(orig[:0x20+16*1380]); body=bytearray(); at=len(out)
    for i,p in enumerate(P2):
        struct.pack_into('<II',out,0x20+16*i,at+len(body),len(p)); body+=p
    return bytes(out+body)
print('start of the pictures',hex(E_[0][0]),hex(0x20+16*1380),'rebuilt unchanged file is the same',build(pics)==orig)
card={'resource/bitmaps.bin':build(P2),'resource/strings.bin':r[F['strings.bin'][0]:][:F['strings.bin'][1]]}
def menu(where,ids):
    c=cam(card)
    def alloc(c):
        d=c.r[0]; n=c.rw(d+8)+31&~31; p=c.heap[0]; c.heap[0]+=n; c.ww(d,p); c.ww(d+4,p); return 0
    c.hooks[0xc03cde1a]=alloc; c.hooks[0xc03cde88]=lambda c:0; c.hooks[0xc028e864]=lambda c:0
    def disk(c): c.ww(c.r[1],0); c.ww(c.r[1]+4,ord('Z') if c.r[0]==25 else ord('D')); return 0
    c.hooks[0xc033677c]=disk
    a=0xcf100000
    for i,v in enumerate((2|4,where,0)): c.ww(a+4*i,v)
    c.call(0xc03ce27a|1,0xb5001601,0,a,limit=3000000); o1=list(c.opened); res=[]
    for i in ids:
        c.opened.clear(); q=c.call(0xc03e513e|1,0xc0e09fb4,0,i,limit=200000); p=c.rw(q)
        got=c.mem(p+16,16)
        res.append((i,c.opened[:],got==P2[i][16:32],got==pics[i][16:32]))
    return o1,res,[x for x in c.said if 'ssert' in x]
if not hasattr(T,'rw'): T.rw=lambda s,a:int.from_bytes(s.mem(a,4),'little')
for w_ in (0x4000,0x3000): print(hex(w_),*menu(w_,(0,719,720,721,1379)),sep='\n   ')
