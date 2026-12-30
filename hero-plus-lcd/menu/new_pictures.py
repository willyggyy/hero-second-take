"""the new pictures: number of the picture -> drawn picture in the user's view.  make() gives all that exist so far"""
from style import *
from words import *
from layout import SIZE,ARROWS,HALF,LOOK0
from filters import NAMES
OLD={i:head(RAW[i])[2:4][::-1] for i in range(COUNT)}; OLD.update(SIZE)      # width, height as the user sees them
OUT={}
def new(i,ground=None): w,h=OLD[i]; return Pic(w,h,ground)
def put(i,p): 
    assert (p.w,p.h)==OLD[i],(i,p.w,p.h,OLD[i]); OUT[i]=p.done()
FULL={'normal':(CARD,None),'pressed':(BLUE,None),'chosen':(CARD,BLUE)}
def tile(i,x,y,w,h,r,kind,fill=CARD,back=BLACK):
    """a rounded card inside its picture; chosen: with a blue frame"""
    p=new(i,back); f,l=FULL[kind]; p.card(x,y,w,h,r,fill if f==CARD else f,l,2 if l else 0); put(i,p); return p
def rows():
    """words on nothing, so that they fit on every ground.  The value that is set goes to the right end of its row"""
    b=bold()
    for i,t in ENGLISH.items():
        g,_,_=look(i); p=new(i); z=chinese(t)
        if i in b and g: p.text(158,13.5,z,17,450,GREY if g==131 else WHITE,'rm',fit=128)
        else: p.text(4,13.5,z,18,500,WHITE,fit=156)
        put(i,p)
def grounds():
    for i,k in ((630,'normal'),(631,'pressed'),(632,'chosen'),(627,'normal'),(628,'pressed'),(629,'chosen')): tile(i,2,3,OLD[i][0]-4,OLD[i][1]-6,14,k)
    for i,k in ((637,'normal'),(643,'pressed'),(638,'chosen'),(639,'normal'),(640,'chosen'),(641,'normal'),(642,'chosen')): tile(i,2,2,OLD[i][0]-4,OLD[i][1]-(5 if ARROWS else 4),16,k)
    for i,k in ((659,'normal'),(660,'pressed'),(661,'chosen')):
        if ARROWS: tile(i,2,3,52,74,16,k)
        else: put(i,new(i))
    for i in (1184,1185,1186): put(i,new(i,BLACK))
    put(1183,new(1183,BLACK)); put(1115,new(1115,BLACK))
    for i in (634,635,636,670,671): tile(i,3,3,OLD[i][0]-6,OLD[i][1]-6,13,{634:'normal',635:'pressed',636:'chosen',670:'normal',671:'pressed'}[i])
def signs():
    p=new(1163); cross(p,15.5,13.5,11); put(1163,p)
    for i,w in ((1157,'down'),(1327,'up')):
        p=new(i)
        if ARROWS: arrow(p,17.5,9.5,10,w,w=3)
        else: arrow(p,12,5.5,6,w,GREY,2)
        put(i,p)
    p=new(1105); arrow(p,15.5,13.5,9,'left',w=3); p.line([(8,13.5),(25,13.5)],3); put(1105,p)
    p=new(1153); tick(p,15.5,13.5,11,w=3); put(1153,p)
    p=new(645); arrow(p,4,8,4.5,'right',GREY,1.8); put(645,p)
    p=new(646); arrow(p,4,8,4.5,'right',WHITE,1.8); put(646,p)
    for i,t,c in ((1164,'離開',None),(1165,'離開',BLUE),(1106,'返回',None),(1107,'返回',BLUE),(1154,'完成',None),(1155,'完成',BLUE)): p=new(i); p.text(p.w/2,9.5,t,15 if ARROWS else 16,500,WHITE,'mm'); put(i,p)
def switches():
    for i,on,press in ((652,0,0),(653,0,1),(654,1,0),(655,1,1),(650,0,0),(651,0,1),(657,1,0),(658,1,1)):
        p=new(i,BLUE if press else None); p.card(4,2,42,22,11,WHITE if press and on else BLUE if on else (128,128,128)); p.dot(35 if on else 15,13,8.6,BLUE if press and on else WHITE); put(i,p)
