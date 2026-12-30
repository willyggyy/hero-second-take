"""the filter in the mode menu, through the camera's own functions: python check_filter.py PART
tap       every filter once round: name, colours in the camera's memory, worked out anew, kept on the card; the stabiliser stays as it is
start     the filter of the last time is there after the start; a file that says nonsense, no file
bad       a colour file is missing, too short, the card is gone, no memory for the task: the filter before stays, the camera's own colours are never touched without need
ways      fingers that come from elsewhere or go elsewhere, long presses, quick taps: never the wrong thing
loop      the task as it really runs, without an end: sees a new choice, sleeps in between
chip      the files through the camera's own way of working out the colours (0xC030B250): what goes to the chip is the filter
camera    the camera wants its other colours (a scene): the filter comes back, and after that the camera does not want them any more"""
import random,time
import follow_bench as F
from whole_bench import *
import filters
PART=sys.argv[1]; X,Y_=160,214; t0=time.time(); N=len(filters.NAMES); W=0xC0404260; SETS=0xC05C4B08; FILES=[card_files()[0]['look%d.bin'%i] for i in range(N)]
bad=lambda b:[x for x in b.s.said if 'STOP' in x]
word_=lambda b:dict(b.s.shown()).get(316); memory=lambda b:b''.join(b.c.mem(filters.PLACE+i,min(4096,filters.ALL-i)) for i in range(0,filters.ALL,4096)); rest=lambda b:b.var('state')==0 and b.var('hold')==0 and b.var('tile')==0 and (b.frames[-1][1]==b.picture).all()
def wears(b,n): return memory(b)==FILES[n]
def shows(b,n): return word_(b)==L.LOOK0+2*n and dict(b.s.shown()).get(284)==359
def start(mode=0,steady=1,card=None,before=0):
    """card: changes of the files on it, None = file away"""
    f=card_files(); keep=f[0].copy()
    for k,v in (card or {}).items():
        if v is None: f[0].pop(k,0)
        else: f[0][k]=v
    try: b=Whole(mode,steady=steady)
    finally: f[0].clear(); f[0].update(keep)
    b.go(200); b.right(); assert b.scene()=='modes',b.scene(); return b
if PART=='tap':
    for m in (0,3):
        b=start(m); blank=not b.anew and shows(b,0); o=[]; st=b.c.rw(W)
        for i in range(1,N+1): k,a=b.beeps,len(b.anew); b.tap(X+5*i-20,Y_-10+2*i); b.go(300); o.append((shows(b,i%N),wears(b,i%N),len(b.anew)-a,b.beeps-k,b.scene(),rest(b)))
        b.go(2500); w=b.wrote[-1][1:]if b.wrote else None; print('mode',m,'untouched before the first tap',blank,'all right',all(x==(True,True,1,1,'modes',True) for x in o),'files written',len(b.wrote),'stabiliser as before',b.c.rw(W)==st,'task',[hex(x) for x in b.tasks[0]],bad(b)); o if all(x==(True,True,1,1,'modes',True) for x in o) else print(o)
        b.tap(X,Y_); b.go(300); n=len(b.wrote); b.go(2500); print('  one tap, then a while: written',b.wrote[n:]); b.go(3000); print('  and nothing more',len(b.wrote)==n+1); b.tap(50,Y_); b.go(300); print('  stabiliser turns, filter stays',b.c.rw(W)==st^1,shows(b,1)); b.left(); b.right(); print('  after closing and opening',shows(b,1),b.scene())
elif PART=='start':
    q=lambda n:struct.pack('<2I',0x4B4F4F4C,n)
    for name,v,n in (('no file',None,0),('filter 5',q(5),5),('last one',q(N-1),N-1),('the camera\'s own',q(0),0),('too high',q(N),0),('minus',q(0xFFFFFFFF),0),('nonsense',b'nonsense',0),('three bytes',b'LOO',0)): b=start(card={'look.set':v}); print(name,'shows',shows(b,n),'worn',b.var('worn')==n,'colours',wears(b,n) if n else not b.anew,'written',len(b.wrote),bad(b))
elif PART=='bad':
    b=start(card={'look2.bin':None}); b.tap(X,Y_); b.go(300); ok=wears(b,1); b.tap(X,Y_); b.go(300); print('file 2 missing: 1 stays',ok,wears(b,1),'wanted',b.var('look')); b.left(); b.right(); print('  menu says so after opening',shows(b,1),bad(b))
    b=start(card={'look1.bin':FILES[1][:90000]}); b.tap(X,Y_); b.go(300); print('file 1 too short: own colours',b.var('worn')==0,wears(b,0),bad(b))
    b=start(); [b.disk.pop('d:\\look%d.bin'%i) for i in range(N)]; a=len(b.anew); b.tap(X,Y_); b.go(500); print('no card: nothing changed',len(b.anew)==a,b.var('worn')==0,bad(b))
    b=Whole(0,steady=1,room=385000); b.go(200); b.right(); b.tap(X,Y_); b.go(500); print('no memory for the task: tasks',len(b.tasks),'nothing changed',not b.anew and shows(b,0),'menu still there',b.scene(),bad(b))
