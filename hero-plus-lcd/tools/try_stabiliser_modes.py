from emulator import *
img=image()
def rw(c,a): return int.from_bytes(c.mem(a,4),'little')
def cap(typ,wd,ht,fps,vinw,patched,arg):
    c=T(img); c.msg=[]; c.log=[]
    if patched: c.wb(0xc01e89c6,2); c.wb(0xc01e89c7,0x20); c.wb(0xc01e89c8,4); c.wb(0xc01e89c9,0xe0)
    c.hooks[0xc037d4b8]=lambda c:(c.msg.append((hex(c.r[0]),c.r[1],c.r[2])),0)[1]
    c.hooks[0xc037a9bc]=lambda c:(c.msg.append((hex(c.r[0]),c.r[1],c.r[2])),0)[1]
    c.hooks[0xc028d24c]=lambda c:(c.log.append((c.cstr(c.r[0]),c.r[1],c.r[2])),0)[1]
    V=0xc9001000
    for o,v in ((0,wd),(2,ht),(18,fps)): c.wb(V+o,v&255); c.wb(V+o+1,v>>8)
    c.hooks[0xc03778da]=lambda c:V; c.hooks[0xc03778aa]=lambda c:0; c.hooks[0xc03649d6]=lambda c:0; c.hooks[0xc0364722]=lambda c:0; c.hooks[0xc03646f6]=lambda c:0
    c.hooks[0xc01cfeb4]=lambda c:0
    def adc(c): p=c.r[3]; c.wb(p+84,vinw&255); c.wb(p+85,vinw>>8); return 0
    c.hooks[0xc02a2ce0]=adc; c.hooks[0xc037a448]=lambda c:1; c.hooks[0xc0364a24]=lambda c:0; c.hooks[0xc026078c]=lambda c:0
    c.call(0xc01e89c6|1,arg,limit=1000); t=c.rb(0xc082ab11)
    c.call(0xc01e8ab4|1,limit=20000)
    m=[x for x in c.msg if x[0]=='0xba0010be']; v=m[-1][2] if m else None
    return t,v,'DIS' if v is not None and v&2 else 'no DIS'
print('as sold: ask for type 2 ->',cap(2,1920,1080,30,1920,0,2)); 
for n,a in (('1080p30',(1920,1080,30)),('1080p25',(1920,1080,25)),('1080p60',(1920,1080,60)),('1080 SuperView 48',(1920,1080,48)),('1440p30',(1920,1440,30)),('1440p25',(1920,1440,25)),('960p30',(1280,960,30)),('960p60',(1280,960,60)),('720p30',(1280,720,30)),('720p60',(1280,720,60)),('720p100',(1280,720,100)),('480p120',(848,480,120))):
    print('%-18s'%n,'changed ->',cap(2,*a,1920,1,1))
