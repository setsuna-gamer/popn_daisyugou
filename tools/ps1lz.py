import struct
def lzss(src):
    win=bytearray(4096); r=0xfee; out=bytearray(); i=0; flags=0
    n=len(src)
    while i<n:
        flags>>=1
        if not flags&0x100:
            flags=src[i]|0xff00; i+=1
            if i>=n: break
        if flags&1:
            c=src[i]; i+=1; out.append(c); win[r]=c; r=(r+1)&0xfff
        else:
            if i+1>=n: break
            b0=src[i]; b1=src[i+1]; i+=2
            p=b0|((b1&0xf0)<<4); l=(b1&0xf)+3
            for k in range(l):
                c=win[(p+k)&0xfff]; out.append(c); win[r]=c; r=(r+1)&0xfff
    return bytes(out)

def unpack(blob):
    """Decode a PS1 pop'n compressed object. Returns (kind, data)."""
    w0=struct.unpack_from('<I',blob,0)[0]
    size=w0&0x3fffffff
    if w0&0x80000000: kind=3
    elif w0&0x40000000: kind=2
    else: return 1, blob[4:4+size]
    total=struct.unpack_from('<I',blob,4)[0]
    src=blob[8:8+total]; out=bytearray(); at=0
    while at<total:
        ln=struct.unpack_from('<H',src,at)[0]; at+=2
        out+=lzss(src[at:at+ln]); at+=ln
    return kind, bytes(out[:size]) if kind==2 else bytes(out)
