import sys; sys.path.insert(0,'rd')
from tcpu import *
from db import at,F
import refs
img=image()
class Tr(T):
    def step(s):
        r=s.r[15]
        if r in F: s.tr.append(r)
        super().step()
def rw(c,a): return int.from_bytes(c.mem(a,4),'little')
def mk():
    c=Tr(img); c.tr=[]; c.cmd=[]; c.out=[]
    c.ww(0xc05c0468,0); c.ww(0xc07efe88+332,0xc05d3fa8)
    c.hooks[0xc028d24c]=lambda c:(c.out.append(c.cstr(c.r[0])),0)[1]
    c.hooks[0xc028e864]=lambda c:(c.out.append(c.cstr(c.r[1])),0)[1]
    def cmd(k,reg): return lambda c:(c.cmd.append((k,rw(c,c.r[reg]),c.mem(c.r[reg],96).hex())),0)[1]
    c.hooks[0xc0330f9a]=cmd('default',0); c.hooks[0xc0330d84]=cmd('once',1)
    for h in (0xc02c7e3c,0xc02c7e9c): c.hooks[h]=lambda c:0      # lock, unlock
    return c
def path(c,n=70):
    o=[]
    for x in c.tr:
        if not o or o[-1]!=x: o.append(x)
    seen=set()
    for x in o:
        if x in seen: continue
        seen.add(x); print('  ',hex(x),F[x],[t[:70].replace('\n',' ') for t in refs.texts(x) if t][:2])
        if len(seen)>n: break
    print('  printed:',c.out[-6:])
