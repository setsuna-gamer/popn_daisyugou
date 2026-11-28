"""pop'n music 9 (PS2) songs in the shape proto_stage3 takes from P13 (see popn10.py, whose formats 9 shares).

ELF file offsets:
  0xc40d0  SOUND/SD_01.DAT sector table: per song a key-sound bank and then the chart
           container (14 format); the bank (pop'n 10 format, 'rpng').
  0xc4880  SOUND/SD_02.DAT sector table: file 0 system sounds, then the BGMs ('GbTs', as pop'n 10).
  0xc2d20  IMAGE.DAT sector table, 713 entries.
  0xd3210  song records, 0xe0 bytes, 111 (#110 LESSON = tutorial):
           +0 id, +4 sort key, +8 genre (list text), +0xc title, +0x10 comment (char*),
           +0x14 genre logo, +0x18 artist, +0x3c list name, +0x40 banner (sprite refs u16 index, u16 sheet),
           +0x1c/+0x1d characters, +0x22 background entry, +0x44 levels N H 5B EX battle-N battle-H,
           +0x4c six 0x18-byte chart entries (N H 5B EX bN bH): u16 notes, u16 volume, .., u32 BGM (SD_02),
           u32 preview BGM, u32 chart file (SD_01; the bank is the file before it).  BGM numbers go through 0xc4480.  BGM 0 = none (key sounds only).
           No title image: the play-screen title is drawn from the title text.
  0xc9190  characters, 0x70 bytes: pop'n 10's 25 words with two extra zero words (+4, +0xc) and the icon
           indices without their sheet (pop'n 9: icon sheet 0).
"""
import os, struct
from previewmix import mix_preview
from iso import Iso
from proto_stage2 import read_entry, SpriteDef, cut_preview, CHAR_SIZE, BGM_BYTES_PER_S
from proto_stage1 import chart_info
from popn10 import P10, bank14, bgm14, zero_type3, char11_words, _table
import genrefont as GF

SD1_TAB, SD2_TAB, IMG_TAB, IMG_N = 0xc40d0, 0xc4880, 0xc2d20, 713
SONG_TAB, SONG_SIZE, CHAR_TAB, CHAR9 = 0xd3210, 0xe0, 0xc9190, 0x70
BGM_TAB = 0xc4480                                   # BGM number -> (SD_02 file, volume)
SPRITE_OFF = {0x18: 0x18, 0x38: 0x3c, 0x40: 0x40}


def char9(e, c):
    w = struct.unpack_from('<28I', e, CHAR_TAB + c * CHAR9)
    t = (w[0], w[2], w[4], w[5], w[6], w[7]) + w[8:27]             # icons: sheet 0
    assert len(t) == 25
    return char11_words(t)


