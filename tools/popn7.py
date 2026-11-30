"""pop'n music 7 (PS2) songs in the shape proto_stage3 takes from P13 (see popn8.py).

ELF file offsets / VAs:
  0xaf2c8  song records, 0x24 bytes x 100: +8 id string, +0xc artist (sprite ref u16 index, u16 sheet 2;
           a blue band), +0x1c small banner (sheet 0x19, 103x50; full-size
           244x88 banners over the comment: IMAGE.DAT entry 3, by song index).  No genre / title text (songs7.py).
  VA 0x1b41b4 - 0x18  per song 5 x 0x18 bytes: u32 file, u16 notes, u16 volume, u16 level, u16 bpm, u32,
           u32 BGM, u32 preview BGM, order N, H, 5-button, EX, battle.  The file field belongs to the
           previous item (it is read from the next one); all modes share one chart container in SD_01, the
           bank is the file before it.  Some songs have a BGM number in the N item only.
  0xa1eb0  SOUND/SD_01.DAT sector table: charts in the old lane format (chart7), banks as pop'n 8.
  0xa2790  SOUND/SD_02.DAT sector table; BGM number -> (file, volume) at file offset 0xa2370; 'P2BT' BGMs.
  0x9f750  IMAGE.DAT sector table.
"""
import struct
from previewmix import mix_preview
from iso import Iso
from proto_stage2 import cut_preview
from popn10 import _table, zero_type3, char11_words
from popn8 import P8, bank14_old, move14, chart_sounds, BANK_HDR, ACTS_PERM, ver_bits_from_origin
import genrefont as GF
import comments_old as CM

SD1_TAB, SD2_TAB, IMG_TAB, BGM_TAB = 0xa1eb0, 0xa2790, 0x9f750, 0xa2370
SONG_TAB, SONG_SIZE, INFO_VA = 0xaf2c8, 0x24, 0x1b41b4
CHAR_TAB, CHAR7, FALLBACK_ICON7 = 0xa8630, 0x98, 0x0004005c
SPRITE_OFF = {0x18: 0x0c, 0x40: 0x1c}
CS_VOL = 101                                           # キー音の音量の欄が 0 の曲に使う値（AC 曲の中央値）
va2o = lambda va: va - 0x100000 + 0x80


# Explicit character debut version bitmask overrides for pop'n 7 characters (bit 0..13 = pop'n 1..14, 0x4000 = CS).
CHAR7_VER_BITS = {
    6: 0x0020,                                  # KITE (pop'n 6)
    87: 0x0001, 88: 0x0002,                     # JOHN1 (pop'n 1), JOHN2 (pop'n 2)
    89: 0x4010,                                 # JUDY5 (CS 5)
    96: 0x4010,                                 # SUIT (CS 5, KG)
    97: 0x4004, 143: 0x4008,                    # HAMA3 (CS 3), HAMA4 (CS 4)
    98: 0x4004, 99: 0x4020,                     # BOY3 (CS 3), BOY6 (CS 6)
    100: 0x4020, 101: 0x4020,                   # VANT1/2 (CS 6)
    102: 0x4020, 103: 0x4020,                   # AGEHA1/2 (CS 6)
    106: 0x4001, 107: 0x4002,                   # HAMA1 (CS 1), HAMA2 (CS 2)
    108: 0x4010, 109: 0x4008,                   # BOY5 (CS 5), BOY4 (CS 4)
}


