"""the words of the pictures of 162 x 26 points, in the order of their numbers, as read from the sheets, and what they become in Chinese"""
from pics import *
import collections
ROWS='''2015|2015|2016|2016|2017|2017|2018|2018|2019|2019|2020|2020|2021|2021|2022|2022|2023|2023|2024|2024|2025|2025|2026|2026
Version 1.01|00|00|01|01|02|02|03|03|04|04|0.5 Second|0.5 Second|0.5 Second|0.5 Second|05|05|06|06|07|07|08|08|09
09|1080|1080|1080|1080|10 Seconds|10 Seconds|10 Seconds|10 Seconds|10|10|11|11|120 Minutes|120 Minutes|120 Minutes
120 Minutes|12|12|13|13|14|14|15|15|16|16|17|17|18|18|19|19|1 Minute|1 Minute|1 Minute|1 Minute|1 Second|1 Second|1 Second
1 Second|2015|2015|2016|2016|2017|2017|2018|2018|2019|2019|2020|2020|2021|2021|2022|2022|2023|2023|2024|2024|2025|2025|2026
2026|20 Minutes|20 Minutes|20 Minutes|20 Minutes|20|20|21|21|22|22|23|23|24|24|25|25|25|25|26|26|27|27|28
28|29|29|2 Minutes|2 Minutes|2 Minutes|2 Minutes|2 Seconds|2 Seconds|2 Seconds|2 Seconds|30 Seconds|30 Seconds|30 Seconds|30 Seconds|30
30|30|30|31|31|32|32|33|33|34|34|35|35|36|36|37|37|38|38|39|39|3 Minutes|3 Minutes|3 Minutes
3 Minutes|40|40|41|41|42|42|43|43|44|44|45|45|46|46|47|47|48|48|49|49|50|50|50
50|51|51|52|52|53|53|54|54|55|55|56|56|57|57|58|58|59|59|5 Minutes|5 Minutes|5 Minutes|5 Minutes|5 Seconds
5 Seconds|5 Seconds|5 Seconds|60 Minutes|60 Minutes|60 Minutes|60 Minutes|60 Seconds|60 Seconds|60 Seconds|60 Seconds|60|60|60|60|720
720|720|720 SuperView|720 SuperView|720 SuperView|720 SuperView|720|All / Format|All / Format|GoPro App|GoPro App|GoPro App|GoPro App|04 - April|04 - April|Ask
Ask|Ask|Ask|08 - August|08 - August|Back|Back|Back|Back|Both|Both|Both|Both Off|Both Off|Both Off|Both Off
Both On|Both On|Both On|Both On|Both|Camera Update|Camera Update|Date / Time|Date / Time|12 - December|12 - December|Delete|Delete|Down|Down|Down
Down|Existing|Existing|Facebook|Facebook|02 - February|02 - February|Frames Per Sec:|Frames Per Sec:|Front|Front|Front|Front On|Front On|Front On|Front On
Front|GoPro|GoPro|Hidden|Hidden|Hidden|Hidden|Interval:|Interval:|01 - January|01 - January|07 - July|07 - July|06 - June|06 - June|LEDs:
LEDs:|Last|Last|Looping:|Looping:|Max|Max|Max|Max|03 - March|03 - March|05 - May|05 - May|Never|Never|Never
Never|NTSC|NTSC|NTSC|NTSC|Network|Network|Network|Network|New|New GoPro App|New GoPro App|New|11 - November|11 - November|Off
Off|Off|Off|10 - October|10 - October|Orientation:|Orientation:|PAL|PAL|PAL|PAL|Touch Display:|Touch Display:|Privacy:|Privacy:|Public
Public|Public|Public|Remote Control|RC & App|RC & App|RC & App|RC & App|Wi-Fi RC|Wi-Fi RC|Remote Control|Rear On|Rear On|Rear On|Rear On|Reset Settings
Reset Settings|Resolution:|Resolution:|Save:|Save Clip|Save Clip|Save:|09 - September|09 - September|Sleep:|Sleep:|to Phone|to Phone|Touch Display|Touch Display|Up
Up|Up|Up|Video Format:|Video Format:|Vimeo|Vimeo|Wi-Fi Remote|Wi-Fi Remote|Wi-Fi|Wi-Fi|Wireless:|Wireless:|YouTube|YouTube'''
ZH={'Version 1.01':'版本 1.01','All / Format':'全部／格式化','Ask':'每次詢問','Back':'後','Both':'前後','Both Off':'全部關閉','Both On':'全部開啟','Front':'前','Front On':'只開前燈','Rear On':'只開後燈',
 'Camera Update':'相機更新','Date / Time':'日期和時間','Delete':'刪除','Down':'朝下','Up':'朝上','Existing':'現有裝置','New':'新裝置','Frames Per Sec:':'每秒張數','Hidden':'隱藏','Interval:':'間隔','LEDs:':'指示燈',
 'Last':'最後一個','Looping:':'循環錄影','Max':'最長','Never':'永不','Network':'網路','New GoPro App':'新的 GoPro App','Off':'關閉','Orientation:':'畫面方向','Touch Display:':'觸控螢幕','Touch Display':'觸控螢幕',
 'Privacy:':'防抖','Public':'公開','Remote Control':'Wi-Fi 遙控器','RC & App':'遙控器和 App','Wi-Fi RC':'Wi-Fi 遙控器','Wi-Fi Remote':'新的 Wi-Fi 遙控器','Reset Settings':'重設 Wi-Fi 設定','Resolution:':'解析度','Save:':'儲存',
 'Save Clip':'儲存片段','Sleep:':'螢幕休眠','to Phone':'傳到手機','Video Format:':'影片制式','Wireless:':'無線連線'}
def chinese(t):
    if t in ZH: return ZH[t]
    a=t.split()
    if len(a)==2 and a[1].startswith('Second'): return a[0]+' 秒'
    if len(a)==2 and a[1].startswith('Minute'): return a[0]+' 分鐘'
    if len(a)==3 and a[1]=='-': return '%d 月'%int(a[0])
    return t
ROW162=[i for i in range(COUNT) if head(RAW[i])[2:4]==(26,162)]; _t=ROWS.replace('\n','|').split('|'); assert len(_t)==len(ROW162),(len(_t),len(ROW162))
ENGLISH=dict(zip(ROW162,_t))
def look(i):
    """ground colour number, amount of ink, darkness of the ink: tells normal, bold, pressed"""
    from screen import RGB
    d=unpack(RAW[i])[2]; g,n=collections.Counter(d).most_common(1)[0]; ink=[k for k in d if k!=g]; light=sum(RGB[3*k] for k in ink)/max(1,len(ink)); return g,len(ink),light
def bold():
    """the pictures whose words are heavier than those of their twin with the same ground"""
    S={}; out=set()
    for i,t in ENGLISH.items():
        g,n,l=look(i); S.setdefault((t,g,g==0 and l>128),[]).append((n,i))
    for k,v in S.items():
        v.sort()
        if len(v)==2 and v[1][0]>v[0][0]*1.02: out.add(v[1][1])
        if len(v)>2: print('three alike',k,v)
    return out
if __name__=='__main__':
    b=bold(); print(len(b),[(i,ENGLISH[i]) for i in sorted(b)][:80])
