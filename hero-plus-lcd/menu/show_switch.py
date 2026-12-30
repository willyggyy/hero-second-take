"""the mode menu with the stabiliser on, while a finger is on the switch, and off: python show_switch.py OUT.png"""
from whole_bench import *
b=Whole(0,steady=1); b.right(); o=[b.image(b.frames[-1][1])]; b.touch(1,110,214); [(b.go(40),b.touch(2,110,214)) for _ in range(10)]; b.go(100); o.append(b.image(b.frames[-1][1])); b.touch(4,110,214); b.go(500); o.append(b.image(b.frames[-1][1]))
s=Image.new('RGB',(3*330+10,260),(236,238,241)); [s.paste(q,(10+330*i,10)) for i,q in enumerate(o)]; s.save(sys.argv[1])
