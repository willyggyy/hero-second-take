"""the finished card files against the camera's own programs, in the emulator: its script reader goes through autoexec.ash, its commands do what the lines say, its
picture loader then reads all 1,380 pictures from the card.  python check_card.py card|card-arrows before|after|bad"""
import struct,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent; sys.path[:0]=[str(HERE),str(HERE.parent/'tools')]
from emulator import *
import pics, card as C
HERE=Path(__file__).resolve().parent; M=0xFFFFFFFF; NAME,PART=sys.argv[1:3]; ROOT=HERE/NAME
DISK={('d:\\'+str(p.relative_to(ROOT)).replace('/','\\')).lower():p.read_bytes() for p in ROOT.rglob('*') if p.is_file()}
IMG=image()
class Cam(T):
    def step(c):
        pc=c.r[15]
        if not c.t and pc not in c.hooks and pc>=0xC0377300 and (pc<0xC0377800 or pc>=0xC8000000):
            w=c.rw(pc)
            if w&0x0F000010==0x0E000010: c.r[15]=pc+4; c.cache+=1; return            # cache instructions do nothing here
            if w&0x0FBF0FFF==0x010F0000 or w&0x0FB0FFF0==0x0120F000: c.r[15]=pc+4; return
        T.step(c)
def camera(disk=DISK,room=4<<20):
    c=Cam(IMG); c.cache=0; c.disk=dict(disk); c.said=[]; c.asked=[]; c.opened=[]; H={}
    for n in ('bitmaps.bin','strings.bin'): c.disk['z:\\'+n]=pics.romfile(n)
    def stat(c):
        b=c.disk.get(c.cstr(c.r[0]).lower())
        if b is None: return M
        c.put(c.r[1],bytes(88)); c.ww(c.r[1]+40,len(b)); return 0
    def op(c):
        n=c.cstr(c.r[0]).lower(); c.opened.append(n)
        if n not in c.disk: return 0
        h=0xCA400000+256*(len(H)+1); H[h]=[n,0]; return h
    def rd(c): h=H[c.r[3]]; n=c.r[1]*c.r[2]; b=c.disk[h[0]][h[1]:h[1]+n]; c.put(c.r[0],b); h[1]+=len(b); return len(b)//c.r[1] if c.r[1] else 0
    def sk(c): H[c.r[0]][1]=c.r[2]; return 0
    def get(c):
        n=c.r[1]+31&~31
        if sum(c.asked)+n>room: return M
        c.ww(c.r[2],0xC8000000+sum(c.asked)); c.asked.append(n); return 0
    def path(c): c.put(c.r[1],c.cstr(c.r[0]).encode()+b'\0'); return 0
    c.hooks.update({0xc029a90e:stat,0xc0299658:op,0xc0299aa0:rd,0xc0299808:lambda c:0,0xc029a562:sk,0xc028ed04:get,0xc028eeb4:lambda c:0,0xc0375fb0:path,0xc02c7950:lambda c:0,0xc02c7afc:lambda c:0,0xc02960b0:lambda c:0,0xc02960c0:lambda c:0,
        0xc028d24c:lambda c:(c.said.append(c.cstr(c.r[0])),0)[1],0xc028e864:lambda c:0,0xc0370bcc:lambda c:0})
    c.hooks[0xc0298ebc]=lambda c:(c.said.append(c.cstr(c.r[1]) if c.r[1]>=0xc0000000 else ''),0)[1]
    c.posted=[]; c.layers=[]; c.hooks[0xc02be51a]=lambda c:(c.posted.append((hex(c.r[0]),c.r[1]&255,c.r[2])),c.layers.append(c.rw(0xC0784140)>>8&15),0)[2]          # messages to the graphics service
    c.tasks=[]; c.hooks[0xc028cd8c]=c.hooks[0xc01e20f4]=lambda c:0; c.hooks[0xc014d768]=lambda c:c.tasks.append(c.r[1])          # making a task: the camera's own code, up to the list of those that are ready
    for i in range(96): c.ww(0xc07e6bf4+48*i+44,0xc9300000+32*i); c.put(0xc07e6bf4+48*i+8,struct.pack('<H',0x1010 if i<60 else 0))
    c.wb(0xc07ec514,1); c.put(0xca600000,struct.pack('<4I',0,0xca600100,0,0)); c.put(0xca600100,bytes(1 if chr(i) in ' \t\n\v\f\r' else 0 for i in range(256))); c.hooks[0xc04aee5c]=lambda c:0xca600000; c.hooks[0xc04d7208]=lambda c:0xca600004
    return c
