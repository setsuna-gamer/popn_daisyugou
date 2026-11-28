"""Minimal ISO9660 reader supporting 2048-byte ISO and 2352-byte raw BIN (MODE1/MODE2)."""
import struct, sys, os

SYNC = b"\x00" + b"\xff" * 10 + b"\x00"

class Iso:
    def __init__(self, path):
        self.f = open(path, "rb")
        head = self.f.read(16)
        if head[:12] == SYNC:
            self.ss = 2352
            mode = head[15]
            self.off = 24 if mode == 2 else 16
        else:
            self.ss = 2048
            self.off = 0
        pvd = self.sector(16)
        assert pvd[1:6] == b"CD001", pvd[:8]
        self.volid = pvd[40:72].decode("ascii", "replace").strip()
        self.root = self.parse_rec(pvd[156:156 + 34])

    def sector(self, lba, n=1):
        out = bytearray()
        for i in range(n):
            self.f.seek((lba + i) * self.ss + self.off)
            out += self.f.read(2048)
        return bytes(out)

    def read(self, lba, size):
        if self.ss == 2048:
            self.f.seek(lba * 2048)
            return self.f.read(size)
        n = (size + 2047) // 2048
        return self.sector(lba, n)[:size]

    @staticmethod
    def parse_rec(b):
        ln = b[0]
        lba = struct.unpack_from("<I", b, 2)[0]
        size = struct.unpack_from("<I", b, 10)[0]
        flags = b[25]
        nl = b[32]
        name = b[33:33 + nl]
        return dict(lba=lba, size=size, dir=bool(flags & 2), name=name)

    def listdir(self, rec):
        data = self.read(rec["lba"], rec["size"])
        i = 0
        out = []
        while i < len(data):
            ln = data[i]
            if ln == 0:
                i = (i // 2048 + 1) * 2048
                continue
            r = self.parse_rec(data[i:i + ln])
            i += ln
            if r["name"] in (b"\x00", b"\x01"):
                continue
            r["name"] = r["name"].decode("ascii", "replace").split(";")[0]
            out.append(r)
        return out

    def walk(self, rec=None, path=""):
        rec = rec or self.root
        for r in self.listdir(rec):
            p = path + "/" + r["name"]
            if r["dir"]:
                yield p, r
                yield from self.walk(r, p)
            else:
                yield p, r

    def find(self, path):
        for p, r in self.walk():
            if p.upper() == path.upper():
                return r

if __name__ == "__main__":
    iso = Iso(sys.argv[1])
    print("VOL", iso.volid, "sector", iso.ss)
    for p, r in iso.walk():
        print(("D " if r["dir"] else "F ") + f"{r['lba']:8d} {r['size']:11d} {p}")
