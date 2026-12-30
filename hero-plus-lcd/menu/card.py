"""makes the files for the card:  python card.py            the page follows the finger, no arrows  -> menu/card/
                                  MENU_ARROWS=1 python card.py    with arrows, no code of our own in the touch path  -> menu/card-arrows/
HERO+ LCD, HD3.21.02.00 only.  The way to bring own code into the camera (command `true` of the script reader) is that of ../stabiliser-card."""
import re,struct,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for p in (HERE,HERE.parent/'tools',HERE.parents[1]/'firmware'/'src'): sys.path.insert(0,str(p))
import cc
import llvmlite.binding as llvm
from pycparser import c_parser
import layout as L, style as Y, filters
MAIN=(HERE.parents[1]/'firmware-stock'/'hero-plus-lcd'/'unpacked'/'main.bin').read_bytes(); B=0xC0100000
firmware=lambda a: struct.unpack_from('<I',MAIN,a-B)[0]
# int sys(address,a,b,c,d,e,f): calls a function of the camera with a..d in r0-r3 and e, f on the stack
SYS=(0xE92D4010,0xE1A0C000,0xE1A00001,0xE1A01002,0xE1A02003,0xE59D3008,0xE59D4010,0xE59DE00C,0xE24DD008,0xE58D4004,0xE58DE000,0xE12FFF3C,0xE28DD008,0xE8BD8010)
DROP=(0xEE070F3E,0xE2800020,0xE2511001,0x1AFFFFFB,0xE3A00000,0xEE070F9A,0xE12FFF1E)          # cache lines: write back and forget; wait
FRESH=(0xE3A01000,0xEE071F9A,0xEE070F35,0xEE071FD5,0xEE071F9A,0xEE071F95,0xE12FFF1E)         # one changed instruction: forget the old one everywhere
JUMP,CALL1,CALL2,CALL3,CALL4,CALL5,STUB=0xC0377360,0xC03BAAAA,0xC043F7CA,0xC041599E,0xC04159E2,0xC04159FC,0xC0377600
TRUE,STOCK=0xC05BF124,0xC0157089                                                            # where the camera keeps the address of its command `true`
RGBAT,ALPHAT=0xC05C5F3A,0xC05C623A
SHADOW=(11,11,7,7,6,6,3,3)                                                                 # black, more and more see-through
def compiled(text,size=0):
    llvm.initialize_all_targets(); llvm.initialize_all_asmprinters(); t='armv6-unknown-linux-gnueabi'
    tm=llvm.Target.from_triple(t).create_target_machine(cpu='arm1136jf-s',features='+strict-align,+soft-float,-vfp2,-vfp2sp',opt=2,reloc='static',codemodel='small')
    q='target triple = "%s"\ntarget datalayout = "%s"\ndeclare i32 @sys(i32, i32, i32, i32, i32, i32, i32)\n%s\nattributes #0 = { nounwind %s"no-builtins" }\n'%(t,tm.target_data,'\n'.join(cc.Compiler(c_parser.CParser().parse(cc.plain(text))).out),'optsize ' if size else '')
    m=llvm.parse_assembly(re.sub(r'define internal (\w+ @(touch|flip|beep|wear|remember|change)\()',r'define \1',q)); m.verify(); tune=llvm.create_pipeline_tuning_options(speed_level=2)
    tune.loop_unrolling=tune.loop_vectorization=tune.slp_vectorization=False
    pb=llvm.create_pass_builder(tm,tune); pb.getModulePassManager().run(m,pb); return tm.emit_object(m)