class P9(P10):
    _cache = {}

    def __init__(self, path, index, title=None):
        self.ver, self.index = 9, index
        if path not in P9._cache:
            iso = Iso(path)
            r = [x for p, x in iso.walk() if p.startswith('/SLPM')][0]
            P9._cache[path] = (iso, iso.read(r['lba'], r['size']))
        self.iso, self.elf = P9._cache[path]
        e = self.elf
        self.rec = rec = SONG_TAB + index * SONG_SIZE
        ents = [struct.unpack_from('<HHHHHHIII', e, rec + 0x4c + sl * 0x18) for sl in range(6)]
        ent = ents[0]                                       # NORMAL chart entry
        vol, bgm_id0, chart = ent[1], ent[6], ent[8]
        bgm, btrim0 = struct.unpack_from('<II', e, BGM_TAB + 8 * bgm_id0) if bgm_id0 else (0, 0)
        sd1, sd2 = self.iso.find('/SOUND/SD_01.DAT'), self.iso.find('/SOUND/SD_02.DAT')
        t1, t2 = _table(e, SD1_TAB), _table(e, SD2_TAB)
        rd = lambda f, t, k: self.iso.read(f['lba'] + t[k], (t[k + 1] - t[k]) * 2048)
        v = min(0x7f, vol) if vol else 106                  # CS9 songs (idx 67..98) have vol=0 in table -> use AC9 median (106)
        chart_c = rd(sd1, t1, chart)
        if bgm:
            g = rd(sd2, t2, bgm)
        else:                                       # no BGM (HIP ROCK 2: key sounds only): silence of the chart's length
            secs = max(x[1] for x in chart_info(chart_c) if x) + 3
            n = secs * BGM_BYTES_PER_S // 0x800 * 0x800
            g = struct.pack('<4sIIIIIII', b'GbTs', 0x24, 0x800, n, 0x20, 0, 44100, 2) + bytes(0x800 - 32 + n)
        # Dual-arrangement songs (e.g. モーター5, スカイ, ラテンポップ, アニメヒーローR, ディスコガールズ)
        # have two BGM IDs across slots and two banks (chart - 2 for N/5B, chart - 1 for H/EX).
        has_dual = any(ents[sl][0] > 3 and ents[sl][6] > 0 and ents[sl][6] != bgm_id0 for sl in range(1, 6))
        dual_bk = (has_dual and chart >= 2
                   and self.iso.read(sd1['lba'] + t1[chart - 2], 4) == b'\x10\0\0\0'
                   and self.iso.read(sd1['lba'] + t1[chart - 1], 4) == b'\x10\0\0\0')
        bk0 = chart - 2 if dual_bk else chart - 1
        self.sd_files = [bank14(rd(sd1, t1, bk0), v | v << 8), zero_type3(chart_c),
                         bgm14(g, trim_ms=btrim0 if bgm else 0)]
        bgm_idx, self.slot_sd = {bgm_id0: 2}, {}
        bk1_off = None
        if has_dual:
            for sl in range(1, 6):
                if ents[sl][0] > 3 and ents[sl][6] > 0 and ents[sl][6] != bgm_id0:
                    bid_s = ents[sl][6]
                    if bid_s not in bgm_idx:
                        bf_s, bt_s = struct.unpack_from('<II', e, BGM_TAB + 8 * bid_s)
                        bgm_idx[bid_s] = len(self.sd_files)
                        self.sd_files.append(bgm14(rd(sd2, t2, bf_s), trim_ms=bt_s))
                    if dual_bk and bk1_off is None:
                        bk1_off = len(self.sd_files)
                        self.sd_files.append(bank14(rd(sd1, t1, chart - 1), v | v << 8))
                    self.slot_sd[sl] = (bk1_off if dual_bk else 0, bgm_idx[bid_s])
        self.preview = mix_preview(*self.sd_files[:3])      # BGM + key sounds
        w = struct.unpack_from('<5I', e, rec)
        self.genre, self.title, self.comment = self.cstr(w[2]), self.cstr(w[3]), self.cstr(w[4])
        # list text in full-width forms as pop'n 11-14 (half-width bytes in it, e.g. ミスティLONG, broke the
        # music select's name sort: the folder sort never ended)
        self.genre = GF.full(self.genre.decode('cp932')).encode('cp932')
        if title:
            self.title = title.encode('cp932')
        self.levels = e[rec + 0x44:rec + 0x4a]
        self.bg = struct.unpack_from('<H', e, rec + 0x22)[0]
        self.char_ids = (e[rec + 0x1c], e[rec + 0x1d])
        if os.environ.get('P9_ONE_CHAR'):                  # test: every song uses these two characters
            self.char_ids = (0, 1)
        self.chars = [char9(e, c) for c in self.char_ids]
        self.band = 0
        self.img, self.itab = self.iso.find('/IMAGE.DAT'), struct.unpack_from('<%dI' % (IMG_N + 1), e, IMG_TAB)

    def image(self, off):
        """Title: drawn from the title text (pop'n 9 has no title image); the rest as on the disc."""
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        from songsprites import _rgba
        return _rgba(*self.sprite(off))

    def sprite(self, off):
        idx, sheet = struct.unpack_from('<HH', self.elf, self.rec + SPRITE_OFF[off])
        subs = self.entry(sheet)
        return subs, SpriteDef(subs[0]).rect(idx)
