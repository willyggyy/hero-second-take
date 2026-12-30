from n5 import *
def cfa(c):     # size of the picture that leaves the sensor part: not reduced
    c.ww(0xc0862110+136,1920); c.ww(0xc0862110+140,1080); return 0
NAMES={1:'warp_control',4:'left',5:'top',6:'right',7:'bottom',8:'zoom x',9:'zoom y',10:'offset x',11:'offset y'}
def show(d):
    w=[int.from_bytes(bytes.fromhex(d[i*8:i*8+8]),'little') for i in range(20)]; s=lambda v:(v-(1<<32) if v>>31 else v)
    return {NAMES[i]:(hex(w[i]) if i==1 else round(s(w[i])/65536,3)) for i in NAMES}
def boot():
    c=mk(); ready(c); state(c); c.hooks[0xc01dda78]=cfa
    c.hooks[0xc026cb94]=lambda c:0          # colour fringe table, not needed here
    c.hooks[0xc037d774]=lambda c:0; c.hooks[0xc0330c78]=lambda c:1
    return c
if __name__=='__main__':
    c=boot()
    for x,y,z in ((0,0,0x11c00),(3,-16,0x11c00),(-40,25,0x11c00),(150,-90,0x11c00),(3,-16,0x10000)):
        c.cmd=[]; c.out=[]; c.count=0
        try: r=hex(move(c,x<<16,y<<16,z))
        except Exception as e: r=repr(e)[:160]
        print('asked',(x,y),'zoom %.3f'%(z/65536),'->',r,'steps',c.count,[t.strip()[:110] for t in c.out][:3])
        for k,a_,d in c.cmd: print('    ',k,hex(a_),show(d))
