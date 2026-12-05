"""R-RANDOM（レーンの並びを保ったまま、ずらす）の絵。
オプション画面のシート 69（1 人用）と 70（2 人用）に「R-RANDOM」、プレイ画面の右下のシート 642 と 634 に「R-RAN」を足す。

純正の「S-RANDOM」「S-RAN」の S を、同じ絵の中の R（縁取りごと）に置き換えて作る（字形・色・縁は純正のまま）。
シート 70・642・634 は同じページの空きにピクセルの番号をそのまま写す。シート 69 は「S-RANDOM」のあるページ 4 に空きが
ないので、空いているページ 5 に色を合わせて置く（categories.place_icons）。UI シートにページは足さない。
ゲームの絵の指定は (シート << 48) | 絵の番号（純正の表 0x228d40、0x22b710 など）。番号は SpriteDef.append の返り値。
"""
from PIL import Image
from tex import Page
from categories import place_icons

# シート: (S-RANDOM / S-RAN の絵の番号, 置くページ（1 から）, 別のページの空きの範囲 (x0, y0, x1, y1)、同じページの
# 空きの左上 (x, y), 左の余白に写す列, R の列 (x0, x1), 「-RANDOM」「-RAN」の列 (x0, x1))
# 69 / 70: 余白は S の左の縁（1・2 列目。文字はない）。R の左の縁（19 列目）と合わせて 3 列、右も M の外の縁を 3 列残す
# 642 / 634: R と余白の幅は S の幅と同じにして、「-RAN」から右は純正と同じ位置に残す（背景は不透明）
SHEETS = {
    69: (94, 5, (0, 100, 512, 200), None, (1, 2), (19, 33), (13, 103)),
    70: (51, 2, None, (110, 100), (1, 2), (19, 33), (13, 103)),
    642: (74, 2, None, (459, 493), (), (13, 23), (10, 46)),      # プレイ画面（1P）右下の S-RAN（0x22b720）
    634: (114, 3, None, (459, 493), (0, 0), (15, 24), (11, 46)),  # 同（0x22b830）
}
OPTION_SHEETS = (69, 70)
HUD_SHEETS = (642, 634)


def _compose(page, x, y, w, h, lead, r_cols, rest_cols):
    """「S-RANDOM」の絵（ピクセルの番号）から「R-RANDOM」を作る。返り値は行ごとの番号のリスト。"""
    src = [[page.px[(y + j) * page.w + x + i] for i in range(w)] for j in range(h)]
    cols = list(lead) + list(range(*r_cols)) + list(range(*rest_cols))
    assert len(cols) == w, len(cols)
    return [[row[c] for c in cols] for row in src]


def build(raw, read_entry, SpriteDef, new_entries):
    """new_entries のシートに R-RANDOM / R-RAN の絵を足す。返り値 {シート: 絵の番号}。"""
    out = {}
    for sheet, (s_idx, page_no, area, at, lead, r_cols, rest_cols) in SHEETS.items():
        subs = list(new_entries.get(sheet) or read_entry(raw(sheet)))
        sdef = SpriteDef(subs[0])
        x, y, w, h = sdef.rect(s_idx)
        src_no = 1 + y // 512
        src = Page(subs[src_no])
        idx = _compose(src, x, y % 512, w, h, lead, r_cols, rest_cols)
        if area is None:                               # 同じページ: 番号をそのまま写す
            assert src_no == page_no
            dx, dy = at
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