def script(c):
    """autoexec.ash through the camera's reader and its commands -> [(line, answer)]"""
    c.put(0xca500000,b'd:\\autoexec.ash\0'); node=c.call(0xc049a020,0xca500000,limit=5000000); handler={}; o=[]
    for a in range(0xc05bed00,0xc05bf800,4):
        if c.rw(a)==0x2315679f: handler[c.cstr(c.rw(a+4))]=a+8
    while node:
        argc=c.rw(node+0xc04); argv=node+0xc08; w=[c.cstr(c.rw(argv+4*i)) for i in range(argc)]; o.append((w,s32(c.call(c.rw(handler[w[0]]),0xca700000,argc,argv,limit=9000000)))); node=c.rw(node+0xdf4)
    return o
def menu(c):
    """the camera's graphics service starts: the same call as in its start-up, with the word that it keeps for it"""
    heap=[0xcb000000]
    def alloc(c): d=c.r[0]; n=c.rw(d+8)+31&~31; p=heap[0]; heap[0]+=n; c.ww(d,p); c.ww(d+4,p); return 0
    c.hooks[0xc03cde1a]=alloc; c.hooks[0xc03cde88]=lambda c:0
    def drive(c): c.ww(c.r[1],0); c.ww(c.r[1]+4,ord('Z') if c.r[0]==25 else ord('D')); return 0
    c.hooks[0xc033677c]=drive; w=c.rw(0xc04a3f30); a=0xcf100000
    for i,v in enumerate((w&0xfff,w&0xf000,0)): c.ww(a+4*i,v)
    n=len(c.opened); c.call(0xc03ce27a|1,0xb5001601,0,a,limit=3000000); return c.opened[n:]
def all_pictures(c,raw):
    ok=0; n=len(c.opened)
    for i in range(1380):
        q=c.call(0xc03e513e|1,0xc0e09fb4,0,i,limit=300000); p=c.rw(q); size=len(raw[i]); ok+=c.mem(p+16,size-16)==raw[i][16:]          # the camera rewrites the 16 bytes in front
    return ok,set(c.opened[n:])
MAIN=(262,318,317,739,721,1111,1109,1368,307,309,320,386)          # what the main screen and the mode menu show at the start
INDEX=lambda c:c.rw(c.rw(0xc0e0a030)); marks=lambda c:[i for i in range(1380) if c.rw(INDEX(c)+16*i+8)&0xffff]
def running(c):
    """the menu is on the screen: it has read some pictures and is just reading one more while the script runs"""
    old=file_pictures(pics.ORIG)
    for i in MAIN: q=c.call(0xc03e513e|1,0xc0e09fb4,0,i,limit=300000); assert c.mem(c.rw(q)+16,40)==old[i][16:56]
    c.ww(0xc05c0dd4,1); c.ww(0xc0e0a10c,0); c.ww(0xc0e0a110,739); c.naps=[]; c.new_while_busy=False
    def nap(c):
        c.naps.append(c.r[0]); c.new_while_busy|=c.r[0]==5 and c.mem(0xc0e09fe8,1)!=b'Z'
        if len(c.naps)==4: c.ww(0xc0e0a110,0)
        return 0
    c.hooks[0xc028d128]=nap; print('menu is on the screen, pictures it has read and keeps:',marks(c))
def file_pictures(b): return [b[a:a+n] for a,n in (struct.unpack_from('<II',b,0x20+16*i) for i in range(1380))]
def changed(c):
    """addresses of the words of the program that are not as sold"""
    o=[]
    for k,p in c.pages.items():
        a=(k<<12)-C.B
        if 0<=a<len(IMG)&~4095 and bytes(p)!=IMG[a:a+4096]: o+=[C.B+a+i for i in range(0,4096,4) if p[i:i+4]!=IMG[a+i:a+i+4]]
    return o