def char7(e, c, default_bits=0x0040):
    """pop'n 7 character record (0x98 bytes at 0xa8630) -> pop'n 11-14 44-word layout."""
    o = CHAR_TAB + c * CHAR7
    short_p = struct.unpack_from('<I', e, o + 0x04)[0]
    flags = CHAR7_VER_BITS.get(c, default_bits)
    main, portrait = struct.unpack_from('<II', e, o + 0x1c)
    np_ref = struct.unpack_from('<I', e, o + 0x34)[0]       # official nameplate (sheet 0xe6, 102x40)
    # キャラセレクトの 32x32 顔アイコン（シート 9）。+0x30 は丸い選択バッジ（118x118）なので使わない。
    # 選択できないキャラ（CPU 専用）は +0x3c のプレイ画面用の顔を使う
    icon, face = struct.unpack_from('<II', e, o + 0x38)
    if np_ref == 0xffffffff or (np_ref >> 16) == 0:
        np_ref = 0
    acts_raw = struct.unpack_from('<10I', e, o + 0x44)
    acts = tuple(acts_raw[i] for i in ACTS_PERM)
    size = struct.unpack_from('<I', e, o + 0x90)[0]
    if icon == 0xffffffff:
        icon = face if face >> 16 not in (0, 0xffff) else 0xffff   # 0xffff: proto_stage3 が立ち絵から作る
    t = (short_p, flags, np_ref, icon, 0, 0, 0, 0, portrait << 16, size, main) + acts + (0x20, 0x20, 0x20, 0)
    return char11_words(t)


def chart7(c):
    """Old chart events -> pop'n 8-14 events.  Notes: lane in the value -> lane field.  Key sounds / auto
    sounds: value = lane << 8 | sound.  Meta events (lane 0x45, or 0 for types 10 / 11) -> lane 15."""
    out = bytearray(c)
    offs = [o for o in struct.unpack_from('<8I', c, 0) if o] + [len(c)]
    for a, z in zip(offs, offs[1:]):
        for j in range(a, z - 7, 8):
            t, lane, typ, v = struct.unpack_from('<IBBH', c, j)
            if typ == 1 and lane == 0x45:
                lane, v = v, 0
            elif typ in (2, 7) and lane == 0x45:
                lane, v = v >> 8, v & 0xff
            elif lane == 0x45 or (lane == 0 and typ in (10, 11)):
                lane = 15
            struct.pack_into('<IBBH', out, j, t, lane, typ, v)
    return bytes(out)


def fill_missing(c):
    """A missing battle chart (a 3-note placeholder) becomes a copy of NORMAL (battle mode needs one); a
    missing HYPER stays missing."""
    offs = list(struct.unpack_from('<8I', c, 0))
    ends = [min([x for x in offs if x > a] + [len(c)]) if a else 0 for a in offs]
    secs = [c[a:z] if a else None for a, z in zip(offs, ends)]
    notes = lambda b: sum(1 for j in range(0, len(b) - 7, 8) if b[j + 5] == 1) if b else 0
    for k in (4,):
        if notes(secs[k]) <= 3 and notes(secs[0]) > 3:
            secs[k] = secs[0]
    out, o = bytearray(32), 32
    for k, b in enumerate(secs):
        if b is not None:
            struct.pack_into('<I', out, 4 * k, o); out += b; o += len(b)
    return bytes(out) + bytes(-len(out) % 2048)


