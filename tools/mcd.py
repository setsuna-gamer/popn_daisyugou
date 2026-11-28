"""Minimal reader for PCSX2 PS2 memory card images (.ps2, 528-byte pages with ECC).

    python mcd.py <card.ps2>                     list directories / files
    python mcd.py <card.ps2> <dir>/<file> <out>  extract a file
"""
import struct, sys


class Card:
    def __init__(self, path):
        self.raw = open(path, 'rb').read()
        sb = self.raw[:512]
        assert sb.startswith(b'Sony PS2 Memory Card Format '), 'not a PS2 memory card'
        (self.page_len, self.ppc, self.ppb) = struct.unpack_from('<HHH', sb, 0x28)
        (self.clusters, self.alloc_off, self.alloc_end, self.root) = struct.unpack_from('<IIII', sb, 0x30)
        self.ifc = [x for x in struct.unpack_from('<32I', sb, 0x50) if x]
        self.raw_page = self.page_len + (16 if len(self.raw) % (self.page_len + 16) == 0 else 0)
        self.cs = self.page_len * self.ppc                 # cluster size (bytes)
        self.fat = self._fat()

    def page(self, n):
        o = n * self.raw_page
        return self.raw[o:o + self.page_len]

    def cluster(self, c):                                  # absolute cluster
        return b''.join(self.page(c * self.ppc + k) for k in range(self.ppc))

    def _fat(self):
        per = self.cs // 4
        fat = []
        for ic in self.ifc:
            for fc in struct.unpack('<%dI' % per, self.cluster(ic)):
                if fc == 0xffffffff:
                    continue
                fat += struct.unpack('<%dI' % per, self.cluster(fc))
        return fat

    def chain(self, c):                                    # relative to alloc_off
        out = []
        while True:
            out.append(c)
            e = self.fat[c]
            if e == 0xffffffff or not e & 0x80000000:
                break
            c = e & 0x7fffffff
        return out

    def read(self, c, length):
        data = b''.join(self.cluster(self.alloc_off + k) for k in self.chain(c))
        return data[:length]

    def entries(self, c, count):
        d = self.read(c, count * 512)
        for k in range(count):
            e = d[k * 512:(k + 1) * 512]
            mode, length = struct.unpack_from('<HxxI', e, 0)
            cl = struct.unpack_from('<I', e, 0x10)[0]
            name = e[0x40:0x60].split(b'\0')[0].decode('ascii', 'replace')
            mtime = e[0x18:0x20]
            yield mode, length, cl, name, mtime

    def listing(self):
        root = list(self.entries(self.root, 1))[0]
        for mode, length, cl, name, _ in self.entries(self.root, root[1]):
            if name in ('.', '..') or not mode & 0x8000:
                continue
            yield name, [(n, ln) for m, ln, c, n, _ in self.entries(cl, length) if n not in ('.', '..') and m & 0x8000]

    def file(self, path):
        dname, fname = path.split('/')
        root = list(self.entries(self.root, 1))[0]
        for mode, length, cl, name, _ in self.entries(self.root, root[1]):
            if name == dname and mode & 0x8000:
                for m, ln, c, n, mt in self.entries(cl, length):
                    if n == fname and m & 0x8000:
                        return self.read(c, ln), mt
        raise KeyError(path)


def _mtime(mt):
    s, mi, h, d, mo, y = mt[1], mt[2], mt[3], mt[4], mt[5], struct.unpack_from('<H', mt, 6)[0]
    return '%04d-%02d-%02d %02d:%02d:%02d (JST-9)' % (y, mo, d, h, mi, s)


if __name__ == '__main__':
    c = Card(sys.argv[1])
    if len(sys.argv) > 2:
        data, mt = c.file(sys.argv[2])
        open(sys.argv[3], 'wb').write(data)
        print('%s: %d bytes, modified %s' % (sys.argv[2], len(data), _mtime(mt)))
    else:
        for d, files in c.listing():
            print(d, files)
