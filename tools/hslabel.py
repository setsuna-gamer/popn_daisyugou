"""ハイスピードの値（×1.0〜×10.0、0.1 刻み）の絵。オプション画面（シート 69 / 70 / 8）とプレイ画面（シート 642 / 634）。

純正の絵は 0.5 刻み（1.5〜6.0）しかない。ゲームには常に ×2.5 を選ばせておき、その絵のテクスチャ（ページの控え。ゲームが
毎フレーム GS へ送る）を実行時に実際の値の絵へ書き換える。純正のスプライトとして描かれるので、決定後もフェードや
表示の順番が純正と同じになる。
字形は純正の絵から取り出す。9 は 6 の 180 度回転、8 と 7 は純正にないので作る。
"""
import struct
import numpy as np
from PIL import Image
from tex import Page, swizzle8

STEP = 2                                               # 選ばせておく純正の段（0 = 1.5、1 = 2.0、2 = 2.5）
V_MIN, V_MAX = 10, 100                                 # 値 x 10
OPT_SHEET, OPT_FIRST = 8, 126                          # ×1.0, 1.5, 2.0, ... 6.0 の順（字形の元。曲決定後の画面では使われない）
# ×2.5 の絵: 69 = 曲決定後の画面（1 人用、0x14b99c）、70 = 同（2 人用、0x14b980）、8 = 選曲画面側
# 69 / 70 は 2.0, 3.0, 4.0, 5.0, 6.0, 1.5, 2.5, ... の順
OPT = ((69, 77 + 6), (70, 34 + 6), (OPT_SHEET, OPT_FIRST + STEP + 1))
HUD = ((642, 57), (634, 97))                           # ×2.0, 1.5, 3.0, 2.5, 4.0, 3.5, 5.0, 4.5, 6.0, 5.5 の順
HUD_ORDER = (20, 15, 30, 25, 40, 35, 50, 45, 60, 55)

HUD7 = ('99999999', '99999999', '97..3999', '1...8996', '...3999.', '...8996.', '..3999..', '..8999..',
        '..8999..')
OPT7 = ('##########', '##########', '##########', '###..#####', '###..#####', '##...####.', '....#####.',
        '....####..', '...#####..', '...#####..', '..#####...', '..#####...', '..#####...', '..#####...',
        '..#####...', '..#####...', '..#####...')
OPT8 = ('..######..', '.########.', '####..####', '####..####', '####..####', '####..####', '.###..###.',
        '..######..', '..######..', '.###..###.', '####..####', '####..####', '####..####', '####..####',
        '####..####', '.########.', '..######..')


def _bitmap(rows):
    return np.array([[0.0 if c == '.' else 1.0 if c == '#' else int(c) / 9 for c in r] for r in rows])


