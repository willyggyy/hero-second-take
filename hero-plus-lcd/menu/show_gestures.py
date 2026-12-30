"""pictures of the gestures as the chip would show them: python show_gestures.py OUT.png [OUT.gif]"""
from whole_bench import *
from PIL import ImageFilter
VIEW=scenery(False)
class Shown(Whole):
    def paint(self):
        """mode sign and battery as they are when nothing records or charges"""
        if getattr(self,'app','')=='main':
            for e,p in ((9,1111),(4,1368)):
                if e in self.s.on: self.s.pic[e]=p
        super().paint()
def film(b,k=0,finger=True):
    o=[]
    for t,d,a,f,off in b.frames[k:]:
        im=b.image(d,VIEW)
        if f and finger: g=ImageDraw.Draw(im,'RGBA'); g.ellipse((f[0]-14,f[1]-14,f[0]+14,f[1]+14),fill=(255,255,255,70),outline=(255,200,0,255),width=3)
        o.append((t,im,off,a>=0xC9000000))
    return o
if __name__=='__main__':
    parts=[]
    def add(b,name,f): k=len(b.frames)-1; f(); parts.append((name,film(b,k)))
    b=Shown(0); b.go(300); add(b,'主畫面往左滑：這個模式的設定',b.left); add(b,'設定頁往右滑：回到主畫面',b.right); add(b,'主畫面往右滑：選模式',b.right); add(b,'模式選單往左滑：關掉',b.left); add(b,'主畫面往下滑：相機設定',b.down); b.right(); add(b,'主畫面往上滑：看剛拍的',b.up)
    s=Image.new('RGB',(5*330+10,len(parts)*280+10),(236,238,241)); g=ImageDraw.Draw(s); font=ImageFont_(20)
    for r,(name,F) in enumerate(parts):
        own=[i for i,x in enumerate(F) if x[3]]; pick=[0,own[4],own[7],own[len(own)*2//3],own[-1] if '往上' in name else len(F)-1]; g.text((14,10+280*r),name,font=font,fill=(20,24,30))
        for k,i in enumerate(pick): s.paste(F[i][1],(10+330*k,38+280*r))
    s.save(sys.argv[1])
    if len(sys.argv)>2:
        F=[x for _,f in parts for x in f]; T=[x[0] for x in F]; F[0][1].save(sys.argv[2],save_all=True,append_images=[x[1] for x in F[1:]],duration=[min(900,max(20,T[i+1]-T[i])) if i+1<len(F) else 900 for i in range(len(F))],loop=0)
    print([(n,len(f)) for n,f in parts])
