"""the program's own way of putting a page over another one against the quick one of the bench: python check_sheet.py 1..6 (left, right, up, down, back, shut)"""
from whole_bench import *
w=int(sys.argv[1]); b=Whole(0); c=b.c; S=b.sym; put=lambda n,v:c.ww(b.base+S[n],v&M); rnd=np.random.default_rng(w); b.go(100); steps=[]; ok=n=0; end=240 if w in (3,4) else 320
def picture(a): c.put(a,(rnd.integers(1,256,81920)*(rnd.random(81920)<.6)).astype(np.uint8).tobytes())
picture(b.var('memory')&M); picture(FB[0]); real=b.base+S['sheet']
for d in (0,1,3,4,7,8,9,31,64,end//2,end-9,end-8,end-1,end):
    for cover,fresh in ((-1,0),(w%11,0),(0,FB[0])):
        r=[]; put('dir',w); put('off',d); put('cover',cover); put('fresh',fresh)
        for quick in (0,1):
            put('slot',1); k=c.count; hook=c.hooks.pop(real); keep=c.r[:]
            if quick: b.sheet(c); c.r[:]=keep
            else: b.nested(lambda:c.call(real,limit=3000000)); steps.append(c.count-k)
            c.hooks[real]=hook; at=(b.var('memory')&M)+2*81920; r.append(np.frombuffer(c.mem(at,81920),np.uint8).reshape(320,256)[:,:240].copy()); c.put(at,bytes(81920))
        n+=1; ok+=np.array_equal(*r)
        if not np.array_equal(*r): x=np.argwhere(r[0]!=r[1]); print('different: way',w,'off',d,'cover',cover,'fresh',bool(fresh),len(x),x[0],x[-1])
print('sheet',w,'the same as the quick one',ok,'of',n,'instructions',min(steps),max(steps))
