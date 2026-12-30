"""second half of the new pictures: messages, buttons, playback, and the colours of everything that needs no new words"""
from new_pictures import *
import numpy as np
from screen import RGB as RGB0,ALPHA as ALPHA0,picture
# ---- words -------------------------------------------------------------------------------------------------------------------------------
BOX={52:'相機已進入\nGoPro App 模式',53:'記憶卡已滿\n錄影會停止，直播會繼續',252:'這個檔案正在分享\n無法刪除',253:'Wi-Fi 連線中斷',254:'網路連線中斷\n請用網路模式重新連線\n才能繼續直播',
 255:'網路訊號不佳\n直播暫停',263:'GoPro.com 目前\n無法直播',404:'相機已進入網路模式',405:'記憶卡已滿，無法剪輯\n請刪除一些檔案再試',406:'這台相機還沒註冊直播\n請到 GoPro.com\n開始使用',
 499:'相機已進入遙控模式',500:'相機已進入\n遙控器和 App 模式',558:'分享完成',613:'之後可以到\n設定 > 相機更新',614:'更新中…\n請勿關機或取出記憶卡',
 246:('low','相機電量過低'),501:('low','遙控器電量過低'),258:('bin','刪除中'),259:('bin','刪除中…'),431:('bad','配對失敗'),432:('bad','配對已停止'),433:('good','配對成功'),
 505:('good','遙控器已更新 100%'),507:('wait','遙控器更新中'),616:('wifi','正在連接 Wi-Fi'),617:('wifi','無線設定已重設')}
SIDE={513:('card','記憶卡是空的'),515:('card','記憶卡\n空間不足'),570:('card','沒有記憶卡'),573:('card','記憶卡錯誤'),574:('card','記憶卡已滿'),575:('card','請插入新的記憶卡'),568:('wait','相機忙碌中'),
 569:('bad','檔案\n無法修復'),571:('good','檔案已修復'),572:('wait','檔案修復中…'),576:('tag','已加精彩標籤'),577:('tag','標籤數量\n已達上限'),578:('tag','已移除標籤')}
PLAIN={247:'要把相機設定\n恢復成原廠值嗎？',248:'相機有新的更新',249:'有相機更新可用',250:'相機更新失敗',251:'取消分享這個項目？',256:'刪除全部檔案？',257:'刪除最後一個檔案？',260:'正在下載更新',261:'下載失敗\n請重新下載更新',
 321:'安裝相機更新？',402:'網路：',403:'已移除',407:'不支援這種 Wi-Fi 網路',408:'相機已連線到：',409:'相機過熱\n即將關機',494:'正在準備要分享的影片',497:'請在 GoPro App 開始配對\n並輸入密碼',498:'請讓 Wi-Fi 遙控器\n進入配對模式',
 503:'遙控器更新完成',504:'遙控器有新的更新',506:'遙控器更新失敗',508:'確定要刪除這個檔案嗎？',509:'確定要刪除\n上傳中的項目嗎？',510:'要移除這個網路嗎？',511:'（只從相機移除）',512:'要重設 Wi-Fi 設定嗎？',
 514:'記憶卡格式不相容\n要格式化嗎？',516:'正在儲存片段',606:'相機必須在網路模式\n才能直播',607:'已連接 USB\n可以存取相機的檔案',612:'相機已是最新版本',626:'密碼錯誤',
 491:'請先到 GoPro.com\n設定要分享的網站',492:'請先到 GoPro.com 註冊相機\n才能分享影片和相片',502:'Wi-Fi 遙控器不能和\n網路模式同時使用',322:'進入網路模式會停止\nGoPro App 和遙控器\n要用 App 控制，請把手機連到：\nSSID#2'}
