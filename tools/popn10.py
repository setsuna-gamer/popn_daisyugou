"""pop'n music 10 (PS2) songs in the shape proto_stage3 takes from P13 (proto_stage2).

pop'n 10 keeps its sound data differently from 11-14 (all ELF file offsets):

  SDS.DAT  sector table 0xbe1a0.  Per song a key-sound bank and then the chart container (same format as 14); the bank, a
           key-sound bank: header (0x10, 0x4010, data size, 0); '6png' (also 'rpng', 'wakk') block with the tone table at 0x20
           (16 bytes: 00 type 00 ff, u16 sample, u16 ?, u16 volume, pan L, pan R, u32 length in frames); at 0x4010
           the sample table (0, count, 0, total) + count x (offset, u16 length/8400 s, u16 ADSR2, size, 0),
           then the PS-ADPCM data (44.1 kHz; stereo = two consecutive mono samples).
  SDB.DAT  sector table 0xbdf70.  BGM streams 'GbTs' (data at 0x800, same stereo PS-ADPCM layout as 14).
  0xbeca0  per song id 12 bytes: SDS bank file, BGM number (-> 0xbe550: SDB file), u16 key / BGM volume.
  0xccae0  song records, 0x38 bytes: +0 comment, +4 genre sprite, +8 title, +0xc artist (sprite refs
           u16 index, u16 sheet), +0x10/+0x11 characters, +0x16 background entry, +0x24 list-name sprite,
           +0x28 banner, +0x2c chart file (SDS), +0x30 levels N H 5B EX battle-N battle-H.
  0xc5d20  characters, 0x64 bytes (25 words; 4-byte sprite refs) -> converted to the 11 layout.
  0xbffd0  IMAGE.DAT sector table, 682 entries (same entry / texture formats as 14).
"""
import os, struct
from previewmix import mix_preview
from iso import Iso
from proto_stage2 import read_entry, SpriteDef, cut_preview, BANK14, CHAR_SIZE
from plz import dec, raw_subs, build_entry, pack_sub

SDS_TAB, SDB_TAB, IMG_TAB, IMG_N = 0xbe1a0, 0xbdf70, 0xbffd0, 682
SONG_TAB, SONG_SIZE, CHAR_TAB, CHAR10 = 0xccae0, 0x38, 0xc5d20, 0x64
FILE_TAB, BGM_TAB, IDS = 0xbeca0, 0xbe550, 0x95
BANK_TONES, BANK_DIR = 0x10, 0x8000            # pop'n 14 bank: tone table, sample table
SPRITE_OFF = {0x10: 0x08, 0x18: 0x0c, 0x38: 0x24, 0x40: 0x28}   # 14 record offset -> pop'n 10 record offset
# (pop'n 14's +0x38 is the katakana list name: pop'n 10's +0x24; 10's +0x04 English genre has no 14 use)


def _table(e, o):
    t = []
    while True:
        v = struct.unpack_from('<I', e, o + 4 * len(t))[0]
        if t and v < t[-1]:
            return t
        t.append(v)


def bank14(b, vols, ntones=None):
    """pop'n 10 key-sound bank -> pop'n 14 bank ('wp' tag).  The tone table can have empty entries between
    used ones (pop'n 9): it is kept up to ntones (the sounds the chart uses) or its last used entry, with
    silent entries in the gaps (stopping at the first gap made the charts play past the end of the table)."""
    hdr, data_off, size = struct.unpack_from('<3I', b, 0)
    assert hdr == 0x10 and data_off == 0x4010 and b[0x18:0x20] == bytes.fromhex('10000000f03f0000'), b[:0x20].hex()
    n = struct.unpack_from('<I', b, 0x4014)[0]
    smp = [struct.unpack_from('<IHHI', b, 0x4020 + 16 * j) for j in range(n)]   # off, len, adsr, size
    data = b[0x4020 + 16 * n:0x4020 + 16 * n + size]
    span = (0x4010 - 0x20) // 16
    last = max((k for k in range(span) if b[0x20 + 16 * k + 1] in (1, 2)), default=-1)
    tones = [b[0x20 + 16 * k:0x30 + 16 * k] for k in range(max(last + 1, min(ntones or 0, span)))]
    out_smp, idx14, tab = [], {}, bytearray()
    for t in tones:
        typ, j = t[1], struct.unpack_from('<H', t, 4)[0]
        if typ not in (1, 2) or j >= n:                 # empty entry: silent
            tab += bytes(16); continue
        off, _, adsr, sz = smp[j]
        ch = 2 if typ == 2 and j + 1 < n and smp[j + 1][0] == off + sz and smp[j + 1][3] == sz else 1
        if (j, ch) not in idx14:
            idx14[j, ch] = len(out_smp); out_smp.append((off, sz, ch, adsr))
        ms = sz // 16 * 28 * 1000 // 44100
        tab += bytes((0, 0xff, 0, ch)) + struct.pack('<I', ms) + bytes((t[10], t[11])) + \
            struct.pack('<HI', idx14[j, ch], t[8])
    assert len(tab) <= BANK_DIR - BANK_TONES
    out = bytearray(BANK14 + struct.pack('<III', BANK_TONES, vols, 0))
    out += tab + bytes(BANK_DIR - len(out) - len(tab))
    out += struct.pack('<4I', len(out_smp), len(data), 0, 0)
    for off, sz, ch, adsr in out_smp:
        out += struct.pack('<IIHHI', off, sz, ch, adsr, 0)
    out += data
    return bytes(out) + bytes(-len(out) % 2048)


