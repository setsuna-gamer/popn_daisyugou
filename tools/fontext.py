"""曲コメントの字の追加（REPORT 4.55）。

純正の字は JIS 第 1 水準（0x227ff0 の表、16 字ずつ）と、追加の 25 字（0x21aa50 の u16 の列、0 で終わり）だけで、第 2 水準の字
（「絆」など）は出ない。追加の列を EXT に移して続きを足し、字の絵をシート 1 の最後のページの空きマスに描く
（純正と同じく、縁のぼかしは半透明ではなく灰色）。
"""
import struct
from PIL import Image, ImageDraw, ImageFont
from tex import Page

SHEET = 1
GROUP_VA, EXTRA_VA = 0x227ff0, 0x21aa50                # JIS の表（u32 x 256）、追加の列（u16 x 240）
EXTRA_REFS = (0x135b54, 0x135b5c)                      # 追加の列の番地を作る lui / addiu
EXTRA_N, EXTRA_MAX = 240, 48                           # 列の長さ、使えるマス（y = 320 から下はカテゴリの絵）
FONT = r'C:\Windows\Fonts\BIZ-UDGothicB.ttc'
FALLBACK = r'C:\Windows\Fonts\NotoSansJP-VF.ttf'


def jis(ch):
    """JIS の番号（全角でなければ None）。"""
    b = ch.encode('cp932', 'replace')
    if len(b) < 2:
        return None
    h, l = b
    v = (h - (0x71 if h < 0xa0 else 0xb1)) * 2 + 1
    if l >= 0x80:
        l -= 1
    if l >= 0x9e:
        l -= 0x7d
        v += 1
    else:
        l -= 0x1f
    return v << 8 | l


def _glyph(ch):
    try:
        f = ImageFont.truetype(FONT, 16)
    except OSError:
        f = ImageFont.truetype(FALLBACK, 16)
    im = Image.new('L', (16, 16), 0)
    x0, y0, x1, y1 = f.getbbox(ch)
    ImageDraw.Draw(im).text(((16 - (x1 - x0)) // 2 - x0, (16 - (y1 - y0)) // 2 - y0), ch, fill=255, font=f)
    return im


def add(elf, fo, ext, point, subs, comments):
    """comments（cp932 のバイト列）に出てくる、純正にない字を足す。subs = シート 1（書き換える）。足した字を返す。"""
    groups = {b for b in struct.unpack_from('<256I', elf, fo(GROUP_VA)) if b}
    col = list(struct.unpack_from('<%dH' % EXTRA_N, elf, fo(EXTRA_VA)))
    n = col.index(0)
    have, new = set(col[:n]), {}
    for t in comments:
        for ch in t.decode('cp932', 'replace'):
            j = jis(ch)
            if j is not None and j not in have and not any(b <= j < b + 16 for b in groups):
                new.setdefault(j, ch)
    new = dict(sorted(new.items()))
    assert n + len(new) <= EXTRA_MAX, '追加の字が多すぎる: %d' % len(new)
    if not new:
        return ''
    page = Page(subs[4])
    cache = {}
    for k, (j, ch) in enumerate(new.items(), n):
        im = _glyph(ch)
        x0, y0 = 256 + (k & 15) * 16, 256 + (k >> 4) * 16
        for y in range(16):
            for x in range(16):
                a = im.getpixel((x, y))
                if a not in cache:
                    cache[a] = page.nearest((a, a, a, 128) if a >= 24 else (0, 0, 0, 0))
                page.px[(y0 + y) * page.w + x0 + x] = cache[a]
        col[k] = j
    subs[4] = page.bytes()
    point(elf, *EXTRA_REFS, ext.va(ext.put(struct.pack('<%dH' % EXTRA_N, *col), 4)))
    return ''.join(new.values())
