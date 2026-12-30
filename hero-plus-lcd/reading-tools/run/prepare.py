# cut the three parts of the firmware that the tools read out of firmware-stock/hero-plus-lcd/unpacked/HD3.21-firmware.bin into lcd/ ; run once
import os
here=os.path.dirname(os.path.abspath(__file__)); d=open(os.path.join(here,'..','..','..','firmware-stock','hero-plus-lcd','unpacked','HD3.21-firmware.bin'),'rb').read()
os.makedirs(os.path.join(here,'lcd'),exist_ok=True)
for name,at,size in (('sec_0054000_c0100000.bin',0x54000,7233540),('sec_1180800_c5dfffb0.bin',0x1180800,4080616),('sec_0b44800_00000000.bin',0xb44800,6535168)):
    open(os.path.join(here,'lcd',name),'wb').write(d[at+0x100:at+0x100+size]); print(name,size)
