"""pop'n music 6（PS1）のキャラアニメ（POPDATA #7..#67、`/AE_xxx_A|B`）を pop'n 14 のキャラシートへ変換する。

アーカイブ（POPDATA の 1 エントリ、type 4）: 先頭 u32 = オフセット表の大きさ、続いて各パートのオフセット。
  part 0  アニメ定義: u16 0, u16 元テクスチャページ数, u32 スプライト表, u32 (未使用 28 バイト),
          u32 キーフレーム領域, u32 レイヤー記録
          スプライト表: 12 バイト (page, CLUT 行, u, v, w, h)
          キーフレーム: 位置・拡大率は 8 バイト (t, x, y, 0)、3 本目は 4 バイト (t, u8, u8)、t = 0xffff で終端
          レイヤー記録: 36 バイト (u16 種別, u16 スプライト, u32 A, u16 t0, u16 t1, u32 B, u16 ax, u16 ay,
          u32 キー1, u32 キー2, u32 キー3, u32 0)。種別 0xffff = アクション終端（t1 = 長さ）、0xfffe = 全体終端
  part 1  CLUT（16bpp TIM、16 色 × 行）
  part 2+ スプライト k の画像（4bpp TIM、CLUT は part 1 の行を使う。TIM 自身の CLUT は仮のもの）
pop'n 14 の 48 バイト記録 (u64 種別, s64 スプライト, A, t0, t1, B, ax, ay, キー1..3, 0) と同じ並びで、
PS2 pop'n 7 のディーノ（DINO1）は PS1 6 の AE_DIN_A と記録・座標・アクション順まで完全一致する
（REPORT 4.34）。種別 2 の「スプライト」はアクション番号（入れ子再生）。
"""
import struct
from popn8 import ACTS_PERM
import numpy as np
from PIL import Image
from pak import pack
import tim

# 変換対象（PS1 6 のアーカイブ番号 1P, 2P）。キーは ps1char の担当キャラ名
AE_FILES = {
    'HON': (7, 8), '6MR': (10, 11), '6NY': (12, 13), 'GRN': (14, 15), 'KIK': (16, 17), 'PEP': (18, 19),
    'PNO': (20, 21), 'ROK': (22, 23), 'ROS': (24, 25), 'TRN': (26, 27), 'YRI': (28, 29), 'MAY': (30, 31),
    'RLY': (32, 33), 'YUN': (34, 35), 'Y6S': (36, 37), '6BY': (40, 41), '6KG': (42, 43), '6MM': (44, 45),
    '6BB': (48, 49), 'DIN': (50, 51), 'HIG': (52, 53), 'JSC': (54, 55), 'MEB': (56, 57), 'OTK': (58, 59),
    'TMR': (60, 61), 'WDC': (62, 63), 'C60': (64, 65), 'C62': (66, 67),
    'SAZ': (46, 46), 'SHO': (47, 47), 'PPS': (38, 38), 'PAS': (39, 39), '3PP': (9, 9),
}


