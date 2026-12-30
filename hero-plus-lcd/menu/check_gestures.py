"""the gestures between whole pages, through the camera's own functions: python check_gestures.py PART
walk0 walk3 walk4 walk5   every way in one mode: what the camera is told, where it ends, that nothing clicks, how the copy differs from the real page
back0 back3               a finger that comes back, or goes only a little: nothing may be told
taps0..taps3              taps, two taps, long presses on the main screen and the mode menu: the camera hears the same as without the program
trouble                   no card, no answer, slow answer, recording that begins while the finger moves, recording
memory                    without memory for pictures, without the copies, settings 1 and 0
any number                a finger that does anything"""
import random,time
from whole_bench import *
def same(b): d=b.frames[-1]; return b.var('state')==0 and b.var('hold')==0 and b.var('dir')==0 and d[2]==b.var('last')&M and (d[1]==b.picture).all()
def quiet(b): return b.var('silent')==b.var('turned') or b.time-b.var('tturn')>=1500
WAY={'left':1,'right':2,'up':3,'down':4}
SENT={'left':['0xd8800301'],'right':['0xd8800300'],'up':['0xd880022a'],'down':['0xd8800300','0xd8800306'],'back':['0xd8800006','0xd8800306'],'shut':['0xd8800304']}
SETS={0:'set16',3:'set17',4:'set18',5:'set19'}
bad=lambda b:[x for x in b.s.said if 'STOP' in x]
def walk(m):
    b=Whole(m); wrong=0
    def go(f,name,to):
        nonlocal wrong
        n=len(b.handled); k=len(b.frames); c=b.beeps; f(); own=[x for x in b.frames[k:] if x[2]>=0xC9000000]; offs=[x[4] for x in own]; full=[x for x in own if x[4]==(240 if name in('up','down') else 320)]
        ok=b.scene()==to and [x[1] for x in b.handled[n:]]==SENT[name] and same(b) and quiet(b) and b.beeps==c and offs==sorted(offs); wrong+=not ok
        if not full: print(name,'to',b.scene(),'WRONG: no picture all the way',[x[1] for x in b.handled[n:]],offs,b.log[-3:],{k:b.var(k) for k in ('state','zone','dir')},'touch on',b.c.rb(b.c.rw(0xc082f6ac)+178)); return
        copy=(full[0][1]!=b.picture); w=np.argwhere(np.rot90(copy,1)); print('%-5s'%name,'to',b.scene(),'right' if ok else 'WRONG','pictures',len(own),'copy differs in',len(w),'points',(tuple(w.min(0)),tuple(w.max(0))) if len(w) else '','last own picture is the page',(own[-1][1]==b.picture).all(),flush=True)
    go(b.left,'left',SETS[m])
    if m in (0,5): b.tap(160,150); print('   a list below, depth',b.c.rw(0xc0877e98)); go(b.right,'back',SETS[m])
    go(b.right,'back','main'); go(b.right,'right','modes'); go(b.left,'shut','main'); go(b.down,'down','set3')
    b.swipe(200,[205,196,186,175,163,150,137,124,112,102,94]); b.go(300)
    go(b.right,'back','main'); go(b.up,'up','play'); print('mode',m,'wrong',wrong,bad(b))
def back(m):
    b=Whole(m); wrong=n_=0; r=random.Random(m)
    def away(dx,dy,x,y,why):
        nonlocal wrong,n_
        n=len(b.handled); p=b.scene(); k=len(b.frames); v=b.beeps
        out=[12,20,26,30,24][:r.randrange(2,6)]; b.touch(1,x,y)
        for s in out: x+=dx*s; y+=dy*s; b.go(16); b.touch(2,x,y)
        while why=='back' and (out and len(out)>0):
            s=out.pop(); x-=dx*s; y-=dy*s; b.go(16); b.touch(2,x,y)
        if why=='slow': b.go(300); b.touch(2,x,y); b.go(60); b.touch(2,x,y)
        b.go(16); b.touch(4,x,y); b.go(900); n_+=1; ok=len(b.handled)==n and b.scene()==p and same(b) and quiet(b) and b.beeps==v; wrong+=not ok
        if not ok: print('WRONG',p,(dx,dy),why,b.handled[n:],b.scene(),same(b))
    for i in range(3):
        for dx,dy,x,y in ((-1,0,280,120),(1,0,40,120),(0,-1,160,200),(0,1,160,40)): away(dx,dy,x,y,'back')
    b.right(); assert b.scene()=='modes'
    for i in range(3): away(-1,0,280,120,'back')
    for d in ((1,0,40,120),(0,-1,160,200),(0,1,160,40)): away(*d,'far')           # ways that mean nothing there
    b.left(); b.down(); assert b.scene()=='set3'
    for i in range(3): away(1,0,40,120,'back')
    away(-1,0,280,120,'far'); print('mode',m,'fingers that came back or meant nothing',n_,'wrong',wrong,bad(b))
