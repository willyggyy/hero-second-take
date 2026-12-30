"""pages with the new pictures, put together by the camera's own page functions: python preview.py OUT.png"""
import sys
from try_pages import *
import more_pictures as N, style as Y
def new_raw():
    """all 1,380 pictures packed for the card, the new ones in place of the old.  Kept in a file as long as the scripts that draw them stay the same"""
    import hashlib,pickle
    here=Path(__file__).resolve().parent; mark=hashlib.sha256(b''.join((here/f).read_bytes() for f in ('style.py','letters.py','words.py','layout.py','new_pictures.py','more_pictures.py','pics.py','filters.py'))).hexdigest(); keep=here/'made'/('pictures-arrows.bin' if L.ARROWS else 'pictures.bin')
    if keep.exists():
        m,r=pickle.loads(keep.read_bytes())
        if m==mark: return r
    r=list(RAW)
    for i,im in N.make().items(): r[i]=Y.raw(im)
    keep.parent.mkdir(exist_ok=True); keep.write_bytes(pickle.dumps((mark,r))); return r
import layout as L
PATCH=L.patches()
def ready(s):
    for a,v in PATCH.items(): s.c.ww(a,v)
def sheet(pages,raw,name,cols=3,zoom=2,rgb=Y.RGB,al=Y.ALPHA):
    n=-(-len(pages)//cols); W,H=320*zoom+16,240*zoom+40; s=Image.new('RGB',(W*cols+16,H*n+16),(236,238,241)); g=ImageDraw.Draw(s); f=ImageFont_(22)
    for k,(t,sh,ground,places) in enumerate(pages):
        x,y=16+W*(k%cols),16+H*(k//cols); g.text((x+4,y-2),t,font=f,fill=(20,24,30)); im=put_together(sh,raw,rgb,al,(0,0,0),places,**({'back':ground} if ground is not None else {})); s.paste(im.resize((320*zoom,240*zoom),Image.NEAREST),(x,y+28))
    s.save(name)
def ImageFont_(n):
    f=Y.ImageFont.truetype(Y.FONT,n); f.set_variation_by_axes([600]); return f
def scenery(bars=True):
    """a drawn picture in place of the camera's picture"""
    import math; im=Image.new('RGB',(320,240)); g=ImageDraw.Draw(im)
    for y in range(240):
        t=y/150; g.line([(0,y),(320,y)],(int(90+110*min(t,1)),int(150+60*min(t,1)),225) if y<150 else (int(60+(y-150)*.5),int(110-(y-150)*.3),70))
    g.polygon([(0,150),(60,85),(110,125),(170,60),(240,130),(290,95),(320,120),(320,152),(0,152)],(92,104,128)); g.polygon([(150,78),(170,60),(188,78),(176,84),(166,78)],(240,244,248)); g.polygon([(120,240),(156,152),(168,152),(215,240)],(120,112,104))
    if bars: g.rectangle((0,0,320,29),(0,0,0)); g.rectangle((0,210,320,240),(0,0,0))
    return im
def fixed(v,**q): v=dict(v); v.update({int(k[1:]):x for k,x in q.items() if x}); return [(e,v[e]) for e in layers(v) if not('_%d'%e in q and not q['_%d'%e])]
def common(new=True):
    from live_menu import open_page,message
    out=[]; do=ready if new else None
    def start():
        s=Screen(); s.c.wb(SETTINGS+160+18,1); s.c.wb(SETTINGS+6,1)
        if do: do(s)
        return s
    every=lambda s,v:{e:s.box(e) for e,_ in v}
    s=start(); s.run(0xc03eb234,40,0,0,limit=250000); m=fixed(s.shown(),_9=1111,_4=1368); out.append(('主畫面',m,scenery(),every(s,m)))
    s=start(); s.run(0xc03eacc8,0,1); v=fixed(m+s.shown()); out.append(('主畫面，點一下之後',v,scenery(),every(s,v)))
    import covers; s=covers.mode_menu(0,1); v=s.shown(); out.append(('模式選單',v,scenery(),every(s,v)))
    s=open_page(0xc0776c1c,prepare=do); out.append(('相機設定第一頁',s.shown(),scenery(False),s.places()))
    message(s,0xd8800004); message(s,0xd8800304); out.append(('往上滑一次',s.shown(),scenery(False),s.places()))
    s=open_page(0xc0777570,prepare=do); out.append(('螢幕休眠',s.shown(),scenery(False),s.places()))
    return out
if __name__=='__main__':
    sheet(common(),new_raw(),sys.argv[1])
