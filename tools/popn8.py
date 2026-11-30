"""pop'n music 8 (PS2) songs in the shape proto_stage3 takes from P13 (see popn10.py / popn9.py).

ELF file offsets / VAs:
  0xc6d30  song records, 0x38 bytes x 104: +0 id, +4 genre, +8 sort key, +0xc title (char*), +0x1c small
           banner (sprite ref u16 index, u16 sheet 0x17; 103x50: genre, title, character; the full-size
           244x88 banners with the comment under them are IMAGE.DAT entry 35, by song index), +0x28 flags (u64),
           +0x30 artist (sheet 0x22; white text on a blue band).  No comment text.
  VA 0x1cbf3c  per song 9 x 0x1c bytes: u32 file, u16 notes, u16 volume, u16 level, u16 bpm x3, u32, u32 BGM,
           u32 preview BGM.  Order N, H, 5-button, EX, battle-N, three other modes, battle-H.  The chart file
           (SD_01) and the BGM number come from the H item (the N item's file is 0); the bank is the file before.
  0xb66f0  SOUND/SD_01.DAT sector table (charts in the 14 format, banks in the old format, see bank14_old).
  0xb6f00  SOUND/SD_02.DAT sector table; BGM number -> (file, volume) at VA 0x1b6aa0.  BGMs 'MOVE': header
           0x800, +8 rate (44100, some 32000: resampled), +0x10 size, stereo, 16-byte interleave.
  0xb41a0  IMAGE.DAT sector table.
Characters and backgrounds: pop'n 8's own are not decoded yet; the songs use stand-ins from pop'n 9.
"""
import struct, os, hashlib
import numpy as np
from scipy.signal import resample_poly
from previewmix import mix_preview
from iso import Iso
from proto_stage2 import read_entry, SpriteDef, cut_preview, BANK14
from popn10 import P10, _table, bgm14, zero_type3, char11_words
import genrefont as GF
import comments_old as CM
import adpcm

SD1_TAB, SD2_TAB, IMG_TAB = 0xb66f0, 0xb6f00, 0xb41a0
SONG_TAB, SONG_SIZE, SONGS = 0xc6d30, 0x38, 104
INFO_VA, BGM_VA = 0x1cbf3c, 0x1b6aa0
CHAR_TAB, CHAR8, FALLBACK_ICON8 = 0xbf680, 0x90, 0x00020059
SPRITE_OFF = {0x18: 0x30, 0x40: 0x1c}
BANK_HDR = bytes.fromhex('10000000')            # old key-sound bank header
va2o = lambda va: va - 0x100000 + 0x80


ACTS_PERM = (3, 1, 2, 5, 6, 9, 4, 0, 7, 8)     # pop'n 7/8 action order -> pop'n 9-14 order

# Explicit character debut version bitmask overrides for pop'n 8 characters whose costume/debut
# differs from their song's ORIGIN (bit 0..13 = pop'n 1..14, bit 14 = 0x4000 CS).
CHAR8_VER_BITS = {
    4: 0x0010,                                  # RIE5 (pop'n 5)
    35: 0x4080, 36: 0x4080,                     # COOK1/2 (CS 8)
    97: 0x0010,                                 # ASH5 (pop'n 5)
    98: 0x0010,                                 # OTOK1 (pop'n 5)
    99: 0x0008, 100: 0x0008, 101: 0x0008, 102: 0x0008,  # POE4, SANA, KIN4, ASH4 (pop'n 4)
    103: 0x4040,                                # HAMA (CS 7, クラシック7)
    104: 0x4002, 105: 0x4002, 106: 0x4002,      # BOY, ROMA, TORO (CS 2)
    107: 0x4001, 108: 0x0001, 109: 0x4001,      # HOUS (CS 1), BOA (pop'n 1), SCAT (CS 1)
    110: 0x4008,                                # SF (CS 4)
    111: 0x4010, 112: 0x4010, 113: 0x4010, 114: 0x4010,  # AYA, JUNE, WALL, SALS (CS 5)
    115: 0x4008, 116: 0x4008,                   # DDR, MANH (CS 4)
    117: 0x4010, 118: 0x4010, 119: 0x4010,      # USAO, LISA, MOBO (CS 5)
    120: 0x4004, 121: 0x4008,                   # CASS (CS 3), JET (CS 4)
    122: 0x4010, 123: 0x4010,                   # 321, LINU (CS 5)
    161: 0x4040, 162: 0x4040,                   # LEICA (CS 7)
    163: 0x4040, 164: 0x4040,                   # AGEHA (CS 7)
    165: 0x4040, 166: 0x4040,                   # FUKI (CS 7)
    167: 0x4040, 168: 0x4040,                   # MOE (CS 7)
    169: 0x4040, 170: 0x4040,                   # KOYAMA7 (CS 7)
}


