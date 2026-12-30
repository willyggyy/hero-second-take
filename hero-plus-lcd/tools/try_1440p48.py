from pathlib import Path
exec(open(Path(__file__).resolve().parent/'try_modes.py',encoding='utf-8').read().split("for protune in")[0])
# 1440p48: one word in the table, then the ordinary commands 1440 and 48
for protune,base in ((0,0xC077C380),(1,0xC077C590)):
    c=fresh(protune); at=base+4*48+5*4; print('word at',hex(at),'is',c.rw(at) if hasattr(c,'rw') else int.from_bytes(c.mem(at,4),'little')); c.ww(at,45)
    c.call(0xc03df0c6|1,4); a=c.rb(PREF+6); c.call(0xc03df108|1,5); b=c.rb(PREF+6); c.call(0xc03df108|1,4); print('Protune',protune,'1440 ->',a,'then 48 ->',b,'then 30 ->',c.rb(PREF+6))
    print('   bit rate the camera asks for in mode 45:',struct.unpack('<f',struct.pack('<I',c.call(0xc03779ce|1,45)))[0],' 46:',struct.unpack('<f',struct.pack('<I',c.call(0xc03779ce|1,46)))[0])
c=fresh(0); c.ww(0xc05c1060+46*64+4,0x42340000); print('46 after writel 45.0 ->',struct.unpack('<f',struct.pack('<I',c.call(0xc03779ce|1,46)))[0])
