"""pictures of a swipe as the chip would show it: python show_swipe.py OUT.png [OUT.gif]"""
from follow_bench import *
def film(b,finger=True):
    o=[]
    for t,d,a,f,off in b.frames:
        im=b.image(d).convert('RGB')
        if f and finger: g=ImageDraw.Draw(im); g.ellipse((f[0]-13,f[1]-13,f[0]+13,f[1]+13),outline=(255,200,0),width=3)
        o.append((t,im,off))
    return o
if __name__=='__main__':
    b=Bench(0xc0776c1c); b.go(200); b.swipe(200,[205,196,186,175,163,150,137,124,112,102,94]); n1=len(b.frames)
    b.go(300); b.swipe(120,[120,132,146,160,170,172,165,150,138,130]); b.go(300); b.swipe(200,[205,196,186,175,163,150,137,124,112,102,94]); F=film(b)
    pick=[0,1,4,7,10,13,16,n1-1]; im=Image.new('RGB',(4*330+10,2*250+10),(236,238,241))
    for k,i in enumerate(pick): im.paste(F[i][1],(10+330*(k%4),10+250*(k//4)))
    im.save(sys.argv[1])
    if len(sys.argv)>2: F[0][1].save(sys.argv[2],save_all=True,append_images=[x[1] for x in F[1:]],duration=[max(20,(F[i+1][0]-F[i][0]) if i+1<len(F) else 900) for i in range(len(F))],loop=0)
    print(len(F),'frames; messages',b.handled)
