"""Prototype stage 2: add one pop'n 13 song to pop'n 14 as a new, selectable song.

usage: python proto_stage2.py <popn14.iso> <popn13.iso> <out.iso> [--chart13 32]

The new song takes the place of song record #112, a hidden test dummy ("テスト用のダミー曲",
flags 0x8000) that sits inside the game's 113-song loop, so the song-count constants stay as is
and the number of selectable songs goes from 112 to 113.

Everything the song uses comes from pop'n 13 (see REPORT.md 4.7):
  SD.DAT     keysound bank / chart / BGM appended after its end; SD sector table shifted 8 bytes
             and grown by 3 entries.
  SDP.DAT    moved to the end of the disc with the song's preview appended (table moved to ext).
  IMAGE.DAT  rebuilt at the end of the disc: sheets #68 (title), #71 (artist), #5 (genre), #3 (banner)
             get the song's sprites; the play background and the character's sheets are appended as
             new entries (#673-); the IMAGE sector table moves to ext.
  ELF        a second PT_LOAD (VA 0x1af5900, right after .bss) holds the moved tables (per-SD-song rows,
             IMAGE / SDP sector tables, character table) and the new strings; SetupHeap starts after it.
             The game's own file LBA table (0x11a990) is updated for SD / SDP / IMAGE; the ELF itself moves
             to the end of the disc because it grows.
"""
import sys, os, struct, shutil, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iso import Iso
from plz import dec, build_entry, raw_subs, pack_sub
from tex import Page
from proto_stage1 import chart_info, find_dirrec, fo, va

ELF_NAME = 'SLPM_667.42'
# ---- pop'n 14 ELF (file offsets unless "VA")
SD_TAB_OFF, SD_TAB_N = 0x119f00, 349
SD_DESC_PTR, CODE_SD_ADDIU_VA = 0x11a494, 0x12c36c
SDP_TAB_OFF, SDP_TAB_N, SDP_DESC_PTR = 0x119d30, 114, 0x11a4a0
IMG_TAB_OFF, IMG_N, IMG_DESC_PTR = 0x11ab20, 673, 0x11b5ec
FILE_TAB, FILE_TAB_END = 0x11a990, 0x11aa90      # name*, 0, first LBA, 0, last LBA, 0, sectors, 0
SONG_TAB, SONG_REC, NEW_REC = 0x13eb50, 0x58, 112
ROW_VA, ROW_SIZE, ROWS = 0x241680, 0xa0, 112
ROW_REFS = [(0x175e68, 0x175e74), (0x1824bc, 0x1824cc), (0x18251c, 0x18252c), (0x1825ac, 0x1825bc),
            (0x18260c, 0x18261c), (0x18266c, 0x18267c), (0x1886fc, 0x18871c), (0x1a4538, 0x1a4548),
            (0x1a4540, 0x1a454c)]                        # (lui VA, user VA)
CHAR_VA, CHAR_SIZE, CHARS = 0x232ae0, 0xb0, 207
# Every code reference to the character table: lui + one addiu / load (verified to have no other user).
CHAR_REFS = [(0x15cfdc, 0x15cfe0), (0x15d020, 0x15d024), (0x15d064, 0x15d068), (0x15d7c4, 0x15d7cc),
             (0x15d8b4, 0x15d8bc), (0x15d918, 0x15d91c), (0x15ef14, 0x15ef18), (0x168bc4, 0x168bc8),
             (0x168bf4, 0x168bf8), (0x168c24, 0x168c28), (0x168c54, 0x168c58), (0x168c84, 0x168c88),
             (0x168ff4, 0x168ff8), (0x169024, 0x169028), (0x169054, 0x169058), (0x169084, 0x169088),
             (0x169798, 0x16979c), (0x1697ec, 0x1697f0), (0x17b05c, 0x17b064), (0x1820b4, 0x1820bc),
             (0x182264, 0x18226c), (0x183e74, 0x183e7c), (0x18614c, 0x186154), (0x18615c, 0x186160),
             (0x1868c4, 0x1868cc), (0x186c94, 0x186c98), (0x18839c, 0x1883a4), (0x192760, 0x192768),
             (0x19417c, 0x194180), (0x1945a8, 0x1945b0), (0x194620, 0x194628), (0x194680, 0x194684),
             (0x197268, 0x197270), (0x19cb18, 0x19cb20), (0x19fbdc, 0x19fbe4), (0x1a6904, 0x1a690c),
             (0x1a6980, 0x1a6988), (0x1a8c7c, 0x1a8c84), (0x1a9e38, 0x1a9e40), (0x1af7f0, 0x1af7f8),
             (0x1b97c4, 0x1b97cc), (0x1b9c58, 0x1b9c68), (0x1b9c60, 0x1b9c6c), (0x1d12fc, 0x1d1304),
             (0x1d1370, 0x1d1374), (0x1d15e4, 0x1d15ec), (0x1d1658, 0x1d165c), (0x1d1b60, 0x1d1b68),
             (0x1d1bd4, 0x1d1bd8), (0x1d1cb0, 0x1d1cb8), (0x1d6408, 0x1d6410), (0x1d6448, 0x1d6450),
             (0x1d64bc, 0x1d64c0), (0x1d64fc, 0x1d6504), (0x1d653c, 0x1d6544), (0x1d65b0, 0x1d65b4),
             (0x1d6624, 0x1d662c), (0x1d6960, 0x1d6968), (0x1d6b74, 0x1d6b7c), (0x1d6cac, 0x1d6cb0),
             (0x1d6cc0, 0x1d6cc4), (0x1d6cd4, 0x1d6cd8), (0x1d6ce8, 0x1d6cec), (0x1d6cfc, 0x1d6d00),
             (0x1d6d10, 0x1d6d14), (0x1d6d24, 0x1d6d2c), (0x1d6ee0, 0x1d6ee4), (0x1d6f18, 0x1d6f1c),
             (0x1d6f2c, 0x1d6f30), (0x1e13e8, 0x1e13f0), (0x1e2968, 0x1e2970), (0x1e2990, 0x1e2998),
             (0x1e339c, 0x1e33d4), (0x1e3900, 0x1e3904), (0x1e3a04, 0x1e3a0c)]
