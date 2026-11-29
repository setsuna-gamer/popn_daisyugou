"""PS1 pop'n music 1〜4 のキャラ・画像バンク（POPDATA の "u32 圧縮長, 1, 0, ページ数, ..." 形式）。

SLPM_862.94（pop'n 2）の読み込み 0x80055908・画像組み立て 0x8001c4c0 / 0x8001c750 を逆アセンブルして解析:
  ヘッダ（ファイル先頭）: u32 圧縮データ長, u32 パレット行数（0x200 バイト単位）, u32 0, u32 ページ数,
       u32 画素バイト数（ページ数 × 0x2000）, u32 セル記述バイト数, u32 展開後の合計, u32 画像数,
       0x20 から画像表 8 バイト × 画像数: (u16 セル列数 × 8 ではなく「32 px セルの列数 × 4」= 横 16, u16 縦 28,
       u32 セル配置表オフセット（展開後の合計からの相対）)
  0x1000..: CLUT（16 色 × 行）、0x1800..: 圧縮データ（Konami LZ、0x80064a5c、klz_dec）
  展開後: [画素: 128×128・4bpp のページ × n][セル記述: 48 バイト × m][セル配置表]
  画像 = 32×32 セルを横 (w/4) × 縦 (h/4) に並べたもの（w, h は 8 px 単位）。配置表は 1 セル 3 バイト
         (u16 セル記述番号, u8 不明)。セル記述 = 8×8 タイル 4×4（3 バイト: u8 フラグ（bit0 = 上下反転）,
         u8 ページ, u8 (タイル行 << 4 | タイル列)）、並びは各行で右から左。
"""
import struct
import numpy as np
from PIL import Image
import tim


def klz_dec(src, at=0):
    """pop'n 1〜4 の LZ 展開（SLPM_862.94 0x80064a5c と同じ）。"""
    out = bytearray()
    flags = 0
    while True:
        flags >>= 1
        if not flags & 0x100:
            flags = src[at] | 0xff00
            at += 1
        b = src[at]
        if not flags & 1:
            out.append(b)
            at += 1
            continue
        if not b & 0x80:
            dist = src[at + 1] | ((b & 3) << 8)
            n = (b >> 2) + 3
            at += 2
        elif not b & 0x40:
            dist = (b & 0xf) + 1
            n = (b >> 4) - 6
            at += 1
        else:
            at += 1
            if b == 0xff:
                return bytes(out)
            n = b - 0xb8
            out += src[at:at + n]
            at += n
            continue
        for _ in range(n):
            out.append(out[-dist])


class Bank:
    def __init__(self, blob):
        h = struct.unpack_from('<8I', blob, 0)
        self.n_clut, self.n_pages, self.pix_bytes, self.desc_bytes, self.total, self.n_images = \
            h[1], h[3], h[4], h[5], h[6], h[7]
        self.images = [struct.unpack_from('<HHI', blob, 0x20 + 8 * i) for i in range(self.n_images)]
        self.clut = np.frombuffer(blob, np.uint16, 16 * 64, 0x1000).reshape(64, 16)
        u = klz_dec(blob, 0x1800)
        px = np.frombuffer(u, np.uint8, self.pix_bytes)
        self.idx = np.stack([px & 15, px >> 4], -1).reshape(self.n_pages * 128, 128)   # 4bpp 索引
        self.desc = u[self.pix_bytes:self.pix_bytes + self.desc_bytes]
        self.maps = u[self.total:]

    def cell(self, k):
        """セル記述 k -> 32×32 の索引配列。"""
        out = np.zeros((32, 32), np.uint8)
        d = self.desc[48 * k:48 * k + 48]
        for row in range(4):
            for col in range(4):
                f, pg, rc = d[(row * 4 + col) * 3:(row * 4 + col) * 3 + 3]
                y0 = pg * 128 + (rc >> 4) * 8
                x0 = (rc & 15) * 8
                t = self.idx[y0:y0 + 8, x0:x0 + 8]
                if f & 1:
                    t = t[::-1]
                out[row * 8:row * 8 + 8, (3 - col) * 8:(3 - col) * 8 + 8] = t
        return out

    def image_index(self, i):
        """画像 i -> (索引配列, セルごとの第 3 バイト)。"""
        w8, h8, off = self.images[i]
        cw, ch = w8 // 4, h8 // 4
        out = np.zeros((ch * 32, cw * 32), np.uint8)
        extra = []
        for cy in range(ch):
            for cx in range(cw):
                o = off + (cy * cw + cx) * 3
                k = self.maps[o] | self.maps[o + 1] << 8
                extra.append(self.maps[o + 2])
                out[cy * 32:cy * 32 + 32, cx * 32:cx * 32 + 32] = self.cell(k)
        return out, extra

    def image(self, i, clut_row=0):
        idx, _ = self.image_index(i)
        pal = tim._rgba(self.clut[clut_row])
        return Image.fromarray(pal[idx], 'RGBA')