PAIR={6:'取消',16:'刪除',18:'格式化',22:'加入',24:'稍後',27:'否',39:'移除',41:'重設',48:'更新',50:'是'}            # normal, the next number pressed
ON={4:'返回',5:'返回',8:'取消',9:'取消',29:'確定',30:'確定',45:'開啟網路模式',46:'開啟網路模式'}
SMALL={(1141,1142):'完成',(1270,1271):'排隊中',(1331,1332):'上傳中',(1362,1363):'等待中',(1145,1147):'日',(1192,1194):'時',(1220,1222):'分',(1223,1225):'月',(1375,1377):'年'}
WIDE={(1113,1114):'提示音',(1272,1273):'快速錄影',(1317,1318):'點測光'}; WIDE.update({(1264,1265):'防抖'} if ARROWS else {})
FOOT={535:'完成',537:'App',538:'App＋遙控',540:'GoPro',541:'網路',542:'關閉',543:'遙控',536:'分享到'}
PLAYBACK={434:'返回',586:'返回',486:'檢視',589:'下一步',598:'儲存',602:'擷取相片',580:'15 秒',581:'30 秒',582:'5 秒',583:'6 秒'}
KEY={337:'取消',338:'取消',341:'完成',342:'完成'}
def mark(p,k,x,y,r):
    if k=='card':
        p.poly([(x-.7*r,y-r),(x+.25*r,y-r),(x+.7*r,y-.5*r),(x+.7*r,y+r),(x-.7*r,y+r)]); [p.line([(x+d*r,y-.62*r),(x+d*r,y-.25*r)],.16*r,CARD) for d in (-.4,-.08,.24)]
    if k=='low': battery(p,x-11,y-5.5,0,RED); p.card(x-8,y-2.7,3,5.4,1,RED)
    if k=='bin': p.line([(x-.8*r,y-.6*r),(x+.8*r,y-.6*r)],2.2); p.line([(x-.3*r,y-.95*r),(x+.3*r,y-.95*r)],2.2); p.card(x-.62*r,y-.35*r,1.24*r,1.35*r,3,None,WHITE,2.2)
    if k=='bad': p.dot(x,y,r,RED); cross(p,x,y,.62*r,w=2.6)
    if k=='good': p.dot(x,y,r,BLUE); tick(p,x,y,.52*r,w=2.6)
    if k=='wait': [p.dot(x+d*.75*r,y,.24*r) for d in (-1,0,1)]
    if k=='wifi': p.dot(x,y+.75*r,.17*r); [p.arc(x,y+.75*r,.55*r*n,-135,-45,.2*r) for n in (1,2,3)]
    if k=='tag': p.poly([(x-.6*r,y-.9*r),(x+.6*r,y-.9*r),(x+.6*r,y+.4*r),(x,y+.95*r),(x-.6*r,y+.4*r)],BLUE)
def words_(p,t,x,y,w,size,weight=500):
    L=t.split('\n')
    size=min(size_for(q,size,weight,w) for q in L)
    d=round(size*1.42); y0=y-d*(len(L)-1)/2
    for k,q in enumerate(L): p.text(x,y0+k*d,q,size,weight,WHITE,'mm')
def messages():
    for i in (1,2,3,20,21,31,36,37,43,615): p=new(i); p.card(0,0,p.w,p.h,16,CARD); put(i,p)
    for i,t in BOX.items():
        k,t=t if isinstance(t,tuple) else (None,t); p=new(i); p.card(0,0,p.w,p.h,16,CARD); y=p.h/2
        if k: mark(p,k,p.w/2,p.h*.33,15); y=p.h*.72
        words_(p,t,p.w/2,y,p.w-28,19); put(i,p)
    for i,(k,t) in SIDE.items():
        p=new(i); p.card(0,0,p.w,p.h,16,CARD); mark(p,k,30,p.h/2,13); words_(p,t,(48+p.w-12)/2,p.h/2,p.w-62,19); put(i,p)
    for i,t in PLAIN.items(): p=new(i); words_(p,t,p.w/2,p.h/2,p.w-6,19 if p.h<100 else 18); put(i,p)
