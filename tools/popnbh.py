"""pop'n music BEST HITS! (PS2, CD image) songs in the shape proto_stage3 takes from P13 (see popn8.py).

ELF file offsets:
  0x82be0  song records, 0x1c bytes x 54: +0 genre (char*), +0x14 group (songsbh.GROUP_ORIGIN).
  0x852e0  per song 4 x 0x14 bytes, N H 5-button EX: u16 notes, u16 level, u16 bpm, u16 bpm kinds, u32 BGM,
           u32 preview BGM, u32 SD_01 chart file (the same for all modes).  No battle entry (filled from N).
  0x799e0  SOUND/SD_01.DAT sector table: charts (14 format), banks before them (old format, bank14_old).
  0x79df0  SOUND/SD_02.DAT sector table; BGM number -> (file, volume) at 0x79bc0; 'MOVE' / 'P2BT' BGMs.
  0x77fa0  IMAGE.DAT sector table; entry 2 artists (244x24, blue band), entry 3 banners (244x88: banner
           over a comment), both in songsbh.IMG order.
"""
import struct
from previewmix import mix_preview
from iso import Iso
from proto_stage2 import cut_preview, SpriteDef
from popn10 import _table, zero_type3, char11_words
from popn8 import P8, bank14_old, move14, chart_sounds, ACTS_PERM, ver_bits_from_origin
from popn7 import fill_missing
import genrefont as GF
import comments_old as CM
import songsbh as SB

SD1_TAB, SD2_TAB, IMG_TAB, BGM_TAB = 0x799e0, 0x79df0, 0x77fa0, 0x79bc0
SONG_TAB, SONG_SIZE, INFO = 0x82be0, 0x1c, 0x852e0
CHAR_TAB, CHARBH = 0x7fbd0, 0x4c
va2o = lambda va: va - 0x100000 + 0x80


_BH_BG_CACHE = {}


def _bh_bg_map(e):
    """Parse BEST HITS! song -> 512x512 stage BG sheet table at 0x831d0..0x836e0."""
    eid = id(e)
    if eid not in _BH_BG_CACHE:
        m = {}
        for off in range(0x83100, 0x83900, 4):
            u0, u1, u2 = struct.unpack_from('<3I', e, off)
            if (u0 >> 16) == 2 and (u2 >> 16) == 1 and (u0 & 0xffff) == (u2 & 0xffff) and 100 <= u1 <= 420:
                m[u0 & 0xffff] = u1
        _BH_BG_CACHE[eid] = m
    return _BH_BG_CACHE[eid]


# キャラ番号（1P、偶数）-> 名前。BEST HITS! の表には名前の文字列がないので、公式ネームプレート（シート 0xbb）の表記から
BH_CHAR_NAME = {
    0: 'ニャミ', 2: 'ミミ', 4: 'マリィ', 6: 'キング', 8: 'リエちゃん', 10: 'リエちゃん',
    12: 'ジャムおじさん', 14: 'バンブー', 16: 'ニャミ', 18: 'ミミ', 20: 'マリィ', 22: 'キング',
    24: 'ジュディ', 26: 'スギくん', 28: 'レオくん', 30: 'タイマー', 32: 'ユーリ', 34: 'シンディ',
    36: 'ケリー', 38: 'メイファ', 40: 'ニャミ', 42: 'ミミ', 44: 'マリィ', 46: 'キング',
    48: 'リンリン', 50: 'ボーイ', 52: 'ニャミ', 54: 'ミミ', 56: 'マリィ', 58: 'キング',
    60: 'ジュディ', 62: 'ポエット', 64: 'ユーリ', 66: 'サナエちゃん', 68: 'アッシュ', 70: 'アイス',
    72: 'スマイル', 74: 'アントニオ', 76: 'ハマノフ', 78: 'ニャミ', 80: 'ミミ', 82: 'マリィ',
    84: 'キング', 86: 'Mr.KK', 88: 'ショルキー', 90: 'ジュディ', 92: 'ワッキー', 94: 'ベル',
    96: 'サナエちゃん', 98: 'リエちゃん', 100: 'スペースマコ', 102: 'アッシュ', 104: 'ニャミ', 106: 'ミミ',
    108: 'マリィ', 110: 'キング', 112: 'バンブー', 114: '六', 116: 'トラン', 118: 'スミレ',
    120: 'おとこマン', 122: 'タイマー', 124: 'アゲハ', 126: 'ウオヲ', 128: 'ＭＺＤ', 130: 'プリティ',
    132: 'あんず', 134: 'ボーイ', 136: 'リデル', 138: 'ニコ', 140: 'ＭＺＤ', 142: 'ＭＺＤ',
}
# 143 以降は 1P / 2P の組ではない（版権曲のミミ・ニャミ）
BH_CHAR_NAME_1 = {143: 'ニャミ', 144: 'ミミ', 145: 'ミミ', 146: 'ミミ', 147: 'ニャミ'}


def bh_char_name(c):
    return BH_CHAR_NAME_1.get(c) or BH_CHAR_NAME.get(c & ~1, '')


def charbh(e, c, default_bits=0x0040, name_ptr=0):
    """BEST HITS! character record (0x4c bytes at 0x7fbd0) -> pop'n 11-14 44-word layout."""
    o = CHAR_TAB + c * CHARBH
    main, port = struct.unpack_from('<II', e, o)
    np_ref = struct.unpack_from('<I', e, o + 0x0c)[0]   # official nameplate sprite ref (sheet 0xbb, 102x40)
    if np_ref == 0xffffffff or (np_ref >> 16) == 0:
        np_ref = 0
    icon = struct.unpack_from('<I', e, o + 0x10)[0]
    if (icon >> 16) == 0xffff or (icon >> 16) == 0:
        icon = 0xffff                                  # sentinel: proto_stage3 builds 32x32 icon from character's own portrait
    acts_raw = struct.unpack_from('<10I', e, o + 0x1c)
    acts = tuple(acts_raw[i] for i in ACTS_PERM)
    t = (name_ptr, default_bits, np_ref, icon, 0, 0, 0, 0, port << 16, 0x600080, main) + acts + (0x20, 0x20, 0x20, 0)
    return char11_words(t)