def zero_type3(c):
    """Move every chart section's type-3 (BGM start) event to t = 0 without touching any other event order
    (including trailing zero padding after the type-6 end event).
    pop'n 11-14 start playing the BGM file at chart time t = type3.time (their BGM files are already cut to
    start there).  pop'n 7-10 / BEST HITS! BGMs always start before chart time 0 regardless of type 3, so
    leaving type 3 at t > 0 made pop'n 14 delay the BGM by type3.time on top of the fixed lead-in."""
    out = bytearray(c)
    offs = list(struct.unpack_from('<8I', c, 0))
    ends = [min([x for x in offs if x > a] + [len(c)]) if a else 0 for a in offs]
    for a, z in zip(offs, ends):
        if not a:
            continue
        evs = [struct.unpack_from('<IBBH', c, j) for j in range(a, z - 7, 8)]
        t3s = [(0, ln, ty, v) for t, ln, ty, v in evs if ty == 3]
        if not t3s or all(t == 0 for t, _, ty, _ in evs if ty == 3):
            continue
        rest = [e for e in evs if e[2] != 3]
        ins = 0
        while ins < len(rest) and rest[ins][0] == 0 and rest[ins][2] != 0:
            ins += 1
        reordered = rest[:ins] + t3s + rest[ins:]
        for k, e in enumerate(reordered):
            struct.pack_into('<IBBH', out, a + 8 * k, *e)
    return bytes(out)


