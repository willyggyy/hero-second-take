from stabiliser_base import *
def state(c): return {'chosen':c.rb(0xc09af520+5),'running':c.rb(0xc09af3c8),'histogram memory':hex(rw(c,0xc09af3a8+104))}
ON=1
def run(a,b,start=True):
    c=new_(); c.call(0xc02b82fa|1,limit=20000)
    def sens(c):
        c.wh(c.r[0],256) if hasattr(c,"wh") else (c.wb(c.r[0],0),c.wb(c.r[0]+1,1)); c.wb(c.r[0]+4,1); c.wb(c.r[0]+5,0); return 0
    c.hooks[0xc0367adc]=sens; c.hooks[0xc0367afa]=sens
    r=c.call(0xc0404fbe|1,limit=300000)
    c.hooks[0xc02a2134]=lambda c:0          # "what is the sensor doing": filled by hand below
    c.hooks[0xc0402bb6]=lambda c:(c.log.append('per-picture task started'),0)[1]
    c.hooks[0xc040454c]=lambda c:(c.log.append('gyro task started'),0)[1]
    c.hooks[0xc01dddf8]=lambda c:0; c.hooks[0xc03d87c8]=lambda c:0; c.hooks[0xc0298fda]=lambda c:0
    def info(c):
        i,a_,p=c.r[0],c.r[1],c.r[2]; c.msg.append((hex(i),a_,p))
        if i==0xb6001010: c.ww(a_+32,30)
        if i==0xb600108d: c.ww(0xc09af7e0+20,0x0101)
        return 0
    c.hooks[0xc0377ac0]=info
    def vin(c): c.ww(c.r[3]+16,1920); c.ww(c.r[3]+20,1080); return 0
    c.hooks[0xc02a2134]=vin
    c.msg=[]; s=c.call(0xc02babe4|1,0xc5001c08,a,b,limit=60000); one_=state(c)
    c.wb(0xc09af3a8+31,1); c.wb(0xc0d90cc8+8,1)
    if ON: c.on=c.call(0xc02babe4|1,0xc5001c01,1,0,limit=60000)
    c.dsp=[]; 
    try: m=c.call(0xc04045d8|1,limit=400000)
    except Exception as e: m=repr(e)[:120]
    print('message (%d,%d) -> %d'%(a,b,s),one_,'| start of filming ->',m,state(c),c.log[-4:],'| sent to the image chip:',c.dsp)
    return c

c=run(0,1); print('switch on ->',c.on,'flags',c.mem(0xc09af520,12).hex())
c.dsp=[]
# one report of the chip: 8 bytes head?  12 bytes, 128 counts for left/right, 64 for up/down (4 bytes each)
A9=0xc09af3a8; ring=rw(c,A9+104); print('ring',hex(ring),'flag',c.rb(0xc09af520+4))
c.wb(0xc09af520+4,1)
P9=0xc09af9ac; print('resolution of the counts x,y',c.mem(P9+20,8).hex())
def report(block,dx,dy):
    c.ww(A9+112,ring); c.ww(ring,block<<8)
    for i in range(128): c.ww(ring+12+4*i,max(0,40-6*abs(i-64-dx))+ (3 if i==20 else 0))
    for i in range(64): c.ww(ring+12+512+4*i,max(0,40-6*abs(i-32-dy)))
    c.hooks[0xc02c7b6c]=lambda c:0
    c.wh(A9+50,1) if hasattr(c,'wh') else (c.wb(A9+50,1),c.wb(A9+51,0))
    c.ww(0xc09af838+24,256); c.ww(0xc09af838+28,256); c.ww(0xc09af42c,256)
    c.hooks[0xc0402448]=lambda c:0
    try: c.call(0xc04026e4|1,limit=200000)
    except Exception as e: return repr(e)[:100]
    return s32(rw(c,0xc09af98c)),s32(rw(c,0xc09af990))
for dx,dy in ((0,0),(5,-3),(-20,10),(30,0)): print('picture moved',(dx,dy),'-> camera says',report(1,dx,dy))

print('sent to the chip',len(c.dsp),c.dsp[:1])
# hand it to the function that writes the chip's command
c.dsp=[]; out=[]
del c.hooks[0xc02f03a6]
def cmd(c): out.append(c.mem(c.r[1],72).hex()); return 0
c.hooks[0xc0330d84]=cmd; c.hooks[0xc0330f9a]=lambda c:(out.append(c.mem(c.r[0],72).hex()),0)[1]
try: print('command',c.call(0xc02f03a6|1,0xc09af9ac,limit=20000),out)
except Exception as e: print(repr(e)[:100],out)
