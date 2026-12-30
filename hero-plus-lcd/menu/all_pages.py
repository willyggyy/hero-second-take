"""every settings page with all its pages below, one sheet, laid over a bright picture: a gap would show: python all_pages.py OUT.png [PART PARTS]"""
import sys
from preview import *
from live_menu import open_page,message
from pages import *
def starts():
    o=[]
    for a in range(0xC0775700,0xC077F000,4):
        w=struct.unpack_from('<6I',EL.MAIN,a-EL.B)
        if w[0]==26 and w[1]<6 and w[2]==0 and (w[3]==0 or ok(w[3])) and w[4]==0 and 1<=word(a+24)<=40 and word(a+28)<5000: o.append(a)
    return o
def look(s): return str(s.shown())+str(s.places())
def walk(a,most=6):
    s=open_page(a,prepare=ready); o=[]; seen=set()
    while look(s) not in seen and len(o)<most and len(s.shown())>3:
        seen.add(look(s)); o.append((hex(a)[2:]+' %d'%(len(o)+1),s.shown(),scenery(False),s.places())); s.c.hooks[0xc0379ea0]=lambda c:0
        if not any(e in (366,369) for e,_ in s.shown()): break
        message(s,0xd8800004); message(s,0xd8800304)
    return o
if __name__=='__main__':
    P=starts(); i,n=(int(x) for x in sys.argv[2:4]) if len(sys.argv)>3 else (0,1); P=P[i::n]; out=[]
    for a in P:
        try: out+=walk(a)
        except Exception as e: print(hex(a),e)
    print(len(P),len(out)); sheet(out,new_raw(),sys.argv[1],cols=8,zoom=1)