def titles():
    T={1291:'解析度',1196:'拍攝間隔',1205:'指示燈',1210:'循環錄影',1251:'畫面方向',1310:'設定',1313:'螢幕休眠',1324:'觸控螢幕',1373:'無線連線',1092:'GoPro App',1151:'刪除',1311:'分享到',1136:'相機',1299:'儲存到',1305:'設定日',1306:'設定時',1307:'設定分',1308:'設定月',1309:'設定年',1146:'日',1193:'時',1221:'分',1224:'月',1376:'年'}
    T2={1130:'直播設定',1131:'連拍設定',1166:'每秒張數',1259:'拍照設定',1282:'遙控器',1301:'選擇網路',1304:'設定日期時間',1319:'縮時設定',1336:'影片制式',1338:'錄影設定'}
    for i,t in {**T,**T2}.items():
        p=new(i); p.text(3,p.h/2+(.5 if p.h>30 else 0),t,20,650,fit=p.w-6); put(i,p)
def modes():
    for i,k in ((395,'normal'),(396,'pressed'),(361,'normal'),(362,'pressed')):
        p=new(i); p.card(0,0,p.w,p.h,16 if p.w>100 else 14,CARD if k=='normal' else BLUE); put(i,p)
    for i in (372,373,371): put(i,new(i))
    for i,k,q in ((359,CARD,CARD),(360,BLUE,CARD),(1264,CARD,BLUE))[:2 if ARROWS else 3]:          # the wide tile: nothing pressed, left half, right half
        p=new(i)
        if not ARROWS:
            for x,c,t in ((0,k,'防抖'),(p.w-HALF,q,'濾鏡')): p.card(x,0,HALF,p.h,14,c); p.text(x+12,p.h/2,t,18,500)
        put(i,p)
    if not ARROWS:
        for n,(_,t) in enumerate(NAMES):
            for k,c in enumerate((GREY if n==0 else mix(BLUE,WHITE,.5),WHITE)): p=new(LOOK0+2*n+k); p.text(45,13,t,18,500,c,'rm'); put(LOOK0+2*n+k,p)
    p=new(397,BLACK); p.card(0,0,p.w,p.h,16,CARD); p.card(0,0,p.w,p.h,16,CARD,BLUE,3); put(397,p)       # nothing in the middle: what lies there stays
    a=np.array(OUT[397]); a[(a[...,:3]==CARD).all(-1)]=0; OUT[397]=Image.fromarray(a)
    p=Pic(320,240); p.im.paste(BLACK+(255,),(0,0,320*S,240*S)); put(386,p)
    W={'錄影':(399,400,398,401,video,21),'拍照':(379,380,378,381,photo,21),'連拍':(368,369,367,370,burst,20),'縮時':(392,393,391,394,lapse,20),'播放':(383,384,382,385,play,14),'設定':(388,389,387,390,gear,15),'離開':(375,376,374,377,cross,14)}
    for t,(a,b,c,d,f,r) in W.items():
        for i in (a,b): p=new(i); p.text(35,p.h/2,t,18 if p.h>25 else 16,500,WHITE,'mm'); put(i,p)
        for i,g in ((c,CARD),(d,BLUE)): p=new(i,g); f(p,p.w/2,p.h/2+(r*.1 if f is burst else 0),r,**({'hole':g} if f in (photo,gear,burst) else {})); put(i,p)
def bars():
    """the lines of the main screen"""
    import re
    T={721:'1080 / 25 / Wide',722:'- 120 Min'}
    def line(i,t):
        p=new(i); t=t.strip(); size=size_for(t,15,550,p.w-24); w=round(letters.width(t,size,550))
        x=(p.w-w-24)//2; p.card(x,2,w+24,24,12,CARD); p.text(round(x)+12,14.5,t,size,550); put(i,p)
    R=(('1080',721,('25','30','50','60')),('720 S',1036,('50','60')),('720',1048,('50','60')))
    for res,i,fs in R:
        for f in fs:
            for q in ('','120 分','20 分','5 分','60 分','最長'):
                line(i,'%s ｜ %s ｜ %s'%(res.replace('720 S','720 SV'),f,'循環 '+q if q else '廣角')); i+=1
    line(912,'360 ｜ 25 ｜ 廣角'); line(913,'360 ｜ 30 ｜ 廣角')
    line(1067,'800 萬 ｜ 廣角'); line(1084,'800 萬 ｜ 廣角')        # no black box round the second of each pair, as the original has it
    for i,t in ((1068,'0.5 秒'),(1070,'10 秒'),(1072,'2 秒 10 張'),(1074,'1 秒'),(1076,'2 秒'),(1078,'30 秒'),(1080,'5 秒'),(1082,'60 秒')): line(i,'800 萬 ｜ 廣角 ｜ '+t); line(i+1,'800 萬 ｜ 廣角 ｜ '+t)
def loop(p,x,y,r,c=WHITE,hole=CARD):
    p.arc(x,y,.9*r,-50,250,.2*r,c); p.poly([(x+.2*r,y-1.15*r),(x+.75*r,y-.72*r),(x+.12*r,y-.42*r)],c); video(p,x,y+.05*r,.45*r,c)
