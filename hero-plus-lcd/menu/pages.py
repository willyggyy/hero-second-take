"""the settings pages: lists of 24 bytes each (kind, value, pointer, ...), ended by a kind of 0"""
from elements import *
ok=lambda v:0xC0550000<=v<B+len(MAIN)-64 or 0xC0100000<=v<0xC0550000 and v&1
def pages():
    out=[]; a=0xC0770000
    while a<0xC077F000:
        n=0
        while True:
            w=struct.unpack_from('<6I',MAIN,a+24*n-B)
            if not(1<=w[0]<=40 and w[1]<5000 and (w[2]==0 or ok(w[2]))): break
            n+=1
        if n>=1 and word(a+24*n)==0 and any(word(a+24*i+8) for i in range(n)): out.append((a,n)); a+=24*n+4
        else: a+=4
    return out
if __name__=='__main__':
    P=pages(); print(len(P))
    for a,n in P: print(hex(a),n,[tuple('%x'%x if x>5000 else x for x in struct.unpack_from('<6I',MAIN,a+24*i-B)) for i in range(min(n,3))])