if __name__=='__main__':
    t=time.time(); raw=file_pictures(DISK['d:\\resource\\bitmaps.bin'])
    if PART!='bad':
        c=camera()
        if PART!='before': print('menu starts first, reads',menu(c)); running(c); c.ww(0xC0784140+24,2*(PART=='open')); GROUND=[('0xb5001325',1,383),('0xb5001324',1,383)]*(PART=='open')          # open: a settings page is on the screen, element 383 is its ground
        r=script(c); print(len(r),'lines, all answered 0:',all(x==0 for _,x in r),'memory',c.asked,'tasks',len(c.tasks),[x for w,x in r if w[0]=='true'])
        if PART!='before': print('waited until the menu had read its picture:',c.naps,'changed before that:',c.new_while_busy,'| old pictures kept:',marks(c),'| messages for drawing:',c.posted,'layer of the ground at each',c.layers); assert not marks(c) and c.posted==GROUND+[('0xb5001346',1,0x11),('0xb5001322',1,3),('0xb5001351',1,0)] and (not GROUND or c.layers==[3,0,0,0,0] and c.naps[-1]==100)
        else: print('menu not there yet, messages for drawing:',c.posted); assert not c.posted
        want=dict(C.words()) if (NAME=='card')!=C.L.ARROWS else {}
        print('new words in place',sum(c.rw(a)==v for a,v in want.items()),'of',len(want)); ch=changed(c)
        rest=[hex(a) for a in ch if a not in want and not 0xC0377360<=a<0xC0377660]; print('changed besides those and the unused program area',rest)
        if PART=='before': print('menu starts now, reads',menu(c))
        print('pictures as in the card file, read by the camera: %d of 1380, from'%all_pictures(c,raw)[0],sorted({x for x in c.opened if 'bitmaps' in x})); print('%.0f s'%(time.time()-t))
    else:
        def state(c): return sum(1 for a in changed(c) if not 0xC0377360<=a<0xC0377660 and a not in (0xC07EC514,0xC05BED68))
        def tr(name,disk,room=4<<20,do=None,twice=0):
            c=camera(disk,room); do and do(c); n=state(c)
            for _ in range(twice+1): r=script(c)
            print(name,'-> answer',[x for w,x in r if w[0]=='true'],'words changed',state(c)-n)
        d=dict(DISK); d.pop('d:\\resource\\bitmaps.bin'); tr('no picture file',d)
        d=dict(DISK); d['d:\\resource\\bitmaps.bin']=pics.ORIG; tr('the wrong picture file',d)
        d=dict(DISK); d['d:\\resource\\bitmaps.bin']=pics.ORIG[:9000]; tr('picture file cut short',d)
        d=dict(DISK); d.pop('d:\\menu2.bin'); tr('no menu2.bin',d)
        d=dict(DISK); d['d:\\menu2.bin']=d['d:\\menu2.bin'][:9000]; tr('menu2.bin cut short',d)
        d=dict(DISK); d.pop('d:\\menu1.bin'); tr('no menu1.bin',d)
        if 'd:\\menu3.bin' in DISK:
            tr('all files there',DISK); d=dict(DISK); d.pop('d:\\menu3.bin'); tr('no menu3.bin (only the copies are missing: starts all the same)',d); d=dict(DISK); d['d:\\menu3.bin']=d['d:\\menu3.bin'][:9000]; tr('menu3.bin cut short (the same)',d); d=dict(DISK); d['d:\\menu3.bin']=bytes(4)+d['d:\\menu3.bin'][4:]; tr('another menu3.bin (the same)',d); tr('memory for all but the copies',DISK,430000)
        tr('no memory at all',DISK,30000); tr('memory for the program only',DISK,140000)
        tr('another firmware',DISK,do=lambda c:c.ww(0xC0414CAC,0x12345678)); tr('twice',DISK,twice=1); print('%.0f s'%(time.time()-t))