def corner():
    """signs in the corners of the main screen: mode, battery, wireless"""
    for f,a,b in ((video,317,318),(loop,298,299),(photo,310,311),(burst,296,297),(lapse,315,316)):
        for i,c in ((a,WHITE),(b,RED)):
            p=new(i); p.card(0,1,40,26,13,CARD)
            if f in (photo,burst,loop): f(p,20,14,9.5,c,hole=CARD)
            else: f(p,20,14,9.5,c)
            put(i,p)
    for i,f in ((309,video),(305,loop),(306,photo),(303,burst),(308,lapse),(307,gear)):       # the round buttons in the lower corners
        p=new(i); p.card(1,1,50,50,25,CARD); f(p,26,26.5,14,**({'hole':CARD} if f in (photo,burst,loop,gear) else {})); put(i,p)
    for i,l in ((1112,0),(1110,.36),(1111,.7),(1109,1)): p=new(i); battery(p,5,5,l,WHITE if l else RED); put(i,p)
    p=new(1137); battery(p,5,5,0); p.poly([(17.5,3),(11,11),(15,11),(13.5,17),(20,9),(16,9)],WHITE); put(1137,p)
    for i,n in ((1370,0),(1371,1),(1369,2),(1368,3)):
        p=new(i); w,h=OLD[i]; p.dot(w/2,h-5,1.8)
        for k in range(1,n+1): p.arc(w/2,h-5,4.6*k,-135,-45,2.1)
        put(i,p)
def heads():
    """signs beside the titles of the settings, 44 x 34"""
    for i,f in ((1261,play),(528,gear)): p=new(i); f(p,22,17,13,**({'hole':BLACK} if f is gear else {})); put(i,p)
    p=new(519); p.text(22,17,'FPS',17,800,WHITE,'mm'); put(519,p)
    p=new(522); p.card(6,6,32,22,4,None,WHITE,2.2); arrow(p,13,17,3,'left',w=2); arrow(p,31,17,3,'right',w=2); p.line([(13,17),(31,17)],2); put(522,p)
    p=new(521); loop(p,22,18,14); put(521,p)
    p=new(529); p.card(6,5,32,22,4,None,WHITE,2.2); p.dot(22,17,8.5,BLACK,WHITE,2); p.line([(22,12.5),(22,17),(25.5,19)],1.8); put(529,p)
    p=new(526); p.dot(22,17,5.5); [p.line([(22+9*math.cos(k*math.pi/4),17+9*math.sin(k*math.pi/4)),(22+13*math.cos(k*math.pi/4),17+13*math.sin(k*math.pi/4))],2.2) for k in range(8)]; put(526,p)
    p=new(527); p.line([(15,27),(15,8)],2.4); arrow(p,15,9,5,'up',w=2.4); p.line([(29,7),(29,26)],2.4); arrow(p,29,25,5,'down',w=2.4); put(527,p)
    p=new(531); p.card(7,10,30,19,4,None,WHITE,2.2); p.line([(15,4),(22,10),(29,4)],2.2); put(531,p)
    for i in (532,): p=new(i); p.dot(22,28,2.4); [p.arc(22,28,7.3*k,-135,-45,2.8) for k in (1,2,3)]; put(i,p)
    p=new(520); p.line([(7,20),(15,11),(23,20),(33,11)],2.4); [p.dot(x,y,3.2) for x,y in ((7,20),(15,11),(23,20),(35,11))]; put(520,p)
    p=new(524); p.card(8,6,28,23,4,None,WHITE,2.2); p.line([(9,13),(35,13)],2.2); [p.dot(x,y,1.5) for x in (15,22,29) for y in (18.5,24)]; put(524,p)
    p=new(525); p.line([(12,10),(32,10)],2.4); p.line([(18,7),(26,7)],2.4); p.card(14.5,12.5,15,17,3,None,WHITE,2.2); p.line([(19.7,17),(19.7,25)],1.7); p.line([(24.3,17),(24.3,25)],1.7); put(525,p)
    p=new(533); p.line([(12,18),(12,27),(32,27),(32,18)],2.4); p.line([(22,20),(22,8)],2.4); arrow(p,22,9,5,'up',w=2.4); put(533,p)
    p=new(518); p.dot(22,16,2.8); [p.arc(22,16,r,a,b,2.2) for r in (7,12) for a,b in ((-45,45),(135,225))]; p.line([(22,16),(22,29)],2.4); put(518,p)
def make():
    if not OUT:
        for f in (rows,grounds,signs,switches,titles,modes,bars,corner,heads): f()
    return OUT
if __name__=='__main__': print(len(make()))
