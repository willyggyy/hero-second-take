"""the pages that slide in before the camera has drawn its own: python covers.py OUT.png
They are the camera's own pages, put together by its own functions, without the values (the camera adds those as soon as it is ready).  blob() -> menu3.bin:
    4 words: mark, number of pages, bytes from here to the runs, all bytes;  then for every page 320 numbers of 16 bits: where its lines begin, counted in runs;
    then the runs: pairs of count - 1 and colour number, as in the pictures of the menu.  Lines that are the same stand there only once."""
import struct,sys
import numpy as np
from preview import *
MARK=0x334E454D
SET=(16,17,18,19,3); MODE=(0,3,4,5)
SETTINGS0,CAMERA,MODES0,PLAY,BACK=0,4,5,13,14            # numbers of the pages: settings of the four modes, of the camera, mode menu with one of four chosen (stabiliser off, then on), playback, a page of a list
def camera():
    s=Screen(); c=s.c; c.wb(SETTINGS+160+18,1); c.wb(SETTINGS+0x124,1); c.wb(SETTINGS+6,1); ready(s); c.ww(0xc082b2c8,0xc0774908); c.ww(0xc082b2c0,0xc02aadf5); c.ww(0xc05c4e90,0xc082b318); c.ww(0xc0877e98,0); return s
def first_page(n):
    """what the camera shows when its settings are entered with this number"""
    s=camera(); s.c.wb(0xc082b2d8,n); s.run(0xc02aadf4,2,0,0); return s
def mode_menu(m,on=0):
    s=camera(); c=s.c; c.ww(0xC07A2F18,652+2*on); main_page(c); c.wb(0xc0a99e40+15,m); c.wb(0xc082b5d4+21,1); s.run(0xc03eb234,5,0,0); s.run(0xc03eb234,0,0,0); return s
def main_page(c,number=1):
    """the page that the camera is on: the main one"""
    c.ww(0xc05c4da4,number); c.ww(0xc082a8b8,1); c.ww(0xc082a8c0,0); c.ww(0xc082a8c8,0xCB000000); c.ww(0xCB000000,0xCB000010); c.ww(0xCB000010,number); c.ww(0xc082b584+28,0xc029d993); c.ww(0xc082b584+32,0xc03eb235); c.ww(0xc082b584+36,0xc077b658)
def numbers(s,raw,first=(),without=()): v=[q for q in list(first)+s.shown() if q[0] not in without]; return numbers_on_screen(v,raw,{e:s.box(e) for e,_ in v})
INSIDE=[(L.BAR+HIGH_+7,L.BAR+HIGH_+L.HIGH-11) for HIGH_ in (L.HIGH,2*L.HIGH)]                 # the lower two rows, without their edges
def bare(n):
    """without the values at the right end of the rows"""
    n=n.copy(); at=int(Y.numbers(Image.new('RGBA',(1,1),Y.CARD+(255,)))[0,0])
    for a,b in INSIDE:
        if n[a+4,30]==at: n[a:b,170:308]=at
    return n
def playback():
    p=Y.Pic(320,240,Y.BLACK); p.dot(160,104,40,Y.CARD); Y.play(p,158,104,22); p.text(160,172,'播放',20,600,anchor='mm'); return Y.numbers(p.done())
def a_list(n):
    """the leave button and two empty rows"""
    n=n.copy(); at=n[L.BAR+2*L.HIGH+20,30]; n[:L.BAR,150:]=n[L.BAR+2,2]; n[L.BAR:L.BAR+L.HIGH]=n[L.BAR+2,2]; row=n[L.BAR+2*L.HIGH:].copy(); row[7:len(row)-4 if len(row)<L.HIGH else L.HIGH-11,20:308]=at; h=min(len(row),L.HIGH); n[L.BAR+L.HIGH:L.BAR+L.HIGH+h]=row[:h]; n[L.BAR+2*L.HIGH:]=row; return n
def pages():
    # the mode menu without the name of the filter (place 316): the camera adds that
    raw=new_raw(); o=[bare(numbers(first_page(n),raw)) for n in SET]+[numbers(mode_menu(m,on),raw,without=(316,)) for on in (0,1) for m in MODE]+[playback()]; return o+[a_list(o[CAMERA])]
def blob(P=None):
    P=P or pages(); runs=bytearray(); seen={}; idx=[]
    for n in P:
        assert n.shape==(240,320) and n.min()>0,'a page must be solid'
        for line in np.rot90(n,-1):
            q=bytearray(); i=0
            while i<240:
                j=i+1
                while j<240 and j-i<128 and line[j]==line[i]: j+=1
                q+=bytes((j-i-1,line[i])); i=j
            q=bytes(q)
            if q not in seen: seen[q]=len(runs)//2; runs+=q
            idx.append(seen[q])
    assert max(idx)<65536; at=16+2*len(idx); at+=-at%32; out=struct.pack('<4I',MARK,len(P),at,0)+struct.pack('<%dH'%len(idx),*idx); out+=bytes(at-len(out))+runs; out+=bytes(-len(out)%32); return out[:12]+struct.pack('<I',len(out))+out[16:]
def unpacked(b):
    m,n,at,size=struct.unpack_from('<4I',b); assert m==MARK and size==len(b); o=[]
    for k in range(n):
        a=np.zeros((320,240),np.uint8)
        for l in range(320):
            p=at+2*struct.unpack_from('<H',b,16+2*(320*k+l))[0]; x=0
            while x<240: a[l,x:x+b[p]+1]=b[p+1]; x+=b[p]+1; p+=2
            assert x==240
        o.append(np.rot90(a))
    return o
def look(n):
    c=np.frombuffer(Y.RGB,np.uint8).reshape(256,3)[n]; return Image.fromarray(c.astype(np.uint8))
if __name__=='__main__':
    P=pages(); b=blob(P); assert all((x==y).all() for x,y in zip(P,unpacked(b))); s=Image.new('RGB',(4*330+10,3*250+10),(236,238,241))
    for i,n in enumerate(P): s.paste(look(n),(10+330*(i%4),10+250*(i//4)))
    s.save(sys.argv[1]); print(len(P),'pages',len(b),'bytes')
