"""the 3,303 places of the touch screen: (up, right, height, width) as stored, screen turned; box() gives them as the user sees them"""
import struct
from pathlib import Path
B=0xC0100000; MAIN=(Path(__file__).resolve().parents[2]/'firmware-stock'/'hero-plus-lcd'/'unpacked'/'main.bin').read_bytes(); TABLE=0xC079F8F0; NONE=3303
word=lambda a:struct.unpack_from('<I',MAIN,a-B)[0]
ADDRESS=[word(TABLE+4*i) for i in range(NONE)]
REC=[struct.unpack_from('<20h',MAIN,a-B) for a in ADDRESS]
def box(e):
    x,y,w,h=REC[e][8:12]; return y,240-x-w,h,w      # left, top, width, height
def size(e): return REC[e][10],REC[e][11]
