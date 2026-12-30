"""the new positions.  Set MENU_ARROWS=1 for the version that keeps the up and down buttons.  Boxes are left, top, width, height as the user sees them.  new_box(place) gives the new box of a place or None,
SIZE the new sizes of pictures, WORDS single words of the program's tables, RECTS the touch areas"""
import os,struct
from elements import *
ARROWS=os.environ.get('MENU_ARROWS')=='1'; ROW=(62,256); SLOT=(0,80,160)
# --- main screens (places 1 to 270): battery left, mode right, the line with the resolution in the middle, a round button in each lower corner
FRONT={(278,5,32,20):(10,5,32,20),(241,4,30,22):(46,4,30,22),(58,0,176,28):(72,0,176,28),(10,1,41,28):(273,1,41,28),(288,214,24,24):(248,3,24,24),
       (7,211,176,28):(72,210,176,28),(7,211,245,28):(37,210,245,28),(0,106,41,28):(4,184,52,52),(279,106,41,28):(264,184,52,52)}
# --- mode menu (271 to 329): four large tiles, on their right three small ones, below the large ones a wide one that looks like two: the switch of the
# stabiliser and the filter.  This is the camera's fifth tile, which it has outside of the screen; which half the finger is on is found out by the program (follow.c).  Without the program that follows the finger it would only close the menu, so the version with arrows has it not
BIG=[(4,4),(112,4),(4,122),(112,122)] if ARROWS else [(4,4),(112,4),(4,98),(112,98)]; SMALL=[(222,4),(222,83),(222,162)]; BIG_SIZE=(104,114) if ARROWS else (104,90); SMALL_SIZE=(94,74); LONG=(4,192,212,44); HALF=104; LOOK0=264          # LOOK0: from here on 24 pictures with years that no page of this camera shows
WHERE={0:('b',0),1:('b',1),2:('b',2),3:('b',3),5:('s',0),6:('s',1),7:('s',2)}
if not ARROWS: WHERE[4]=('l',0)
def tile_boxes(slot):
    """ground, sign, words of a tile"""
    if slot not in WHERE: return None
    k,n=WHERE[slot]
    if k=='l': x,y,w,h=LONG; return LONG,(x+HALF-54,y+9,50,26),(x+w-56,y+9,48,26)
    if k=='b': x,y=BIG[n]; return (x,y,*BIG_SIZE),(x+20,y+(18 if ARROWS else 7),64,48),(x+17,y+(72 if ARROWS else 57),70,28)
    x,y=SMALL[n]; return (x,y,*SMALL_SIZE),(x+25,y+7,44,36),(x+12,y+43,70,25)
MODES={}
for s in range(8):
    b=tile_boxes(s)
    if b: MODES[276+2*s]=MODES[277+2*s]=b[0]; MODES[292+2*s]=MODES[293+2*s]=b[1]; MODES[308+2*s]=MODES[309+2*s]=b[2]
assert all(b[0]+b[2]<=320 and b[1]+b[3]<=240 for b in MODES.values())
for s in range(4): MODES[324+s]=tile_boxes(s)[0]        # the small lamp of the mode that is on becomes a frame around its tile
MODES[328]=(0,238,2,2)
# --- settings (330 to 1473): a narrow strip with leave, up and down on the left, wide rows on its right, the chosen value at the row's right end
SET={(2,2,212,78):(62,2,256,78),(2,2,316,80):(62,2,256,80),(214,2,104,78):(2,2,56,78),(251,15,31,27):(14,17,31,27),(232,47,68,18):(2,49,56,18),(214,80,104,80):(2,80,56,80),(214,160,104,80):(2,160,56,80),
     (249,110,35,19):(12,110,35,19),(249,191,35,19):(12,191,35,19),(20,23,44,34):(74,23,44,34),(64,14,142,52):(124,14,142,52),(64,23,142,34):(124,23,142,34),(214,26,2,28):(60,26,2,28)}