CHAR_BOUNDS = [0x185a58, 0x188388, 0x1a68ec, 0x1a693c]   # `slti x, y, 0xcf` character-id range checks
# Record (44 words): 0 char*, 1 flags, 2/3 ref, 4/5 icon ref, 6-9 refs, 10/11 name label ref,
# 12 size, 13 main sheet entry, 14-33 ten frame refs, 34-36 0x20, 37 flags, 38-43 char* (battle lines).
CHAR_REF_WORDS = [3, 7, 9, 11] + list(range(15, 34, 2))   # sprite refs (entry << 16)
CHAR_ENTRY_WORD = 13                                # plain IMAGE entry number (main sheet)
CHAR_STR_WORDS = [0] + list(range(38, 44))        # char* (SJIS): name / battle lines -> copied into ext
CHAR_ICON_WORDS = (4, 5)                           # icon sprite ref: pop'n 13 sheet #0, pop'n 14 sheet #4 (32x32)
SHEET_ICON = 4
HEAP_LUI_VA, HEAP_ADDIU_VA, BSS_END = 0x1001d0, 0x1001d8, 0x1af5900
SBRK_PTR_VA = 0x215f54                             # libc sbrk's heap pointer (data word, initial value = _end)
EXT_VA, EXT_SIZE = BSS_END, 0x12000
EXT_ROWS, EXT_STR, EXT_IMG, EXT_SDP, EXT_CHAR, EXT_CSTR = 0x0000, 0x4700, 0x4800, 0x5400, 0x5800, 0xf000
EXT_GRID, EXT_SELWORK = 0xe800, 0x10000            # character-select grid (static) / its runtime work block
# ---- CHARACTER SELECT: static grid of 0x67 rows x 8 char ids (s16, -1 = empty); rows = selectable
# entries in display order, extra ids in a row = alternates. At runtime it is built into a work block
# (BSS 0x1ad16a0): 2 players x 0x67 cursor nodes of 0xc (ring list), then a 0x67 x 0x20 row buffer, then
# the s16 row count. All of it is sized by the row count, so the whole block moves to ext.
GRID_VA, GRID_ROWS = 0x245ee0, 0x67
GRID_LUI, GRID_USE = 0x18596c, 0x18597c
GRID_BOUNDS = [0x185948, 0x1859f4]                 # slti ..., 0x67 (clear loop / build loop)
SEL_NODES, SEL_BUF, SEL_COUNT = 0x1ad16a0, 0x1ad2050, 0x1ad2d30
SEL_REFS = [(0x185634, 0x185640), (0x185798, 0x1857a0), (0x18579c, 0x1857a4), (0x185788, 0x18578c),
            (0x185890, 0x185898), (0x1858a0, 0x1858b8), (0x1858ac, 0x1858c4), (0x1858cc, 0x1858d4),
            (0x1858d0, 0x1858d8), (0x1858e0, 0x1858e8), (0x185904, 0x185914), (0x185970, 0x185980),
            (0x185a00, 0x185a04), (0x185a6c, 0x185a74), (0x185a90, 0x185a9c), (0x185b6c, 0x185b74),
            (0x185c64, 0x185c6c), (0x185e68, 0x185e6c), (0x1860ac, 0x1860b4)]
