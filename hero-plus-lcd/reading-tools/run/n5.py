from n4 import *
class Div(Exception): pass
def state(c,w=1920,h=1080,capw=1920,caph=1080):
    def d0(c): raise Div('division by zero called from %x / %x'%(c.r[14],c.tr[-2]))
    c.hooks[0xc012a902]=d0
    for i,v in enumerate((0,0,capw,caph,capw,0x0101,30,0)): c.ww(0xc05cf4e0+4*i,v)     # x, y, width, height, ?, binning
    for i,v in enumerate((0,0,capw,caph,capw,0x0101,30,0)): c.ww(0xc05cf5f0+4*i,v)
    s=0xc0862110
    for o,v in ((32,w),(36,h),(40,w),(44,h),(48,0x10000),(52,0x10000),(56,0x10000),(60,0x10000),(80,0x10000),(84,0x10000)): c.ww(s+o,v)
    c.wb(0xc05cf620+16,1)
if __name__=='__main__':
    c=mk(); ready(c); state(c)
    try: print('returns',hex(move(c,3<<16,-(16<<16))),'steps',c.count)
    except Exception as e: print(repr(e)[:200])
    for x in sorted(set(c.out),key=c.out.index)[:12]: print('  printed:',x.strip()[:140])
    print('last functions',[hex(x) for x in c.tr[-14:]]); print('commands',[(k,hex(a),d) for k,a,d in c.cmd])
    print('state',[hex(rw(c,0xc0862110+4*i)) for i in range(48)])
    import collections
    print(len(c.tr),'function calls')