def link(obj,base,head):
    """-> bytes for the address base, {name: address}, [places of the words that are addresses]"""
    u=lambda f,o:struct.unpack_from('<'+f,obj,o)
    shoff,shn=u('I',32)[0],u('H',48)[0]; sec=[u('10I',shoff+40*i) for i in range(shn)]; names=sec[u('H',50)[0]][4]
    text=lambda o:obj[o:obj.index(b'\0',o)].decode(); out,where,sym,moves=bytearray(head),{},{},[]
    sysat=base+len(out); out+=struct.pack('<%dI'%len(SYS),*SYS)
    for kind in (0,1,2):                 # code and constants, data, empty
        for i,s in enumerate(sec):
            if not s[2]&2 or text(names+s[0]).startswith('.ARM.ex') or (2 if s[1]==8 else s[2]&1)!=kind: continue
            out+=bytes(-len(out)%max(4,s[8])); where[i]=len(out); out+=bytes(s[5]) if s[1]==8 else obj[s[4]:s[4]+s[5]]
    tab=next(s for s in sec if s[1]==2); st=sec[tab[6]][4]
    def symbol(n):
        nm,val,_,info,_,idx=u('IIIBBH',tab[4]+16*n)
        if idx==0:
            assert text(st+nm)=='sys',text(st+nm); return sysat
        return base+where[idx]+val
    for n in range(tab[5]//16):
        nm,_,_,info,_,idx=u('IIIBBH',tab[4]+16*n)
        if nm and idx in where: sym[text(st+nm)]=symbol(n)
    for s in sec:
        if s[1]!=9 or s[7] not in where: continue
        for k in range(s[5]//8):
            place,info=u('II',s[4]+8*k); o=where[s[7]]+place; w,=struct.unpack_from('<I',out,o); kind=info&255; pc=base+o
            if kind==40: continue
            to=symbol(info>>8)
            if kind==2: w=w+to&0xFFFFFFFF; moves.append(o)
            elif kind==3: w=w+to-pc&0xFFFFFFFF
            elif kind in (28,29): w=w&0xFF000000|(to-pc>>2)+((w&0xFFFFFF)-(w<<1&0x1000000))&0xFFFFFF
            else: raise ValueError(kind)
            struct.pack_into('<I',out,o,w)
    out+=bytes(-len(out)%32); return out,dict(sym,sys=sysat),moves
def blx(at,to):
    off=to-(at+4&~3); assert -1<<22<off<1<<22 and not off&3; return 0xF000|off>>12&0x7FF|(0xE800|off>>1&0x7FF)<<16
def words():
    """address -> new word: places, touch areas, table words, colours"""
    P=dict(L.patches()); 
    for a,v in ((RGBAT,Y.RGB),(ALPHAT,Y.ALPHA)):
        for i,x in enumerate(v):
            k=a+i&~3; s=8*(a+i&3); P[k]=P.get(k,firmware(k))&~(255<<s)|x<<s
    return [(a,v) for a,v in sorted(P.items()) if v!=firmware(a)]
def program(swipe=True,last=0,covers=0):
    """d:\\menu2.bin: stands anywhere, its loader adds the address"""
    head=bytearray(128); head[32:60]=struct.pack('<7I',*DROP); head[64:92]=struct.pack('<7I',*FRESH)
    out,sym,moves=link(compiled(named((HERE/'src'/'follow.c').read_text(encoding='utf-8'),WORD5=firmware(CALL3&~3),WORD6=firmware(CALL4&~3),WORD7=firmware(CALL5),BLACK=255,SHADE=', '.join(map(str,SHADOW)),LOOKS=len(filters.NAMES),LOOK0=L.LOOK0,CUBES=filters.PLACE,CUBEBYTES=filters.ALL)),0,head); P=words(); at=len(out)
    for a,v in P: out+=struct.pack('<II',a,v)
    out+=bytes(-len(out)%32)
    struct.pack_into('<8I',out,0,0xEA000000|(sym['main']-8>>2)&0xFFFFFF,sym['touch'],sym['flip'],last,at,len(P),blx(CALL1,JUMP) if swipe else 0,blx(CALL2,JUMP+8) if swipe else 0)
    struct.pack_into('<6I',out,96,sym['beep'],blx(CALL3,JUMP+16) if swipe else 0,blx(CALL4,JUMP+16) if swipe else 0,covers,blx(CALL5,JUMP+16) if swipe else 0,sym['wear'])
    n=len(out); moves=[4,8,96,116]+moves; out+=struct.pack('<%dI'%(2+len(moves)),0x554E454D,2+len(moves),*moves); out+=bytes(-len(out)%32); return bytes(out),sym,n,len(P)
def named(text,**v):
    text=cc.plain(text)
    for k,x in v.items(): text=re.sub(r'\b%s\b'%k,x if isinstance(x,str) else '0x%X'%x,text)
    return text
def loader(size,whole):
    text=named((HERE/'src'/'loader.c').read_text(encoding='utf-8'),SIZE=size,ALL=whole,WORD1=firmware(CALL1&~3),WORD2=firmware(CALL2&~3),WORD3=firmware(0xC0414CAC),WORD4=firmware(0xC079F8F0))
    out,sym,_=link(compiled(text,1),JUMP,bytes(8)); assert sym['main']==JUMP+64 and len(out)<=512,(hex(sym['main']),len(out)); return bytes(out)+bytes(512-len(out)),sym
def stub():
    """what the command `true` does for a moment: reads the file of its first word to JUMP and calls JUMP + 64 with the same r0, r1, r2"""
    return (0xE92D4037,0xE5920004,0xE3A01C02,0xE59F4034,0xE1A02004,0xE59F3030,0xE12FFF33,0xE3500000,0x1A000006,0xE1A00004,0xE3A01C02,0xE59F301C,0xE12FFF33,0xE89D0007,0xE2843040,0xE12FFF33,0xE28DD00C,0xE8BD8030,JUMP,0xC028FEE1,0xC02C7950)
def script(how):
    assert firmware(TRUE)==STOCK
    return ('# HERO+ LCD (HD3.21.02.00 only): new menu, test\n'+''.join('writel 0x%08X 0x%08X\n'%(STUB+4*i,w) for i,w in enumerate(stub()))
            +'writel 0x%08X 0x%08X\ntrue d:\\menu1.bin d:\\menu2.bin %d\nwritel 0x%08X 0x%08X\n'%(TRUE,STUB,how,TRUE,STOCK))
def bitmaps(raw):
    """resource/bitmaps.bin: index of 1,380 pictures, 16 bytes each, then the pictures"""
    from pics import ORIG as old
    out=bytearray(old[:0x20+16*1380]); body=bytearray()
    for i,p in enumerate(raw): struct.pack_into('<II',out,0x20+16*i,len(out)+len(body),len(p)); body+=p
    return bytes(out+body)
def files():
    import preview; how=0 if L.ARROWS else 2; pic=bitmaps(preview.new_raw()); more={}
    if not L.ARROWS: import covers; more={'menu3.bin':covers.blob(),**filters.files()}
    p,s,n,k=program(not L.ARROWS,struct.unpack_from('<I',pic,0x20+16*1379)[0],len(more.get('menu3.bin',b''))); l,ls=loader(n,len(p))
    return {'autoexec.ash':script(how).encode(),'menu1.bin':l,'menu2.bin':p,**more,'resource/bitmaps.bin':pic,'resource/strings.bin':strings()},s,ls
def strings():
    from pics import romfile; return romfile('strings.bin')
if __name__=='__main__':
    f,s,ls=files(); out=HERE/('card-arrows' if L.ARROWS else 'card')
    for k,v in f.items(): (out/k).parent.mkdir(parents=True,exist_ok=True); (out/k).write_bytes(v)
    print(out.name,{k:len(v) for k,v in f.items()})
