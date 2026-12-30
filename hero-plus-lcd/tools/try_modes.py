from emulator import *
import struct
img=image(); PREF=0xC9000000
RES=['WVGA','720','960','1080','1440','2.7K','4K','2.7KCIN','4KCIN','1080S','720S']; FPS='12 15 24 25 30 48 50 60 100 120 240 12.5'.split()
def fresh(protune=0,pal=0):
    c=T(img); c.log=[]; c.msg=[]
    c.ww(0xc082f6ac,PREF); c.wb(PREF+6,2); c.wb(PREF+4,pal); c.wb(PREF+169,protune); c.wb(0xc0a99ea0+6,1)
    def pr(c): c.log.append((c.cstr(c.r[0]),c.r[1],c.r[2],c.r[3])); return 0
    c.hooks[0xc028d24c]=pr
    c.hooks[0xc02ea6ba]=lambda c:0; c.hooks[0xc02ea68c]=lambda c:0              # semaphore
    c.hooks[0xc03472d0]=lambda c:0                                              # "is the camera busy"
    def send(c): c.msg.append(('notify',c.r[0],c.r[1])); return 0
    c.hooks[0xc0367bcc]=send; c.hooks[0xc03682b4]=send
    def msg(c): c.msg.append(('app message',c.r[0],c.r[1],c.r[2])); return 0
    c.hooks[0xc02ea3c8]=msg
    return c
for protune in(0,1):
    print('== Protune',protune)
    for v in range(12):
        c=fresh(protune); r=s32(c.call(0xc03df0c6|1,v)); first=c.rb(PREF+6)
        line=[]
        for f in range(12):
            c.call(0xc03df108|1,f); line.append('%s:%d'%(FPS[f],c.rb(PREF+6)))
        print('%2d %-7s'%(v,RES[v] if v<11 else 'none'),'answer',r,'mode',first,'then fps ->',' '.join(line[i] for i in(3,4,5,7,8,9,10)))
c=fresh(); c.call(0xc03df0c6|1,4); print(c.msg); print([l for l in c.log][:6])