def buttons():
    for i,k in ((10,'normal'),(11,'pressed'),(12,'chosen'),(13,'normal'),(14,'pressed'),(15,'chosen'),(672,'normal'),(673,'pressed'),(674,'chosen')):
        p=new(i); f,l=FULL[k]; p.card(1,1,p.w-2,p.h-2,13,CARD2 if f==CARD else f,l,2 if l else 0); put(i,p)
    for i,t in PAIR.items():
        for n in (i,i+1): p=new(n); p.text(p.w/2,14.5,t,18,500,WHITE,'mm'); put(n,p)
    for i,t in ON.items(): p=new(i); p.text(p.w/2,14.5,t,18,500,WHITE,'mm',fit=p.w-8); put(i,p)
    for (a,b_),t in {**SMALL,**WIDE}.items():
        for n,g in ((a,CARD),(b_,BLUE)):
            p=new(n,None if (a,b_) in WIDE else g)
            if (a,b_) in WIDE: p.text(4,13.5,t,18,500)
            else: p.text(p.w/2,p.h/2,t,15,500,WHITE,'mm')
            put(n,p)
    for i,t in FOOT.items(): p=new(i); p.text(p.w/2,8.5 if 'p' in t else 9.5,t,15,500,WHITE,'mm',fit=p.w-2); put(i,p)
    for i,t in KEY.items(): p=new(i); p.text(42,14,t,17,500,WHITE,'mm'); put(i,p)
    for i,t in PLAYBACK.items(): p=new(i); p.text(33,24,t,17,600,WHITE,'mm',fit=62); put(i,p)
    for i,a in ((487,'normal'),(488,'pressed'),(489,'chosen')): p=new(i); f,l=FULL[a]; p.card(1,1,70,64,13,CARD+(220,) if f==CARD else f+(200,),l,2 if l else 0); p.text(36,33.5,'檢視',18,600,WHITE,'mm'); put(i,p)
    for i,t in ((480,'已加精彩標籤'),(481,'已移除標籤'),(483,'已加精彩標籤')): p=new(i); p.card(1,2,p.w-40,24,12,CARD); p.text(12,14.5,t,15,600); put(i,p)
    p=new(34); p.text(4,14.5,'配對剩餘',18); put(34,p); p=new(26); p.text(4,14.5,'分鐘',18,fit=38); put(26,p)
    for i,t in ((1133,'相機'),(1298,'儲存到')): p=new(i); p.text(4,13.5,t,19,700); put(i,p)
    p=new(1278); p.text(3,14,'Wi-Fi 遙控器和',16,600); p.text(3,38,'GoPro App',16,600); put(1278,p)
    for i,t,f,k in ((54,'播放',play,CARD),(55,'播放',play,BLUE),(56,'設定',gear,CARD),(57,'設定',gear,BLUE)):
        p=new(i); p.card(2,2,162,160,20,k); f(p,83,64,30,**({'hole':k} if f is gear else {})); p.text(83,120,t,26,600,WHITE,'mm'); put(i,p)
    for i,f in ((1132,burst),(1260,photo),(1320,lapse),(1339,video)): p=new(i); f(p,14.5,8.5,8,**({'hole':BLACK} if f in (burst,photo) else {})); put(i,p)
def playback():
    """play, pause and the side arrows over the picture"""
    for a,sign in ((453,'pause'),(457,'play')):
        for n,k in ((0,'normal'),(1,'pressed'),(2,'chosen')):
            p=new(a+n); f,l=FULL[k]; p.dot(36,33,31,None); p.card(5,2,62,62,31,CARD+(200,) if f==CARD else f+(215,),l,2.4 if l else 0)
            if sign=='play': play(p,35,33,15)
            else: p.card(26,20,7,26,2.5,WHITE); p.card(39,20,7,26,2.5,WHITE)
            put(a+n,p)
    for a,way in ((447,'right'),(460,'left')):
        for n,k in ((0,'normal'),(1,'pressed'),(2,'chosen')): p=new(a+n); f,l=FULL[k]; p.card(1,1,26,44,13,CARD+(200,) if f==CARD else f+(215,),l,2 if l else 0); arrow(p,14,23,7,way,w=2.6); put(a+n,p)
