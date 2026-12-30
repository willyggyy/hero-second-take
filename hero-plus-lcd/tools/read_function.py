from disasm import *
def fn(f,maxn=300):
    """prints a function to its last return"""
    a=f; far=f; n=0
    while n<maxn:
        k,s=one(a); print('%x  %s'%(a,s)); n+=1
        x=h(a)
        if x>>12==13 or x>>11==28 and k==2:
            t=int(s.split()[-1],16)
            if t>far and t<f+1500: far=t
        end=(x>>8==0xbd or x==0x4770 or (x>>11==28 and k==2 and int(s.split()[-1],16)<a))
        a+=k
        if end and a>far: break
import sys
if __name__=='__main__':
    for t in sys.argv[1:]:
        f=int(t,16) if t.startswith('0x') else next(k for k,v in NM.items() if v==t)
        print('\n###',NM.get(f,''),hex(f)); fn(f)