class P7(P8):
    _cache = {}

    def __init__(self, path, index, genre, title, stand_in):
        self.ver, self.index = 7, index
        if path not in P7._cache:
            iso = Iso(path)
            r = [x for p, x in iso.walk() if p.startswith('/SLPM')][0]
            P7._cache[path] = (iso, iso.read(r['lba'], r['size']))
        self.iso, self.elf = P7._cache[path]
        e = self.elf
        self.rec = SONG_TAB + index * SONG_SIZE
        base = va2o(INFO_VA) - 0x18 + index * 0x78
        it = [struct.unpack_from('<IHHHHIII', e, base + s * 0x18) for s in range(6)]
        chart = it[1][0]
        modes = it[:5]
        played = [m for m in modes if m[1]]
        vol = played[0][2] or CS_VOL                    # CS 曲（79〜96）は欄が 0
        bid0 = it[0][6] or it[1][6]
        sd1, sd2 = self.iso.find('/SOUND/SD_01.DAT'), self.iso.find('/SOUND/SD_02.DAT')
        t1, t2 = _table(e, SD1_TAB), _table(e, SD2_TAB)
        rd = lambda f, t, k: self.iso.read(f['lba'] + t[k], (t[k + 1] - t[k]) * 2048)
        bfile, btrim0 = struct.unpack_from('<II', e, BGM_TAB + 8 * bid0)
        v = min(0x7f, vol)
        c = zero_type3(fill_missing(chart7(rd(sd1, t1, chart))))
        bank = chart - 1                               # the bank is the file before the chart
        while self.iso.read(sd1['lba'] + t1[bank], 4) != BANK_HDR:
            bank -= 1
        # Collect unique BGMs across N/H/5B/EX/BN slots (some songs have 2 or 3 separate arrangements/banks)
        slot_bids = [it[sl][6] or bid0 for sl in range(5)]
        uniq_bids = []
        for sl in range(5):
            if it[sl][1] and slot_bids[sl] not in uniq_bids:
                uniq_bids.append(slot_bids[sl])
        # Check how many real banks precede `bank` (1 per unique BGM, in ascending BGM order)
        banks_avail = [bank]
        for k in range(1, len(uniq_bids)):
            b_idx = bank - k
            if b_idx < 0:
                break
            b_raw = rd(sd1, t1, b_idx)
            if len(b_raw) >= 0x40 and b_raw[:4] == BANK_HDR:
                so_p = struct.unpack_from('<I', b_raw, 4)[0]
                if 0x20 <= so_p <= len(b_raw) - 16 and 0 < struct.unpack_from('<I', b_raw, so_p + 4)[0] < 2000:
                    banks_avail.insert(0, b_idx)
        nt = chart_sounds(c)
        bk0 = banks_avail[0] if len(banks_avail) == len(uniq_bids) else bank
        self.sd_files = [bank14_old(rd(sd1, t1, bk0), v | v << 8, nt, rate_mul=1), c, move14(rd(sd2, t2, bfile), trim_ms=btrim0)]
        bgm_idx, bk_idx, self.slot_sd = {bid0: 2}, {bk0: 0}, {}
        for sl in range(5):
            if it[sl][1] and slot_bids[sl] != bid0:
                b_id = slot_bids[sl]
                if b_id not in bgm_idx:
                    bf, bt = struct.unpack_from('<II', e, BGM_TAB + 8 * b_id)
                    bgm_idx[b_id] = len(self.sd_files)
                    self.sd_files.append(move14(rd(sd2, t2, bf), trim_ms=bt))
                b_src = banks_avail[uniq_bids.index(b_id)] if len(banks_avail) == len(uniq_bids) else bank
                if b_src not in bk_idx:
                    bk_idx[b_src] = len(self.sd_files)
                    self.sd_files.append(bank14_old(rd(sd1, t1, b_src), v | v << 8, nt, rate_mul=1))
                self.slot_sd[sl] = (bk_idx[b_src], bgm_idx[b_id])
        self.preview = mix_preview(*self.sd_files[:3])      # BGM + key sounds
        self.genre = genre.encode('cp932')
        self.title_display = title                   # 曲名の画像はこの表記で描く（cp932 にない字も）
        self.title = GF.to_cp932(title)
        self.comment = CM.comment(CM.C7[index]).encode('cp932')    # drawn under the banner (comments_old)
        lv = [m[3] if m[1] else 0 for m in modes] + [modes[4][3] if modes[4][1] else 0]
        self.levels = bytes(min(x, 0x7f) for x in lv)
        self.band = 0
        self.img, self.itab = self.iso.find('/IMAGE.DAT'), _table(e, IMG_TAB)
        u_rec = struct.unpack_from('<9I', e, self.rec)
        import songs7 as S7
        vbits = ver_bits_from_origin(S7.ORIGIN.get(index, 7), 7)
        self.char_src = self
        self.char_ids = (u_rec[4], u_rec[5])
        self.chars = [char7(e, c, vbits) for c in self.char_ids]
        main_sh = struct.unpack_from('<44I', self.chars[0], 0)[13]
        self.bg_src, self.bg = self, main_sh - 1

    BANNER_SHEET = 3                                # full-size banners by song index (see P8.sprite)

    def sprite(self, off):
        from proto_stage2 import SpriteDef
        if off == 0x40:
            return P8.sprite(self, off)
        idx, sheet = struct.unpack_from('<HH', self.elf, self.rec + SPRITE_OFF[off])
        subs = self.entry(sheet)
        return subs, SpriteDef(subs[0]).rect(idx)