def action_table(exe, va, n=9):
    """キャラのアクション表（pop'n 1 の SLPM_861.83 など）: 12 バイト × n
    (u32 フレーム番号列, u32 表示時間列, u16 個数, u16 種別（2 = ループ, 1 = 静止）) -> [(フレーム, 時間, 種別)]。"""
    t_addr = struct.unpack_from('<I', exe, 0x18)[0]
    off = lambda v: v - t_addr + 0x800
    out = []
    for k in range(n):
        p1, p2, cnt, fl = struct.unpack_from('<IIHH', exe, off(va) + 12 * k)
        out.append((list(struct.unpack_from('<%dH' % cnt, exe, off(p1))),
                    list(struct.unpack_from('<%dH' % cnt, exe, off(p2))), fl))
    return out


# pop'n 1 の 9 アクション（0 静止, 1 ダンス（ループ）, 2 GOOD 系, 3 GREAT 系, 4 BAD, 5 決めポーズ,
# 6 GREAT 系ループ, 7 BAD 系ループ, 8 GREAT 系）-> pop'n 14 のアクション枠 0..9。
# 枠の意味（REPORT 4.47）: 0 FEVER, 1 GOOD, 2 GREAT, 3 おじゃま 1, 4 おじゃま 2, 5 負け, 6 BAD, 7 通常, 8 勝ち, 9 FEVER 勝ち
SLOTS_P1 = (3, 2, 3, 5, 1, 7, 4, 1, 6, 8)
# pop'n 2/3 の 11 アクション（0 静止, 1〜3 ダンスのループ（だんだん派手）, 4 GOOD, 5 GREAT, 6 BAD, 7 決めポーズの
# ループ, 8 GREAT のループ, 9 BAD のループ, 10 決めポーズ）、pop'n 4 の 10 アクション（0 静止, 1 ダンスのループ,
# 2 GOOD, 3 演奏, 4 BAD, 5 GREAT 系, 6 長い休憩ループ, 7 BAD のループ, 8 GREAT, 9 GREAT のループ）を
# カーリー・メグミ・ジュン＆シンゴの全アクションを描いて確認して割り当てる（REPORT 4.36）
SLOTS_P2 = (3, 4, 5, 10, 2, 9, 6, 1, 8, 7)
SLOTS_P4 = (5, 2, 8, 3, 3, 7, 4, 1, 9, 9)
SLOTS = {1: SLOTS_P1, 2: SLOTS_P2, 3: SLOTS_P2, 4: SLOTS_P4}
FIT_W, FIT_YS = 128, 1.0      # 元の幅 96 は枠の外が切れた絵: 枠幅 128 に広げて切れ目を枠の端へ
# 縦の倍率: 等倍（ユーザー指定。「キャラが小さい」は PMP/PMP2 のキャラのことだった）。枠の上端（足元 FOOT_Y から
# AVAIL_H 上）からはみ出すキャラだけ縮める
FIT_YS_MAX, AVAIL_H = 1.0, 220
# 画像の下端（PS1 1〜4 は足元と一致。余白 0〜2 px がほとんど）を置く y。純正 14 のミミの足元と同じ高さ
# （実機のスクリーンショットで確認。枠の下端から 8 px 上）
FOOT_Y = 248


def fit(im, ys=FIT_YS):
    """PS1 1〜4 のキャラ画像（幅 96）を pop'n 14 の枠に合わせた大きさにする。"""
    return im.resize((FIT_W, int(round(im.height * ys))), Image.LANCZOS)


