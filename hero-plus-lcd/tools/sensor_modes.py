from emulator import *
from disasm import NM,B,new
img=image(); lab={2:'1080p30*',7:'1080p25*',58:'1080p60/720p60*',60:'1080p50*',141:'720p60SV*',142:'720p50SV*',68:'1440p30',69:'1440p25',92:'1440p48',108:'1080p48SV',109:'1080p30SV',110:'1080p25SV',139:'960p60',140:'960p50',115:'960p30',116:'960p25',59:'720p30',61:'720p25',113:'720p30SV',114:'720p25SV',143:'720p100wide',136:'720p100med',93:'720p100nar',94:'WVGA120',24:'1080p60med',86:'1080p60nar',42:'1080p48',43:'1080p24',44:'960p48'}
ready=[]; ptr={}
for m in range(156):
    c=T(img); logs=[]
    c.hooks[0xc028d24c]=lambda c:(logs.append(c.cstr(c.r[0])),0)[1]
    try:
        a=c.call(0xc0308e0a|1,m,-1,-1); ptr[m]=a
        if c.rw(a): ready.append(m)
    except Exception as e: ptr[m]=repr(e)[:80]
print('ready',len(ready),ready)
print('wanted but not ready',[ (m,lab[m]) for m in lab if m not in ready])
c=T(img)
for m in sorted(lab,key=lambda m:-('*' in lab[m])):
    a=ptr[m]
    if isinstance(a,int): print('%3d %-16s %x'%(m,lab[m],a),' '.join('%x'%c.rw(a+i*4) for i in range(32)))
    else: print(m,lab[m],a)