X,VALUE=78,126
for y in SLOT:
    SET[2,y,212,80]=(62,y,256,80); SET[2,y,316,80]=(62,y,256,80); r=y+27
    SET[16,r,162,26]=(X,r,162,26); SET[16,r-16,162,26]=(X,r,162,26); SET[16,r+16,162,26]=(VALUE,r,162,26)
    SET[16,r,122,26]=(X,r,122,26)
    for x in (42,142,248): SET[x,r,50,26]=(238,r,50,26)
    for t in (y+32,y+33):
        for x in (183,289): SET[x,t,8,16]=(296,y+32,8,16)
BAR,HIGH=42,66        # without arrows: a bar with the leave button, below it three rows over the whole width.  On the first page the top row holds a large title
if not ARROWS:
    # the program moves the words of a row up and down itself when it turns the page (0xC0369AA0), never sideways: all three rows need the same left edge
    SET={(2,2,212,78):(2,BAR,316,HIGH),(2,2,316,80):(2,BAR,316,HIGH),(214,2,104,78):(4,3,86,36),(251,15,31,27):(8,7,31,27),(232,47,68,18):(38,12,46,18),
         (20,23,44,34):(16,BAR+16,44,34),(64,14,142,52):(66,BAR+7,142,52),(64,23,142,34):(66,BAR+16,142,34),(214,26,2,28):(316,0,2,28),
         # the arrows' places become two small signs that say that there is more; no finger gets to their touch areas (the original hides areas like this too)
         (214,80,104,80):(318,0,2,2),(214,160,104,80):(318,0,2,2),(249,110,35,19):(286,8,24,11),(249,191,35,19):(286,23,24,11)}
    for i,y in enumerate(SLOT):
        n=BAR+HIGH*i; r=y+27; t=n+20
        for w in (212,316): SET[2,y,w,80]=(2,n,316,HIGH)
        for q in (r,r-16): SET[16,q,162,26]=(18,t,162,26)
        SET[16,r+16,162,26]=(126,t,162,26); SET[16,r,122,26]=(18,t,122,26)
        for x in (42,142,248): SET[x,r,50,26]=(238,t,50,26)
        for q in (y+32,y+33):
            for x in (183,289): SET[x,q,8,16]=(296,n+25,8,16)
# rows whose name stands in two lines in the original (Wi-Fi / Remote Control): the lower line becomes the whole name, the upper one is cut to nothing
def one_line(e):
    if e in (701,702,707,708,763,764): l,t,w,h=SET[box(e)]; return 316,t,2,h
    if e in (703,704,709,710,765,766): x,y,w,h=box(e); return SET[x,y-32,w,h]
def new_box(e):
    if e<271: n=FRONT.get(box(e))
    elif e<330: n=MODES.get(e)
    elif e<1474: n=one_line(e) or SET.get(box(e))
    else: n=None
    return n if n!=box(e) else None
SIZE={i:(56,78) for i in (637,638,639,640,641,642,643)}; SIZE.update({1264:(122,26),1265:(122,26)} if ARROWS else {1264:LONG[2:],**{i:(48,26) for i in range(LOOK0,LOOK0+24)}})        # 1264 and 1265 were the words Privacy, which no page of this camera shows; now 1264 is the wide tile with a finger on its right half
SIZE.update({i:(56,80) for i in (659,660,661)}); SIZE.update({i:(256,80) for i in (630,631,632)}); SIZE.update({i:(256,80) if ARROWS else (316,80) for i in (627,628,629)}); SIZE.update({i:(256,78) for i in (1184,1185,1186)})
SIZE.update({i:(56,18) for i in (1164,1165,1106,1107,1154,1155)}); SIZE.update({i:(52,52) for i in (302,303,305,306,307,308,309)})
SIZE.update({395:BIG_SIZE,396:BIG_SIZE,397:BIG_SIZE,361:SMALL_SIZE,362:SMALL_SIZE}); SIZE.update({} if ARROWS else {359:LONG[2:],360:LONG[2:]})
for i in (398,401,378,381,367,370,391,394): SIZE[i]=(64,48)
for i in (382,385,387,390,374,377): SIZE[i]=(44,36)
for i in (399,400,379,380,368,369,392,393): SIZE[i]=(70,28)
for i in (383,384,388,389,375,376): SIZE[i]=(70,25)
# --- the table of the mode menu: which ground a tile has
WORDS={}
for s,a in enumerate(word(0xc07a2dd0+4*i) for i in range(8)):
    if s==4: WORDS.update({a+16:652,a+20:653,a+24:300,a+28:LOOK0,a+32:LOOK0+1,a+36:316} if s in WHERE else {})          # switch, name of the filter; which ones the program says (follow.c)
    elif s in WHERE: big=WHERE[s][0]=='b'; WORDS[a]=395 if big else 361; WORDS[a+8]=396 if big else 362