def fit_scale(bank, acts=None, slots=None):
    """キャラごとの縦の倍率: min(1.2, 枠に収まる倍率)。普段見える待機（枠 0）と踊り（枠 7）のフレームの、足元
    （画像の下端）から一番高い所までで決める（全フレームで決めるとジャンプ等の一瞬の絵で 1.0 倍近くに縮んだ）。"""
    top = 1
    idx = range(bank.n_images)
    if acts and slots:
        idx = sorted({f for a in (slots[0], slots[7]) for f in acts[min(a, len(acts) - 1)][0]}) or idx
    for i in idx:
        im = bank.image(i)
        bb = im.getbbox()
        if bb:
            top = max(top, im.height - bb[1])
    return min(FIT_YS_MAX, AVAIL_H / float(top))


def action_table_auto(exe, va, max_n=11):
    """アクション表をエントリが壊れるまで読む（pop'n 2〜4 は 1 バイト目だけが個数、残りは別用途）。"""
    t_addr = struct.unpack_from('<I', exe, 0x18)[0]
    off = lambda v: v - t_addr + 0x800
    out = []
    for k in range(max_n):
        p1, p2, cnt, _, fl, _ = struct.unpack_from('<IIBBBB', exe, off(va) + 12 * k)
        # フレーム列と時間列は隣り合わないこともある（pop'n 2 の PRETTY など）
        if not (t_addr <= p1 < t_addr + len(exe) and t_addr <= p2 < t_addr + len(exe) and 0 < cnt <= 120 and fl < 4):
            break
        out.append((list(struct.unpack_from('<%dH' % cnt, exe, off(p1))),
                    list(struct.unpack_from('<%dH' % cnt, exe, off(p2))), fl))
    return out


def objects_by_id(files):
    """POPDATA のファイル列 -> {通し番号: データ}（pop'n 3/4 の画像一覧は通し番号で引く。pak.objects と同じ数え方）。"""
    from pak import pack
    out, nid = {}, None
    for x in files:
        if x[:4] in (b'\x01\0\0\0', b'\x02\0\0\0') and len(x) >= 12:
            pid, ents = pack(x)
            for j, (_, o, z) in enumerate(ents):
                out[pid + j] = x[o:o + z]
            nid = pid + len(ents)
        else:
            if nid is not None:
                out[nid] = x
                nid += 1
    return out


# 作品ごとのキャラ表（REPORT 4.36）。曲 -> キャラ番号 -> (アニメ画像バンク, アクション表, ネームプレート)
#   anim: u16 の一覧（pop'n 1/2 はファイル番号、3/4 は通し番号）、acts: u32 ポインタ表、
#   plates: ネームプレート（pop'n 1/3/4 は「画像バンクの n 枚目 = キャラ番号」、pop'n 2 はファイル番号の一覧）
_P2_PLATE_NAMES = ['Anzu', 'BOY', 'CINDY', 'Dami~yan', 'Edward', 'FLOWER', 'HAMANOV', 'Hiroshi Jingu', 'JUDY',
                   'KARLI', 'Kelly', 'the KING', 'KoKo', 'KRAFT?', 'Mary', 'May-Fa', 'Mimi', 'Mrs.Wilson', 'MZD',
                   'Nyami', 'OLIVIA', 'PRETTY', 'POPPERS', 'Rave Girl', 'Reo★kun', 'RIE♡chan', 'S.G.TARO',
                   'SANAE♡chan', 'SHOLL KEE', 'Sugi★kun', 'SURVIVOR', 'SYLVIE', 'Timer', 'tourmaline', 'Yuli']