def taps(k):
    """the same fingers with and without the program"""
    r=[]
    for how in (0,2):
        q=random.Random(k); b=Whole((0,3,4,5)[k],how=how); got=[]; o=b.deliver; b.deliver=lambda m,p:(got.append((hex(m),p)),o(m,p))
        if how==0: b.deliver=lambda m,p,o=o,b=b,got=got:(lambda m:(got.append((hex(m),p)),o(m,p)))(0xd880032a if m==0xd8800304 and b.scene()=='modes' else m)          # the fifth tile is a switch now and does not close the menu: the one wanted difference
        for i in range(70):
            x,y=q.randrange(320),q.randrange(240); kind=q.choice(('tap','tap','two','long','wobble'))
            if b.app=='main' and i%7==0: x,y=(20,220) if q.random()<.5 else (300,220)         # the two buttons
            at=lambda x,y:next((i for i in range(b.c.rw(0xc0801708)) if (lambda t,o,l,r:l<=x<=r and t<=y<=o)(*[b.c.rw(0xc0801740+28*i+4*j) for j in (2,3,4,5)])),None); still=len({at(min(319,max(0,x+u)),min(239,max(0,y+v))) for u in (-2,0,2) for v in (-2,0,2)})>1          # at the edge of a button a trembling finger is not the same twice
            for j in range(2 if kind=='two' else 1):
                b.touch(1,x,y); b.go(q.choice((30,60,90)))
                if kind in('wobble','long'):
                    for u in range(60 if kind=='long' else 4): u,v=q.randrange(-1,2),q.randrange(-1,2); b.touch(2,*((x,y) if still else (min(319,max(0,x+u)),min(239,max(0,y+v))))); b.go(20)
                b.touch(4,x,y); b.go(q.choice((60,90,120)))
            b.go(700); got.append(b.scene())
            if b.app!='main': b.which=0; b.main((0,3,4,5)[k]); b.starts.clear(); b.todo.clear(); b.go(100)
        r.append((got,b.beeps,b.log))
    n=sum(1 for x in r[0][0] if isinstance(x,tuple)); two=sum(1 for x in r[0][0] if x[0]=='0xd880022a'); strip=lambda g:[x if isinstance(x,str) else x[0] for x in g]; A,B_=strip(r[0][0]),strip(r[1][0]); first=next((i for i,(x,y) in enumerate(zip(A,B_)) if x!=y),None)
    print('taps',k,'messages',n,'of them two taps',two,'the same',strip(r[0][0])==strip(r[1][0]),'also the places',r[0][0]==r[1][0],'clicks',r[0][1],r[1][1],'scenes',sorted(set(x for x in r[0][0] if isinstance(x,str))),'' if first is None else (A[max(0,first-6):first+5],B_[max(0,first-6):first+5]))