elif PART=='ways':
    b=start(); r=random.Random(3); n=wrong=0
    def stay(x,y,ms=500):
        for i in range(ms//20): b.go(20); b.touch(2,x+i%2,y)
    def see(name,want,sw):
        global n,wrong
        b.go(900); n+=1; ok=b.var('look')==b.var('worn')==want and wears(b,want) and b.c.rw(W)==sw and rest(b) and (b.scene()!='modes' or shows(b,want)); wrong+=not ok
        if not ok: print('WRONG',name,b.var('look'),want,hex(b.c.rw(W)),b.scene(),rest(b),b.s.shown())
        if b.scene()!='modes': b.app!='main' and b.main(0); b.starts.clear(); b.scene()=='main' and b.right(); assert b.scene()=='modes',b.scene()
    for i in range(4):
        v,s=b.var('look'),b.c.rw(W); b.tap(X,Y_); v=(v+1)%N; see('tap',v,s); b.tap(X+40,Y_+15); v=(v+1)%N; see('tap',v,s)
        b.touch(1,X,Y_); stay(X,Y_,440); p=dict(b.s.shown()); assert (p.get(284),p.get(285)).count(1264)==1,p; b.touch(4,X,Y_); v=(v+1)%N; see('held for half a second',v,s)
        b.touch(1,50,Y_); stay(50,Y_,440); p=dict(b.s.shown()); assert (p.get(284),p.get(285)).count(360)==1,p; b.touch(4,50,Y_); s^=1; see('stabiliser',v,s)
        b.touch(1,X,Y_); stay(X,Y_)
        for x in range(X,40,-20): b.touch(2,x,Y_); b.go(16)
        b.touch(4,40,Y_); see('held, then over to the stabiliser',v,s)
        b.touch(1,50,Y_); stay(50,Y_)
        for x in range(50,170,20): b.touch(2,x,Y_); b.go(16)
        b.touch(4,170,Y_); see('held, then over to the filter',v,s)
        b.touch(1,X,Y_); stay(X,Y_)
        for y in range(Y_,40,-20): b.touch(2,X,y); b.go(16)
        b.touch(4,X,40); see('held, then to another tile',v,s)
        b.go_way(200,Y_,[(-d,0) for d in (3,8,14,18,22,24,22,18,14)]); see('swipe that closes',v,s)
        b.go_way(X,Y_,[(0,-d) for d in (3,8,14,18,22,24)]); see('swipe that means nothing',v,s)
        [(b.touch(1,X,Y_),b.go(40),b.touch(4,X,Y_),b.go(60)) for _ in range(3)]; v=(v+3)%N; see('three quick taps',v,s)
        b.touch(1,X,Y_); stay(X,Y_,1000); b.touch(4,X,Y_); v=0; see('long press: own colours',v,s)
    print('fingers',n,'wrong',wrong,bad(b))
elif PART=='loop':
    b=start(); c=b.c; seen=[]; put=lambda v:c.ww(b.base+b.sym['look'],v)
    class End(Exception): pass
    def nap(c):
        seen.append((c.r[0],b.var('worn'))); n=len(seen); b.time+=c.r[0]; c.ww(0xC07EEFF8,b.time)
        if n==3: put(4)
        if n==6: put(0)
        if n>60: raise End
        return 0
    c.hooks[0xc028d128]=nap
    try: c.call(b.tasks[0][2],sp=0xCE800000,limit=9000000)
    except End: pass
    print('sleeps',set(x for x,_ in seen),'worn at each',[w for _,w in seen][:12],'written',[w[2] for w in b.wrote])
elif PART=='chip':
    from emulator import T,image
    base,own=0xC05E3814,0xC9000000
    for prof in (0xC061AF34,0xC066AAD4):          # a film profile of each of the camera's two kinds
        o=[]
        for n in range(N):
            c=T(image()); d=bytearray(c.mem(prof,0x7F90)); at=filters.PLACE+(5*filters.CUBE if d[0xE4E] else 0)
            for i in range(5): struct.pack_into('<I',d,0xE54+26*i,at+i*filters.CUBE)          # as 0xC01B278C does it
            c.put(own,bytes(d)); c.put(0xC0CD2640,c.mem(base,0x1E34)); c.ww(0xC09B5614,0xC0CD2640); c.ww(0xC0CA56B0,0xCA000000); c.ww(0xC0CA56B8,0xCA010000); c.put(filters.PLACE,FILES[0])
            for f in (0xC028D24C,0xC028E864): c.hooks[f]=lambda c:0
            c.hooks[0xC0400F14]=lambda c:1; go=lambda:(c.wb(0xC0CA56AC,0),c.call(0xC030B251,0,300,300,6000,4096,7000,own+0x4BA,limit=6000000),c.rb(0xC0CA56AC))[2]
            c.call(0xC030B181); [go() for _ in range(5)]; quiet=go(); c.put(filters.PLACE,FILES[n]); c.call(0xC030B181); sent=go(); out=c.mem(0xCA000000,filters.CUBE); o.append((quiet,sent,any(out==FILES[n][i*filters.CUBE:(i+1)*filters.CUBE] for i in range(10))))
        print('profile %x'%prof,'quiet before, sent after, the filter\'s own cube:',o)
elif PART=='camera':
    b=start(); c=b.c; sc=0xC0A99980; ef=0xC0A99A60
    for i in range(39): c.ww(sc+4*i,(0,1,1,0,0,1,1,0)[i] if i<8 else 255)
    for i in range(24): c.ww(ef+4*i,1 if i==7 else 255)
    b.tap(X,Y_); b.go(300); print('worn',wears(b,1),'scenes that want the other set',sum(c.rw(sc+4*i)==1 for i in range(39))+sum(c.rw(ef+4*i)==1 for i in range(24)),'the rest as it was',c.rw(sc+4*20)==255 and c.rw(ef)==255)
    b.store(filters.PLACE&~4095,bytes(4096)); c.ww(SETS+4,1); b.go(200); print('after the camera had put in its own: filter is back',wears(b,1),c.rw(SETS+4)==0,bad(b))
print('%.0f s'%(time.time()-t0))
