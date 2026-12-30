import struct,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
from emulator import *
from index import *
img=image(); r=open(HERE.parents[1]/'firmware-stock'/'hero-plus-lcd'/'unpacked'/'rom.bin','rb').read(); F=json.load(open(HERE.parents[1]/'firmware-stock'/'hero-plus-lcd'/'unpacked'/'romfiles.json'))
def cam(card):
    c=T(img); c.opened=[]; c.fp={}; c.heap=[0xc4000000]; c.said=[]
    def fopen(c):
        n=c.cstr(c.r[0]); c.opened.append(n); d,f=n[0].lower(),n[3:].replace('\\','/')
        data=None
        if d=='z' and f in F: o,s=F[f]; data=r[o:o+s]
        if d=='d': data=card.get(f.lower())
        if data is None: return 0
        k=0x1000+len(c.fp); c.fp[k]=[data,0]; return k
    def fread(c):
        p,s,n,k=c.r[0],c.r[1],c.r[2],c.r[3]; f=c.fp[k]; d=f[0][f[1]:f[1]+s*n]; f[1]+=len(d)
        for i in range(0,len(d)-3,4): c.ww(p+i,int.from_bytes(d[i:i+4],'little'))
        for i in range(len(d)&~3,len(d)): c.wb(p+i,d[i])
        return len(d)//s if s!=1 else len(d)
    def fseek(c):
        k=c.r[0]; c.fp[k][1]=c.r[2]; return 0
    c.hooks[0xc0299658]=fopen; c.hooks[0xc0299aa0]=fread; c.hooks[0xc0299808]=lambda c:0; c.hooks[0xc029a562]=fseek
    c.hooks[0xc028d24c]=lambda c:(c.said.append(c.cstr(c.r[0])),0)[1]
    return c
# --- 1. colour, films
card={'h3b/t%d'%i:bytes([i+1])*0x4480 for i in range(5)}
def colour(patch):
    c=cam(card)
    def disk(c): c.ww(c.r[1],0); c.ww(c.r[1]+4,ord('Z')); return 0
    c.hooks[0xc033677c]=disk
    def spr(c):
        t=c.cstr(c.r[1]).replace('%c',chr(c.r[2])).replace('%s',c.cstr(c.r[3]))
        for i,b in enumerate(t.encode()+b'\0'): c.wb(c.r[0]+i,b)
        return len(t)
    c.hooks[0xc0298ebc]=spr
    c.hooks[0xc0375fb0]=lambda c:([c.wb(c.r[1]+i,b) for i,b in enumerate(c.cstr(c.r[0]).encode()+b'\0')],0)[1]
    c.ww(0xc05c4b08,99); c.ww(0xc05c4b0c,99)
    if patch:
        names=0xc05b0fdf    # room of names not used otherwise in this test
        for i in range(5):
            for k,b in enumerate(b'h3b\\t%d\0'%i): c.wb(names+8*i+k,b)
            c.ww(0xc0573580+4*i,names+8*i)
        c.wh(0xc01b2fa4,0x2264) if hasattr(c,'wh') else (c.wb(0xc01b2fa4,0x64),c.wb(0xc01b2fa5,0x22))
    ret=c.call(0xc01b2f4e|1,0,0,limit=300000)
    return ret,c.opened,[c.mem(0xc0a6ec80+0x4480*i,2).hex() for i in range(5)],c.said[-2:]
print('colour, as sold :',colour(0)); print('colour, changed :',colour(1))
