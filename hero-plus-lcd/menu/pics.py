"""the 1,380 pictures of the touch screen: read, unpack, pack"""
import json,struct
from pathlib import Path
HERE=Path(__file__).resolve().parent; UN=HERE.parents[1]/'firmware-stock'/'hero-plus-lcd'/'unpacked'
F=json.load(open(UN/'romfiles.json'))
def romfile(n):
    o,s=F[n]
    with open(UN/'rom.bin','rb') as f: f.seek(o); return f.read(s)
ORIG=romfile('bitmaps.bin'); COUNT=1380; TOP=0x20+16*COUNT
INDEX=[struct.unpack_from('<IIII',ORIG,0x20+16*i) for i in range(COUNT)]
RAW=[ORIG[a:a+n] for a,n,_,_ in INDEX]
def head(p): return struct.unpack_from('<BBHHHII',p)
def unpack(p):
    """width, height, colour numbers as stored (turned).  As strict as the camera's chip: only pairs of count - 1 (below 80) and colour, each line for itself"""
    kind,bits,w,h,x,y,n=head(p); d=p[16:16+n]; out=bytearray()
    if (kind,bits,n%2)!=(0x81,8,0) or len(p)!=16+n: raise ValueError('not a picture for this camera')
    for i in range(0,n,2):
        if d[i]>127 or len(out)%w+d[i]+1>w: raise ValueError('packed in a way that the chip cannot read, at byte %d'%i)
        out+=d[i+1:i+2]*(d[i]+1)
    if len(out)!=w*h: raise ValueError('%d points instead of %d'%(len(out),w*h))
    return w,h,bytes(out)
