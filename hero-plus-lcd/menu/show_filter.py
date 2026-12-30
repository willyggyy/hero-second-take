"""the mode menu: camera's own colours, a finger on the filter, the next filter, two more, and a finger on the stabiliser: python show_filter.py OUT.png"""
from whole_bench import *
b=Whole(0,steady=1); b.right(); o=[]; see=lambda:o.append(b.image(b.frames[-1][1]))
def hold(x): b.touch(1,x,214); [(b.go(40),b.touch(2,x,214)) for _ in range(10)]; b.go(100); see(); b.touch(4,x,214); b.go(500); see()
see(); hold(160); b.tap(160,214); b.go(500); b.tap(160,214); b.go(500); see(); hold(50)
s=Image.new('RGB',(3*330+10,2*250+10),(236,238,241)); [s.paste(q,(10+330*(i%3),10+250*(i//3))) for i,q in enumerate(o)]; s.save(sys.argv[1]); print(len(o),[x for x in b.s.said if 'STOP' in x])
