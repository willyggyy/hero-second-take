"""two questions for a menu that follows the finger, answered with the camera's own code: does moving the screen's
start address work without drawing, and are moving fingers reported with their position"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'tools'))
from emulator import *
img=image()
def cam():
    c=T(img); c.said=[]; c.sent=[]
    c.hooks[0xc028d24c]=lambda c:(c.said.append(c.cstr(c.r[0])),0)[1]
    for f in (0xc0296ab4,0xc02c7e3c,0xc02c7e9c,0xc02c7afc,0xc03d23a8,0xc03d2408): c.hooks[f]=lambda c:0
    return c
rw=lambda c,a:int.from_bytes(c.mem(a,4),'little')
c=cam(); c.ww(0xc0823fd8,1); c.wh(0xc0a4489c+24,240)
for row in (0,1,2,160,320): c.call(0xc01807cc|1,0,0xc5000000+row*240,0); print('row',row,'address',hex(rw(c,0xc0a449a4)),'pitch',rw(c,0xc0a449a8)&0xffff,'instructions',c.count,c.said)
c=cam()
def post(c): c.sent.append((hex(c.r[0]),hex(c.r[1]),hex(c.r[2]))); return 0
c.hooks[0xc0379ea0]=post; c.hooks[0xc0414f88]=lambda c:0
c.ww(0xc05bd2d8,0xffffffff); c.ww(0xc05bd2dc,0xffffffff); c.ww(0xc05bd2e0,0xffffffff)
for kind,x,y in ((1,300,120),(2,280,121),(2,240,122),(2,150,122),(4,150,122)):
    n=len(c.sent)
    try: c.call(0xc0414caa|1,0,kind,0,x,y); q='x,y kept %d,%d'%(rw(c,0xc0801720),rw(c,0xc0801724))
    except Exception as e: q=repr(e)
    print('kind',kind,(x,y),q,'message to the menu',c.sent[n:],c.said)
