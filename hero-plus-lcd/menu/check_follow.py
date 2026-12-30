"""taps, swipes and broken-off swipes on the settings pages, with slow and quick drawing, without memory, and with a finger that does anything: python check_follow.py [part]"""
import random,time
from follow_bench import *
from emulator import s32
def same(b):
    """at rest: nothing held, the screen shows the camera's newest picture, and that is the page as the menu has it"""
    d=b.frames[-1]; return b.var('state')==0 and b.var('hold')==0 and d[2]==b.var('last')&M and (d[1]==b.picture).all()
PAGES=(0xc0776c1c,0xc0775850,0xc0776324,0xc0777570,0xc07787dc,0xc07792e8,0xc0778158)
UP=[205,196,186,175,163,150,137,124,112,102,94]; DOWN=[70,79,90,101,114,128,141,154,166,175,181]; BIT=[200,195,190,184,180,176,174,172]
sent=lambda b,n:[m for _,m in b.handled[n:]]
def taps():
    b=Bench(0xc0776c1c); 
    for y,k in ((140,1),(207,2),(75,None)):
        n=len(b.handled); f=len(b.frames); b.tap(160,y); print('tap at',y,sent(b,n),'expected area',k,'rest',same(b),'clicks so far',b.beeps)
    n=len(b.handled); b.tap(60,20); print('leave button',sent(b,n)); 
    b=Bench(0xc0776c1c); n=len(b.handled); b.touch(1,160,140); [ (b.go(30),b.touch(2,160,140+i%3)) for i in range(20)]; print('held',sent(b,n)); b.touch(4,160,141); b.go(300); print('let go',sent(b,n))