def ver_bits_from_origin(orig, default_ver):
    if isinstance(orig, int) and 1 <= orig <= 14:
        return 1 << (orig - 1)
    if orig == 'cs':
        return 0x4000 | (1 << (default_ver - 1))
    return 1 << (default_ver - 1)


def char8(e, c, default_bits=0x0080):
    """pop'n 8 character record (0x90 bytes at 0xbf680) -> pop'n 11-14 44-word layout."""
    o = CHAR_TAB + c * CHAR8
    short_p = struct.unpack_from('<I', e, o + 0x04)[0]
    # Nameplate is extracted via P8.char_nameplate_im() and attached to the character's main sheet by
    # proto_stage3 (pop'n 14's play screen never loads a separate nameplate sheet like 0xe9).
    np_ref = 0
    flags = CHAR8_VER_BITS.get(c, default_bits)
    size = struct.unpack_from('<I', e, o + 0x38)[0]
    acts_raw = struct.unpack_from('<10I', e, o + 0x3c)
    acts = tuple(acts_raw[i] for i in ACTS_PERM)
    main, portrait = struct.unpack_from('<II', e, o + 0x7c)
    # キャラセレクトの 32x32 顔アイコン（シート 6）。+0x78 は丸い選択バッジ（118x118）なので使わない
    icon, face = struct.unpack_from('<II', e, o + 0x14)
    if icon == 0xffffffff:
        icon = face if face >> 16 not in (0, 0xffff) else 0xffff   # 0xffff: proto_stage3 が立ち絵から作る
    t = (short_p, flags, np_ref, icon, 0, 0, 0, 0, portrait << 16, size, main) + acts + (0x20, 0x20, 0x20, 0)
    return char11_words(t)


def chart_sounds(chart):
    """Number of key sounds a chart container uses (type 2 / type 7 events: sound number)."""
    offs = [o for o in struct.unpack_from('<8I', chart, 0) if o] + [len(chart)]
    top = 0
    for a, z in zip(offs, offs[1:]):
        for j in range(a, z - 7, 8):
            if chart[j + 5] in (2, 7):
                top = max(top, struct.unpack_from('<H', chart, j + 6)[0] & 0x7ff)
    return top + 1


