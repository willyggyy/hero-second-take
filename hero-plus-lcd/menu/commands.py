"""what the graphics service does with each of its commands: sends them to its switch in the emulator and notes the functions it calls first"""
import sys
from screen import *
from index import h
def trace(f,cmd,args,n=14,extra=None):
    s=Screen(); c=s.c; calls=[]; arg=0xcfd00000
    for i,v in enumerate(args): c.ww(arg+4*i,v)
    if extra: extra(c)
    T_=type(c); old=T_.step
    def step(self):
        pc=self.r[15]
        if len(calls)<n and h(pc)>>11==0x1e and h(pc+2)>>14==3:      # a call
            off=((h(pc)&0x7ff)<<12|(h(pc+2)&0x7ff)<<1); off-=(off&0x400000)*2; t=pc+4+off
            if not(0xc03ce684<=t<0xc03cf300) and t not in (0xc028d24c,): calls.append((hex(t),*['%x'%self.r[i] for i in range(4)]))
        old(self)
    T_.step=step
    try: c.call(f|1,cmd,0,arg,limit=3000)
    except Exception as e: calls.append(repr(e)[:60])
    T_.step=old; return calls,s.said
if __name__=='__main__':
    for cmd in range(0xb5001320,0xb5001356):
        c,said=trace(0xc03ce684,cmd,(23,111,222,333)); print(hex(cmd),c[:7],said[:1])
