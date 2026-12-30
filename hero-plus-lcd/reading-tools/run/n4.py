from n1base import *
def ready(c):
    def wait(c):
        if c.r[3]: c.ww(c.r[3],c.r[1])
        return 0
    c.hooks[0xc023780c]=wait
    for h in (0xc028ee04,0xc028ee5c,0xc028ecac,0xc025fb5c,0xc026da00): c.hooks[h]=lambda c:0
    c.hooks[0xc037e918]=lambda c:0; c.hooks[0xc037d942]=lambda c:1
def move(c,x,y,z=0x11c00,extra=1):
    p=0xc9100000
    for i,v in enumerate((0,z,z,x&M,y&M,0,0,extra)): c.ww(p+4*i,v)
    return c.call(0xc0377ac0,0xb6001442,0,p,limit=300000)
if __name__=='__main__':
    c=mk(); ready(c)
    try: print('returns',hex(move(c,3<<16,-(16<<16))),'steps',c.count)
    except Exception as e: print(repr(e)[:150],[hex(x) for x in c.r])
    path(c); print('commands',[(k,hex(a),d) for k,a,d in c.cmd])