def bank14_old(b, vols, ntones=None, rate_mul=2):
    """Old key-sound bank (pop'n 7 / 8 / BEST HITS!) -> pop'n 14 bank.
    Header (0x10, sample table, data size), tones from 0x20 (00 type 00 ff|01, u32 sample * 0x18, u32 second
    sample * 0x18, 0), sample table (0, count, 0, total) + count x (offset, u16 root_note/pitch, u16 rate_field, 0, 0),
    data after it.  In pop'n 8 & BEST HITS!, rate_field = rate / 2 (rate_mul=2); in pop'n 7, rate_field = rate (rate_mul=1).
    All used samples are resampled to 44.1 kHz, so the wp02 sample pitch word MUST be set to 0x3e44 (44.1 kHz).
    Cached in build/cache."""
    key = hashlib.sha1(b'old14v6' + b + struct.pack('<III', vols, ntones or 0, rate_mul)).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bank')
    if os.path.exists(path):
        return open(path, 'rb').read()
    hdr, so, size = struct.unpack_from('<3I', b, 0)
    assert hdr == 0x10, b[:16].hex()
    n = struct.unpack_from('<I', b, so + 4)[0]
    total = struct.unpack_from('<I', b, so + 12)[0]
    offs = [struct.unpack_from('<I', b, so + 16 + 16 * j)[0] for j in range(n)] + [total]
    words = [struct.unpack_from('<I', b, so + 16 + 16 * j + 4)[0] for j in range(n)]
    adsr = [w & 0xffff for w in words]
    rate = [rate_mul * (w >> 16) or 44100 for w in words]
    data = b[so + 16 + 16 * n:so + 16 + 16 * n + total]
    # tones: a table of 16-byte entries from 0x20; empty ones (type 0) in between.  Its length is the number
    # of sounds the charts use (ntones) or, without it, up to the last entry of type 1 / 2
    span = (so - 0x20) // 16
    last = max((k for k in range(span) if b[0x20 + 16 * k + 1] in (1, 2)), default=-1)
    tones = [b[0x20 + 16 * k:0x30 + 16 * k] for k in range(min(span, ntones) if ntones else last + 1)]

    def channel(j):                                     # sample j at 44.1 kHz, PS-ADPCM
        raw = data[offs[j]:offs[j + 1]]
        if rate[j] == 44100:
            return raw
        x = adpcm.decode(raw).astype(np.float64)
        up, down = 44100 // np.gcd(44100, rate[j]), rate[j] // np.gcd(44100, rate[j])
        y = resample_poly(x, up, down)
        return adpcm.encode_vag(np.clip(np.round(y), -32768, 32767).astype(np.int32))

    out_smp, idx14, tab, out_data = [], {}, bytearray(), bytearray()
    for t in tones:
        typ, j = t[1], struct.unpack_from('<I', t, 4)[0] // 0x18
        if typ not in (1, 2):                           # empty slot: a silent entry (byte 0 varies: not a flag)
            tab += bytes(16); continue
        j = min(j, n - 1)
        sz = offs[j + 1] - offs[j]
        ch = 2 if typ == 2 and j + 1 < n and offs[j + 2] - offs[j + 1] == sz else 1
        if (j, ch) not in idx14:
            chans = [channel(j)] + ([channel(j + 1)] if ch == 2 else [])
            m = max(len(c) for c in chans)
            chans = [c + bytes(m - len(c)) for c in chans]
            idx14[j, ch] = len(out_smp); out_smp.append((len(out_data), m, ch, 0x3e44))
            for c in chans:
                out_data += c
        m = out_smp[idx14[j, ch]][1]
        ms = m // 16 * 28 * 1000 // 44100
        pans = (0x01, 0x7f) if ch == 2 else (0x40, 0x40)
        tab += bytes((0, 0xff, 0, ch)) + struct.pack('<I', ms) + bytes(pans) + struct.pack('<HI', idx14[j, ch], 0x7f)
    out = bytearray(BANK14 + struct.pack('<III', 0x10, vols, 0))
    out += tab + bytes(0x8000 - len(out) - len(tab))
    out += struct.pack('<4I', len(out_smp), len(out_data), 0, 0)
    for off, sz, ch, a in out_smp:
        out += struct.pack('<IIHHI', off, sz, ch, a, 0)
    out += out_data
    out = bytes(out) + bytes(-len(out) % 2048)
    os.makedirs(adpcm.CACHE, exist_ok=True)
    open(path, 'wb').write(out)
    return out


