"""R-RANDOM（レーンの並びを保ったまま、ずらす）の絵。オプション画面のシート 69（1 人用）と 70（2 人用）に足す。

純正の「S-RANDOM」の S を、同じ絵の中の R（縁取りごと）に置き換えて作る（字形・色・縁は純正のまま）。
シート 70 は同じページ（2）の空きにピクセルの番号をそのまま写す。シート 69 は「S-RANDOM」のあるページ 4 に空きが
ないので、空いているページ 5 に色を合わせて置く（categories.place_icons）。UI シートにページは足さない。
ゲームの絵の指定は (シート << 48) | 絵の番号（純正の表 0x228d40 など）。番号は SpriteDef.append の返り値。
"""
from PIL import Image
from tex import Page
from categories import place_icons

# シート: (S-RANDOM の絵の番号, 置くページ（1 から）, 空きの範囲 (x0, y0, x1, y1)、同じページなら None)
SHEETS = {69: (94, 5, (0, 100, 512, 200)), 70: (51, 2, None)}
SHEET70_AT = (110, 100)                                # シート 70 のページ 2 の空き（左上）
R_COLS = (19, 33)                                      # 「S-RANDOM」の R（右の縁を含む。左の 18 列目には S の端が残る）
REST_COLS = (13, 101)                                  # 「-RANDOM」（前の隙間 1 列を含む）
LEAD = 4                                               # 左の余白


def _compose(page, x, y, w, h):
    """「S-RANDOM」の絵（ピクセルの番号）から「R-RANDOM」を作る。返り値は行ごとの番号のリスト。"""
    src = [[page.px[(y + j) * page.w + x + i] for i in range(w)] for j in range(h)]
    cols = [0] * LEAD + list(range(*R_COLS)) + list(range(*REST_COLS))      # 余白は左端の列（S の縁を写さない）
    assert len(cols) == w, len(cols)
    return [[row[c] for c in cols] for row in src]


def build(raw, read_entry, SpriteDef, new_entries):
    """new_entries のシート 69 / 70 に R-RANDOM の絵を足す。返り値 {シート: 絵の番号}。"""
    out = {}
    for sheet, (s_idx, page_no, area) in SHEETS.items():
        subs = list(new_entries.get(sheet) or read_entry(raw(sheet)))
        sdef = SpriteDef(subs[0])
        x, y, w, h = sdef.rect(s_idx)
        src_no = 1 + y // 512
        src = Page(subs[src_no])
        idx = _compose(src, x, y % 512, w, h)
        if area is None:                               # 同じページ: 番号をそのまま写す
            assert src_no == page_no
            dx, dy = SHEET70_AT
            assert src.region_uniform(dx, dy, w, h), 'sheet %d: area not free' % sheet
            for j in range(h):
                for i in range(w):
                    src.px[(dy + j) * src.w + dx + i] = idx[j][i]
            subs[page_no] = src.bytes()
            out[sheet] = sdef.append((dx, (page_no - 1) * 512 + dy, w, h))
            subs[0] = bytes(sdef.d)
        else:                                          # 別のページ: 色を合わせて置く
            im = Image.new('RGBA', (w, h))
            im.putdata([src.pal[p][:3] + (255 if src.pal[p][3] >= 0x40 else 0,) for row in idx for p in row])
            out[sheet] = place_icons(subs, sdef, page_no, [(area, [(0, im)])], ncolors=32)[0]
        new_entries[sheet] = subs
    print('R-RANDOM sprites: %s' % out)
    return out
