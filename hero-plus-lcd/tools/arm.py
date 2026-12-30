# rough reader of ARM code: calls, literals, branches, simple moves; the rest as numbers
from index import *
CN=['eq','ne','cs','cc','mi','pl','vs','vc','hi','ls','ge','lt','gt','le','','nv']
OP=['and','eor','sub','rsb','add','adc','sbc','rsc','tst','teq','cmp','cmn','orr','mov','bic','mvn']
def txt(v):
    if B<=v<B+len(new):
        t=new[v-B:v-B+70].split(b'\0')[0]
        if len(t)>2 and all(9<=c<127 for c in t): return ' '+repr(t.decode())
    return ''
def arm(a):
    q=w(a); c=CN[q>>28]; o=q&0xffffff; o=(o-(1<<24) if o>>23 else o)*4+a+8
    if q>>25==0x7d: return 'blx %x'%(o+2*(q>>24&1))
    if q>>25&7==5: return ('bl' if q>>24&1 else 'b')+c+' %x'%o
    rn,rd,rm=q>>16&15,q>>12&15,q&15
    if q>>25&7==1:
        r=q>>7&30; im=((q&255)>>r|(q&255)<<(32-r))&0xffffffff if r else q&255; k=q>>21&15
        if k in(0,2,3,4) and rn==15: return OP[k]+c+' r%d,=%x%s'%(rd,a+8+(im if k==4 else -im),txt(a+8+(im if k==4 else -im)))
        return OP[k]+c+(' r%d,#%d'%(rd,im) if k in(13,15) else ' r%d,#%d'%(rn,im) if k in(8,9,10,11) else ' r%d,r%d,#%d'%(rd,rn,im))
    if q>>26&3==1 and not q>>25&1:
        im=q&4095; im=im if q>>23&1 else -im; n=('ldr' if q>>20&1 else 'str')+('b' if q>>22&1 else '')
        if rn==15: v=w(a+8+im); return n+c+' r%d,=%x%s'%(rd,v,txt(v))
        return n+c+' r%d,[r%d%s'%(rd,rn,',#%d]'%im if q>>24&1 else '],#%d'%im)
    if q>>25&7==4: return ('ldm' if q>>20&1 else 'stm')+c+' r%d{%s}'%(rn,','.join(str(i) for i in range(16) if q>>i&1))
    if q>>25&7==0 and q&0x90!=0x90 and q&0xffffff0!=0x12fff10 and q&0xffffff0!=0x12fff30:
        k=q>>21&15; sh='' if not q&0xff0 else ' shift %x'%(q>>4&255)
        return OP[k]+c+' r%d,r%d,r%d%s'%(rd,rn,rm,sh)
    if q&0xffffff0==0x12fff10: return 'bx%s r%d'%(c,rm)
    if q&0xffffff0==0x12fff30: return 'blx%s r%d'%(c,rm)
    return '%08x'%q
def armfn(a):
    while not(w(a)>>16&0xffff==0xe92d and w(a)&0x4000): a-=4
    return a
if __name__=='__main__':
    import sys
    a,b=int(sys.argv[1],16),int(sys.argv[2],16)
    for x in range(a,b,4): print('%x  %s'%(x,arm(x)))