def move14(g, trim_ms=200):
    """'MOVE' / 'P2BT' BGM -> pop'n 14 BGM (44.1 kHz: other rates resampled; trim 200 ms fixed lead-in)."""
    assert g[:4] in (b'MOVE', b'P2BT'), g[:16].hex()
    rate, size = struct.unpack_from('<I', g, 8)[0], struct.unpack_from('<I', g, 0x10)[0]
    data = g[0x800:0x800 + size]
    if rate != 44100:
        data = adpcm.resample_stereo(data, rate, 44100)
    gb = struct.pack('<4sIIIIIII', b'GbTs', 0x24, 0x800, len(data), 0x20, 0, 44100, 2) + bytes(0x800 - 32) + data
    return bgm14(gb, trim_ms=trim_ms)


class P8(P10):
    _cache = {}

    def __init__(self, path, index, stand_in):
        """stand_in: a song object of another game whose characters / background the song borrows."""
        self.ver, self.index = 8, index
        if path not in P8._cache:
            iso = Iso(path)
            r = [x for p, x in iso.walk() if p.startswith('/SLPM')][0]
            P8._cache[path] = (iso, iso.read(r['lba'], r['size']))
        self.iso, self.elf = P8._cache[path]
        e = self.elf
        self.rec = rec = SONG_TAB + index * SONG_SIZE
        info = [struct.unpack_from('<IHHHHHHIII', e, va2o(INFO_VA) + index * 0xfc + s * 0x1c) for s in range(9)]
        chart = info[1][0]
        # 音量: HYPER のない曲（パワーフォーク４など）は H の欄が空（0）なので、譜面のある欄から取る
        vol = info[1][2] or max(m[2] for m in info[:5])
        bid0 = info[0][8] if info[0][3] > 0 else info[1][8]
        sd1, sd2 = self.iso.find('/SOUND/SD_01.DAT'), self.iso.find('/SOUND/SD_02.DAT')
        t1, t2 = _table(e, SD1_TAB), _table(e, SD2_TAB)
        rd = lambda f, t, k: self.iso.read(f['lba'] + t[k], (t[k + 1] - t[k]) * 2048)
        bfile, btrim0 = struct.unpack_from('<II', e, va2o(BGM_VA) + 8 * bid0)
        v = min(0x7f, vol)
        # the bank is the nearest file before the chart with a bank header (its tone count matches the sounds
        # the chart uses; taking the file after the chart gave the next song's sounds)
        bank = chart - 1
        while self.iso.read(sd1['lba'] + t1[bank], 4) != BANK_HDR:
            bank -= 1
        c = zero_type3(rd(sd1, t1, chart))
        has_dual = any(info[sl][3] > 0 and info[sl][8] != bid0 for sl in range(5))
        dual_bk = False
        if has_dual and bank >= 1:
            b_prev = rd(sd1, t1, bank - 1)
            if len(b_prev) >= 0x40 and b_prev[:4] == BANK_HDR:
                so_p = struct.unpack_from('<I', b_prev, 4)[0]
                if 0x20 <= so_p <= len(b_prev) - 16 and 0 < struct.unpack_from('<I', b_prev, so_p + 4)[0] < 2000:
                    dual_bk = True
        bk0 = bank - 1 if dual_bk else bank
        nt = chart_sounds(c)
        self.sd_files = [bank14_old(rd(sd1, t1, bk0), v | v << 8, nt), c, move14(rd(sd2, t2, bfile), trim_ms=btrim0)]
        bgm_idx, self.slot_sd = {bid0: 2}, {}
        bk1_off = None
        for sl in range(5):
            if info[sl][3] > 0 and info[sl][8] != bid0:
                b_id = info[sl][8]
                if b_id not in bgm_idx:
                    bf, bt = struct.unpack_from('<II', e, va2o(BGM_VA) + 8 * b_id)
                    bgm_idx[b_id] = len(self.sd_files)
                    self.sd_files.append(move14(rd(sd2, t2, bf), trim_ms=bt))
                if dual_bk and bk1_off is None:
                    bk1_off = len(self.sd_files)
                    self.sd_files.append(bank14_old(rd(sd1, t1, bank), v | v << 8, nt))
                self.slot_sd[sl] = (bk1_off if dual_bk else 0, bgm_idx[b_id])
        self.preview = mix_preview(*self.sd_files[:3])      # BGM + key sounds
        w = struct.unpack_from('<4I', e, rec)
        self.genre = GF.full(self.cstr(w[1]).decode('cp932')).encode('cp932')
        self.title = {65: b'A LOVE WE NEVER KNEW'}.get(index) or self.cstr(w[3])   # 65（ハウス）: 曲名の文字列の誤り（バナーが正しい）
        self.comment = CM.comment(CM.C8[index]).encode('cp932')    # drawn under the banner (comments_old)
        lv = [info[k][3] for k in (0, 1, 2, 3, 4, 8)]
        self.levels = bytes(min(x, 0x7f) for x in lv)
        self.band = 0
        self.img, self.itab = self.iso.find('/IMAGE.DAT'), _table(e, IMG_TAB)
        u_rec = struct.unpack_from('<14I', e, rec)
        import songs8 as S8
        vbits = ver_bits_from_origin(S8.ORIGIN.get(index, 8), 8)
        self.char_src = self
        self.char_ids = (u_rec[4], u_rec[5])
        self.chars = [char8(e, c, vbits) for c in self.char_ids]
        main_sh = struct.unpack_from('<44I', self.chars[0], 0)[13]
        bg_sh = None
        for cand in (main_sh - 1, main_sh - 2):
            if 200 <= cand < len(self.itab) - 1:
                subs_b = self.entry(cand)
                if len(subs_b) == 2 and len(subs_b[0]) == 128 and SpriteDef(subs_b[0]).rect(0) == (0, 0, 512, 512):
                    bg_sh = cand
                    break
        self.bg_src, self.bg = (self, bg_sh) if bg_sh is not None else (stand_in, stand_in.bg)

    def char_nameplate_im(self, cid):
        """Extract official 104x40 character nameplate RGBA image from pop'n 8 sheet 0xe9."""
        np_ref = struct.unpack_from('<I', self.elf, CHAR_TAB + cid * CHAR8 + 0x10)[0]
        sh, idx = np_ref >> 16, np_ref & 0xffff
        if np_ref == 0xffffffff or sh == 0:
            return None
        cache = getattr(P8, '_np_sheet_cache', None)
        if cache is None:
            cache = P8._np_sheet_cache = {}
        key = (id(self.iso), sh)
        if key not in cache:
            subs = self.entry(sh)
            cache[key] = (subs, SpriteDef(subs[0]))
        subs, sdef = cache[key]
        if idx >= sdef.n:
            return None
        from songsprites import _rgba
        return _rgba(subs, sdef.rect(idx))

    def image(self, off):
        import numpy as np
        from PIL import Image
        from songsprites import _rgba
        if off == 0x10:
            return GF.render_title(getattr(self, 'title_display', None) or self.title.decode('cp932'))
        im = _rgba(*self.sprite(off))
        if off == 0x18:                             # white text on a blue band -> white on black
            a = np.asarray(im).astype(np.int32)
            v = np.clip((np.minimum(a[..., 0], a[..., 1]) - 90) * 255 // 140, 0, 255)
            out = np.zeros_like(a); out[..., 0] = out[..., 1] = out[..., 2] = v; out[..., 3] = 255
            return Image.fromarray(out.astype(np.uint8), 'RGBA')
        return im

    BANNER_SHEET = 35                               # full-size banners (244x88 by song index: banner over comment)

    def sprite(self, off):
        if off == 0x40:                             # the 244x58 banner as in pop'n 14 (the record's +0x1c is a
            subs = self.entry(self.BANNER_SHEET)    # small 103x50 one); the comment under it is left out
            x, y = SpriteDef(subs[0]).rect(self.index)[:2]
            return subs, (x, y, 244, 58)
        idx, sheet = struct.unpack_from('<HH', self.elf, self.rec + SPRITE_OFF[off])
        subs = self.entry(sheet)
        return subs, SpriteDef(subs[0]).rect(idx)