class PBH(P8):
    _cache = {}

    def __init__(self, path, index, stand_in):
        self.ver, self.index = 70, index               # distinct from pop'n 7 (ver=7) so IMAGE.DAT sheet remaps never collide
        if path not in PBH._cache:
            iso = Iso(path)
            r = [x for p, x in iso.walk() if p.startswith('/SLPM')][0]
            PBH._cache[path] = (iso, iso.read(r['lba'], r['size']))
        self.iso, self.elf = PBH._cache[path]
        e = self.elf
        it = [struct.unpack_from('<HHHHIII', e, INFO + index * 0x50 + s * 0x14) for s in range(4)]
        chart, bid = it[0][6], it[0][4]
        sd1, sd2 = self.iso.find('/SOUND/SD_01.DAT'), self.iso.find('/SOUND/SD_02.DAT')
        t1, t2 = _table(e, SD1_TAB), _table(e, SD2_TAB)
        rd = lambda f, t, k: self.iso.read(f['lba'] + t[k], (t[k + 1] - t[k]) * 2048)
        bank = chart - 1
        while self.iso.read(sd1['lba'] + t1[bank], 4) != b'\x10\0\0\0':   # two charts can share a bank
            bank -= 1
        bfile, btrim0 = struct.unpack_from('<II', e, BGM_TAB + 8 * bid)
        c = zero_type3(fill_missing(rd(sd1, t1, chart)))
        has_dual = any(it[sl][0] > 0 and it[sl][4] != bid for sl in range(1, 4))
        dual_bk = False
        if has_dual and bank >= 1:
            b_prev = rd(sd1, t1, bank - 1)
            if len(b_prev) >= 0x40 and b_prev[:4] == b'\x10\0\0\0':
                so_p = struct.unpack_from('<I', b_prev, 4)[0]
                if 0x20 <= so_p <= len(b_prev) - 16 and 0 < struct.unpack_from('<I', b_prev, so_p + 4)[0] < 2000:
                    dual_bk = True
        bk0 = bank - 1 if dual_bk else bank
        nt = chart_sounds(c)
        self.sd_files = [bank14_old(rd(sd1, t1, bk0), 0x6464, nt), c, move14(rd(sd2, t2, bfile), trim_ms=btrim0)]
        bgm_idx, self.slot_sd = {bid: 2}, {}
        bk1_off = None
        for sl in range(1, 4):
            if it[sl][0] > 0 and it[sl][4] != bid:
                b_id = it[sl][4]
                if b_id not in bgm_idx:
                    bf, bt = struct.unpack_from('<II', e, BGM_TAB + 8 * b_id)
                    bgm_idx[b_id] = len(self.sd_files)
                    self.sd_files.append(move14(rd(sd2, t2, bf), trim_ms=bt))
                if dual_bk and bk1_off is None:
                    bk1_off = len(self.sd_files)
                    self.sd_files.append(bank14_old(rd(sd1, t1, bank), 0x6464, nt))
                self.slot_sd[sl] = (bk1_off if dual_bk else 0, bgm_idx[b_id])
        self.preview = mix_preview(*self.sd_files[:3])      # BGM + key sounds
        rec = SONG_TAB + index * SONG_SIZE
        g = e[va2o(struct.unpack_from('<I', e, rec)[0]):].split(b'\0')[0].decode('cp932')
        self.genre = GF.full(g).encode('cp932')
        self.title_display = SB.TITLE[index]
        self.title = GF.to_cp932(SB.TITLE[index])
        self.group = struct.unpack_from('<I', e, rec + 0x14)[0]
        self.comment = CM.comment(CM.CBH[index]).encode('cp932')   # drawn under the banner (comments_old)
        lv = [m[1] if m[0] else 0 for m in it] + [it[0][1], it[0][1]]
        self.levels = bytes(min(x, 0x7f) for x in lv)
        self.band = 0
        self.img, self.itab = self.iso.find('/IMAGE.DAT'), _table(e, IMG_TAB)
        u_rec = struct.unpack_from('<7I', e, rec)
        orig = SB.ORIGIN_OVERRIDE.get(index, SB.GROUP_ORIGIN[self.group])
        vbits = ver_bits_from_origin(orig, 7)
        self.char_ver = orig if isinstance(orig, int) else 7
        self.char_src = self
        self.char_ids = (u_rec[1], u_rec[2])
        self._vnames = {0x70000000 + c: bh_char_name(c).encode('cp932', 'replace') for c in self.char_ids}
        self.chars = [charbh(e, c, vbits, name_ptr=0x70000000 + c) for c in self.char_ids]
        bg_sh = _bh_bg_map(e).get(index)
        if bg_sh is not None:
            self.bg_src, self.bg = self, bg_sh
        else:
            self.bg_src, self.bg = stand_in, stand_in.bg

    def cstr(self, va):
        if va in getattr(self, '_vnames', ()):
            return self._vnames[va]
        return super().cstr(va)

    def sprite(self, off):
        sheet = {0x18: 2, 0x40: 3}[off]
        subs = self.entry(sheet)
        r = SpriteDef(subs[0]).rect(SB.IMG[self.index])
        if off == 0x40:
            r = (r[0], r[1], 244, 58)                  # the banner without the comment (as pop'n 14's)
        return subs, r