if not ARROWS:
    SIZE.update({i:(316,HIGH) for i in (627,628,629,630,631,632,1184,1185,1186)}); SIZE.update({i:(86,36) for i in (637,638,639,640,641,642,643)})
    SIZE.update({i:(46,18) for i in (1164,1165,1106,1107,1154,1155)}); SIZE.update({659:(2,2),660:(2,2),661:(2,2),1327:(24,11),1157:(24,11)})
# the lamp's value uses the pictures of the list; it gets those made for values
WORDS.update({0xc0776ecc:1124,0xc0776edc:1126,0xc0776ee0:1177,0xc0776ef0:1179,0xc0776ef4:1285,0xc0776f04:1287,0xc0776f08:1120,0xc0776f18:1122})
# --- touch
RECTS={0xc077b6d0:(256,176,64,64),0xc077b6d8:(0,176,64,64)}
for s in range(8):
    b=tile_boxes(s)
    if b: RECTS[word(0xc077b6b0+4*s)]=b[0]
for a in range(0xc07b6288,0xc07b62b8,8): RECTS[a]=SET[struct.unpack_from('<4h',MAIN,a-B)]
NOWHERE=(321,241,20,20); LEAVE=(0,0,130,BAR)
def button_rects():
    from buttons import tables
    for t in tables():
        for b in t:
            p=b['area']
            if not p or not b['ground']<NONE: continue
            n=new_box(b['ground'])
            if n: RECTS[word(b['at']+52)]=n if ARROWS else LEAVE if p[1]==2 else NOWHERE
button_rects()
# place 383 is the whole screen and is shown on every settings page (the white lines between the rows in the original).  In the lowest layer, with a black
# picture (1115), it is the ground: where no picture lies the camera's live picture comes through, and that is what made light edges and a light bar
GROUND=383
# the main menu's program takes the places turned
def turned(b): l,t,w,h=b; return 240-t-h,l,h,w
def patches():
    """address -> new word, everything that differs from the program as sold"""
    P={}
    def halves(a,v):
        for i,x in enumerate(v): 
            k=a+2*i&~3; old=P.get(k,word(k)); s=16*((a+2*i)>>1&1); P[k]=old&~(0xffff<<s)|(x&0xffff)<<s
    for e in range(1,NONE):
        n=new_box(e)
        if n: halves(ADDRESS[e]+16,turned(n))
    for a,r in RECTS.items(): halves(a,r)
    P[ADDRESS[GROUND]]=word(ADDRESS[GROUND])&~0xF00; P.update(WORDS); return {a:v for a,v in sorted(P.items()) if v!=word(a)}
if __name__=='__main__':
    P=patches(); print(len(P),'words;',sum(1 for e in range(1,NONE) if new_box(e)),'places;',len(RECTS),'touch areas')
    print({hex(a):r for a,r in RECTS.items()})
    # boxes of the settings that stay where they are
    import collections
    print(collections.Counter(box(e) for e in range(330,1474) if not new_box(e)).most_common(60))
