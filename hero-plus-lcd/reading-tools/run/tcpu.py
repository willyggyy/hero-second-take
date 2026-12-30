"""armemu's processor with the 16-bit instructions of ARMv6 added"""
import sys,struct,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','..','firmware','tests'))
import armemu
from armemu import CPU,Undefined,Stop,s32,ror,M
armemu.THUMB.clear()
END=0xFFFFFFF0
class T(CPU):
    t=0
    def jump(self,v): self.t=v&1; self.r[15]=v&~1 if v&1 else v&~3
    def nz(self,v): self.n=v>>31; self.z=int(v==0)
    def step(self):
        r=self.r; pc=r[15]; k=self.hooks.get(pc)
        if k is not None:
            q=k(self)
            if q is not None: r[0]=q&M
            if r[15]==pc: self.jump(r[14])
            return
        if self.t: self.count+=1; return self.tstep()
        w=self.rw(pc); c=w>>28
        if c==15 and w>>25==0x7D:
            o=w&0xFFFFFF; o-=(1<<24) if o&0x800000 else 0; r[14]=pc+4; self.t=1; r[15]=(pc+8+o*4+(w>>23&2))&M; self.count+=1; return
        if c<15 and (w&0x0FFFFFD0)==0x012FFF10:
            if not self.cond(c): r[15]=pc+4; return
            t=self.g(w&15)
            if w&0x20: r[14]=pc+4
            self.jump(t); return
        if c<15 and (w&0x0E108000)==0x08108000 and self.cond(c):   # ldm with pc
            rn=w>>16&15; up=w>>23&1; pre=w>>24&1; l=[i for i in range(16) if w>>i&1]; b=r[rn]; n=len(l)*4; a=b if up else b-n
            if pre==up: a+=4
            v=[self.rw(a+4*i) for i in range(len(l))]
            if w>>21&1: r[rn]=(b+n if up else b-n)&M
            for i,x in zip(l,v): r[i]=x
            self.jump(r[15]); return
        if c<15 and (w&0x0C10F000)==0x0410F000 and self.cond(c) and not (w>>25&1 and w&16):
            off=w&0xFFF if not w>>25&1 else self.shift(w)[0]; rn=w>>16&15; b=self.g(rn); e=(b+off if w>>23&1 else b-off)&M; a=e if w>>24&1 else b
            v=self.rw(a)
            if not w>>24&1 or w>>21&1: r[rn]=e
            self.jump(v); return
        super().step()
    def tstep(self):
        r=self.r; pc=r[15]; x=self.rh(pc); r[15]=pc+2; op=x>>12; d=x&7; m=x>>3&7
        if op<2:
            if x>>11==3:
                b=x>>6&7 if x>>10&1 else r[x>>6&7]
                v,C,V=self.adc(r[m],~b&M,1) if x>>9&1 else self.adc(r[m],b,0); r[d]=v; self.nz(v); self.c=C; self.v=V; return
            n=x>>6&31; t=x>>11&3; a=r[m]
            if t==0: v=(a<<n)&M; C=(a>>(32-n))&1 if n else self.c
            else:
                n=n or 32; C=(a>>(n-1))&1
                v=(a>>n if n<32 else 0) if t==1 else (s32(a)>>min(n,31))&M
            r[d]=v; self.nz(v); self.c=C; return
        if op<4:
            d=x>>8&7; i=x&255; t=x>>11&3
            if t==0: r[d]=i; self.nz(i); return
            v,C,V=self.adc(r[d],i,0) if t==2 else self.adc(r[d],~i&M,1); self.nz(v); self.c=C; self.v=V
            if t!=1: r[d]=v
            return
        if x>>10==16:
            o=x>>6&15; a=r[d]; b=r[m]; C=self.c; V=self.v; st=True
            if o==0: v=a&b
            elif o==1: v=a^b
            elif o in(2,3,4,7):
                n=b&255; v=a
                if n:
                    if o==2: v=(a<<n)&M if n<32 else 0; C=(a>>(32-n))&1 if n<=32 else 0
                    elif o==3: v=a>>n if n<32 else 0; C=(a>>(n-1))&1 if n<=32 else 0
                    elif o==4: v=(s32(a)>>min(n,31))&M; C=(a>>(min(n,32)-1))&1
                    else: v=ror(a,n); C=v>>31
            elif o==5: v,C,V=self.adc(a,b,self.c)
            elif o==6: v,C,V=self.adc(a,~b&M,self.c)
            elif o==8: v=a&b; st=False
            elif o==9: v,C,V=self.adc(0,~b&M,1)
            elif o==10: v,C,V=self.adc(a,~b&M,1); st=False
            elif o==11: v,C,V=self.adc(a,b,0); st=False
            elif o==12: v=a|b
            elif o==13: v=a*b&M
            elif o==14: v=a&~b&M
            else: v=~b&M
            if st: r[d]=v
            self.nz(v); self.c=C; self.v=V; return
        if x>>10==17:
            o=x>>8&3; d|=x>>4&8; k=x>>3&15; b=(pc+4) if k==15 else r[k]
            if o==3:
                if x&0x80: r[14]=pc+3
                return self.jump(b)
            a=(pc+4) if d==15 else r[d]
            if o==1: v,self.c,self.v=self.adc(a,~b&M,1); self.nz(v); return
            v=(a+b)&M if o==0 else b
            if d==15: r[15]=v&~1
            else: r[d]=v
            return
        if x>>11==9: r[x>>8&7]=self.rw((pc+4&~3)+(x&255)*4); return
        if op==5:
            a=(r[m]+r[x>>6&7])&M; o=x>>9&7
            if o==0: self.ww(a,r[d])
            elif o==1: self.wh(a,r[d])
            elif o==2: self.wb(a,r[d])
            elif o==3: v=self.rb(a); r[d]=v|0xFFFFFF00 if v&0x80 else v
            elif o==4: r[d]=self.rw(a)
            elif o==5: r[d]=self.rh(a)
            elif o==6: r[d]=self.rb(a)
            else: v=self.rh(a); r[d]=v|0xFFFF0000 if v&0x8000 else v
            return
        i=x>>6&31
        if op==6:
            a=(r[m]+i*4)&M
            if x>>11&1: r[d]=self.rw(a)
            else: self.ww(a,r[d])
            return
        if op==7:
            a=(r[m]+i)&M
            if x>>11&1: r[d]=self.rb(a)
            else: self.wb(a,r[d])
            return
        if op==8:
            a=(r[m]+i*2)&M
            if x>>11&1: r[d]=self.rh(a)
            else: self.wh(a,r[d])
            return
        if op==9:
            a=(r[13]+(x&255)*4)&M; d=x>>8&7
            if x>>11&1: r[d]=self.rw(a)
            else: self.ww(a,r[d])
            return
        if op==10: r[x>>8&7]=((r[13] if x>>11&1 else pc+4&~3)+(x&255)*4)&M; return
        if op==11:
            k=x>>8&15
            if k==0: n=(x&127)*4; r[13]=(r[13]-n if x&128 else r[13]+n)&M; return
            if k==2:
                v=r[m]; t=x>>6&3; v=v&0xFFFF if t in(0,2) else v&0xFF
                if t==0 and v&0x8000: v|=0xFFFF0000
                if t==1 and v&0x80: v|=0xFFFFFF00
                r[d]=v; return
            if k in(4,5):
                l=[j for j in range(8) if x>>j&1]+([14] if x&256 else []); a=r[13]-4*len(l); r[13]=a
                for j in l: self.ww(a,r[j]); a+=4
                return
            if k in(12,13):
                a=r[13]
                for j in range(8):
                    if x>>j&1: r[j]=self.rw(a); a+=4
                if x&256: v=self.rw(a); r[13]=a+4; return self.jump(v)
                r[13]=a; return
            if k==10:
                t=x>>6&3; v=r[m]; b=v.to_bytes(4,'little')
                if t==0: r[d]=int.from_bytes(b,'big')
                elif t==1: r[d]=(v>>8&0xFF00FF)|(v<<8&0xFF00FF00)
                else: raise Undefined('revsh')
                return
            if k==6: return                                        # cps
            raise Undefined('%08X: %04X'%(pc,x))
        if op==12:
            n=x>>8&7; a=r[n]; l=[j for j in range(8) if x>>j&1]
            for j in l:
                if x>>11&1: r[j]=self.rw(a)
                else: self.ww(a,r[j])
                a+=4
            if not(x>>11&1 and n in l): r[n]=a&M
            return
        if op==13:
            k=x>>8&15
            if k>13: raise Undefined('%08X: %04X'%(pc,x))
            if self.cond(k): o=x&255; o-=256 if o>127 else 0; r[15]=(pc+4+o*2)&M
            return
        if x>>11==28: o=x&0x7FF; o-=0x800 if o&0x400 else 0; r[15]=(pc+4+o*2)&M; return
        if x>>11==30:
            y=self.rh(pc+2); o=x&0x7FF; o-=0x800 if o&0x400 else 0; t=(pc+4+(o<<12)+((y&0x7FF)<<1))&M; r[14]=pc+5
            if y>>11==31: r[15]=t; return
            if y>>11==29: self.t=0; r[15]=t&~3; return
        raise Undefined('%08X: %04X'%(pc,x))
    def run(self,end,limit):
        most=self.count+limit
        while self.r[15]!=end:
            self.step()
            if self.count>most: raise Stop('limit at %08X'%self.r[15])
    def call(self,addr,*args,sp=0xCF000000,limit=400000,stack=()):
        r=self.r; r[13]=sp
        for i,x in enumerate(args[:4]): r[i]=x&M
        for i,x in enumerate(tuple(args[4:])+tuple(stack)): self.ww(sp+i*4,x)
        r[14]=END; self.jump(addr); self.run(END,limit); return r[0]
def image(folder=os.path.join(os.path.dirname(os.path.abspath(__file__)),'lcd')):
    from pathlib import Path
    return next(Path(folder).glob('sec_0054000_*')).read_bytes()