def _page_rect(subs, sdef, k):
    x, y, w, h = sdef.rect(k)
    return Page(subs[1 + y // 512]), 1 + y // 512, x, y % 512, w, h


def _rgba(page, x, y, w, h):
    return np.array([[page.rgba(x + i, y + j) for i in range(w)] for j in range(h)], dtype=np.float64)


def _coverage(a):
    """水色の濃さ 0..1（黒い縁と背景は 0）。"""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    c = np.minimum(g, b) / 245.0
    c[(r > 40) | (np.abs(g - b) > 40)] = 0.0           # 背景（緑・灰色）
    c[a[..., 3] == 0] = 0.0
    c[c < 0.12] = 0.0
    return np.clip(c, 0, 1)


def _trim(g):
    """左右の空きを除く。"""
    cols = np.where(g.max(axis=0) > 0.2)[0]
    return g[:, cols[0]:cols[-1] + 1]


def _dilate(mask, r2):
    h, w = mask.shape
    out = np.zeros_like(mask)
    r = int(r2 ** 0.5)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r2:
                src = mask[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
                out[max(0, dy):h - max(0, -dy), max(0, dx):w - max(0, -dx)] |= src
    return out


def _compose(glyphs, dot, shape, x_lead, w_lead, x_dot, x_tail, w_tail, v, clip_x, right=0):
    """値 v の数字の部分の濃さ（shape の大きさ）。clip_x より左と、右端の right 列（黒い縁の分）は使わない。"""
    h, w = shape[0], shape[1] - right
    if v >= 100:                                       # 10.0: 横に並べてから縮めて枠に収める
        parts, gap = [glyphs[1], glyphs[0], dot, glyphs[0]], 2
        wide = np.zeros((h, sum(p.shape[1] for p in parts) + gap * 3))
        x = 0
        for p in parts:
            wide[:, x:x + p.shape[1]] = np.maximum(wide[:, x:x + p.shape[1]], p)
            x += p.shape[1] + gap
        room = min(x_tail + w_tail, w) - x_lead + 1
        if wide.shape[1] > room:
            im = Image.fromarray((wide * 255).astype(np.uint8)).resize((room, h), Image.LANCZOS)
            wide = np.asarray(im) / 255.0
        out = np.zeros(shape)
        x0 = min(x_tail + w_tail, w) - wide.shape[1]
        out[:, x0:x0 + wide.shape[1]] = wide
        return out
    out = np.zeros(shape)
    for g, x, cell in ((glyphs[v // 10], x_lead, w_lead), (glyphs[v % 10], x_tail, w_tail)):
        x0 = min(max(x + int(round((cell - g.shape[1]) / 2)), clip_x), w - g.shape[1])
        out[:, x0:x0 + g.shape[1]] = np.maximum(out[:, x0:x0 + g.shape[1]], g)
    out[:, x_dot:x_dot + dot.shape[1]] = np.maximum(out[:, x_dot:x_dot + dot.shape[1]], dot)
    return out


def _rot(g, rows):
    """rows = (上, 下) の範囲だけを 180 度回す（6 → 9）。"""
    out = np.zeros_like(g)
    out[rows[0]:rows[1]] = g[rows[0]:rows[1]][::-1, ::-1]
    return out


def _indices(page, target, keep):
    """RGBA の絵をページのパレット番号へ（keep = 触らないピクセルの番号、-1 は変換）。"""
    cache, out = {}, np.zeros(target.shape[:2], dtype=np.uint8)
    for y in range(target.shape[0]):
        for x in range(target.shape[1]):
            if keep[y, x] >= 0:
                out[y, x] = keep[y, x]
                continue
            c = tuple(int(round(t)) for t in target[y, x])
            if c not in cache:
                cache[c] = page.nearest(c)
            out[y, x] = cache[c]
    return out


def _offsets(page, x, y, w, h):
    """ページの控えの中での各ピクセルの位置（スウィズル後）。"""
    idx = np.zeros((page.h, page.w), dtype=np.int64)
    idx[y:y + h, x:x + w] = np.arange(1, w * h + 1).reshape(h, w)
    flat = [0] * (w * h)
    # スウィズルは場所の入れ替えだけなので、番号を 2 バイトに分けて通せば位置が分かる
    lo = swizzle8(bytes((idx & 0xff).astype(np.uint8).tobytes()), page.w, page.h)
    hi = swizzle8(bytes((idx >> 8).astype(np.uint8).tobytes()), page.w, page.h)
    a = np.frombuffer(bytes(lo), np.uint8).astype(np.int64) | np.frombuffer(bytes(hi), np.uint8).astype(np.int64) << 8
    for p in np.nonzero(a)[0]:
        flat[a[p] - 1] = int(p)
    return struct.pack('<%dI' % (w * h), *flat)


def _option_glyphs(subs, sdef):
    cov = {}
    for i in range(11):
        page, _, x, y, w, h = _page_rect(subs, sdef, OPT_FIRST + i)
        cov[10 + 5 * i] = _coverage(_rgba(page, x, y, w, h))
    cross = cov[25].copy()
    cross[:, 13:] = 0
    dot = cov[25][:, 24:29].copy()
    dot[:19] = 0
    glyph = {}
    for d in range(1, 7):
        g = cov[10 * d].copy()
        g[:, :13] = 0
        g[:, 25:] = 0
        if d == 4:                                     # 4 は横に広いので点の手前まで
            g[19:, 24:] = 0
        glyph[d] = _trim(g)
    g = cov[20].copy()
    g[:, :28] = 0
    g[21:, :29] = 0
    glyph[0] = _trim(g)
    rows = np.where(glyph[6].max(axis=1) > 0.2)[0]
    glyph[9] = _rot(glyph[6], (rows[0], rows[-1] + 1))
    for d, bm in ((7, OPT7), (8, OPT8)):
        g = np.zeros((cross.shape[0], 10))
        g[rows[0] + (rows[-1] + 1 - rows[0] - 17) // 2:][:17] = _bitmap(bm)
        glyph[d] = g
    return cross, glyph, _trim(dot)


def _option(subs, sdef, sheet, k, font):
    cross, glyph, dot = font
    page, pno, x, y, w, h = _page_rect(subs, sdef, k)
    native = _rgba(page, x, y, w, h)
    clear = page.px[(y + 0) * page.w + x]               # 左上の角（透明）
    for j in range(h):
        for i in range(w):
            if page.rgba(x + i, y + j)[3] == 0:
                clear = page.px[(y + j) * page.w + x + i]
    images = []
    for v in range(V_MIN, V_MAX + 1):
        c = np.maximum(cross, _compose(glyph, dot, (h, w), 13, 12, 25, 28, 13, v, 12))
        border = _dilate(c > 0.3, 10)
        out = np.zeros((h, w, 4))
        out[..., 3] = 128
        for k, full in enumerate((0, 245, 246)):
            out[..., k] = c * full
        keep = np.full((h, w), -1)
        keep[~border] = clear
        images.append(_indices(page, out, keep).tobytes())
    return sheet, pno, _offsets(page, x, y, w, h), images, native


def _hud(subs, sdef, sheet, first, font=None, x_lead=24):
    """font: 別のシートから取り出した (字形, 点)（634 は背景が混ざるので 642 のものを使う）。"""
    cov = {}
    for k, v in enumerate(HUD_ORDER):
        page, _, x, y, w, h = _page_rect(subs, sdef, first + k)
        cov[v] = np.clip(_coverage(_rgba(page, x, y, w, h)) * 245 / 224, 0, 1)    # 水色の b は 224 まで（暗くならないように）
    h, w = cov[25].shape

    def cut(v, x0, x1, y0=0, y1=10):
        g = np.zeros((h, x1 - x0))
        g[y0:y1] = cov[v][y0:y1, x0:x1]
        return g
    glyph = {1: cut(15, 24, 33), 2: cut(25, 24, 33), 3: cut(35, 24, 33, 0, 11), 4: cut(45, 23, 33), 5: cut(55, 24, 33),
             6: cut(60, 24, 33), 0: cut(20, 36, 46)}
    for d in glyph:
        glyph[d][:, :][glyph[d] < 0.2] = 0
    glyph[5] = cut(25, 37, 46)                         # 右側の 5 の方がきれい
    for d in (1, 2, 3, 4, 6):
        glyph[d][8:, -1] *= 0 if d != 4 else 1         # 右下の点が入った所を除く
    glyph = {d: _trim(g) for d, g in glyph.items()}
    glyph[9] = _rot(glyph[6], (1, 10))
    g8 = glyph[9].copy()
    g8[5:] = glyph[6][5:]
    glyph[8] = g8
    g7 = np.zeros((h, 8))
    g7[1:10] = _bitmap(HUD7)
    glyph[7] = g7
    dot = np.zeros((h, 4))
    dot[9:13] = cov[25][9:13, 32:36]
    dot = _trim(dot)
    if font:
        glyph, dot = font
    page, pno, x, y, w, h = _page_rect(subs, sdef, first + HUD_ORDER.index(25))
    native = _rgba(page, x, y, w, h)
    px = np.array([[page.px[(y + j) * page.w + x + i] for i in range(w)] for j in range(h)])
    dark = (native[..., :3].sum(axis=2) < 100)
    bg = np.array([[-1 if dark[j, i] or cov[25][j, i] > 0.1 else px[j, i] for i in range(w)] for j in range(h)])
    vals, cnt = np.unique(bg[bg >= 0], return_counts=True)
    plain = int(vals[cnt.argmax()])                    # いちばん多い背景の色
    images = []
    for v in range(V_MIN, V_MAX + 1):
        # 純正の右の数字は x 37〜44。右端の 1 列は縁に残す（残さないと 7 などの右が切れて見える）
        c = _compose(glyph, dot, (h, w), x_lead, 9, x_lead + 8 if x_lead == 24 else 33, 37, 8, v, x_lead - 1, 1)
        border = _dilate(c > 0.3, 5)
        out = np.zeros((h, w, 4))
        out[..., 3] = 128
        for k, full in enumerate((0, 245, 224)):
            out[..., k] = c * full
        keep = np.full((h, w), -1)
        x1 = x_lead - 1
        keep[:, :x1] = px[:, :x1]                      # 「HS×」は純正のまま
        for j in range(h):
            for i in range(x1, w):
                if not border[j, i]:
                    keep[j, i] = bg[j, i] if bg[j, i] >= 0 else plain
        images.append(_indices(page, out, keep).tobytes())
    return (sheet, pno, _offsets(page, x, y, w, h), images, native), (glyph, dot)


def build(raw, read_entry, SpriteDef, new_entries=None):
    """[(シート, ページ（1 から）, 位置の表（u32 x n）, [値ごとの絵（n バイト）], 元の絵, シートの印)]。先頭の len(OPT) 個が
    オプション画面。シートの印 = (ページ数, 定義の +4, 定義の +0xc): 読み込まれているシートかどうかの照合に使う。"""
    def sheet(n):
        subs = (new_entries or {}).get(n) or read_entry(raw(n))
        return subs, SpriteDef(subs[0])
    def sig(n):
        return struct.unpack_from('<2xHHxxxxxxI', sheet(n)[0][0], 0)
    gl = _option_glyphs(*sheet(OPT_SHEET))
    out = [_option(*sheet(n), n, k, gl) + (sig(n),) for n, k in OPT]
    font = None
    for n, first in HUD:
        lab, font = _hud(*sheet(n), n, first, font, 24 if font is None else 25)
        out.append(lab + (sig(n),))
    return out