def spot(b): c=b.c; return c.rw(0xC0877EB4),max(0,s32(c.rw(0xC0877E94)))          # the camera's own words: first row on the screen, chosen row
def pages(k):
    for a in PAGES[k::2]:
        b=Bench(a,quick=True); o=[]; b.swipe(200,UP); b.swipe(200,DOWN)       # the day page starts without a date here
        for turn_ in range(6):
            before=b.look(); n=len(b.handled); b.swipe(200,BIT); o.append(('broken off',b.look()==before,same(b),len(sent(b,n))))
            n=len(b.handled); b.swipe(200,[r+0 for r in reversed(BIT)]); o.append(('broken off downwards',b.look()==before,same(b),len(sent(b,n))))
            f=UP if turn_<3 else DOWN; top=spot(b); n=len(b.handled); b.swipe(200,f); m=len(sent(b,n)); now=spot(b); o.append(('next' if turn_<3 else 'back',b.look()!=before and m==2 and (now>top)==(turn_<3) if m else b.look()==before and now==top,same(b),m))
        bad=[x for x in o if not(x[1] and x[2])]; print(hex(a),len(o),'swipes, wrong:',bad,'turned',[x[3]//2 for x in o[2::3]],'clicks',b.beeps,[x for x in b.s.said if 'STOP' in x or 'ssert' in x][:2])
def ends(k):
    """every list of the camera: swipes to its end and back.  What the pages are and where they end comes from the camera's own menu, which goes round in a circle"""
    import all_pages as A
    wrong=lists=turns=0
    for a in A.starts()[k::4]:
        lists+=1; s=A.open_page(a,prepare=A.ready); s.c.hooks[0xc0379ea0]=lambda c:0; at=lambda s:(str(s.shown()),str(s.places()))
        if not any(e in (366,369) for e in s.on): continue
        for i in range(40):                # to the start of the circle: the page after which the camera begins again
            top=s.c.rw(0xC0877EB4),max(0,s32(s.c.rw(0xC0877E94))); A.message(s,0xd8800004); A.message(s,0xd8800304)
            if (s.c.rw(0xC0877EB4),max(0,s32(s.c.rw(0xC0877E94))))<=top: break
        ring=[]
        while at(s) not in ring and len(ring)<40: ring.append(at(s)); A.message(s,0xd8800004); A.message(s,0xd8800304)
        b=Bench(a,quick=True); me=lambda:at(b.s)
        for i in range(40): b.swipe(200,DOWN)if spot(b)!=(0,0) else 0          # some lists open in the middle, at the value that is set
        b.swipe(200,UP); b.swipe(200,DOWN); b.beeps=0; o=[me()]; tops=[spot(b)]
        while len(o)<50:
            n=len(b.handled); b.swipe(200,UP)
            if not sent(b,n): break
            o.append(me()); tops.append(spot(b))
        still=me()==o[-1] and same(b); good=[x==y for x,y in zip(o,ring)]; down=[]
        while len(down)<50:
            n=len(b.handled); b.swipe(200,DOWN)
            if not sent(b,n): break
            down.append(spot(b))
        back=[tops[-1]]+down; ok=len(o)==len(ring) and all(good) and still and tops==sorted(set(tops)) and back==sorted(set(back),reverse=True) and back[-1]==(0,0) and me()==ring[0] and same(b) and not b.beeps; turns+=len(o)+len(down)-1
        if not ok: wrong+=1; print(hex(a),'WRONG pages',len(o),'camera',len(ring),good,'first rows',tops,back,'clicks',b.beeps,[x for x in b.s.said if 'STOP' in x or 'ssert' in x][:2])
    print('ends',k,lists,'lists',turns,'pages turned, wrong',wrong)
def frame():
    """the program's own way of putting two pages together against the quick one, for many shifts; and how much work it is"""
    b=Bench(0xc0776c1c); c=b.c; ok=0; b.go(100); S=b.sym; put=lambda n,v:c.ww(b.base+S[n],v&M); rnd=np.random.default_rng(1); steps=[]
    for a in (FB[0],FB[1],b.var('memory')&M): c.put(a,rnd.integers(0,256,81920,np.uint8).tobytes())
    put('last',FB[0]); shifts=[0,1,2,3,4,5,31,32,33,64,97,100,150,195,196,197,198]
    T=[(d*s,m) for d in shifts for s in (1,-1) for m in (0,1)]
    for d,m in T:
        put('off',d); put('more',m); put('flips',5); put('first',4); r=[]
        for f in (0,1):
            put('slot',1); n=c.count
            if f: b.nested(lambda:c.call(b.base+S['frame'],limit=900000)); steps.append(c.count-n)
            else: keep=c.r[:]; b.frame(c); c.r[:]=keep
            r.append(c.mem((b.var('memory')&M)+2*81920,81920)); c.put((b.var('memory')&M)+2*81920,bytes(81920))
        same_=all(np.array_equal(np.frombuffer(r[0],np.uint8).reshape(320,256)[:,:240],np.frombuffer(x,np.uint8).reshape(320,256)[:,:240]) for x in r[1:]); ok+=same_
    print('frame: the same as the quick one',ok,'of',len(T),'instructions',min(steps),max(steps),'and',81920//1024,'KB copied')
def others():
    b=Bench(0xc07764f4); f=len(b.frames); n=len(b.handled); before=b.look(); b.swipe(200,UP); offs=[x[4] for x in b.frames[f:]]; print('page without a next one: messages',sent(b,n),'gives way by',max(offs),'and comes back',same(b),b.look()==before)
    b=Bench(0xc077ad10); n=len(b.handled); b.tap(94,137); print('question "delete all?": tap on cancel',sent(b,n)); b=Bench(0xc077ad10); n=len(b.handled); f=len(b.frames); b.swipe(100,UP); print('  swipe there goes to the camera as before',sent(b,n),'own pictures',sum(x[2]>0xC9000000 for x in b.frames[f:]))
    for room,how in ((100000,2),(210000,2),(1<<20,1),(1<<20,0)):
        b=Bench(0xc0776c1c,how=how,room=room); f=len(b.frames); n=len(b.handled); b.swipe(200,UP); print('memory',room,'setting',how,'-> pictures of our own',b.var('frames'),'messages',sent(b,n),'own pictures shown',sum(x[2]>0xC9000000 for x in b.frames[f:]),'rest',same(b))
    for draw in (5,30,120,250,450,900):
        b=Bench(0xc0776c1c,draw=draw,quick=True); before=b.look(); n=len(b.handled); b.swipe(200,UP); b.go(2000); x=(b.look()!=before,same(b)); b.swipe(200,[205,170,130]); b.go(2000); y=same(b); before=b.look(); b.swipe(200,BIT); b.go(3000); print('drawing takes',draw,'ms: next',x,'flick',y,'broken off',b.look()==before,same(b))
def elsewhere():
    """questions: the camera must hear exactly the same with and without the program.  Main screen and mode menu have gestures: check_gestures.py taps0..3"""
    for name,a,op in (('question',0xc077ad10,None),('question 2',0xc0777b8c,None)):
        r=[]
        for how in (0,2):
            q=random.Random(5); b=Bench(a,how=how,quick=True,quiet=True,opener=op); b.todo.clear(); got=[]; b.c.hooks[0xc0379ea0]=lambda c:(got.append((b.time,hex(c.r[0]),c.r[1],hex(c.r[2]))),0)[1]
            for i in range(60):
                x,y=q.randrange(320),q.randrange(240); b.touch(1,x,y)
                for k in range(q.randrange(6)): x=min(319,max(0,x+q.randrange(-30,31))); y=min(239,max(0,y+q.randrange(-30,31))); b.go(16); b.touch(2,x,y)
                b.go(16); b.touch(4,x,y); b.go(50)
            r.append(got)
        print(name,'areas',b.c.rw(0xc0801708),'messages',len(r[0]),'the same with the program',r[0]==r[1])
def anything(seed):
    r=random.Random(seed); b=Bench(r.choice(PAGES),draw=r.choice((10,40,90,200)),quick=True,quiet=True); t=time.time(); n=0; wrong=0
    while time.time()-t<18:
        x,y=r.randrange(140,320),r.randrange(0,240); b.touch(1,x,y); v=r.uniform(-14,14)
        for i in range(r.randrange(0,14)):
            v+=r.uniform(-5,5); y=int(min(239,max(0,y+v))); b.go(r.choice((8,16,16,33))); b.touch(2,x,y)
        b.go(10)
        if r.random()<.97: b.touch(4,x,y)
        else: b.go(300); b.touch(4,x,y)
        b.go(r.choice((0,30,900))); n+=1
        if not b.todo:
            b.go(900)
            if not same(b): wrong+=1
    b.go(3000); print('seed',seed,n,'touches,',len(b.frames),'pictures, not at rest',wrong,'at the end',same(b),[x for x in b.s.said if 'STOP' in x or 'ssert' in x][:3])
if __name__=='__main__':
    p=sys.argv[1]; {'taps':taps,'pages0':lambda:pages(0),'pages1':lambda:pages(1),**{'ends%d'%k:lambda k=k:ends(k) for k in range(4)},'others':others,'frame':frame,'elsewhere':elsewhere}.get(p,lambda:anything(int(p)))()
