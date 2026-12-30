"""draws the settings pages as sold with the camera's own code: python try_pages.py OUT.png PAGE [PAGE ...]"""
import sys
from screen import *
from PIL import ImageDraw
def page(a,settings={160+18:1},limit=400000,prepare=None):
    s=Screen()
    for k,v in settings.items(): s.c.wb(SETTINGS+k,v)
    if prepare: prepare(s)
    s.run(0xc034ee3a,a,limit=limit); return s
if __name__=='__main__':
    P=[int(x,16) for x in sys.argv[2:]]; n=(len(P)+3)//4; sheet=Image.new('RGB',(330*4,262*n)); g=ImageDraw.Draw(sheet)
    for k,a in enumerate(P):
        s=page(a); sh=s.shown(); print(hex(a),len(s.log),sh[:16],[x for x in s.said if 'STOP' in x or 'ssert' in x][:2],s.c.count,[hex(x) for x,_ in s.away[:3]])
        sheet.paste(put_together(sh),(330*(k%4),262*(k//4)+16)); g.text((330*(k%4)+4,262*(k//4)+2),hex(a),fill=(255,255,0))
    sheet.save(sys.argv[1])
