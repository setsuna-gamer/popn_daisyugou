"""PS1 TIM images (4 / 8 / 16 bpp) -> PIL RGBA."""
import struct
import numpy as np
from PIL import Image


def _rgba(c):
    c = np.asarray(c, np.uint32)
    r = (c & 31) << 3; g = ((c >> 5) & 31) << 3; b = ((c >> 10) & 31) << 3
    a = np.where(c == 0, 0, 255)                       # colour 0 (black, no STP bit) is transparent
    return np.stack([r, g, b, a], -1).astype(np.uint8)


def decode(t, clut_row=0):
    assert t[:4] == b'\x10\0\0\0', t[:8].hex()
    fl = struct.unpack_from('<I', t, 4)[0]
    p = 8
    clut = None
    if fl & 8:
        cl, cx, cy, cw, ch = struct.unpack_from('<IHHHH', t, p)
        pal = np.frombuffer(t, np.uint16, cw * ch, p + 12).reshape(ch, cw)
        clut = _rgba(pal[min(clut_row, ch - 1)])
        p += cl
    bl, x, y, w, h = struct.unpack_from('<IHHHH', t, p)
    px = np.frombuffer(t, np.uint8, w * h * 2, p + 12)
    mode = fl & 3
    if mode == 0:
        idx = np.stack([px & 15, px >> 4], -1).reshape(h, w * 4)
        img = clut[idx]
    elif mode == 1:
        img = clut[px.reshape(h, w * 2)]
    else:
        img = _rgba(np.frombuffer(px.tobytes(), np.uint16).reshape(h, w))
    return Image.fromarray(img, 'RGBA')
