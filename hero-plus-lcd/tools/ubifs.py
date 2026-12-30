"""Lists and unpacks a UBIFS image: python ubifs.py image outdir [regex of paths to write]"""
import sys,struct,re,zlib,stat
from pathlib import Path
d=open(sys.argv[1],'rb').read(); out=Path(sys.argv[2]); want=re.compile(sys.argv[3]) if len(sys.argv)>3 else None
def lzo(s,n):
    o=bytearray(); i=0; L=len(s)
    def run(t):
        nonlocal i
        while s[i]==0: t+=255; i+=1
        t+=s[i]; i+=1; return t
    def copy(dist,k):
        p=len(o)-dist
        if p<0: raise ValueError
        for _ in range(k): o.append(o[p]); p+=1
    st=0
    if s[0]>17:
        t=s[0]-17; i=1; o.extend(s[i:i+t]); i+=t; st=t if t<4 else 4
    while True:
        t=s[i]; i+=1
        if t<16:
            if st==0:
                k=(run(15) if t==0 else t)+3; o.extend(s[i:i+k]); i+=k; st=4; continue
            if st==4: dist=(t>>2)+(s[i]<<2)+0x801; i+=1; copy(dist,3)
            else: dist=(t>>2)+(s[i]<<2)+1; i+=1; copy(dist,2)
            st=t&3
        elif t>=64: dist=((t>>2)&7)+(s[i]<<3)+1; i+=1; copy(dist,(t>>5)+1); st=t&3
        elif t>=32:
            k=(run(31) if t&31==0 else t&31)+2; e=s[i]|s[i+1]<<8; i+=2; copy((e>>2)+1,k); st=e&3
        else:
            k=(run(7) if t&7==0 else t&7)+2; e=s[i]|s[i+1]<<8; i+=2; dist=((t&8)<<11)+(e>>2)
            if dist==0: break
            copy(dist+0x4000,k); st=e&3
        if st: o.extend(s[i:i+st]); i+=st
    return bytes(o)
ino,data,dent={}, {}, {}
p=-1
while (p:=d.find(b'\x31\x18\x10\x06',p+1))>=0:
    crc,sq,n,typ=struct.unpack_from('<IQIB',d,p+4)
    if n<24 or n>8192 or p+n>len(d) or (zlib.crc32(d[p+8:p+n])^0xffffffff)!=crc: continue
    b=d[p+24:p+n]
    if typ==0:
        k=struct.unpack_from('<I',b)[0]; size=struct.unpack_from('<Q',b,24)[0]; mode=struct.unpack_from('<I',b,80)[0]; dl=struct.unpack_from('<I',b,88)[0]
        if k not in ino or ino[k][0]<sq: ino[k]=(sq,size,mode,b[136:136+dl])
    elif typ==1:
        k,bl=struct.unpack_from('<II',b); bl&=0x1fffffff; sz,c=struct.unpack_from('<IH',b,16)
        if (k,bl) not in data or data[k,bl][0]<sq: data[k,bl]=(sq,sz,c,b[24:])
    elif typ==2:
        par=struct.unpack_from('<I',b)[0]; i=struct.unpack_from('<Q',b,16)[0]; nl=struct.unpack_from('<H',b,26)[0]; nm=b[32:32+nl].decode('latin1')
        if (par,nm) not in dent or dent[par,nm][0]<sq: dent[par,nm]=(sq,i)
print('inodes',len(ino),'data',len(data),'names',len(dent))
kids={}
for (par,nm),(sq,i) in dent.items():
    if i: kids.setdefault(par,[]).append((nm,i))
files=[]
def walk(i,path,depth=0):
    for nm,k in sorted(kids.get(i,())):
        q=path+'/'+nm; m=ino.get(k,(0,0,0,b''))
        files.append((q,k,m[1],m[2],m[3]))
        if stat.S_ISDIR(m[2]) and depth<20: walk(k,q,depth+1)
walk(1,'')
def read(k,size):
    r=bytearray(size)
    for bl in range((size+4095)//4096):
        x=data.get((k,bl))
        if not x: continue
        v=x[3] if x[2]==0 else lzo(x[3],x[1]) if x[2]==1 else zlib.decompress(x[3],-15)
        r[bl*4096:bl*4096+len(v)]=v
    return bytes(r[:size])
out.mkdir(parents=True,exist_ok=True)
with open(out/'_list.txt','w',encoding='utf-8') as f:
    for q,k,size,mode,extra in files: f.write('%s %d %s%s\n'%(stat.filemode(mode),size,q,' -> '+extra.decode('latin1') if stat.S_ISLNK(mode) else ''))
bad=0
for q,k,size,mode,extra in files:
    if stat.S_ISREG(mode) and want and want.search(q):
        try: b=read(k,size)
        except Exception as e: bad+=1; print('failed',q,repr(e)); continue
        t=out/re.sub(r'[<>:"|?*]','_',q.lstrip('/')); t.parent.mkdir(parents=True,exist_ok=True); t.write_bytes(b)
print('files',len(files),'failed',bad)