def bgm14(g, trim_ms=0):
    """GbTs BGM -> pop'n 14 BGM header + the same stream data (optionally trimming trim_ms of lead-in)."""
    assert g[:4] == b'GbTs'
    size, rate, ch = struct.unpack_from('<I', g, 12)[0], struct.unpack_from('<I', g, 0x18)[0], g[0x1c]
    step = 16 * ch
    skip = min(round(trim_ms * rate / 1000 / 28) * step, size // step * step) if trim_ms > 0 else 0
    data = g[0x800 + skip:0x800 + size]
    head = struct.pack('<4sIIIIIIIIIII', bytes.fromhex('01006408'), 0, 0x800, len(data), 0, 0, rate, ch, 0, 0x10, 0x72, 1)
    out = head + bytes(0x800 - len(head)) + data
    return out + bytes(-len(out) % 2048)


REC10, REC11 = 36, 48


def _rec11(r):
    """36-byte animation record (u16 id, s16 next, u32, 28 bytes) -> 48 bytes (u64, s64, u32, same 28 bytes)."""
    a, n = struct.unpack_from('<Hh', r, 0)
    return struct.pack('<Qq', a, n) + r[4:]


def sprite_def11(d):
    """pop'n 10 sprite definition (sub-file 0 of a sheet) -> the pop'n 11-14 layout.
    Both: header (u16 0, u16 pages, u32 0xd, u32 0x10, u32 P), rects and keyframe lists (unchanged), then
    animation records up to P (animation A starts at off_a, B at off_b), the animation pointers at P, then
    (off_a, off_b, 0, 0).  Only the records differ (36 -> 48 bytes); pop'n 10 pads them to 16 bytes before P."""
    off_a, off_b = struct.unpack_from('<II', d, len(d) - 16)
    pa = struct.unpack_from('<I', d, 0x0c)[0]
    assert (len(d) - 16 - pa) % 4 == 0
    ptrs = list(struct.unpack_from('<%dI' % ((len(d) - 16 - pa) // 4), d, pa))
    start = min(p for p in ptrs if p)
    n = (pa - start) // REC10
    assert start % 16 == 0 and pa - start - n * REC10 < 16
    assert all((o - start) % REC10 == 0 for o in (off_a, off_b) if o >= start)
    move = lambda o: start + (o - start) // REC10 * REC11 if o >= start else o
    out = bytearray(d[:start])
    for o in range(start, start + n * REC10, REC10):
        out += _rec11(d[o:o + REC10])
    struct.pack_into('<I', out, 0x0c, len(out))
    out += struct.pack('<%dI' % len(ptrs), *[move(p) if p else 0 for p in ptrs])
    out += struct.pack('<IIII', move(off_a), move(off_b), 0, 0)
    return bytes(out)


def is_anim_def(d):
    """A sprite definition with animations (character sheets): P points inside, after off_b."""
    off_a, off_b = struct.unpack_from('<II', d, len(d) - 16)
    pa = struct.unpack_from('<I', d, 0x0c)[0]
    return 0 < off_a < pa < len(d) - 16 and off_b < pa          # off_b = 0: no block B (pop'n 9)


def char11(e, c):
    """pop'n 10 character record -> pop'n 11 layout (44 words, text words empty)."""
    return char11_words(struct.unpack_from('<25I', e, CHAR_TAB + c * CHAR10))


def char11_words(t):
    """25 words of a pop'n 10 character record -> pop'n 11 layout."""
    main = t[10]
    ref = lambda v: (v & 0xffff, (v >> 16) << 16)
    w = [0] * 44
    # flags: pop'n 9/10 bit 0x1000 (LONG characters) stops pop'n 14's music select from loading; 0x8000 is 10-only
    w[0], w[1] = t[0], int(os.environ['P10_FLAGS'], 0) if os.environ.get('P10_FLAGS') else t[1] & 0x6fff
    w[2], w[3] = ref(t[2])
    w[4], w[5] = ref(t[3])                     # icon (sheet 3)
    w[6], w[7], w[8], w[9] = 1, main << 16, 2, main << 16
    w[11], w[12], w[13] = t[8], t[9], main     # name label entry, ?, main sheet entry
    for j in range(10):
        w[14 + 2 * j], w[15 + 2 * j] = ref(t[11 + j])
    w[34:38] = t[21:25]
    return struct.pack('<44I', *w)


def _outside(dark):
    """Dark pixels connected to the image border."""
    h, w = dark.shape
    seen = [[False] * w for _ in range(h)]
    st = [(y, x) for y in range(h) for x in (0, w - 1)] + [(y, x) for x in range(w) for y in (0, h - 1)]
    out = dark & False
    while st:
        y, x = st.pop()
        if not (0 <= y < h and 0 <= x < w) or seen[y][x] or not dark[y, x]:
            continue
        seen[y][x] = True; out[y, x] = True
        st += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
    return out


class P10:
    _cache = {}

    def __init__(self, path, index, genre):
        self.ver, self.index = 10, index
        if path not in P10._cache:
            iso = Iso(path)
            r = [x for p, x in iso.walk() if p.startswith('/SLPM')][0]
            P10._cache[path] = (iso, iso.read(r['lba'], r['size']))
        self.iso, self.elf = P10._cache[path]
        e = self.elf
        self.rec = rec = SONG_TAB + index * SONG_SIZE
        chart = struct.unpack_from('<I', e, rec + 0x2c)[0]
        sds, sdb = self.iso.find('/SDS.DAT'), self.iso.find('/SDB.DAT')
        st, bt = _table(e, SDS_TAB), _table(e, SDB_TAB)
        rd = lambda f, t, k: self.iso.read(f['lba'] + t[k], (t[k + 1] - t[k]) * 2048)
        # Per-slot sound IDs from pop'n 10's ROW table (0xce210, 96 B/row, 16 B/slot, u16 sid at +12).
        # Songs with separate N/H/EX arrangements (e.g. スクリーン, ナイトアウト, キャンディポップ) have
        # two (bank, BGM) pairs in FILE_TAB; each slot gets its exact bank and BGM via slot_sd.
        ri = struct.unpack_from('<H', e, rec + 0x36)[0]
        row_sids = [struct.unpack_from('<H', e, 0xce210 + ri * 96 + sl * 16 + 12)[0] for sl in range(6)]
        sid0 = row_sids[0] if row_sids[0] < IDS and row_sids[0] > 0 else next(
            k for k in range(IDS) if struct.unpack_from('<I', e, FILE_TAB + 12 * k)[0] == chart - 1)

        def load_sid(sid):
            bk_i, bid = struct.unpack_from('<II', e, FILE_TAB + 12 * sid)
            vk, vb = e[FILE_TAB + 12 * sid + 9], e[FILE_TAB + 12 * sid + 11]
            vols = min(0x7f, 2 * vk) | min(0x7f, 2 * vb) << 8
            bgm, btrim = struct.unpack_from('<II', e, BGM_TAB + 8 * bid)
            return bk_i, bgm, vols, btrim

        bk0, bgm0, vols0, btrim0 = load_sid(sid0)
        self.sd_files = [bank14(rd(sds, st, bk0), vols0), zero_type3(rd(sds, st, chart)),
                         bgm14(rd(sdb, bt, bgm0), trim_ms=btrim0)]
        bk_idx, bgm_idx, self.slot_sd = {bk0: 0}, {bgm0: 2}, {}
        for sl, s_i in enumerate(row_sids):
            if s_i <= 0 or s_i >= IDS or s_i == sid0:
                continue
            bk_i, bgm_i, vols_i, btrim_i = load_sid(s_i)
            if bk_i not in bk_idx:
                bk_idx[bk_i] = len(self.sd_files)
                self.sd_files.append(bank14(rd(sds, st, bk_i), vols_i))
            if bgm_i not in bgm_idx:
                bgm_idx[bgm_i] = len(self.sd_files)
                self.sd_files.append(bgm14(rd(sdb, bt, bgm_i), trim_ms=btrim_i))
            self.slot_sd[sl] = (bk_idx[bk_i], bgm_idx[bgm_i])
        self.preview = mix_preview(*self.sd_files[:3])      # BGM + key sounds
        self.genre = genre.encode('cp932')
        self.comment = self.cstr(struct.unpack_from('<I', e, rec)[0])
        self.levels = e[rec + 0x30:rec + 0x36]
        self.bg = struct.unpack_from('<H', e, rec + 0x16)[0]
        self.char_ids = (e[rec + 0x10], e[rec + 0x11])
        if os.environ.get('P10_ONE_CHAR'):                 # test: every song uses this character
            c = int(os.environ['P10_ONE_CHAR'], 0); self.char_ids = (c, c + 1)
        self.chars = [char11(e, c) for c in self.char_ids]
        self.band = 0
        img = self.iso.find('/IMAGE.DAT')
        self.img, self.itab = img, struct.unpack_from('<%dI' % (IMG_N + 1), e, IMG_TAB)

    def cstr(self, v):
        o = v - 0x100000 + 0x80
        return bytes(self.elf[o:self.elf.index(b'\0', o)])

    def raw(self, n):
        raw = self.iso.read(self.img['lba'] + self.itab[n], (self.itab[n + 1] - self.itab[n]) * 2048)
        subs = raw_subs(raw)
        d = dec(subs[0], 4)[0]
        if is_anim_def(d):
            # animations in pop'n 10 records: rebuilt in the 11-14 layout (only sub-file 0 is re-encoded)
            return build_entry([None] * len(subs), [pack_sub(sprite_def11(d))] + subs[1:])   # fast encoder
        return raw

    def entry(self, n):
        return read_entry(self.raw(n))

    def image(self, off):
        """The sprite as RGBA in the style of pop'n 11-14 (white text on black, recoloured by the game):
        10's title is coloured text on black, its artist purple text on a cream pill, its list name dark
        katakana with a white outline on a pink pill.  Banners stay as they are."""
        import numpy as np
        from PIL import Image
        from songsprites import _rgba
        a = np.asarray(_rgba(*self.sprite(off))).astype(np.int32)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        if off == 0x10:
            v = a[..., :3].max(axis=2)
        elif off == 0x18:
            # Cream pill (~255,255,215) with purple text (~155,75,205): linear deblend on (b - g)
            # preserves thin strokes & anti-aliasing; mask only the 4 rounded corners (6x6) and fit to 200x30.
            v = np.clip((b - g + 22.0) * (255.0 / 110.0), 0.0, 255.0)
            v[a[..., 3] < 128] = 0.0
            v[:6, :6] = v[:6, -6:] = v[-6:, :6] = v[-6:, -6:] = 0.0
            v = np.clip((v / 255.0) ** 0.85 * 255.0, 0.0, 255.0).astype(np.uint8)
            out = np.zeros_like(a, dtype=np.uint8)
            out[..., 0] = out[..., 1] = out[..., 2] = v; out[..., 3] = 255
            im = Image.fromarray(out, 'RGBA')
            nz = np.nonzero(v.max(axis=0) > 20)[0]
            if len(nz) and nz[0] >= 6 and nz[-1] < im.width - 6:
                return im.crop((6, 0, 206, im.height))
            return im.resize((200, im.height), Image.LANCZOS)
        elif off == 0x38:
            v = np.clip((110 - (r * 3 + g * 6 + b) // 10) * 255 // 80, 0, 255)
            v[_outside(v > 0)] = 0                     # the black around the pill is not text
        else:
            return Image.fromarray(a.astype(np.uint8), 'RGBA')
        out = np.zeros_like(a); out[..., 0] = out[..., 1] = out[..., 2] = v; out[..., 3] = 255
        return Image.fromarray(out.astype(np.uint8), 'RGBA')

    def sprite(self, off):
        idx, sheet = struct.unpack_from('<HH', self.elf, self.rec + SPRITE_OFF[off])
        subs = self.entry(sheet)
        return subs, SpriteDef(subs[0]).rect(idx)