def recolour():
    """everything else: grey ground with black signs becomes dark with white signs, orange becomes blue; words stay"""
    rgb=np.frombuffer(RGB0,np.uint8).reshape(256,3).astype(float); al=np.frombuffer(ALPHA0,np.uint8).astype(int); C=np.array(CARD,float); B_=np.array(BLUE,float); n=0
    for i in range(COUNT):
        if i in OUT or i in KEEP: continue
        w,h,d=unpack(RAW[i]); c=collections.Counter(d); top=c.most_common(1)[0][0]; grey=c.get(131,0)>w*h*.3; seen=[k for k in c if al[k]]
        orange=any(rgb[k][0]-rgb[k][2]>40 and rgb[k][1]>=rgb[k][0]*.2 for k in seen); black=not grey and top==0 and seen and max(rgb[k].max() for k in seen)<90 and i in INK
        if not(grey or orange or black): continue
        t=np.zeros((256,4)); 
        for k in c:
            r,g,b=rgb[k]; o=max(0,(r-b)/255); v=b
            if grey or i in GREYLIKE: u=min(1-o,v/192); q=o*B_+u*C+max(0,1-o-u)*255
            elif black: q=np.array([255-v*.2]*3)
            else: q=o*B_+np.array([v]*3)
            t[k]=[*np.clip(q,0,255),al[k]*17]
        a=t[np.frombuffer(d,np.uint8)].reshape(h,w,4).round().astype(np.uint8); OUT[i]=Image.fromarray(np.rot90(a),'RGBA'); n+=1
    for i in (323,339): put(i,new(i,CARD))
    return n
KEEP={262,320,333,1115}; INK={324,329,348,351,353,356,618,620,622,624}; GREYLIKE={336,355,340,328}
BAR_=(0,0,0,153)          # the bar below a picture that is played
def under():
    """picture -> colour of what it lies on.  The camera mixes nothing when it draws (screen.py): a half see-through point takes the place of the point below, and the
    live picture comes through it.  So everything that lies on something else gets edges that are already mixed with it.  What lies on the live picture itself is not here"""
    U={i:BLUE if look(i)[0]==211 else CARD for i in ENGLISH}; S=lambda c,*n:U.update({i:c for i in n})
    S(CARD,645,1105,1106,1153,1154,1163,1164,650,652,654,657); S(BLUE,646,1107,1155,1165); S(CARD if ARROWS else BLACK,1157,1327)
    S(BLACK,1291,1196,1205,1210,1251,1310,1313,1324,1373,1092,1151,1311,1136,1299,1305,1306,1307,1308,1309,1146,1193,1221,1224,1376,1130,1131,1166,1259,1282,1301,1304,1319,1336,1338)
    S(BLACK,*range(518,530),531,532,533,1261,1278,1133,1298,1132,1260,1320,1339,54,55,56,57)
    S(BLACK,361,362,395,396,359,360,*(() if ARROWS else (1264,))); S(CARD,399,379,368,392,383,388,375); S(BLUE,400,380,369,393,384,389,376)
    S(None,1,2,3,20,21,31,36,37,43,615,*BOX,*SIDE); S(None,*range(296,300),303,*range(305,312),*range(315,319),480,481,483,*range(721,745),*range(912,914),*range(1036,1060),1067,1084,*range(1068,1084))
    S(CARD,*PLAIN,10,11,12,13,14,15,672,673,674,34,26)
    S(CARD2,*PAIR,4,8,29,45); S(BLUE,*(i+1 for i in PAIR),5,9,30,46); S(CARD,1113,1272,1317,337,341); S(BLUE,1114,1273,1318,1265,338,342); S(CARD,*([1264] if ARROWS else range(LOOK0,LOOK0+24,2))); S(BLUE,*([] if ARROWS else range(LOOK0+1,LOOK0+24,2))); S(BAR_,*PLAYBACK)
    return U
def solid(im,c):
    """c None: a box that lies sometimes on the live picture and sometimes on a bar or a page: its corner points are there or not, nothing between"""
    a=np.asarray(im)[...,3]
    if c is None: r=np.asarray(im).copy(); r[...,3]=np.where(a>127,255,0); return Image.fromarray(r,'RGBA')
    g=Image.new('RGBA',im.size,tuple(c) if len(c)==4 else tuple(c)+(255,)); r=np.asarray(Image.alpha_composite(g,im)).copy(); r[a<9]=0; return Image.fromarray(r,'RGBA')
def make():
    if len(OUT)<900:
        for f in (rows,grounds,signs,switches,titles,modes,bars,corner,heads,messages,buttons,playback): f()
        recolour()
        for i,c in under().items(): OUT[i]=solid(OUT[i] if i in OUT else picture(RAW[i],RGB0,ALPHA0),c)
    return OUT
if __name__=='__main__':
    o=make(); print('new',len(o),'left as they are',[i for i in range(COUNT) if i not in o])