DISCS = {
    1: dict(anim=0x800779a8, anim2=0x800779e4, acts=0x80079d5c, plates=('file', (75,)),
            # 色付きのネームプレート（#91: Mimi, Nyami, Mary, the KING の後にキャラ番号 0〜11 の順）
            color_plates=(91, 4, 12),
            names=['RIE♡chan', 'UNCLE JAM', 'DON MOMMY', 'SHOLL KEE', 'DINO', 'KRAFT', 'JUDY', 'OLIVIA',
                   'TORU KAMIKAZE', 'CHAMEL', 'CHARLY', 'BAMBOO', 'SANAE♡chan', 'Rave girl', 'PRETTY', 'BOY',
                   'SYLVESTER', 'HAMANOV', 'UMBABO']),
    2: dict(anim=0x8008d804, acts=0x80092d9c, plate_tab=0x8008c874),
    3: dict(anim=0x8008d454, acts=0x80090dd0, plates=('obj', (44, 45)),
            names=['Ash', 'AYA', 'Bamboo?', 'Candy', 'Cyber', 'ice', 'JUDY', 'Kate', 'LingLing', 'Megumi', 'Poet',
                   'RIE♡chan', 'SANAE♡chan', 'Rave Girl', 'P-1&P-2', 'tourmaline', 'May-Fa', 'HAMANOV', 'BOY',
                   'Anzu', 'FLOWER', 'Kelly', 'Edward', 'Jennifer', 'HIKARU', 'PEPPER', 'sunny',
                   'CAPTAIN SUPER POP', 'Mimi', 'Nyami', 'Mary', 'the KING', 'SHOLLKEE', 'CHARLY']),
    4: dict(anim=0x8008f808, acts=0x800936b4, plates=('obj', (44, 45, 46)),
            names=['Mimi', 'Nyami', 'Mary', 'the KING', 'JUDY', 'RIE♡chan', 'Elle', 'Jyun&Shingo', 'Poet', 'Mayumi',
                   'PAL', 'Henry', 'Yuli', 'YUKI', 'Ash', 'SANAE♡chan', 'Taro&Okon', 'Donna', 'NK2000', 'ice',
                   'Smile', 'Rave Girl', 'RIE♡chan', 'SHOLLKEE', 'JUDY', 'SANAE♡chan', 'SANAE♡chan', 'Dia', 'Donna',
                   'Bamboo?', 'Edward', 'HIKARU', 'sunny', 'May-Fa', 'SURVIVOR', 'Jennifer', 'HAMANOV', 'OLIVIA',
                   'Juanita', 'Jhonny.D', 'Kobe', 'Antonio']),
}


def song_char(v, disc, idx):
    """曲 idx の担当キャラ番号。pop'n 2/3 の曲表は実際には 8 バイト前から始まり、キャラ番号は 2 バイト目
    （SLPM_862.94 0x80031118）。pop'n 1 は 18 語目、pop'n 4 は曲番号 w[6] の記録の w[0]。"""
    if v == 1:
        return disc.recs[idx][18]
    if v in (2, 3):
        import popn2, popn3
        tab = (popn2 if v == 2 else popn3).SONG_TAB
        return struct.unpack_from('<H', disc.exe, tab - 8 + 36 * idx + 2)[0]
    rec = next(w for w in disc.recs if w[6] == idx)
    return rec[0]


class DiscChars:
    """pop'n 1〜4 のディスク 1 枚分のキャラ（本物のアニメ・ネームプレート）。"""
    def __init__(self, v, disc):
        self.v, self.disc, self.info = v, disc, DISCS[v]
        self.t = struct.unpack_from('<I', disc.exe, 0x18)[0]
        self.objs = objects_by_id(disc.files) if v >= 3 else None

    def _u16(self, va, i):
        return struct.unpack_from('<H', self.disc.exe, va - self.t + 0x800 + 2 * i)[0]

    def _blob(self, key):
        return self.objs[key] if self.objs is not None else self.disc.files[key]

    def bank(self, cid, side=0):
        va = self.info.get('anim2') if side and self.info.get('anim2') else self.info['anim']
        return Bank(self._blob(self._u16(va, cid)))

    def actions(self, cid):
        p = struct.unpack_from('<I', self.disc.exe, self.info['acts'] - self.t + 0x800 + 4 * cid)[0]
        return action_table_auto(self.disc.exe, p)

    def nameplate(self, cid):
        """(ローマ字名, 公式ネームプレート画像)。"""
        if 'plate_tab' in self.info:
            fi = self._u16(self.info['plate_tab'], cid)
            return _P2_PLATE_NAMES[fi - 200] if 200 <= fi < 200 + len(_P2_PLATE_NAMES) else '', Bank(self.disc.files[fi]).image(0)
        kind, keys = self.info['plates']
        cp = self.info.get('color_plates')
        if cp and cid < cp[2]:
            names = self.info['names']
            return (names[cid] if cid < len(names) else ''), Bank(self._blob(cp[0])).image(cp[1] + cid)
        k = cid
        for key in keys:
            bk = Bank(self._blob(key))
            if k < bk.n_images:
                names = self.info['names']
                return (names[cid] if cid < len(names) else ''), bk.image(k)
            k -= bk.n_images
        return '', None


