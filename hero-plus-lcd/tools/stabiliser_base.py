from emulator import *
import struct
img=image()
VT=0xc07c7358; K=0xc0b9aa98; PP=0xc9000000
def rw(c,a): return int.from_bytes(c.mem(a,4),'little')
def new_():
    c=T(img); c.log=[]; c.dsp=[]; c.msg=[]; c.heap=0xc4000000
    c.ww(K+108,VT); c.ww(0xc082f6ac,PP)
    def pr(c): c.log.append(c.cstr(c.r[0])); return 0
    def pr2(c): c.log.append(c.cstr(c.r[1])); return 0
    c.hooks[0xc028d24c]=pr; c.hooks[0xc028e864]=pr2
    c.hooks[0xc02c7e3c]=lambda c:0; c.hooks[0xc02c7e9c]=lambda c:0; c.hooks[0xc026d9a0]=lambda c:5; c.hooks[0xc035895a]=lambda c:7
    def alloc(c):
        n=c.r[2]+63&~63; p=c.heap; c.heap+=n; c.ww(c.r[0],p); c.ww(c.r[1],p); return 0
    c.hooks[0xc0298f92]=alloc
    def kick(c): c.msg.append((hex(c.r[0]),c.r[1],c.r[2])); return 0
    c.hooks[0xc037d4b8]=kick; c.hooks[0xc0377ac0]=kick
    def dsp(c): c.dsp.append(c.mem(c.r[0],64).hex()); return 0
    c.hooks[0xc02f03a6]=dsp; c.hooks[0xc037e918]=lambda c:0
    return c
def switch(c,a,b): return c.call(0xc02babe4|1,0xc5001c01,a,b,limit=60000)
if __name__=='__main__':
    for a,b in ((1,0),(0,1),(0,0)):
        c=new_()
        try: r=c.call(0xc0404fbe|1,limit=200000)
        except Exception as e: r=repr(e)[:100]
        try: s=switch(c,a,b)
        except Exception as e: s=repr(e)[:100]
        print('library start',r,'switch',(a,b),'->',s,'gyro kind',c.rb(0xc09af708),'stabiliser now',c.rb(0xc09af520+5),c.rb(0xc09af52c+4),c.log[-3:])
