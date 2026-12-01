"""Per-song sprites (title / artist / genre / banner) of imported songs, streamed from disc into cache cells.

pop'n 14 keeps the song sprite sheets in memory (IMAGE.DAT 68 title, 71 artist, 5 genre, 3 banner: 16
pages of the 32 texture page buffers at 0xfc2000).  Hundreds of new songs do not fit there, so:

  * each sheet gets a few "cells" in an unused, 16-aligned area of one of its pages (CELLS below) plus a
    zero-size "blank" sprite; the cell page's palette gets some generic colours for the imported sprites;
  * every imported song has one small IMAGE.DAT entry per kind: u16 w, u16 h (padded to 16 bytes), then
    the cell's pixels already in the page's swizzled (PSMT8) byte order, line by line;
  * its song record refers to sprite 0x8000 | song (sheet unchanged);
  * the 15 sprite functions that take a sprite reference in a0 (SPRITE_FUNCS) first pass references with
    bit 15 set to `lookup`, which returns the cell holding that song's sprite, or the blank sprite and
    starts reading the entry (one read at a time, through the game's loader 0x135510);  a finished read is
    copied into the cell (page buffer in memory; the game uploads the pages every frame), and the cell's
    rect gets the sprite's size;
  * after the sheet loader 0x13c0e0 (re)loads one of the sheets, that sheet's cells are emptied.
Cells are reused least-recently-looked-up first.
Kinds in `mem_kinds` (128 MB mode: the list names) also keep all their entries in the ext segment: a miss
fills the cell at once from memory (`fill`, shared with the disc path) instead of starting a disc read, so a
category change shows every list name immediately.
"""
import struct
import numpy as np
from PIL import Image
from tex import Page, csm, swizzle8
from mips import Asm, j_word

# (key, record offset, sheet, page (1-based), area x0 y0 x1 y1 (page coords), cell w, cell h, max cells)
CELLS = [('title', 0x10, 68, 1, (368, 0, 512, 512), 144, 32, 16),
         ('artist', 0x18, 71, 4, (0, 272, 512, 512), 208, 32, 16),
         ('genre', 0x38, 5, 2, (0, 368, 512, 512), 112, 32, 16),
         ('banner', 0x40, 3, 8, (0, 416, 512, 512), 256, 64, 16)]
# character icons: bottom of icon sheet 4 (its free cells cannot hold every new character)
ICON_CELLS = ('icon', None, 4, 1, (0, 448, 512, 512), 32, 32, 32)
GENERIC_COLORS = {'title': 48, 'artist': 64, 'genre': 64, 'banner': 64}
MARK = 0x8000

# sprite functions (ref in a0) and their first two instructions (moved into the trampolines)
SPRITE_FUNCS = [0x13a430, 0x13a490, 0x13a980, 0x13aa20, 0x13aac0, 0x13abd0, 0x13ac60, 0x13acf0, 0x13ad70,
                0x13af00, 0x13b030, 0x13b120, 0x13b210, 0x13b740, 0x13b900]
LOADER_REQ, LOADER_BUSY, LOADER_BUF, LOADER_FREE, LOADER_DESC = 0x135510, 0x135420, 0x1353d0, 0x135450, 0x21b568
MEMCPY = 0x124620
YIELD = 0x1430b0                                                 # wait loops of the game's loader use it
# kinds drawn once into a screen (play screen title, character icons): lookup waits for the read
SYNC_KINDS = ('title', 'icon')
SLOTMAP, SLOTS, SLOT_SIZE = 0xfc1bb0, 0x1a4e800, 36            # IMAGE entry -> slot; slot: rects, .., tex @+0x10
PAGEBUF, PAGE_SIZE = 0xfc2000, 0x40410                           # texture page buffers (header, palette, pixels)
LOADED_HOOK, LOADED_NEXT = 0x13c398, 0x142aa0                    # 0x13c0e0: `jal 0x142aa0; addiu a0, zero, 1`
MAXC = 32                                                        # cells per kind
# kind table (KSIZE bytes): +0 sheet, +2 cells, +4 entry of item 0, +8 bytes per line, +a bands, +c page,
# +e first cell sprite, +10 blank sprite, +12 wait for reads (1), +14 / +16 full width / height (0 = none); +20 x[32], +60 y[32],
# +a0 tag[32] (item + 1), +e0 state[32], +100 stamp[32], +180 / +1c0 width / height of the image in each cell[32]
# (1 reading, 2 ready), +100 stamp[32]
KSIZE = 0x200
K_X, K_Y, K_TAG, K_STATE, K_STAMP, K_W, K_H = 0x20, 0x60, 0xa0, 0xe0, 0x100, 0x180, 0x1c0
K_MEM = 0x18                                  # u32 entries in memory (0 = read from disc), u32 entry size
# Song titles are 180x18 in pop'n 14 (sheet 68) and some screens draw them from a fixed corner without
# asking the size: the cells hold 144 wide (titles scaled to 144x14), so these functions get
# x += (180 - w) / 2 and y += (18 - h) / 2.
FULL_SIZE = {'title': (180, 18)}
X_FUNCS = (0x13abd0, 0x13ac60, 0x13acf0)                         # a1 = x, a2 = y


