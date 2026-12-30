"""the colour files for the filters of the menu: python filters.py            -> dict for card.py
                                            python filters.py OUT.png FILM.png  all filters on a picture
The camera keeps five colour cubes for films and five for photos, one behind the other: 10 x 17,536 bytes from 0xC0A6EC80.  A filter is one file with all ten.  Each is the camera's
own cube with the filter of the HERO3 app (../../app/index.html, LOOKS and grader) put behind the camera's tone curve: value -> curve -> filter -> curve backwards."""
import json,re,struct,subprocess,sys
from pathlib import Path
import numpy as np
from pics import romfile
HERE=Path(__file__).resolve().parent; APP=HERE.parents[1]/'app'/'index.html'
NAMES=[('std0','原色'),('vivid','鮮明'),('clear','清透'),('leica','萊卡'),('film','電影'),('negative','底片'),('mono','黑白'),('sea','水下'),('flat','平光')]          # number of the file, and the order in the menu
CUBE=17536; HEAD=128; TAIL=HEAD+4*4096; PLACE=0xC0A6EC80; ALL=10*CUBE
def curve():
    """the tone curve that the camera starts with (0xC05E3814, copied by 0xC02A3748); all its profiles keep to it in every light"""
    from layout import MAIN,B
    c=np.frombuffer(MAIN,'<u2',256,0xC05E3814+0x50C-B).astype(int); assert c[0]==0 and c[255]>1015 and (np.diff(c)>=0).all(),c
    return c
def stock(): return [romfile('A5S_CC_3d_color_0_%s_%d.bin'%(k,i)) for k in ('video','still') for i in range(5)]
JS='''
const fs=require('fs'); const q=JSON.parse(fs.readFileSync(0,'utf8'));
%s
const T=q.curve, N=T.length-1;
const along=v=>{ v=clamp(v)*N; const i=Math.min(v|0,N-1); return (T[i]+(T[i+1]-T[i])*(v-i))/1023; };
const back=v=>{ v=clamp(v)*1023; let i=0; while (i<N-1&&v>T[i+1]) i++; return (i+(v-T[i])/Math.max(1e-6,T[i+1]-T[i]))/N; };
const see=Array.from({length:1024},(_,i)=>along(i/1023)), ten=v=>Math.round(clamp(back(v))*1023);
const out={cubes:{},screen:{}};
for (const id of q.ids) {
  const f=grader(LOOKS[id]);
  out.cubes[id]=q.cubes.map(c=>c.map(v=>{ const [r,g,b]=f(see[v&1023],see[v>>>10&1023],see[v>>>20&1023]); return (ten(r)|ten(g)<<10|ten(b)<<20|v>>>30<<30)>>>0; }));
  if (q.colours) out.screen[id]=q.colours.map(c=>f(...c));
}
process.stdout.write(JSON.stringify(out));
'''
def graded(ids,cubes,colours=None):
    t=APP.read_text(encoding='utf-8'); a=t.index('const { grader, clamp } = (() => {'); b=t.index('\n};\n',t.index('const LOOKS = {',a))+4
    r=subprocess.run(['node','-e',JS%t[a:b]],input=json.dumps(dict(curve=[int(x) for x in curve()],ids=ids,cubes=cubes,colours=colours)).encode(),capture_output=True)
    assert not r.returncode,r.stderr.decode()[-600:]
    return json.loads(r.stdout)
def files():
    old=stock(); assert all(len(c)==CUBE for c in old); kinds=sorted(set(old)); words=[[int(x) for x in np.frombuffer(c,'<u4',4096,HEAD)] for c in kinds]
    new=graded([k for k,_ in NAMES[1:]],words)['cubes']; out={'look0.bin':b''.join(old)}
    for n,(k,_) in enumerate(NAMES[1:],1): out['look%d.bin'%n]=b''.join(c[:HEAD]+np.array(new[k][kinds.index(c)],'<u4').tobytes()+c[TAIL:] for c in old)          # the two small tables behind the 4,096 colours stay
    assert all(len(v)==ALL for v in out.values()); return out
if __name__=='__main__':
    f=files(); a=[np.frombuffer(f['look%d.bin'%i],'<u4').reshape(10,-1)[:,HEAD//4:TAIL//4] for i in range(len(NAMES))]
    grey=[sum(1<<4*k for k in range(3))*i for i in range(16)]; print('curve',curve()[::16])
    for n,(k,t) in enumerate(NAMES): v=a[n]; print(n,t,'different entries',int((v!=a[0]).sum()),'of',v.size,'| top bits kept',bool(((v^a[0])>>30==0).all()),'| green along grey',[int(x>>10&1023) for x in v[0][grey]])
    if len(sys.argv)>2:
        import style as Y
        from PIL import Image
        im=Image.open(sys.argv[2]).convert('RGB').resize((480,270)); d=np.asarray(im).reshape(-1,3)/255; u,inv=np.unique((d*63).round().astype(int),axis=0,return_inverse=True); s=graded([k for k,_ in NAMES[1:]],[],(u/63).tolist())['screen']; o=Image.new('RGB',(3*490+10,3*310+10),(236,238,241))
        from PIL import ImageDraw,ImageFont
        g=ImageDraw.Draw(o); ft=ImageFont.truetype(Y.FONT,22)
        for n,(k,t) in enumerate(NAMES):
            q=im if n==0 else Image.fromarray((np.array(s[k])[inv.reshape(-1)].clip(0,1)*255).round().astype(np.uint8).reshape(270,480,3)); x,y=10+490*(n%3),10+310*(n//3); g.text((x+2,y-2),t,font=ft,fill=(20,24,30)); o.paste(q,(x,y+30))
        o.save(sys.argv[1])
