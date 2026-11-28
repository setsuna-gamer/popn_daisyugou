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


# Display names per BEST HITS! song index (BEST HITS! CHAR_TAB has no name strings)
BH_SONG_CHAR_NAME = {
    0: 'ミミ', 1: 'ＭＺＤ', 2: 'ファット', 3: 'キング', 4: 'リエちゃん', 5: 'サナエちゃん',
    6: 'ＭＺＤ', 7: 'アッシュ', 8: 'ユーリ', 9: 'キャンディ', 10: 'ジュディ', 11: 'ＭＺＤ',
    12: 'リンダ', 13: 'リンリン', 14: 'ポエット', 15: 'エレーヌ', 16: 'ＭＺＤ', 17: 'サナエちゃん',
    18: 'ユーリ', 19: 'ＭＺＤ', 20: 'ジズ', 21: 'アッシュ', 22: 'アル', 23: 'ナイト',
    24: 'ホセ', 25: 'ハマノフ', 26: 'サイモン', 27: 'クラフト', 28: 'ハート', 29: 'ケンジ',
    30: 'リエちゃん', 31: 'サナエちゃん', 32: 'リエちゃん', 33: 'リエちゃん', 34: 'リエちゃん',
    35: 'ミミ', 36: 'アッシュ', 37: '六', 38: 'キカ', 39: 'サナエちゃん', 40: 'キャンディ',
    41: 'リエちゃん', 42: 'ユン', 43: 'ロク', 44: 'ニャミ', 45: 'ミミ', 46: 'ミミ',
    47: 'ニャミ', 48: 'ミミ', 49: 'ＭＺＤ', 50: 'ＭＺＤ', 51: 'ＭＺＤ', 52: 'ボーイ', 53: 'エレクトロ',
}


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
        self.title = SB.TITLE[index].encode('cp932')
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
        self._vnames = {0x70000000 + index: BH_SONG_CHAR_NAME.get(index, '').encode('cp932', 'replace')}
        nptr = 0x70000000 + index
        self.chars = [charbh(e, c, vbits, name_ptr=nptr) for c in self.char_ids]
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