SEL_STRIDE = [0x185718, 0x185858, 0x185860, 0x1858c0]   # addiu ..., 0x4d4 (= 0x67 * 0xc, player stride)
SEL_STRIDE2 = 0x1857d4                                   # sh ..., 0x4d6(...) (player stride + 2)
SHEET_TITLE, SHEET_ARTIST, SHEET_GENRE, SHEET_BANNER = 68, 71, 5, 3
# ---- pop'n 13 ELF
P13_SD_TAB, P13_SDP_TAB, P13_IMG_TAB, P13_IMG_N, P13_CHAR = 0x10c420, 0x10c250, 0x10a420, 653, 0x127ef0
P13_SONG_TAB, P13_SONGS = 0x1339a0, 114            # ELF file offset (VA 0x233920); #114 = test dummy, then randoms
# Source games (ELF file offsets).  Same record / character / IMAGE / chart / BGM formats as pop'n 14; the
# key-sound bank of 11/12 (`65 66 01 00`) has the same layout as 13/14's (`77 70 02 00`) except the tag.
SOURCES = {
    13: dict(sd_tab=P13_SD_TAB, sdp_tab=P13_SDP_TAB, img_tab=P13_IMG_TAB, img_n=P13_IMG_N, char=P13_CHAR,
             song_tab=P13_SONG_TAB, bank=b'\x77\x70\x02\x00', row_tab=0x136560, row_size=160, row_off=0x48),
    12: dict(sd_tab=0xddb00, sdp_tab=0xe0b40, img_tab=0xde120, img_n=599, char=0xec9e0, song_tab=0xf6d30,
             bank=b'\x65\x66\x01\x00', row_tab=0xf9100, row_size=160, row_off=0x48),
    # 11: chart number at +0x48 and levels at +0x50 (one byte earlier); no SDP.DAT (previews cut from the
    # BGM); character records 0x98 bytes (words 38..43, the text pointers, missing)
    11: dict(sd_tab=0xbf3d0, sdp_tab=None, img_tab=0xbfd90, img_n=692, char=0xca270, song_tab=0xd4220,
             bank=b'\x65\x66\x01\x00', chart_off=0x48, lv_off=0x50, char_size=0x98,
             row_tab=0xd6a60, row_size=120, row_off=0x56),
}
BANK14 = b'\x77\x70\x02\x00'
PREVIEW_START, PREVIEW_SECONDS = 0.35, 15      # previews cut from the BGM: start (fraction), length
BGM_BYTES_PER_S = 44100 * 2 * 16 // 28         # stereo PS-ADPCM, 44.1 kHz