def _cells(area, cw, ch, nmax):
    x0, y0, x1, y1 = area
    out = []
    for y in range(y0, y1 - ch + 1, ch):
        for x in range(x0, x1 - cw + 1, cw):
            out.append((x, y))
    return out[:nmax]


def _rgba(subs, rect):
    x, y, w, h = rect
    page = Page(subs[1 + y // 512])
    y %= 512
    im = Image.new('RGBA', (w, h))
    px = im.load()
    for yy in range(h):
        for xx in range(w):
            r, g, b, a = page.rgba(x + xx, y + yy)
            px[xx, yy] = (r, g, b, min(255, a * 2))
    return im


def _swizzled_cell(lin, cw, ch):
    """Cell pixels (linear, cw x ch) -> bytes in copy order: for each 16-row band, 8 lines of 2*cw bytes."""
    full = bytearray(512 * ch)
    for y in range(ch):
        full[y * 512:y * 512 + cw] = lin[y * cw:(y + 1) * cw]
    sw = swizzle8(full, 512, ch)
    out = bytearray()
    for band in range(ch // 16):
        for line in range(8):
            o = band * 16 * 512 + line * 1024
            out += sw[o:o + 2 * cw]
    assert len(out) == cw * ch
    return bytes(out)


def _check_swizzle_layout():
    """The copy order above covers exactly the cell's pixels (16-aligned cells)."""
    cw, ch = 32, 32
    lin = bytes(range(256)) * 4
    full = bytearray(512 * ch)
    for y in range(ch):
        full[y * 512:y * 512 + cw] = lin[y * cw:(y + 1) * cw]
    assert sorted(_swizzled_cell(lin, cw, ch)) == sorted(lin), 'swizzle layout'


def _old_genre(im):
    """Genre text colour of an old song.  The music select list recolours the genre images by their text colour
    (pop'n 14: yellow = new song -> blue, white = old song -> black); the text becomes white, keeping its
    brightness (anti-aliasing)."""
    import numpy as np
    a = np.asarray(im.convert('RGBA')).copy()
    v = a[..., :3].max(axis=2)
    a[..., 0] = a[..., 1] = a[..., 2] = v
    return Image.fromarray(a, 'RGBA')


ARTIST_H = 30


def _pad_height(im, h):
    """im centred vertically on a transparent canvas h high (no change when it is h or taller)."""
    if im.height >= h:
        return im
    out = Image.new('RGBA', (im.width, h), (0, 0, 0, 0))
    out.paste(im.convert('RGBA'), (0, (h - im.height) // 2))
    return out


def _source(subs, rect, cw, ch, im=None):
    im = _rgba(subs, rect) if im is None else im
    if im.width > cw or im.height > ch:                   # scaled down to the cell when larger
        sc = min(cw / im.width, ch / im.height)
        im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.LANCZOS)
    return im


def build_kind(raw, read_entry, SpriteDef, new_entries, add_entry, free_slots, spec, ims, ncolors):
    """Cells for one sheet + one entry per image (consecutive entry numbers).  Returns the kind info."""
    key, off, sheet, page_no, area, cw, ch, nmax = spec
    subs = new_entries.get(sheet) or read_entry(raw(sheet))
    sdef = SpriteDef(subs[0])
    page = Page(subs[page_no])
    x0, y0, x1, y1 = area
    bg = page.px[y0 * page.w + x0]
    assert all(page.px[y * page.w + x] == bg for y in range(y0, y1) for x in range(x0, x1)),         'sheet %d page %d: cell area not free' % (sheet, page_no)
    cells = _cells(area, cw, ch, min(nmax, MAXC))
    # generic colours for this page
    slots, clear, worst = free_slots(page, ncolors)
    if key == 'banner':
        # every banner counts the same: its own 16 main colours, each as many pixels as it covers there
        # (one strip of all pictures let the common colours win; a few banners' orange was lost)
        swatches = []
        for im in ims:
            qi = im.convert('RGB').quantize(16, method=Image.Quantize.MEDIANCUT)
            cnt = np.bincount(np.asarray(qi).reshape(-1), minlength=16)
            pal16 = qi.getpalette()[:48]
            for c in range(16):
                if cnt[c]:
                    swatches += [tuple(pal16[3 * c:3 * c + 3])] * max(1, int(64 * cnt[c] / cnt.sum()))
        strip = Image.new('RGB', (len(swatches), 1))
        strip.putdata(swatches)
    else:
        strip = Image.new('RGB', (sum(im.width for im in ims), ch))
        xx = 0
        for im in ims:
            strip.paste(im.convert('RGB'), (xx, 0)); xx += im.width
    q = strip.quantize(ncolors, method=Image.Quantize.MEDIANCUT)
    qpal = (q.getpalette() + [0] * (3 * ncolors))[:3 * ncolors]      # 曲が少ないと色数が ncolors に満たない
    rawpal = bytearray(page.raw_pal)
    for k, slot in enumerate(slots):
        c = tuple(qpal[3 * k:3 * k + 3]) + (0x80,)
        page.pal[slot] = c
        rawpal[csm(slot) * 4:csm(slot) * 4 + 4] = bytes(c)
    page.raw_pal = bytes(rawpal)
    if clear is None:
        clear = next(i for i in range(256) if page.pal[i][3] == 0)
    opaque = [i for i in range(256) if page.pal[i][3] == 0x80]
    cand = np.array([page.pal[i][:3] for i in opaque], dtype=np.int32)
    subs[page_no] = page.bytes()
    # cell sprites + blank (rects are set at run time; zero size until filled)
    id0 = None
    for x, y in cells:
        i = sdef.append((x, (page_no - 1) * 512 + y, 0, 0))
        id0 = i if id0 is None else id0
    blank = sdef.append((x0, (page_no - 1) * 512 + y0, 0, 0))
    subs[0] = bytes(sdef.d)
    new_entries[sheet] = subs
    base = None
    blob = bytearray()                               # the entries again, for kinds kept in memory
    if key == 'banner':                               # pictures: error diffusion against the shared palette
        palimg = Image.new('P', (1, 1))               # (nearest colour alone turned e.g. orange into pale
        flat = [int(v) for c in cand for v in c]      # yellow when the palette has no orange)
        palimg.putpalette(flat + flat[:3] * (256 - len(cand)))
    for k, im in enumerate(ims):
        a = np.asarray(im, dtype=np.int32)
        if key == 'banner':
            q = im.convert('RGB').quantize(palette=palimg, dither=Image.Dither.FLOYDSTEINBERG)
            qi = np.asarray(q).reshape(-1)
            idx = np.array(opaque, dtype=np.uint8)[np.where(qi < len(opaque), qi, 0)]   # padding = colour 0
        else:
            rgb = a[:, :, :3].reshape(-1, 1, 3)
            d = ((rgb - cand[None, :, :]) ** 2).sum(axis=2)
            idx = np.array(opaque, dtype=np.uint8)[d.argmin(axis=1)]
        idx[a[:, :, 3].reshape(-1) < 0x80] = clear
        lin = bytearray([clear]) * (cw * ch)
        for yy in range(im.height):
            lin[yy * cw:yy * cw + im.width] = bytes(idx[yy * im.width:(yy + 1) * im.width])
        ent = struct.pack('<HH', im.width, im.height) + bytes(12) + _swizzled_cell(lin, cw, ch)
        e = add_entry(ent)
        blob += ent
        base = e if base is None else base
        assert e == base + k
    print('sprite cache %-6s sheet %3d page %d: %d cells %dx%d, ids %d.., blank %d, entries %d.., '
          'palette merge <= %d' % (key, sheet, page_no, len(cells), cw, ch, id0, blank, base, worst ** 0.5))
    return dict(key=key, off=off, sheet=sheet, page=page_no - 1, cells=cells, cw=cw, ch=ch,
                id0=id0, blank=blank, base=base, blob=bytes(blob), entsize=16 + cw * ch)


def build(raw, read_entry, SpriteDef, songs, new_entries, add_entry, free_slots, genre_images=None):
    """Song sprites: cells + entries.  Returns (per song: {key: sprite ref idx}, kind infos).
    songs: objects with .sprite(off) -> (subs, rect) from their own game.  add_entry(bytes) -> entry number."""
    _check_swizzle_layout()
    kinds = []
    for spec in CELLS:
        key, off, cw, ch = spec[0], spec[1], spec[5], spec[6]
        if key == 'genre' and genre_images is not None:   # list names redrawn in pop'n 14's lettering
            ims = [_source(None, None, cw, ch, im) for im in genre_images]
        else:                                         # .image: sources whose sprites need restyling (pop'n 10)
            ims = [_source(None, None, cw, ch, s.image(off)) if hasattr(s, 'image') else
                   _source(*s.sprite(off), cw, ch) for s in songs]
        if key == 'genre':                            # imported songs are old songs in pop'n 14
            ims = [_old_genre(im) for im in ims]
        if key == 'artist':                           # pop'n 14's artist sprites are 30 high and drawn from
            ims = [_pad_height(im, ARTIST_H) for im in ims]   # their top: lower ones (8-5) sat too high
        kinds.append(build_kind(raw, read_entry, SpriteDef, new_entries, add_entry, free_slots, spec, ims,
                                GENERIC_COLORS[key]))
    refs = [{k['key']: MARK | i for k in kinds} for i in range(len(songs))]
    return refs, kinds


def build_icons(raw, read_entry, SpriteDef, sources, new_entries, add_entry, free_slots):
    """Character icons (32x32, sheet 4): sources = [(subs, rect) or PIL.Image] -> (sprite ref idx per icon, kind info)."""
    ims = [_source(None, None, 32, 32, x) if isinstance(x, Image.Image) else _source(x[0], x[1], 32, 32) for x in sources]
    kind = build_kind(raw, read_entry, SpriteDef, new_entries, add_entry, free_slots, ICON_CELLS, ims, 64)
    return [MARK | i for i in range(len(ims))], kind


def patch_runtime(elf, ext, kinds, ins_get, fo, slotmap=SLOTMAP, mem_kinds=()):
    """Write the cache tables, lookup / poll code, trampolines and the sheet-load hook."""
    ktab = ext.alloc(KSIZE * len(kinds), 16)
    for k, kd in enumerate(kinds):
        b = bytearray(KSIZE)
        struct.pack_into('<HHIHHHHHHHH', b, 0, kd['sheet'], len(kd['cells']), kd['base'], 2 * kd['cw'], kd['ch'] // 16,
                         kd['page'], kd['id0'], kd['blank'], kd['key'] in SYNC_KINDS, *FULL_SIZE.get(kd['key'], (0, 0)))
        if kd['key'] in mem_kinds:                    # entries in memory (K_MEM: address, entry size)
            o = ext.put(kd['blob'], 16)
            struct.pack_into('<II', b, K_MEM, ext.va(o), kd['entsize'])
            print('sprite cache %-6s: %d entries in memory (%d KB)' % (kd['key'], len(kd['blob']) // kd['entsize'],
                                                                   len(kd['blob']) // 1024))
        for c, (x, y) in enumerate(kd['cells']):
            struct.pack_into('<H', b, K_X + 2 * c, x)
            struct.pack_into('<H', b, K_Y + 2 * c, y)
        ext.b[ktab + k * KSIZE:ktab + (k + 1) * KSIZE] = b
    G = ext.alloc(0x40, 16)
    code_o = ext.alloc(0x1000, 16)
    KT, GV = ext.va(ktab), ext.va(G)
    a = Asm(ext.va(code_o))
    regs_args = ['a1', 'a2', 'a3', 't0', 't1', 't2', 't3']

    # ---- lookup: a0 = ref (bit 15 set) -> a0 = ref of the cell / blank sprite
    # (t9 / t8 out = x / y shift for X_FUNCS)
    a.label('lookup')
    a.op('addu', 't9', 'zero', 'zero')
    a.op('addu', 't8', 'zero', 'zero')
    a.op('addiu', 'sp', 'sp', -0x100)
    for k, rg in enumerate(regs_args + ['s0', 's1', 's2', 's3', 's4', 'ra']):
        a.op('sq', rg, 16 * k, 'sp')
    a.move('s0', 'a0')
    a.op('andi', 's1', 'a0', 0x7fff)                      # song
    a.op('dsrl32', 'v0', 'a0', 16)
    a.op('andi', 'v0', 'v0', 0xffff)                      # sheet
    a.li('s2', KT)
    a.op('addiu', 't4', 'zero', len(kinds))
    a.label('lk_find')
    a.op('lhu', 'v1', 0, 's2')
    a.op('beq', 'v1', 'v0', 'lk_found'); a.nop()
    a.op('addiu', 't4', 't4', -1)
    a.op('bgtz', 't4', 'lk_find')
    a.op('addiu', 's2', 's2', KSIZE)
    a.op('beq', 'zero', 'zero', 'lk_out'); a.nop()
    a.label('lk_found')
    a.li('s3', GV)
    a.op('lw', 'v0', 0, 's3'); a.op('addiu', 'v0', 'v0', 1); a.op('sw', 'v0', 0, 's3')     # counter
    a.op('jal', 'poll'); a.nop()
    a.op('lhu', 't5', 2, 's2')                            # cells
    a.op('addiu', 't6', 's1', 1)                          # tag
    a.op('addu', 't7', 'zero', 'zero')
    a.label('lk_search')
    a.op('sll', 't8', 't7', 1); a.op('addu', 't8', 't8', 's2')
    a.op('lhu', 'v1', K_TAG, 't8')
    a.op('beq', 'v1', 't6', 'lk_hit'); a.nop()
    a.op('addiu', 't7', 't7', 1)
    a.op('bne', 't7', 't5', 'lk_search'); a.nop()
    # miss: start a read unless one is running (sync kinds wait for the running one first)
    a.op('lhu', 'at', 0x12, 's2')
    a.op('beq', 'at', 'zero', 'lk_req'); a.nop()
    a.label('lk_wait1')
    a.op('lw', 'v1', 4, 's3')
    a.op('beq', 'v1', 'zero', 'lk_req'); a.nop()
    a.op('jal', YIELD); a.nop()
    a.op('jal', 'poll'); a.nop()
    a.op('beq', 'zero', 'zero', 'lk_wait1'); a.nop()
    def victim(sfx):                                  # s4 = least recently used cell not being read
        a.op('addiu', 's4', 'zero', -1)
        a.li('v0', 0x7fffffff)
        a.op('addu', 't7', 'zero', 'zero')
        a.label('lk_vic' + sfx)
        a.op('addu', 't8', 's2', 't7'); a.op('lbu', 'v1', K_STATE, 't8')
        a.op('addiu', 'at', 'zero', 1)
        a.op('beq', 'v1', 'at', 'lk_vnext' + sfx); a.nop()
        a.op('sll', 't8', 't7', 2); a.op('addu', 't8', 't8', 's2'); a.op('lw', 'v1', K_STAMP, 't8')
        a.op('slt', 'at', 'v1', 'v0')
        a.op('beq', 'at', 'zero', 'lk_vnext' + sfx); a.nop()
        a.move('v0', 'v1'); a.move('s4', 't7')
        a.label('lk_vnext' + sfx)
        a.op('addiu', 't7', 't7', 1)
        a.op('bne', 't7', 't5', 'lk_vic' + sfx); a.nop()
        a.op('bltz', 's4', 'lk_blank'); a.nop()

    a.label('lk_req')
    # kinds kept in memory: fill a cell at once from its entry in memory (no disc read)
    a.op('lw', 'v1', K_MEM, 's2')
    a.op('beq', 'v1', 'zero', 'lk_disc'); a.nop()
    victim('m')
    a.op('sll', 't8', 's4', 1); a.op('addu', 't8', 't8', 's2')
    a.op('addiu', 'v1', 's1', 1); a.op('sh', 'v1', K_TAG, 't8')
    a.op('sll', 't8', 's4', 2); a.op('addu', 't8', 't8', 's2')
    a.op('lw', 'v1', 0, 's3'); a.op('sw', 'v1', K_STAMP, 't8')
    a.op('lw', 'v1', K_MEM + 4, 's2'); a.op('mult', 'v1', 's1'); a.op('mflo', 'v1')
    a.op('lw', 'a2', K_MEM, 's2'); a.op('addu', 'a2', 'a2', 'v1')
    a.move('a0', 's2'); a.move('a1', 's4')
    a.op('jal', 'fill'); a.nop()
    a.op('addu', 't8', 's2', 's4'); a.op('lbu', 'v1', K_STATE, 't8')
    a.op('addiu', 'at', 'zero', 2)
    a.op('bne', 'v1', 'at', 'lk_blank'); a.nop()
    a.op('beq', 'zero', 'zero', 'lk_cell')
    a.move('t7', 's4')
    a.label('lk_disc')
    a.op('lw', 'v1', 4, 's3')
    a.op('bne', 'v1', 'zero', 'lk_blank'); a.nop()
    victim('d')
    a.op('addiu', 'a0', 's3', 0x20)
    a.li('a1', LOADER_DESC)
    a.op('lw', 'a2', 4, 's2'); a.op('addu', 'a2', 'a2', 's1')
    a.op('jal', LOADER_REQ)
    a.op('addu', 'a3', 'zero', 'zero')
    a.op('bne', 'v0', 'zero', 'lk_blank'); a.nop()
    a.op('sll', 't8', 's4', 1); a.op('addu', 't8', 't8', 's2')
    a.op('addiu', 'v1', 's1', 1); a.op('sh', 'v1', K_TAG, 't8')
    a.op('addu', 't8', 's2', 's4'); a.op('addiu', 'v1', 'zero', 1); a.op('sb', 'v1', K_STATE, 't8')
    a.op('sll', 't8', 's4', 2); a.op('addu', 't8', 't8', 's2')
    a.op('lw', 'v1', 0, 's3'); a.op('sw', 'v1', K_STAMP, 't8')
    a.op('addiu', 'v1', 'zero', 1); a.op('sw', 'v1', 4, 's3')
    a.op('sw', 's2', 8, 's3'); a.op('sw', 's4', 0xc, 's3'); a.op('sw', 's1', 0x10, 's3')
    # sync kinds (drawn once, e.g. the title on the play screen): wait until the cell is filled
    a.label('lk_sync')
    a.op('lhu', 'at', 0x12, 's2')
    a.op('beq', 'at', 'zero', 'lk_blank'); a.nop()
    a.label('lk_wait2')
    a.op('jal', YIELD); a.nop()
    a.op('jal', 'poll'); a.nop()
    a.op('addu', 't8', 's2', 's4'); a.op('lbu', 'v1', K_STATE, 't8')
    a.op('addiu', 'at', 'zero', 2)
    a.op('beq', 'v1', 'at', 'lk_ready'); a.nop()
    a.op('lw', 'v1', 4, 's3')
    a.op('bne', 'v1', 'zero', 'lk_wait2'); a.nop()
    a.op('beq', 'zero', 'zero', 'lk_blank'); a.nop()      # read finished without filling (dropped)
    a.label('lk_ready')
    a.op('beq', 'zero', 'zero', 'lk_cell')
    a.move('t7', 's4')
    a.label('lk_hit')                                     # t7 = cell
    a.op('sll', 't8', 't7', 2); a.op('addu', 't8', 't8', 's2')
    a.op('lw', 'v1', 0, 's3'); a.op('sw', 'v1', K_STAMP, 't8')
    a.op('addu', 't8', 's2', 't7'); a.op('lbu', 'v1', K_STATE, 't8')
    a.op('addiu', 'at', 'zero', 1)
    a.op('bne', 'v1', 'at', 'lk_hit2'); a.nop()
    a.op('beq', 'zero', 'zero', 'lk_sync')                # still reading
    a.move('s4', 't7')
    a.label('lk_hit2')
    a.op('addiu', 'at', 'zero', 2)
    a.op('bne', 'v1', 'at', 'lk_blank'); a.nop()
    a.label('lk_cell')                                    # t7 = filled cell
    a.op('lhu', 'v1', 0xe, 's2')
    a.op('addu', 'v1', 'v1', 't7')
    a.op('lhu', 'at', 0x14, 's2')                         # full width
    a.op('addu', 't9', 'zero', 'zero')                    # (poll uses t8 / t9)
    a.op('beq', 'at', 'zero', 'lk_setid')
    a.op('addu', 't8', 'zero', 'zero')
    a.op('sll', 't8', 't7', 1); a.op('addu', 't8', 't8', 's2')
    a.op('lhu', 't9', K_W, 't8')
    a.op('subu', 't9', 'at', 't9')
    a.op('sra', 't9', 't9', 1)
    a.op('lhu', 'at', 0x16, 's2')                         # full height
    a.op('lhu', 't8', K_H, 't8')
    a.op('subu', 't8', 'at', 't8')
    a.op('beq', 'zero', 'zero', 'lk_setid')
    a.op('sra', 't8', 't8', 1)
    a.label('lk_blank')
    a.op('lhu', 'v1', 0x10, 's2')
    a.op('addu', 't9', 'zero', 'zero')
    a.op('addu', 't8', 'zero', 'zero')
    a.label('lk_setid')
    a.op('andi', 'v0', 's0', 0xffff)
    a.op('dsubu', 's0', 's0', 'v0')
    a.op('daddu', 's0', 's0', 'v1')
    a.label('lk_out')
    a.move('a0', 's0')
    for k, rg in enumerate(regs_args + ['s0', 's1', 's2', 's3', 's4', 'ra']):
        a.op('lq', rg, 16 * k, 'sp')
    a.op('jr', 'ra')
    a.op('addiu', 'sp', 'sp', 0x100)

    # ---- poll: finish a running read (copy into its cell)
    a.label('poll')
    a.op('addiu', 'sp', 'sp', -0xa0)
    saved = ['s0', 's1', 's2', 's3', 's4', 's5', 's6', 's7', 'ra']
    for k, rg in enumerate(saved):
        a.op('sq', rg, 16 * k, 'sp')
    a.li('s3', GV)
    a.op('lw', 'v0', 4, 's3')
    a.op('beq', 'v0', 'zero', 'pl_ret'); a.nop()
    a.op('jal', LOADER_BUSY)
    a.op('addiu', 'a0', 's3', 0x20)
    a.op('bne', 'v0', 'zero', 'pl_ret'); a.nop()
    a.op('jal', LOADER_BUF)
    a.op('addiu', 'a0', 's3', 0x20)
    a.move('s0', 'v0')                                    # buffer
    a.op('lw', 's1', 8, 's3'); a.op('lw', 's2', 0xc, 's3')
    a.op('sll', 't8', 's2', 1); a.op('addu', 't8', 't8', 's1')
    a.op('lhu', 'v1', K_TAG, 't8')
    a.op('lw', 'v0', 0x10, 's3'); a.op('addiu', 'v0', 'v0', 1)
    a.op('bne', 'v1', 'v0', 'pl_free'); a.nop()           # cell was emptied meanwhile
    a.move('a0', 's1'); a.move('a1', 's2'); a.move('a2', 's0')
    a.op('jal', 'fill'); a.nop()
    a.label('pl_free')
    a.op('jal', LOADER_FREE)
    a.op('addiu', 'a0', 's3', 0x20)
    a.op('sw', 'zero', 4, 's3')
    a.label('pl_ret')
    for k, rg in enumerate(saved):
        a.op('lq', rg, 16 * k, 'sp')
    a.op('jr', 'ra')
    a.op('addiu', 'sp', 'sp', 0xa0)

    # ---- fill: a0 = kind record, a1 = cell, a2 = entry (u16 w, u16 h, 12 bytes, swizzled pixels): copy the
    # pixels to the cell's place in the sheet's page buffer and set the cell sprite's rect (state 2), or empty
    # the cell when the sheet is not loaded
    a.label('fill')
    a.op('addiu', 'sp', 'sp', -0xa0)
    for k, rg in enumerate(saved):
        a.op('sq', rg, 16 * k, 'sp')
    a.move('s1', 'a0'); a.move('s2', 'a1'); a.move('s0', 'a2')
    a.op('lhu', 'v0', 0, 's1')                            # sheet -> slot
    a.li('v1', slotmap); a.op('addu', 'v1', 'v1', 'v0'); a.op('lbu', 'v0', 0, 'v1')
    a.op('addiu', 'at', 'zero', 0xff)
    a.op('beq', 'v0', 'at', 'fl_drop'); a.nop()
    a.op('sll', 'v1', 'v0', 3); a.op('addu', 'v1', 'v1', 'v0'); a.op('sll', 'v1', 'v1', 2)
    a.li('s4', SLOTS); a.op('addu', 's4', 's4', 'v1')     # slot record
    a.op('lw', 'v0', 0x10, 's4')                          # first texture page of the sheet
    a.op('lhu', 'v1', 0xc, 's1'); a.op('addu', 'v0', 'v0', 'v1')
    a.li('v1', PAGE_SIZE); a.op('mult', 'v0', 'v1'); a.op('mflo', 'v0')
    a.li('s5', PAGEBUF + 0x410); a.op('addu', 's5', 's5', 'v0')
    a.op('sll', 't8', 's2', 1); a.op('addu', 't8', 't8', 's1')
    a.op('lhu', 'v0', K_X, 't8'); a.op('lhu', 'v1', K_Y, 't8')
    a.op('sll', 'v1', 'v1', 9); a.op('addu', 's5', 's5', 'v1')
    a.op('sll', 'v0', 'v0', 1); a.op('addu', 's5', 's5', 'v0')
    a.op('addiu', 's6', 's0', 16)                         # source
    a.op('lhu', 's7', 0xa, 's1')                          # 16-row bands
    a.label('fl_band')
    a.op('addu', 'v0', 'zero', 'zero')
    a.op('sw', 'v0', 0x90, 'sp')
    a.label('fl_line')
    a.op('lw', 'v0', 0x90, 'sp')
    a.op('sll', 'a0', 'v0', 10); a.op('addu', 'a0', 'a0', 's5')
    a.move('a1', 's6')
    a.op('jal', MEMCPY)
    a.op('lhu', 'a2', 8, 's1')
    a.op('lhu', 'v0', 8, 's1'); a.op('addu', 's6', 's6', 'v0')
    a.op('lw', 'v0', 0x90, 'sp'); a.op('addiu', 'v0', 'v0', 1); a.op('sw', 'v0', 0x90, 'sp')
    a.op('addiu', 'at', 'zero', 8)
    a.op('bne', 'v0', 'at', 'fl_line'); a.nop()
    a.op('addiu', 's5', 's5', 0x2000)
    a.op('addiu', 's7', 's7', -1)
    a.op('bgtz', 's7', 'fl_band'); a.nop()
    # rect of the cell sprite: x, sheet y, w, h
    a.op('lw', 't9', 0, 's4')                             # rects
    a.op('lhu', 'v0', 0xe, 's1'); a.op('addu', 'v0', 'v0', 's2')
    a.op('sll', 'v0', 'v0', 3); a.op('addu', 't9', 't9', 'v0')
    a.op('sll', 't8', 's2', 1); a.op('addu', 't8', 't8', 's1')
    a.op('lhu', 'v0', K_X, 't8'); a.op('sh', 'v0', 0, 't9')
    a.op('lhu', 'v1', K_Y, 't8'); a.op('lhu', 'v0', 0xc, 's1'); a.op('sll', 'v0', 'v0', 9)
    a.op('addu', 'v1', 'v1', 'v0'); a.op('sh', 'v1', 2, 't9')
    a.op('lhu', 'v0', 0, 's0'); a.op('sh', 'v0', 4, 't9'); a.op('sh', 'v0', K_W, 't8')
    a.op('lhu', 'v0', 2, 's0'); a.op('sh', 'v0', 6, 't9'); a.op('sh', 'v0', K_H, 't8')
    a.op('addu', 't8', 's1', 's2'); a.op('addiu', 'v0', 'zero', 2); a.op('sb', 'v0', K_STATE, 't8')
    a.op('beq', 'zero', 'zero', 'fl_ret'); a.nop()
    a.label('fl_drop')                                    # sheet not loaded: forget the cell
    a.op('sll', 't8', 's2', 1); a.op('addu', 't8', 't8', 's1'); a.op('sh', 'zero', K_TAG, 't8')
    a.op('addu', 't8', 's1', 's2'); a.op('sb', 'zero', K_STATE, 't8')
    a.label('fl_ret')
    for k, rg in enumerate(saved):
        a.op('lq', rg, 16 * k, 'sp')
    a.op('jr', 'ra')
    a.op('addiu', 'sp', 'sp', 0xa0)

    # ---- after 0x13c0e0 loaded IMAGE entry s6: empty the cells of that sheet
    a.label('loaded')
    a.li('t4', KT)
    a.op('addiu', 't5', 'zero', len(kinds))
    a.label('ld_loop')
    a.op('lhu', 'v0', 0, 't4')
    a.op('bne', 'v0', 's6', 'ld_next'); a.nop()
    for o in range(K_TAG, K_STAMP, 16):
        a.op('sq', 'zero', o, 't4')
    a.label('ld_next')
    a.op('addiu', 't5', 't5', -1)
    a.op('bgtz', 't5', 'ld_loop')
    a.op('addiu', 't4', 't4', KSIZE)
    a.op('j', LOADED_NEXT)
    a.op('addiu', 'a0', 'zero', 1)

    # ---- trampolines
    for f in SPRITE_FUNCS:
        i0, i1 = ins_get(elf, f), ins_get(elf, f + 4)
        assert i0 >> 26 not in (1, 2, 3, 4, 5, 6, 7) and i1 >> 26 not in (1, 2, 3, 4, 5, 6, 7) and \
            not (i0 >> 26 == 0 and (i0 & 0x3f) in (8, 9)) and not (i1 >> 26 == 0 and (i1 & 0x3f) in (8, 9)), hex(f)
        a.label('tr_%x' % f)
        a.op('andi', 'at', 'a0', MARK)
        a.op('beq', 'at', 'zero', 'tr_go_%x' % f); a.nop()
        a.op('addiu', 'sp', 'sp', -0x10)
        a.op('sq', 'ra', 0, 'sp')
        a.op('jal', 'lookup'); a.nop()
        a.op('lq', 'ra', 0, 'sp')
        a.op('addiu', 'sp', 'sp', 0x10)
        if f in X_FUNCS:
            a.op('addu', 'a1', 'a1', 't9')
            a.op('addu', 'a2', 'a2', 't8')
        a.label('tr_go_%x' % f)
        a.word(i0); a.word(i1)
        a.op('j', f + 8); a.nop()
    code = a.assemble()
    assert len(code) <= 0x1000, hex(len(code))
    assert len(code) <= 0x1000
    ext.b[code_o:code_o + len(code)] = code
    for f in SPRITE_FUNCS:
        struct.pack_into('<II', elf, fo(f), j_word(a.addr('tr_%x' % f)), 0)
    assert ins_get(elf, LOADED_HOOK) == (3 << 26) | (LOADED_NEXT >> 2), 'sheet loader hook'
    struct.pack_into('<I', elf, fo(LOADED_HOOK), (3 << 26) | (a.addr('loaded') >> 2))
    print('sprite cache: %d kinds, code %#x (%d bytes), tables %#x' % (len(kinds), a.base, len(code), KT))