def frame_groups(bank, cut=0.025):
    """pop'n 5 のようにアクション表がないキャラ: 隣のフレームとの差が局所的に大きい所（極大かつ cut 以上）で
    区切った連続フレームの組（カレンで、待機・笛・踊り・扇の区切りがほぼ取れることを確認）。"""
    import numpy as np
    feats = []
    for i in range(bank.n_images):
        a = np.asarray(bank.image(i).convert('RGBA').resize((24, 32)), dtype=np.float32) / 255.0
        feats.append(a[..., :3] * a[..., 3:])
    d = [0.0] + [float(np.abs(feats[i] - feats[i - 1]).mean()) for i in range(1, len(feats))] + [0.0]
    groups, cur = [], [0]
    for i in range(1, len(feats)):
        if d[i] >= cut and d[i] >= d[i - 1] and d[i] >= d[i + 1] and len(cur) >= 2:
            groups.append(cur); cur = []
        cur.append(i)
    groups.append(cur)
    return groups


def anim_entry_groups(bank, cache_key, fit_im=None):
    """アクション表のないキャラ（pop'n 5）の本体シート。区切った組を 10 枠へ割り当てる（推定）:
    待機・長いループ = 最初の組の往復、GREAT / GOOD / FEVER / 決めポーズ = 以降の組を順に。"""
    import charbuild as CB
    fit_im = fit_im or (lambda im: im)
    frames = []
    for i in range(bank.n_images):
        im = fit_im(bank.image(i))
        bb = im.getbbox() or (0, 0, 1, 1)
        frames.append((im.crop(bb), im.width // 2 - bb[0], im.height - bb[1]))
    g = frame_groups(bank)
    import numpy as np
    small = [np.asarray(bank.image(i).convert('RGBA').resize((24, 32)), dtype=np.float32) / 255.0 for i in g[0]]
    small = [a[..., :3] * a[..., 3:] for a in small]
    idle = [f for f, a in zip(g[0], small) if float(np.abs(a - small[0]).mean()) < 0.04] or [0]
    g = [idle] + g                                     # 待機はフレーム 0 に近い絵だけ（赤木タカユキのバイク登場などを除く）
    pingpong = lambda fr: fr + fr[-2:0:-1] if len(fr) > 2 else fr
    seq = lambda fr, d=6: [(f, d, 64, FOOT_Y) for f in fr]
    others = g[1:] or g
    pick = lambda k: others[k % len(others)]
    # 枠: 0 FEVER, 1 GOOD, 2 GREAT, 3・4 おじゃま, 5 負け, 6 BAD, 7 通常, 8 勝ち, 9 FEVER 勝ち（REPORT 4.47）
    idle, last = seq(pingpong(g[0]), 8), seq(pick(len(others) - 1), 8)
    actions = [seq(pingpong(pick(1))), seq(pick(0)), seq(pick(2)), seq(pingpong(pick(3))), idle,
               last, last, idle, seq(pingpong(pick(1))), seq(pingpong(pick(1)))]
    return CB.build_anim_entry(frames, actions, max_pages=6, cache_key='ps1grp_v3:' + cache_key)


def portrait_frame(acts, slots):
    """立ち絵（オプション画面）に使うフレーム: 待機（枠 0）の最初のフレーム（画像の 1 枚目は演出の一枚絵のことがある）。"""
    fr = acts[min(slots[7], len(acts) - 1)][0]             # 枠 7 = 通常
    return fr[0] if fr else 0


def anim_entry(bank, acts, cache_key, slots=SLOTS_P1):
    """画像バンク + アクション表 -> pop'n 14 キャラ本体シート（フレームは不透明部分で切り詰め、足元基準）。"""
    import charbuild as CB
    frames = []
    ys = fit_scale(bank, acts, slots)
    for i in range(bank.n_images):
        im = fit(bank.image(i), ys)
        bb = im.getbbox() or (0, 0, 1, 1)
        frames.append((im.crop(bb), im.width // 2 - bb[0], im.height - bb[1]))
    actions = []
    for a in slots:
        fr, du, _ = acts[min(a, len(acts) - 1)]
        actions.append([(f, d if d else 30, 64, FOOT_Y) for f, d in zip(fr, du)])
    return CB.build_anim_entry(frames, actions, max_pages=6, cache_key='ps1old_v7:' + cache_key)