def cut_preview(bgm):
    """A preview (SDP file) from a BGM file: same header, PREVIEW_SECONDS of the data from PREVIEW_START,
    cut at 2 KB boundaries."""
    size = struct.unpack_from('<I', bgm, 12)[0]
    start = int(size * PREVIEW_START) // 0x800 * 0x800
    n = min(PREVIEW_SECONDS * BGM_BYTES_PER_S // 0x800 * 0x800, (size - start) // 0x800 * 0x800)
    head = bytearray(bgm[:0x800])
    struct.pack_into('<I', head, 12, n)
    return bytes(head) + bgm[0x800 + start:0x800 + start + n]


def ins_get(elf, v):
    return struct.unpack_from('<I', elf, fo(v))[0]


def ins_set_imm(elf, v, imm):
    w = ins_get(elf, v)
    struct.pack_into('<I', elf, fo(v), (w & 0xffff0000) | (imm & 0xffff))


def ins_target(elf, lui_va, use_va):
    return ((ins_get(elf, lui_va) & 0xffff) << 16) + struct.unpack('<h', struct.pack('<H', ins_get(elf, use_va) & 0xffff))[0]


def point(elf, lui_va, use_va, target):
    """Repoint a lui + (addiu / load / store) pair at target."""
    lo = target & 0xffff
    hi = ((target - (lo - 0x10000 if lo >= 0x8000 else lo)) >> 16) & 0xffff
    assert ins_get(elf, lui_va) >> 26 == 0x0f
    ins_set_imm(elf, lui_va, hi); ins_set_imm(elf, use_va, lo)


def move_refs(elf, refs, old_base, size, new_base):
    for lui_va, use_va in refs:
        old = ins_target(elf, lui_va, use_va)
        assert old_base - 0x10 <= old < old_base + size * (CHARS if size == CHAR_SIZE else 1), hex(old)
        point(elf, lui_va, use_va, new_base + (old - old_base))


def read_entry(raw):
    hs = struct.unpack_from('<I', raw, 0)[0]
    offs = [o for o in struct.unpack_from('<%dI' % (hs // 4), raw, 0) if o]
    return [dec(raw, o + 4)[0] for o in offs[:-1]]


def read_table(elf, off, end_value):
    t = []
    while True:
        v = struct.unpack_from('<I', elf, off + 4 * len(t))[0]
        t.append(v)
        if v == end_value:
            return t


class SpriteDef:
    """Sprite definition subfile: header, rects, then 0xFFFF / 0xFEFF blocks located by the last 16 bytes."""
    def __init__(self, d):
        self.d = bytearray(d)
        self.off_a, self.off_b = struct.unpack_from('<II', d, len(d) - 16)
        self.n = (self.off_a - 0x10) // 8

    def rect(self, i):
        return struct.unpack_from('<4H', self.d, 0x10 + i * 8)

    def append(self, r):
        at = self.off_a
        self.d[at:at] = struct.pack('<4H', *r)
        self.off_a += 8
        if self.off_b:                            # 0 = no second block (e.g. sheet 61)
            self.off_b += 8
        struct.pack_into('<II', self.d, len(self.d) - 16, self.off_a, self.off_b)
        struct.pack_into('<I', self.d, 0x0c, struct.unpack_from('<I', self.d, 0x0c)[0] + 8)
        self.n += 1
        return self.n - 1


def blit(dst_subs, dst_rect, src_subs, src_rect):
    sx, sy, sw, sh = src_rect
    dx, dy, dw, dh = dst_rect
    src = Page(src_subs[1 + sy // 512]); dst = Page(dst_subs[1 + dy // 512])
    sy %= 512; dy %= 512
    if sw > dw:                                   # centre-crop a wider source sprite
        sx += (sw - dw) // 2; sw = dw
    dst.blit(src, sx, sy, min(sw, dw), min(sh, dh), dx, dy)
    dst_subs[1 + dst_rect[1] // 512] = dst.bytes()


def set_file_lba(elf, old_lba, new_lba, sectors):
    for o in range(FILE_TAB, FILE_TAB_END, 0x10):
        if struct.unpack_from('<I', elf, o + 8)[0] == old_lba and 0x200000 < struct.unpack_from('<I', elf, o)[0] < 0x300000:
            struct.pack_into('<IIIIII', elf, o + 8, new_lba, 0, new_lba + sectors - 1, 0, sectors, 0)
            return
    raise KeyError('LBA %d not in the file table' % old_lba)


class P13:
    """Everything taken from pop'n 13 for one song."""
    _cache = {}

    def __init__(self, path, chart=None, index=None, ver=13):
        """One song of a source game (SOURCES[ver]), by SD chart file number (chart) or song table index (index)."""
        self.ver = ver
        cf = SOURCES[ver]
        if path not in P13._cache:
            iso = Iso(path)
            r = [x for p, x in iso.walk() if p.startswith('/SLPM')][0]
            P13._cache[path] = (iso, iso.read(r['lba'], r['size']))
        self.iso, self.elf = P13._cache[path]
        e = self.elf
        if index is not None:
            self.index = index
            self.rec = rec = cf['song_tab'] + index * SONG_REC
            chart = struct.unpack_from('<I', e, rec + cf.get('chart_off', 0x4c))[0]
        else:
            self.rec = rec = max(o for o in range(0x100000, len(e) - SONG_REC, 4)
                                 if struct.unpack_from('<I', e, o + 0x4c)[0] == chart
                                 and 0x200000 < struct.unpack_from('<I', e, o)[0] < 0x300000)
            self.index = (rec - cf['song_tab']) // SONG_REC
        self.chart = chart
        sd = self.iso.find('/SD.DAT')
        t = read_table(e, cf['sd_tab'], sd['size'] // 2048)

        def read_sd(i):
            return self.iso.read(sd['lba'] + t[i], (t[i + 1] - t[i]) * 2048)

        # Read per-slot (bank, bgm) from the source game's ROW table so songs with separate N/H/EX
        # arrangements (e.g. pop'n 11 J-テクノ2, pop'n 13 サーカス) keep their exact bank and BGM per chart.
        slot_pairs = {}
        if 'row_tab' in cf:
            ri = struct.unpack_from('<H', e, rec + cf['row_off'])[0]
            ro = cf['row_tab'] + ri * cf['row_size']
            if 0 <= ro and ro + cf['row_size'] <= len(e):
                for sl in range(min(6, cf['row_size'] // 20)):
                    bk_i, bgm_i = struct.unpack_from('<IH', e, ro + sl * 20 + 12)
                    if 0 < bk_i < len(t) - 1 and 0 < bgm_i < len(t) - 1:
                        slot_pairs[sl] = (bk_i, bgm_i)
        bk0, bgm0 = slot_pairs.get(0, (chart - 1, chart + 1))
        ch_raw = read_sd(chart)
        bk0_raw, bgm0_raw = read_sd(bk0), read_sd(bgm0)
        if bk0_raw[:4] != cf['bank'] or bgm0_raw[:4] != bytes.fromhex('01006408'):
            bk0, bgm0 = chart - 1, chart + 1
            bk0_raw, bgm0_raw = read_sd(bk0), read_sd(bgm0)
            slot_pairs = {}
        assert [bk0_raw[:4], ch_raw[:4], bgm0_raw[:4]] == [cf['bank'], bytes.fromhex('20000000'), bytes.fromhex('01006408')]
        if cf['bank'] != BANK14:
            bk0_raw = BANK14 + bk0_raw[4:]
        self.sd_files = [bk0_raw, ch_raw, bgm0_raw]
        sd_idx = {bk0: 0, bgm0: 2}
        self.slot_sd = {}
        for sl, (bk_i, bgm_i) in slot_pairs.items():
            if (bk_i, bgm_i) == (bk0, bgm0):
                continue
            if bk_i not in sd_idx:
                b_raw = read_sd(bk_i)
                if b_raw[:4] != cf['bank']:
                    continue
                sd_idx[bk_i] = len(self.sd_files)
                self.sd_files.append(BANK14 + b_raw[4:] if cf['bank'] != BANK14 else b_raw)
            if bgm_i not in sd_idx:
                g_raw = read_sd(bgm_i)
                if g_raw[:4] != bytes.fromhex('01006408'):
                    continue
                sd_idx[bgm_i] = len(self.sd_files)
                self.sd_files.append(g_raw)
            self.slot_sd[sl] = (sd_idx[bk_i], sd_idx[bgm_i])
        self.flags30, self.flags32 = struct.unpack_from('<HH', e, rec + 0x30)
        s = lambda v: e[v - 0x100000 + 0x80:e.index(b'\0', v - 0x100000 + 0x80)]
        self.genre = s(struct.unpack_from('<I', e, rec)[0]); self.comment = s(struct.unpack_from('<I', e, rec + 4)[0])
        lv = cf.get('lv_off', 0x51)
        self.levels = e[rec + lv:rec + lv + 6]
        self.img = self.iso.find('/IMAGE.DAT')
        self.itab = struct.unpack_from('<%dI' % (cf['img_n'] + 1), e, cf['img_tab'])
        if cf['sdp_tab'] is None:                     # pop'n 11 has no previews: cut from the song's own BGM
            from previewmix import mix_preview          # (imports this module)
            self.preview = mix_preview(*self.sd_files[:3])  # BGM + key sounds
        else:
            sdp = self.iso.find('/SDP.DAT')
            st = read_table(e, cf['sdp_tab'], sdp['size'] // 2048)
            n = struct.unpack_from('<I', e, rec + 0x48)[0]
            self.preview = self.iso.read(sdp['lba'] + st[n], (st[n + 1] - st[n]) * 2048)
        self.bg = struct.unpack_from('<H', e, rec + 0x2e)[0]
        self.char_ids = (e[rec + 0x20], e[rec + 0x21])
        cs = cf.get('char_size', CHAR_SIZE)               # shorter records: missing words are 0
        self.chars = [bytes(e[cf['char'] + c * cs:cf['char'] + (c + 1) * cs]) + bytes(CHAR_SIZE - cs) for c in self.char_ids]
        self.band = struct.unpack_from('<H', e, rec + 0x34)[0] if ver == 13 else 0   # crossover band

    def cstr(self, v):
        o = v - 0x100000 + 0x80
        return bytes(self.elf[o:self.elf.index(b'\0', o)])

    def raw(self, n):
        return self.iso.read(self.img['lba'] + self.itab[n], (self.itab[n + 1] - self.itab[n]) * 2048)

    def entry(self, n):
        return read_entry(self.raw(n))

    def sprite(self, off):
        idx = struct.unpack_from('<I', self.elf, self.rec + off)[0]
        sheet = struct.unpack_from('<H', self.elf, self.rec + off + 6)[0]
        subs = self.entry(sheet)
        return subs, SpriteDef(subs[0]).rect(idx)

    def char_entries(self):
        """pop'n 13 IMAGE entries used by the song's characters (main sheets, name labels, effects)."""
        out = []
        for c in self.chars:
            w = struct.unpack_from('<44I', c)
            for n in [w[CHAR_ENTRY_WORD]] + [w[k] >> 16 for k in CHAR_REF_WORDS if w[k] & 0xffff == 0 and w[k]]:
                if n not in out:
                    out.append(n)
        return out


def edit_icons(raw, p13, new_entries):
    """Copy the characters' 32x32 icons into free cells of pop'n 14 icon sheet #4. Returns the new sprite indices."""
    subs = read_entry(raw(SHEET_ICON)); sdef = SpriteDef(subs[0])
    rects = [sdef.rect(i) for i in range(sdef.n) if sdef.rect(i)[2] and sdef.rect(i)[0] != 0xffff]
    used = {(r[0], r[1]) for r in rects}
    page = Page(subs[1])
    free = [(x, y) for y in range(0, page.h, 32) for x in range(0, page.w, 32)
            if (x, y) not in used and page.region_uniform(x, y, 32, 32)]
    out = []
    for c in p13.chars:
        w = struct.unpack_from('<44I', c)
        idx, sheet = w[CHAR_ICON_WORDS[0]], w[CHAR_ICON_WORDS[1]] >> 16
        src = p13.entry(sheet)
        x, y = free.pop(0)
        r = (x, y, 32, 32)
        out.append(sdef.append(r))
        blit(subs, r, src, SpriteDef(src[0]).rect(idx))
    subs[0] = bytes(sdef.d)
    new_entries[SHEET_ICON] = subs
    print('icons: sheet #%d sprites %s' % (SHEET_ICON, out))
    return out


def edit_sheets(raw, rec, elf, p13, new_entries):
    # title: new sprite in the free right column of page 0
    subs = read_entry(raw(SHEET_TITLE)); sdef = SpriteDef(subs[0])
    tr = (360, 0, 152, 18)
    assert Page(subs[1]).region_uniform(*tr), 'title area not free'
    title_idx = sdef.append(tr); subs[0] = bytes(sdef.d)
    blit(subs, tr, *p13.sprite(0x10)); new_entries[SHEET_TITLE] = subs
    # artist / genre: overwrite the test dummy's own sprites
    artist_idx = struct.unpack_from('<I', elf, rec + 0x18)[0]
    genre_idx = struct.unpack_from('<H', elf, rec + 0x38)[0]
    for sheet, idx, off in ((SHEET_ARTIST, artist_idx, 0x18), (SHEET_GENRE, genre_idx, 0x38)):
        subs = read_entry(raw(sheet)); r = SpriteDef(subs[0]).rect(idx)
        blit(subs, r, *p13.sprite(off)); new_entries[sheet] = subs
    # banner: new sprite below the last one on the last page
    subs = read_entry(raw(SHEET_BANNER)); sdef = SpriteDef(subs[0])
    rects = [sdef.rect(i) for i in range(sdef.n) if sdef.rect(i)[2] and sdef.rect(i)[0] != 0xffff]
    y = max(r[1] + r[3] for r in rects)
    br = (0, y, 244, 58)
    assert y // 512 == (y + 57) // 512 and Page(subs[1 + y // 512]).region_uniform(0, y % 512, 244, 58), 'banner area not free'
    banner_idx = sdef.append(br); subs[0] = bytes(sdef.d)
    blit(subs, br, *p13.sprite(0x40)); new_entries[SHEET_BANNER] = subs
    print('sprites: title #%d, artist #%d, genre #%d, banner #%d' % (title_idx, artist_idx, genre_idx, banner_idx))
    return title_idx, banner_idx


def build_image(raw, new_entries, extra_raw):
    """IMAGE.DAT blob + sector table. Edited entries keep their original size (padded);
    extra_raw are appended as entries 673, 674, ..."""
    blob = bytearray(); tab = []
    for n in range(IMG_N):
        tab.append(len(blob) // 2048)
        if n in new_entries:
            orig_raw = raw(n); orig = read_entry(orig_raw); packed = raw_subs(orig_raw)
            keep = [packed[j] if j < len(orig) and new_entries[n][j] == orig[j] else None
                    for j in range(len(new_entries[n]))]                    # added subfiles are encoded
            e = build_entry(new_entries[n], keep)
            if len(e) > len(orig_raw):     # make room: re-encode unchanged subfiles too where that is shorter
                keep = [None if k is None else min(k, pack_sub(new_entries[n][j], opt=True), key=len) for j, k in enumerate(keep)]
                e = build_entry(new_entries[n], keep)
            # an entry that grows (e.g. a new texture page) shifts the later ones; the sector table is rebuilt
            blob += e + bytes(max(0, len(orig_raw) - len(e)))
        else:
            blob += raw(n)
    for r in extra_raw:
        tab.append(len(blob) // 2048); blob += r
    tab.append(len(blob) // 2048)
    return bytes(blob), tab


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('iso14'); ap.add_argument('iso13'); ap.add_argument('out')
    ap.add_argument('--chart13', type=int, default=32)
    a = ap.parse_args()

    p13 = P13(a.iso13, a.chart13)
    print('pop\'n 13 song: %s / levels %s' % (p13.genre.decode('cp932'), list(p13.levels)))

    i14 = Iso(a.iso14)
    elf_r = i14.find('/' + ELF_NAME)
    elf = bytearray(i14.read(elf_r['lba'], elf_r['size']))
    sd = i14.find('/SD.DAT'); img = i14.find('/IMAGE.DAT'); sdp = i14.find('/SDP.DAT')
    sd_secs = sd['size'] // 2048
    disc_secs = os.path.getsize(a.iso14) // 2048
    ext = bytearray(EXT_SIZE)

    # ---- SD.DAT: 3 files after its end; SD table shifted onto the SDP table's padding and grown
    tab = list(struct.unpack_from('<%dI' % SD_TAB_N, elf, SD_TAB_OFF))
    assert tab[-1] == sd_secs
    bank = len(tab) - 1
    for f in p13.sd_files:
        tab.append(tab[-1] + len(f) // 2048)
    elf[SD_TAB_OFF - 8:SD_TAB_OFF - 8 + len(tab) * 4] = struct.pack('<%dI' % len(tab), *tab)
    struct.pack_into('<I', elf, SD_DESC_PTR, va(SD_TAB_OFF - 8))
    ins_set_imm(elf, CODE_SD_ADDIU_VA, 0x9e80 - 8)
    chart, bgm = bank + 1, bank + 2

    # ---- SDP.DAT: moved to the end of the disc with the preview appended; table -> ext
    stab = list(struct.unpack_from('<%dI' % SDP_TAB_N, elf, SDP_TAB_OFF))
    assert stab[-1] == sdp['size'] // 2048
    preview_no = len(stab) - 1
    stab.append(stab[-1] + len(p13.preview) // 2048)
    struct.pack_into('<%dI' % len(stab), ext, EXT_SDP, *stab)
    struct.pack_into('<I', elf, SDP_DESC_PTR, EXT_VA + EXT_SDP)
    sdp_blob = i14.read(sdp['lba'], sdp['size']) + p13.preview

    # ---- IMAGE.DAT: edited sheets + appended background / character entries; table -> ext
    itab = struct.unpack_from('<%dI' % (IMG_N + 1), elf, IMG_TAB_OFF)
    raw = lambda n: i14.read(img['lba'] + itab[n], (itab[n + 1] - itab[n]) * 2048)
    rec = SONG_TAB + NEW_REC * SONG_REC
    new_entries = {}
    title_idx, banner_idx = edit_sheets(raw, rec, elf, p13, new_entries)
    icon_idx = edit_icons(raw, p13, new_entries)
    ported = [p13.bg] + p13.char_entries()         # background + character sheets / name labels: appended
    remap = {n: IMG_N + i for i, n in enumerate(ported)}
    print('pop\'n 13 IMAGE entries ported:', remap)
    image_blob, new_itab = build_image(raw, new_entries, [p13.raw(n) for n in ported])
    struct.pack_into('<%dI' % len(new_itab), ext, EXT_IMG, *new_itab)
    struct.pack_into('<I', elf, IMG_DESC_PTR, EXT_VA + EXT_IMG)

    # ---- characters: table -> ext (+2 records from pop'n 13, IMAGE refs remapped)
    ctab = bytearray(elf[fo(CHAR_VA):fo(CHAR_VA) + CHARS * CHAR_SIZE])
    new_chars = []
    str_pool = {}; str_at = [EXT_CSTR]                # character strings
    for ci, c in enumerate(p13.chars):
        w = list(struct.unpack_from('<44I', c))
        w[CHAR_ENTRY_WORD] = remap.get(w[CHAR_ENTRY_WORD], w[CHAR_ENTRY_WORD])
        for k in CHAR_REF_WORDS:
            if w[k] & 0xffff == 0 and w[k]:
                w[k] = remap.get(w[k] >> 16, w[k] >> 16) << 16
        w[CHAR_ICON_WORDS[0]], w[CHAR_ICON_WORDS[1]] = icon_idx[ci], SHEET_ICON << 16
        for k in CHAR_STR_WORDS:
            s = p13.cstr(w[k])
            if s not in str_pool:
                str_pool[s] = EXT_VA + str_at[0]
                ext[str_at[0]:str_at[0] + len(s)] = s; str_at[0] += len(s) + 1; str_at[0] += -str_at[0] % 4
            w[k] = str_pool[s]
        new_chars.append(len(ctab) // CHAR_SIZE)
        ctab += struct.pack('<44I', *w)
    ext[EXT_CHAR:EXT_CHAR + len(ctab)] = ctab
    assert EXT_CHAR + len(ctab) <= EXT_CSTR and str_at[0] <= EXT_SELWORK
    move_refs(elf, CHAR_REFS, CHAR_VA, CHAR_SIZE, EXT_VA + EXT_CHAR)
    for v in CHAR_BOUNDS:
        assert ins_get(elf, v) >> 26 == 0x0a and ins_get(elf, v) & 0xffff == CHARS, hex(v)   # slti ..., 0xcf
        ins_set_imm(elf, v, len(ctab) // CHAR_SIZE)

    # ---- CHARACTER SELECT grid -> ext, one new row holding the new characters (+ runtime buffer)
    grid = bytearray(elf[fo(GRID_VA):fo(GRID_VA) + GRID_ROWS * 16])
    grid += struct.pack('<8h', *(new_chars + [-1] * (8 - len(new_chars))))
    rows = len(grid) // 16
    assert EXT_CHAR + len(ctab) <= EXT_GRID and EXT_GRID + len(grid) <= EXT_CSTR
    ext[EXT_GRID:EXT_GRID + len(grid)] = grid
    point(elf, GRID_LUI, GRID_USE, EXT_VA + EXT_GRID)
    for v in GRID_BOUNDS:
        assert ins_get(elf, v) >> 26 == 0x0a and ins_get(elf, v) & 0xffff == GRID_ROWS, hex(v)
        ins_set_imm(elf, v, rows)
    stride = rows * 0xc
    nodes = EXT_VA + EXT_SELWORK; buf = nodes + 2 * stride + 0x10 & ~0xf; count = buf + rows * 0x20
    assert count + 2 <= EXT_VA + EXT_SIZE
    old_stride = GRID_ROWS * 0xc
    for lui_va, use_va in SEL_REFS:
        t = ins_target(elf, lui_va, use_va)
        if t < SEL_NODES + old_stride - 8:
            n = nodes + (t - SEL_NODES)
        elif t < SEL_BUF:
            n = nodes + stride + (t - SEL_NODES - old_stride)
        elif t < SEL_COUNT:
            n = buf + (t - SEL_BUF)
        else:
            assert t == SEL_COUNT; n = count
        point(elf, lui_va, use_va, n)
    for v in SEL_STRIDE:
        assert ins_get(elf, v) >> 26 == 0x09 and ins_get(elf, v) & 0xffff == old_stride, hex(v)
        ins_set_imm(elf, v, stride)
    assert ins_get(elf, SEL_STRIDE2) >> 26 == 0x29 and ins_get(elf, SEL_STRIDE2) & 0xffff == old_stride + 2
    ins_set_imm(elf, SEL_STRIDE2, stride + 2)

    # ---- per-SD-song rows -> ext (+1 row), strings
    ext[EXT_ROWS:EXT_ROWS + ROWS * ROW_SIZE] = elf[fo(ROW_VA):fo(ROW_VA) + ROWS * ROW_SIZE]
    info = chart_info(p13.sd_files[1])
    for s, v in enumerate(info[:5] + [info[4], None, None]):
        if v:
            struct.pack_into('<HHHHHHIHH', ext, EXT_ROWS + ROWS * ROW_SIZE + s * 20, v[0], v[1], v[2], v[3], v[4], v[5], bank, bgm, 0)
    move_refs(elf, ROW_REFS, ROW_VA, ROW_SIZE, EXT_VA + EXT_ROWS)
    o = EXT_STR
    genre_va = EXT_VA + o; ext[o:o + len(p13.genre)] = p13.genre; o += len(p13.genre) + 1; o += -o % 4
    comment_va = EXT_VA + o; ext[o:o + len(p13.comment)] = p13.comment; o += len(p13.comment) + 1
    assert o <= EXT_IMG
    point(elf, HEAP_LUI_VA, HEAP_ADDIU_VA, EXT_VA + EXT_SIZE)
    assert struct.unpack_from("<I", elf, fo(SBRK_PTR_VA))[0] == BSS_END
    struct.pack_into("<I", elf, fo(SBRK_PTR_VA), EXT_VA + EXT_SIZE)   # malloc must not start inside ext

    # ---- song record #112
    struct.pack_into('<II', elf, rec, genre_va, comment_va)
    struct.pack_into('<I', elf, rec + 0x10, title_idx)
    struct.pack_into('<H', elf, rec + 0x40, banner_idx)
    elf[rec + 0x20], elf[rec + 0x21] = new_chars
    struct.pack_into('<H', elf, rec + 0x2e, remap[p13.bg])
    struct.pack_into('<HHH', elf, rec + 0x30, 0x0008, 0x00d0 if p13.levels[3] else 0x00c0, 13)
    struct.pack_into('<II', elf, rec + 0x48, preview_no, chart)
    elf[rec + 0x50] = ROWS
    elf[rec + 0x51:rec + 0x57] = p13.levels; elf[rec + 0x57] = 0
    print('record #%d: chart %d, preview %d, bg %d, chara %s' % (NEW_REC, chart, preview_no, remap[p13.bg], new_chars))

    # ---- ELF: second PT_LOAD = ext segment
    ph2 = struct.unpack_from('<I', elf, 0x1c)[0] + 32
    assert struct.unpack_from('<I', elf, ph2 + 8)[0] == BSS_END and struct.unpack_from('<I', elf, ph2 + 16)[0] == 0
    elf += bytes(-len(elf) % 16)
    seg_off = len(elf); elf += ext
    struct.pack_into('<8I', elf, ph2, 1, seg_off, EXT_VA, EXT_VA, EXT_SIZE, EXT_SIZE, 6, 16)

    # ---- disc layout: ELF, IMAGE.DAT, SDP.DAT appended after the original end
    secs = lambda b: (len(b) + 2047) // 2048
    elf_lba = disc_secs
    img_lba = elf_lba + secs(elf)
    sdp_lba = img_lba + secs(image_blob)
    set_file_lba(elf, sd['lba'], sd['lba'], sd_secs + sum(secs(x) for x in p13.sd_files))
    set_file_lba(elf, img['lba'], img_lba, secs(image_blob))
    set_file_lba(elf, sdp['lba'], sdp_lba, secs(sdp_blob))

    if not os.path.exists(a.out):
        print('copying image ...')
        shutil.copyfile(a.iso14, a.out)
    with open(a.out, 'r+b') as f:
        lba = sd['lba'] + sd_secs
        assert lba + sum(secs(x) for x in p13.sd_files) <= disc_secs - 1
        for x in p13.sd_files:
            f.seek(lba * 2048); f.write(x); lba += secs(x)
        r = find_dirrec(f, i14, 'SD.DAT'); size = (sd_secs + sum(secs(x) for x in p13.sd_files)) * 2048
        f.seek(r + 10); f.write(struct.pack('<I', size) + struct.pack('>I', size))
        end = disc_secs
        for name, blob in ((ELF_NAME, bytes(elf)), ('IMAGE.DAT', image_blob), ('SDP.DAT', sdp_blob)):
            f.seek(end * 2048); f.write(blob + bytes(-len(blob) % 2048))
            r = find_dirrec(f, i14, name)
            f.seek(r + 2); f.write(struct.pack('<I', end) + struct.pack('>I', end) + struct.pack('<I', len(blob)) + struct.pack('>I', len(blob)))
            print('%s -> LBA %d (%d bytes)' % (name, end, len(blob)))
            end += secs(blob)
        f.truncate(end * 2048)
        f.seek(16 * 2048 + 80); f.write(struct.pack('<I', end) + struct.pack('>I', end))
    print('written', a.out, 'sectors', end)


if __name__ == '__main__':
    main()