def _archive(disc6, fi):
    b = disc6.files[fi]
    _, es = pack(b)
    _, o, z = es[0]
    a = b[o:o + z]
    offs = [x for x in struct.unpack_from('<%dI' % (struct.unpack_from('<I', a, 0)[0] // 4), a, 0) if x]
    offs.append(len(a))
    name = a[offs[0] + 0x18:offs[0] + 0x24].split(b'/')[1].decode('ascii', 'replace') if b'/AE_' in a[:0x400] else ''
    return name, [a[offs[k]:offs[k + 1]] for k in range(len(offs) - 1)]


def parse(disc6, fi):
    """アーカイブ fi -> dict(sprites=[RGBA 画像 or None], rects=[(w, h)], kf=(bytes, base), acts=[(記録, 長さ)])."""
    _, parts = _archive(disc6, fi)
    d = parts[0]
    _, _, o_spr, o_x, o_kf, o_rec = struct.unpack_from('<HH4I', d, 0)
    spr = [struct.unpack_from('<6H', d, o_spr + 12 * i) for i in range((o_x - o_spr) // 12)]
    clut_t = parts[1]
    _, _, _, cw, ch = struct.unpack_from('<IHHHH', clut_t, 8)
    pal = np.frombuffer(clut_t, np.uint16, cw * ch, 20).reshape(ch, cw)
    images = []
    for k, (_, cl, _, _, w, h) in enumerate(spr):
        if not w or not h or k + 2 >= len(parts):
            images.append(None)
            continue
        t = parts[k + 2]
        p = 8 + struct.unpack_from('<I', t, 8)[0]          # 4bpp TIM: 自前 CLUT ブロックの後ろ
        _, _, _, iw, ih = struct.unpack_from('<IHHHH', t, p)
        px = np.frombuffer(t, np.uint8, iw * ih * 2, p + 12)
        idx = np.stack([px & 15, px >> 4], -1).reshape(ih, iw * 4)
        images.append(Image.fromarray(tim._rgba(pal[min(cl, ch - 1)])[idx], 'RGBA').crop((0, 0, w, h)))
    acts, cur, o = [], [], o_rec
    while o + 36 <= len(d):
        r = struct.unpack_from('<HHIHHIHHIIII', d, o)
        o += 36
        if r[0] == 0xfffe:
            break
        if r[0] == 0xffff:
            acts.append((cur, r[4]))
            cur = []
            continue
        cur.append(r)
    return dict(sprites=images, rects=[(s[4], s[5]) for s in spr], kf=(d[o_kf:o_rec], o_kf), acts=acts)


def _track(kf, base, o, size=8):
    out = []
    o -= base
    while 0 <= o and o + size <= len(kf):
        k = struct.unpack_from('<4h' if size == 8 else '<hBB', kf, o)
        o += size
        if k[0] == -1:
            break
        out.append(k)
    return out


def _coverage(a, act, depth=0, seen=None):
    """アクション全体で描かれる範囲（スプライトの不透明部分の外接矩形の和）の面積。入れ子も含める。"""
    kf, base = a['kf']
    x0 = y0 = 1 << 30
    x1 = y1 = -(1 << 30)
    for r in a['acts'][act][0]:
        kind, spr, _, t0, t1, _, ax, ay, k1, k2, _, _ = r
        if kind == 2:
            if depth < 3 and spr < len(a['acts']):
                bx = _coverage(a, spr, depth + 1)
                if bx:
                    x0, y0, x1, y1 = min(x0, bx[0]), min(y0, bx[1]), max(x1, bx[2]), max(y1, bx[3])
            continue
        if spr >= len(a['sprites']) or a['sprites'][spr] is None:
            continue
        bb = a['sprites'][spr].getbbox()
        if not bb:
            continue
        pos = _track(kf, base, k1) or [(t0, 64, 160, 0)]
        scl = _track(kf, base, k2) or [(t0, 100, 100, 0)]
        for _, px, py, _ in pos:
            sx = max(abs(k[1]) for k in scl) / 100.0
            sy = max(abs(k[2]) for k in scl) / 100.0
            x0, y0 = min(x0, px + (bb[0] - ax) * sx), min(y0, py + (bb[1] - ay) * sy)
            x1, y1 = max(x1, px + (bb[2] - ax) * sx), max(y1, py + (bb[3] - ay) * sy)
    return (x0, y0, x1, y1) if x1 > x0 else None


def action_slots(a, n=10):
    """pop'n 14 のアクション枠 0..n-1 に使う PS1 アクション番号。

    PS1 6 には枠ごとの割り当て表が見当たらない（ディーノは pop'n 7 で恒等）。部品だけのアクション
    （入れ子再生される小さな飾り・背景片）を除き、残りを先頭から順に割り当てる。グリーンでは
    この規則が pop'n 8 の実際の割り当てと 10 枠中 9 枠一致する（REPORT 4.34）。"""
    def tallest(act, depth=0):                  # 入れ子込みで一番背の高いスプライト（体の有無）
        h = 0
        for r in a['acts'][act][0]:
            if r[0] == 2:
                if depth < 3 and r[1] < len(a['acts']):
                    h = max(h, tallest(r[1], depth + 1))
            elif r[1] < len(a['sprites']) and a['sprites'][r[1]] is not None:
                bb = a['sprites'][r[1]].getbbox()
                h = max(h, bb[3] - bb[1] if bb else 0)
        return h
    full = []
    for i in range(len(a['acts'])):
        bx = _coverage(a, i)                      # キャラ枠は幅 128（中心 x = 64）
        if bx and bx[3] - bx[1] >= 100 and bx[0] < 64 < bx[2] and tallest(i) >= 60:
            full.append(i)
    full = full or [0]
    # 先頭からの並びは pop'n 7 / 8 と同じ（0 通常, 1 GOOD, 2 GREAT, 3 FEVER, 4 BAD, 5 おじゃま 1, 6 おじゃま 2, 7 勝ち,
    # 8 FEVER 勝ち, 9 負け）。pop'n 14 の枠へは popn8.ACTS_PERM で並べ替える（REPORT 4.47）
    raw = [full[j % len(full)] for j in range(max(n, 10))]
    return [raw[j] for j in ACTS_PERM][:n]


def _flag(a):
    """記録の A: 下位の 0x20（半透明）は PS2 では 0x04。上位 16 ビットはそのまま（pop'n 7 DINO1 と照合）。"""
    lo = a & 0xffff
    return (a & 0xffff0000) | (lo & ~0x20) | (4 if lo & 0x20 else 0)


def build_entry(a, cache_key):
    """parse() の結果 -> pop'n 14 キャラ本体シート（IMAGE.DAT エントリ）。スプライト番号・キーフレームはそのまま。"""
    import charbuild as CB
    return CB.build_layered_anim_entry(a['sprites'], a['kf'][0], a['kf'][1], a['acts'],
                                       cache_key='ps1ae_v1:' + cache_key, flag_map=_flag)
