import struct
def toc(d):
    first,n=struct.unpack_from('<II',d,0)
    return [struct.unpack_from('<II',d,8+i*8) for i in range(n)]
def files(d):
    return [d[s*2048:s*2048+z] for s,z in toc(d)]
def pack(f):
    ver,n,pid=struct.unpack_from('<III',f,0)
    return pid,[struct.unpack_from('<III',f,12+i*12) for i in range(n)]

def objects(d):
    """Flatten POPDATA into objects with global IDs.
    Returns list of dict(id, file, sub, type, data). Pack entries consume consecutive IDs; raw files one ID."""
    out=[]; nid=None
    for i,x in enumerate(files(d)):
        if x[:4] in (b'\x01\0\0\0', b'\x02\0\0\0') and len(x)>=12:
            pid,ents=pack(x)
            if nid is not None and pid!=nid:
                raise ValueError('id gap at file %d: expected %d got %d'%(i,nid,pid))
            for j,(t,o,z) in enumerate(ents):
                out.append(dict(id=pid+j,file=i,sub=j,type=t,data=x[o:o+z]))
            nid=pid+len(ents)
        else:
            out.append(dict(id=nid if nid is not None else None,file=i,sub=None,type=None,data=x))
            if nid is not None: nid+=1
    return out
