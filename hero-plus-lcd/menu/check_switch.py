"""the switch of the stabiliser in the mode menu, through the camera's own functions: python check_switch.py PART
tap       in every mode, on and off: the switch turns, one click, the picture is right, the menu stays open; then the other tiles still do what they did
off       no stabiliser, or another program's words in that place: shows off, a tap changes nothing
ways      a finger that comes down there and goes elsewhere, comes from elsewhere, stays long, taps twice, swipes: never turned by mistake
copy      the page that slides in shows the switch as it is
tiles     a tap on every other tile: the camera hears the same as without the program"""
import random,time
from whole_bench import *
PART=sys.argv[1]; ON,OFF,W=0x53544231,0x53544230,0xC0404260; X,Y_=56,214; t0=time.time()
bad=lambda b:[x for x in b.s.said if 'STOP' in x]
pic=lambda b:dict(b.s.shown()).get(300); word_=lambda b:b.c.rw(W)
right=lambda b:pic(b)==(654 if word_(b)==ON else 652) and dict(b.s.shown()).get(284)==359
rest=lambda b:b.var('state')==0 and b.var('hold')==0 and b.var('tile')==0 and (b.frames[-1][1]==b.picture).all()
def menu(mode=0,steady=1): b=Whole(mode,steady=steady); b.right(); assert b.scene()=='modes',b.scene(); b.handled.clear(); return b
if PART=='tap':
    for m in (0,3,4,5):
        for st in (1,0):
            b=menu(m,st); o=[right(b)]
            for i in range(4):
                v,k=word_(b),b.beeps; b.tap(X+20*i-30,Y_-12+8*i); b.go(300); o.append((word_(b)==v^1,b.beeps-k,right(b),b.scene(),rest(b)))
            print('mode',m,'starts',st,'all right:',o[0] and all(x==(True,1,True,'modes',True) for x in o[1:]),[x[1] for x in b.handled[:2]],bad(b))
    b.left(); print('closed by a finger:',b.scene(),'opened again:',(b.right(),b.scene(),right(b))[1:],hex(word_(b)))
elif PART=='off':
    for st,name in ((None,'no stabiliser'),(1,'another program there')):
        b=menu(0,st)
        if st: b.c.ww(W,0x2D2D2D20)
        v=word_(b); b.tap(X,Y_); b.go(300); print(name,'stays',word_(b)==v,'shows off',pic(b)==652,b.scene(),rest(b),bad(b))
elif PART=='ways':
    b=menu(); r=random.Random(5); n=wrong=0
    def stay(x,y,ms=500):
        """a finger that rests: the camera's touch chip goes on telling where it is"""
        for i in range(ms//20): b.go(20); b.touch(2,x+i%2,y)
    def see(name,want):
        global n,wrong
        b.go(900); n+=1; ok=word_(b)==want and rest(b) and right(b) if b.scene()=='modes' else word_(b)==want and rest(b); wrong+=not ok
        if not ok: print('WRONG',name,hex(word_(b)),hex(want),b.scene(),rest(b),pic(b),b.handled[-4:])
        if b.scene()!='modes': b.app!='main' and b.main(0); b.starts.clear(); b.scene()=='main' and b.right(); assert b.scene()=='modes',b.scene()
    for i in range(6):
        v=word_(b); b.touch(1,X,Y_); stay(X,Y_); b.go(100); assert dict(b.s.shown()).get(285)==360 or dict(b.s.shown()).get(284)==360,b.s.shown(); b.touch(4,X,Y_); see('long press turns',v^1)
        v=word_(b); b.touch(1,X,Y_); stay(X,Y_)
        for y in range(Y_,40,-20): b.touch(2,X,y); b.go(16)
        b.touch(4,X,40); see('held, then gone to another tile',v)
        v=word_(b); b.touch(1,60,40); stay(60,40)
        for y in range(40,Y_,20): b.touch(2,60,y); b.go(16)
        b.touch(4,60,Y_); see('from another tile to it',v)
        v=word_(b); b.go_way(104,Y_,[(-d,0) for d in (3,8,14,18,22,24,22,18,14)]); see('swipe that closes',v)
        v=word_(b); b.go_way(X,Y_,[(d,0) for d in (3,8,14,18,22,24)]); see('swipe that means nothing',v)
        v=word_(b); b.go_way(X,Y_,[(0,-d) for d in (3,8,14,18,22,24)]); see('swipe up that means nothing',v)
        v=word_(b); b.tap(X,Y_,50); b.tap(X,Y_,50); see('two taps',v)
        v=word_(b); [(b.touch(1,X,Y_),b.go(40),b.touch(4,X,Y_),b.go(60)) for _ in range(3)]; see('three quick taps',v^1)
    print('fingers',n,'wrong',wrong,'depth of messages',len(b.todo),bad(b))
elif PART=='copy':
    for m in (0,3,4,5):
        for st in (1,0):
            b=Whole(m,steady=st); b.go(100); k=len(b.frames); b.right(); own=[x for x in b.frames[k:] if x[2]>=0xC9000000]; print('mode',m,'switch',st,b.scene(),'own pictures',len(own),'the last of them is the page',(own[-1][1]==b.picture).all(),'right',right(b))
elif PART=='tiles':
    out=[]
    for how in (0,2):
        o=[]
        for x,y in ((55,50),(160,50),(55,140),(160,140),(268,40),(268,120),(268,200)):
            b=Whole(0,how=how); b.steady=0; b.tap(300,205); b.go(500); s=b.scene(); b.handled.clear(); b.log.clear(); b.tap(x,y); b.go(1500); o.append((s,[h[1] for h in b.handled],b.scene(),b.log and b.log[-1][1:],b.beeps))
        out.append(o)
    print('the same with the program',out[0]==out[1]); [print(' ',a,'' if a==c else c) for a,c in zip(*out)]
print('%.0f s'%(time.time()-t0))
