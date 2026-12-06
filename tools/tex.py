"""pop'n music PS2 IMAGE.DAT texture subfiles (after LZ, see plz.py).

Layout: u16 width, u16 height, ... header 0x10 bytes, 256-entry RGBA palette (CSM1 order,
alpha 0-0x80), then width*height 8bpp pixels in PS2 GS PSMT8 swizzled order.
usage: python tex.py <subfile.bin> <out.png>
"""
import struct
from functools import lru_cache
import numpy as np
from PIL import Image


@lru_cache(None)
def _map(w, h):
    """m[y*w+x] = index in the swizzled buffer."""
    m = [0] * (w * h)
    for y in range(h):
        for x in range(w):
            bl = (y & ~0xf) * w + (x & ~0xf) * 2
            sw = (((y + 2) >> 2) & 1) * 4
            py = (((y & ~3) >> 1) + (y & 1)) & 7
            cl = py * w * 2 + ((x + sw) & 7) * 4
            bn = ((y >> 1) & 1) + ((x >> 2) & 2)
            m[y * w + x] = bl + cl + bn
    return m


@lru_cache(None)
def _map_np(w, h):
    return np.array(_map(w, h), dtype=np.intp)


def unswizzle8(buf, w, h):
    # numpy でまとめて並べ替える（1 画素ずつの Python のループはビルドで 7 分かかっていた）
    src = np.frombuffer(bytes(buf[:w * h]), dtype=np.uint8)
    return bytearray(src[_map_np(w, h)].tobytes())


def swizzle8(lin, w, h):
    out = np.zeros(w * h, dtype=np.uint8)
    out[_map_np(w, h)] = np.frombuffer(bytes(lin[:w * h]), dtype=np.uint8)
    return bytearray(out.tobytes())


def csm(i):
    """Pixel index -> palette slot (CSM1 swaps bits 3 and 4)."""
    return (i & 0xe7) | ((i & 0x08) << 1) | ((i & 0x10) >> 1)


class Page:
    """Editable texture page (linear pixel indices + palette in pixel-index order)."""
    def __init__(self, data):
        self.head = bytes(data[:0x10])
        self.w, self.h = struct.unpack_from('<HH', data, 0)
        pal = data[0x10:0x410]
        self.pal = [tuple(pal[csm(i) * 4:csm(i) * 4 + 4]) for i in range(256)]
        self.px = unswizzle8(data[0x410:0x410 + self.w * self.h], self.w, self.h)
        self.tail = bytes(data[0x410 + self.w * self.h:])
        self.raw_pal = bytes(pal)

    def rgba(self, x, y):
        return self.pal[self.px[y * self.w + x]]

    def nearest(self, c):
        best, bi = None, 0
        for i, p in enumerate(self.pal):
            d = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2 + 4 * (p[3] - c[3]) ** 2
            if best is None or d < best:
                best, bi = d, i
        return bi

    def blit(self, src, sx, sy, w, h, dx, dy):
        """Copy a w*h rect from Page src (colours remapped to this palette)."""
        cache = {}
        for y in range(h):
            for x in range(w):
                c = src.rgba(sx + x, sy + y)
                if c not in cache:
                    cache[c] = self.nearest(c)
                self.px[(dy + y) * self.w + dx + x] = cache[c]

    def region_uniform(self, x0, y0, w, h):
        vals = {self.px[(y0 + y) * self.w + x0 + x] for y in range(h) for x in range(w)}
        return len(vals) == 1

    def bytes(self):
        return self.head + self.raw_pal + bytes(swizzle8(self.px, self.w, self.h)) + self.tail

    def image(self):
        img = Image.new('RGB', (self.w, self.h))
        img.putdata([self.pal[p][:3] for p in self.px])
        return img


def tex(fn):
    return Page(open(fn, 'rb').read()).image()


if __name__ == '__main__':
    import sys
    tex(sys.argv[1]).save(sys.argv[2])