def trouble():
    def say(t,b,n): print('%-44s'%t,'told',[x[1] for x in b.handled[n:]],'ends at',b.scene(),'rest',same(b),'silent',quiet(b),bad(b),flush=True)
    b=Whole(0); b.playback=False; b.up(end=2500); say('up without a card',b,0)
    b=Whole(0); b.change=lambda c:0; b.c.hooks[0xc0368e3a]=lambda c:0; b.left(end=4000); say('settings never come',b,0); b.down(end=4000); say('camera settings never come',b,1); print('   (the camera itself stays in its mode menu then)')
    for t in (20,900,2200,4000): b=Whole(0,switch=t); b.left(end=6000); say('settings after %d ms'%t,b,0); n=len(b.handled); b.right(end=6000); say('  and back',b,n)
    for name,steps,x,y in (('left',[(-20,0)]*8,280,120),('up',[(0,-20)]*7,160,215),('right',[(20,0)]*8,40,120),('down',[(0,20)]*7,160,25)):
        b=Whole(0); b.touch(1,x,y)
        for i,(dx,dy) in enumerate(steps):
            x+=dx; y+=dy; b.go(16)
            if i==4: b.nested(lambda:(b.c.call(0xc0414c5e|1,sp=0xCD000000),b.own(0xc03770ca,2),b.own(0xc03eb234,40,0,0),b.paint()))          # what the camera does when recording begins
            b.touch(2,x,y)
        b.go(16); b.touch(4,x,y); b.go(1500); say('recording begins during '+name,b,0); r=[]
        n=len(b.handled); k=len(b.frames); getattr(b,name)(); say('  and the same finger while it records',b,n); print('   pictures of our own',sum(f[2]>=0xC9000000 for f in b.frames[k:]))
    b=Whole(0); b.left(); b.c.ww(b.base+b.sym['turned'],b.var('silent')+1); b.c.ww(b.base+b.sym['tturn'],b.time-1600); k=b.beeps; b.tap(160,150); print('   a page that never turned: the next tap clicks',b.beeps==k+1)
    b=Whole(0); b.c.wb(SETTINGS+160+18,0); b.left(); say('touch switched off in the settings',b,0)
    b=Whole(0); b.c.ww(STATE_+76,0); b.up(); say('playback not possible now',b,0); n=len(b.handled); b.left(); say('  settings all the same',b,n)
def memory():
    for room,how,t in ((100000,2,'no pictures'),(212000,2,'two pictures, no copies'),(260000,2,'three pictures, no copies'),(1<<20,1,'setting 1'),(1<<20,0,'setting 0')):
        b=Whole(0,room=room,how=how); o=[]
        for f in ('left','right','right','left','down','right','up'): n=len(b.handled); getattr(b,f)(); o.append((f,b.scene(),len(b.handled)-n))
        print('%-26s'%t,'pictures',b.var('frames'),'copies',bool(b.var('covers')),o,'rest',same(b),'silent',quiet(b),'clicks',b.beeps,bad(b),flush=True)
def real():
    """one way with the program's own drawing instead of the quick one"""
    r=[]
    for quick in (True,False): b=Whole(0,quick=quick); b.go(100); b.go_way(40,120,[(40,0),(60,1),(50,1)]); r.append(b)
    a,b=r; print('own drawing: pictures',len(a.frames),len(b.frames),'the same',all((x[1]==y[1]).all() for x,y in zip(a.frames,b.frames)),b.scene(),same(b))
def anything(seed):
    r=random.Random(seed); b=Whole(r.choice((0,3,4,5)),switch=r.choice((30,150,400,900)),draw=r.choice((10,40,90,200))); t=time.time(); n=wrong=0; seen={}
    while time.time()-t<25:
        x,y=r.randrange(320),r.randrange(240); a=r.random()*6.283; v=r.uniform(0,26); b.touch(1,x,y)
        for i in range(r.randrange(0,16)):
            v=max(0,v+r.uniform(-5,5)); a+=r.uniform(-.25,.25); x=int(min(319,max(0,x+v*np.cos(a)))); y=int(min(239,max(0,y+v*np.sin(a)))); b.go(r.choice((8,16,16,33))); b.touch(2,x,y)
        b.go(10)
        if r.random()<.05: b.go(400)
        b.touch(4,x,y); b.go(r.choice((0,30,300,1500))); n+=1; seen[b.scene()]=seen.get(b.scene(),0)+1
        if not b.todo and not b.starts:
            b.go(1700)
            if not b.todo and not b.starts and not (same(b) and quiet(b)): wrong+=1; print('not at rest',b.scene(),{k:b.var(k) for k in ('state','hold','dir','silent','turned')},b.handled[-4:]) if wrong<4 else 0
        if b.app=='play' or r.random()<.02: b.go(5000); b.nested(lambda:b.main(r.choice((0,3,4,5)))); b.go(200)
    b.go(5000); print('seed',seed,n,'touches,',len(b.frames),'pictures,',len(b.handled),'messages, not at rest',wrong,'at the end',same(b),'pages',seen,bad(b)[:3])
if __name__=='__main__':
    p=sys.argv[1]; k=p.rstrip('0123456789'); d=int(p[len(k):] or 0); {'walk':lambda:walk(d),'back':lambda:back(d),'taps':lambda:taps(d),'trouble':trouble,'memory':memory,'real':real,'':lambda:anything(d)}[k]()
