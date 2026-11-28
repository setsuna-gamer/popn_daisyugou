"""Options and the mod menu (pop'n 14 ELF patches; code and data in the ext segment).

Hi-speed in 0.1 steps (option screen)
  On the play option screen the blue buttons change P1's hi-speed in 0.1 steps (left blue down, right blue up,
  held = repeat): OFF, x1.0 .. x10.0, and 10.0 <-> OFF wrap.  The value is cfg[C_HS1] (0 = OFF: the game's own
  value); the game's option word (0x1a533d0) gets the nearest lower native step so the rest of the game sees a
  sensible value, and its label's digits are drawn over with the real value.  The blue buttons' own actions
  (P1 / P2 hi-speed steps) are taken away on that screen.
  The speed is applied where the game stores the per-player speed (0x175830, sd v1 -> 0x1aa3cc0): the hook
  replaces the double with x/10.  Objects of type >= 10 use a separate table (game: one step slower,
  >= 1.2); the hook keeps that relation (0x174990).
Auto hi-speed (mod menu)
  hs = target / BPM rounded to 0.1 (1.0 .. 10.0), BPM = the BPM played longest in the chart: the play's BPM
  list (struct at gp-0x760c: +8 entries of 16 bytes {u64 rate, u32 start (4 ms), s16 BPM, s16}, +0x408 s16
  count, +0x428 end time in ms), built before the speed is set.  The last value is shown in the menu.
Mod menu (music select, pop'n buttons 2+4+6+8 together)
  green = item, blue = -/+, yellow = -/+ more, red (or 2+4+6+8) = close.  While it is open the select screen
  gets no input (the pad state arrays are cleared before its frame handler runs).
  Items: hi-speed mode (option value / auto), auto target, key beam length, lane brightness, timing adjust
  (4 ms steps), score formula, COOL window.
Drawing: as the pop'n 13 hi-speed label patch: after the vsync (0x142FD0) a GIF packet of flat sprites (A+D,
GS context 2) is sent by DMA; the text is pre-rendered (BIZ UDGothic Bold) into rectangles.
Settings live in the save data (save_size reserves CFG_SIZE bytes) so they are kept on the memory card;
without the magic byte (new data / older save) the defaults are written.
Ported from the earlier pnach patches (popn14-summary.md): key beam length (cave of 0x138D2C), lane
brightness (0x138D34), judge adjust in 4 ms steps, score formula, COOL window.
"""
import struct
from mips import Asm, j_word, jal_word

CFG_SIZE = 0x20
C_MAGIC, C_MODE, C_HS1, C_COOL, C_SCORE, C_BEAM, C_LANE, C_HS2, C_TARGET, C_GREAT, C_GOOD, C_SUDDEN, C_LIFT, C_ROOF, C_FS, C_RETRY, C_FREE_COOL = \
    0, 1, 2, 3, 4, 5, 6, 7, 8, 0xc, 0x10, 0x14, 0x16, 0x18, 0x1a, 0x1b, 0x1c
MAGIC = 0x53
DEFAULTS = {C_MAGIC: MAGIC, C_MODE: 0, C_HS1: 0, C_COOL: 6, C_SCORE: 1, C_BEAM: 100, C_LANE: 100, C_HS2: 0, C_FS: 1, C_RETRY: 1}
TARGET_DEFAULT = 600
SUDDEN_OFF = -271                       # SUDDEN+ range: -271 (OFF), -270 .. +90 (pop'n units = val + 287)

# runtime state (not saved): S_FS_FRAME = 3 x u32 (0x70..0x7b), S_FS_DIR = 3 x u8 (0x7c..0x7e), S_RETRY = u8 (0x7f)
# S_CSEL = u32 (0x80, last frame in char select), S_CVER = u8 (0x84, selected char version index)
S_OPEN, S_CUR, S_PREV, S_REP, S_SEL, S_OPT, S_LASTHS, S_LASTBPM, S_SP2, S_OPT_AUTO, S_SUD_INIT, S_SUD_ON, S_OVR, S_PLAY, S_TMP, S_VBUF, S_FS_FRAME, S_FS_DIR, S_RETRY, S_CSEL, S_CVER = \
    0, 1, 2, 3, 4, 8, 0xc, 0xe, 0x10, 0x1c, 0x1d, 0x1e, 0x20, 0x28, 0x30, 0x40, 0x70, 0x7c, 0x7f, 0x80, 0x84
STATE_SIZE = 0x90

GP_FRAME = -0x7948
GP_BPMS = -0x760c
GP_FREE_COOL = -0x7350                  # Free Mode COOL judgment ON/OFF flag (0 = OFF, 1 = ON)
CUR_SONG_ID = 0x1a533c4                 # currently selected song id on music select / option screen
POPN_PAD = 0x1a61348                    # mapped pop'n buttons: port 0, port 1, both (8 bytes each:
POPN_ALL = 0x1a61358                    # +0 pressed, +2 held, +4 released, +6 repeat)
RAW_PAD0, RAW_PAD1 = 0x1a61360, 0x1a61368   # raw PS2 controller state (+0 pressed: 0x0100 = SELECT, 0x0800 = START)
B_SELECT_RAW, B_START_RAW = 0x0100, 0x0800
B_ODD_POPN, B_EVEN_POPN = 0x0155, 0x00aa    # buttons 1,3,5,7,9 and 2,4,6,8
OPT_WORD = 0x1a533d0                    # P1 option word (hi-speed bits 0x4 .. 0x800, low 0x1000)
B_YL, B_GL, B_BL, B_RED, B_BR, B_GR, B_YR = 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x80
COMBO = B_YL | B_BL | B_BR | B_YR       # buttons 2 + 4 + 6 + 8
REP_DELAY, REP_INT = 18, 3              # blue held on the option screen: repeat after 18 frames, every 3

# hook sites (original words checked)
FRAME_HOOK = 0x142fd0                   # lw a1, -0x7948(gp)
PAD_HOOK, PAD_ORIG = 0x142dc0, 0x13e800 # main-loop pad post-update (runs before ALL tasks!)
SEL_HANDLER_LUI, SEL_HANDLER_ADDIU, SEL_HANDLER = 0x1bd044, 0x1bd04c, 0x1bc8f0
OPT_CALLS, OPT_INPUT = (0x149c94, 0x149bfc), 0x147b60
OPT_HS_OBJ, OPT_OBJ_GET, OPT_OBJ_SHOW, OPT_OBJ_HIDE = 0x1aa241c, 0x1346d0, 0x1347e0, 0x134a40
SPEED_STORE = 0x175830                  # lui a1, 0x1aa (delay slot of the jal: sd v1, (s2))
SPEED2 = 0x174990                       # lui a0, 0x3ff3 (type >= 10 objects' speed from the bits)
SPEED2_DONE, SPEED2_BACK = 0x174a68, 0x174998
LIFT_V1_SITES = (0x173960, 0x173b9c)    # lui v1, 0x152 (note Y origin = 338 << 16)
LIFT_V0_SITES = (0x173fe8,)             # lui v0, 0x152
LANE_X0, LANE_X1 = 131, 379             # play lane horizontal bounds (covers all 9 lanes incl. right white lane)
Y_JUDGE = 338                           # native judge line Y (0x152)
COOL_SITE = 0x179e2c
FS_HOOK = 0x179ec4                      # sltiu at, s2, 7 ; bnel at, zero, 0x179ee8 (all hit judgments converge)
FS_DUR = 24                             # FAST/SLOW total duration in frames (matches judgment text ~0.4 s)
FS_FADE = 14                            # frame age when alpha fade-out starts (14..23 -> 10-frame smooth fade)
FS_Y = 242                              # base Y above 3-column judgment text (8px higher for clean gap)
FS_ZONE_X = (174, 255, 336)             # X centers of Left / Center / Right judgment columns
SCORE_GREAT, SCORE_GOOD = 0x1798c0, 0x1798f0
BEAM_HOOK, LANE_HOOK, QUAD_HOOK = 0x138d2c, 0x138d34, 0x13820c
RETRY_HOOK, PLAY_MAIN = 0x177348, 0x1771d0  # epilogue of main gameplay runner (0x1771d0)
FREE_COOL_INIT, FREE_COOL_SAVE = 0x19f9f4, 0x1a06e4  # Free Mode COOL flag reset / submenu close
CSEL_GRID_HOOK, CSEL_IN_HOOK = 0x18598c, 0x184e94    # char select grid filter / 1P input hook
CSEL_BUILD_GRID, CSEL_BUILD_NODES, CSEL_RESET_CUR, CSEL_IN_ORIG = 0x185900, 0x185630, 0x185a40, 0x186280
CVER_NAMES = {
    0: 'ALL', 20: "pop'n 20", 19: "pop'n 19", 18: "pop'n 18", 17: "pop'n 17", 16: "pop'n 16", 15: "pop'n 15",
    14: "pop'n 14", 13: "pop'n 13", 12: "pop'n 12", 11: "pop'n 11",
    10: "pop'n 10", 9: "pop'n 9", 8: "pop'n 8", 7: "pop'n 7",
    6: "pop'n 6", 5: "pop'n 5", 4: "pop'n 4", 3: "pop'n 3", 2: "pop'n 2",
}
ADJ_MUL = (0x174b20, 0x174b34, 0x17be44)
ADJ_RANGE = {0x1e46b0: 0x2841ffc4, 0x1e46bc: 0x2402003c, 0x1e4784: 0x2841003d, 0x1e4790: 0x2402ffc4}
ADJ_DISP = 0x1e3bf8                     # lb v1, -0x6f34(gp) (option screen: value shown / 4)
# 480p progressive scan (DTV480P, 512x448p, no interlace, no 1-line deflicker blur)
PROG_PATCHES = (
    (0x142560, 0x24050000, 0x24050001),  # sceGsResetGraph inter: 1 (INTERLACE) -> 0 (NOINTERLACE)
    (0x142564, 0x24060050, 0x24060002),  # sceGsResetGraph omode: 2 (NTSC) -> 0x50 (DTV480P)
    (0x14304c, 0x3463f3ff, 0x3463f9ff),  # DISPLAY1/2 DW: 0x9ff (2559, MAGH=4) -> 0x3ff (1023, MAGH=1, 512 px)
    (0x143054, 0x3c030082, 0x3c030203),  # DISPLAY1/2 MAGH=1, DY=0x24 (36)
    (0x143058, 0x346441b0, 0x3464227c),  # DISPLAY2 DX=0x1b0 (432), DY=0x24 (36)
    (0x14305c, 0x346341b0, 0x3463327c),  # DISPLAY1 DX=0x1b0 (432), DY=0x24 (36, match DISPLAY2 = no blur)
)

# option-screen hi-speed label (P1): native 45x26 '×1.0..×6.0' sprite sits around (389, 189)
HS_LABEL_RECT = (396, 190, 446, 214)
HS_LABEL_XY = (389, 192)
FB_PARITY = 1                           # FRAME FBP = 0x38 when (frame counter & 1) == FB_PARITY, else 0

# Native pop'n 14 HI-SPEED bitmap font (19px tall; 'x', '.', '0'..'6' extracted verbatim from IMAGE.DAT sheet 8
# sprites 126..136; '9' is native '6' rotated 180 deg; '7' and '8' matched pixel-for-pixel to the same style).
NATIVE_HS_GLYPHS = {
    'x': (11, [
        '.........', '.........', '.........', '.........', '.........', '.........', '.........',
        '##.....##', '.##...##.', '..#####..', '...###...', '...###...', '..#####..', '.##...##.',
        '##.....##', '#......#.', '.........', '.........', '.........',
    ]),
    '.': (4, [
        '...', '...', '...', '...', '...', '...', '...', '...', '...', '...', '...', '...', '...',
        '...', '...', '.#.', '###', '###', '###',
    ]),
    '0': (11, [
        '..#####...', '.###.###..', '.###.###..', '####.####.', '####.####.', '####.#####', '####.#####',
        '####.#####', '####.#####', '####.#####', '####.#####', '####.#####', '####.#####', '####.####.',
        '####.####.', '.###.####.', '.###.###..', '..#####...', '..........',
    ]),
    '1': (9, [
        '#######.', '.######.', '..#####.', '..#####.', '..#####.', '..#####.', '..#####.', '..#####.',
        '..#####.', '..#####.', '..#####.', '..#####.', '..#####.', '..#####.', '..#####.', '..#####.',
        '########', '........', '........',
    ]),
    '2': (11, [
        '..#####...', '.########.', '###..####.', '####.#####', '####.#####', '####.#####', '.##..#####',
        '.....#####', '....#####.', '...#####..', '..###.....', '.##......#', '.#########', '##########',
        '##########', '#########.', '########..', '..........', '..........',
    ]),
    '3': (11, [
        '..#####...', '.##..####.', '####.####.', '####.#####', '####.#####', '####.#####', '.##..#####',
        '.....####.', '...#####..', '.....####.', '.##..#####', '####.#####', '####.#####', '####.#####',
        '####.#####', '.##..####.', '.#######..', '..........', '..........',
    ]),
    '4': (11, [
        '......###.', '......###.', '.....####.', '....#####.', '....#####.', '...######.', '...######.',
        '..#..####.', '.##..####.', '.#...####.', '##...####.', '##########', '##########', '.....####.',
        '.....####.', '.....####.', '...######.', '..........', '..........',
    ]),
    '5': (11, [
        '..###..###', '.#########', '.########.', '.########.', '.#######..', '.#.###....', '.#........',
        '.#######..', '.##.#####.', '.....#####', '.##..#####', '####.#####', '####.#####', '####.#####',
        '####.#####', '###..####.', '.#######..', '..........', '..........',
    ]),
    '6': (12, [
        '....####...', '...#######.', '..####.###.', '.####.#####', '.####.#####', '#####..###.', '#####......',
        '##########.', '##########.', '#####.#####', '#####.#####', '#####.#####', '#####.#####', '.####.#####',
        '.####.#####', '..###.####.', '...######..', '...........', '...........',
    ]),
    '7': (11, [
        '##########', '##########', '##########', '###..#####', '###..#####', '##...####.', '....#####.',
        '....####..', '...#####..', '...#####..', '..#####...', '..#####...', '..#####...', '..#####...',
        '..#####...', '..#####...', '..#####...', '..........', '..........',
    ]),
    '8': (11, [
        '..######..', '.########.', '####..####', '####..####', '####..####', '####..####', '.###..###.',
        '..######..', '..######..', '.###..###.', '####..####', '####..####', '####..####', '####..####',
        '####..####', '.########.', '..######..', '..........', '..........',
    ]),
    '9': (12, [
        '..######...', '.####.###..', '#####.####.', '#####.####.', '#####.#####', '#####.#####', '#####.#####',
        '#####.#####', '.##########', '.##########', '......#####', '.###..#####', '#####.####.', '#####.####.',
        '.###.####..', '.#######...', '...####....', '...........', '...........',
    ]),
}

FONT = 'C:/Windows/Fonts/BIZ-UDGothicB.ttc'
HS_FONT = 'C:/Windows/Fonts/HGSoeiKakupoptai_X0213(04).ttc'
FS_FONT = 'C:/Windows/Fonts/ariblk.ttf'
WHITE, YELLOW, CYAN, RED, GRAY, NAVY, BLACK = 0x80ffffff, 0x8000ffff, 0x80ffff00, 0x802020ff, 0x80a0a0a0, 0x80501c10, 0x80000000

# menu items: label, kind, value (cfg offset or 'adj'), min, max, small step, big step, enum names
K_ENUM, K_NUM, K_PCT, K_MS, K_COOL, K_SNUM, K_SUD = 0, 2, 3, 4, 5, 6, 7
ITEMS = [
    ('ハイスピード', K_ENUM, C_MODE, 0, 3, 1, 1, ['オプション画面の値', '自動（メインBPM）', '自動（MAX BPM）', '自動（MIN BPM）']),
    ('自動の目標値（BPM×倍率）', K_NUM, C_TARGET, 100, 2000, 10, 100, None),
    ('SUDDEN+（SELECT切替）', K_SUD, C_SUDDEN, SUDDEN_OFF, 90, 5, 20, None),
    ('LIFT（-200〜0）', K_SNUM, C_LIFT, -200, 0, 5, 20, None),
    ('ROOF（0〜400）', K_NUM, C_ROOF, 0, 400, 5, 20, None),
    ('FAST/SLOW 表示', K_ENUM, C_FS, 0, 2, 1, 1, ['OFF', 'ON（GREAT以下）', 'ON（COOL含む）']),
    ('クイックリトライ', K_ENUM, C_RETRY, 0, 1, 1, 1, ['OFF', 'ON（白緑赤+黄青で中断）']),
    ('キービームの長さ', K_PCT, C_BEAM, 0, 100, 1, 10, None),
    ('レーン背景の明るさ', K_PCT, C_LANE, 0, 100, 1, 10, None),
    ('タイミング調整', K_MS, 'adj', -60, 60, 1, 4, None),
    ('スコア計算式', K_ENUM, C_SCORE, 0, 1, 1, 1, ['14 標準', '現行（GREAT 0.7 / GOOD 0.4）']),
    ('COOL 判定幅', K_COOL, C_COOL, 1, 12, 1, 1, None),
]
ITEM_SIZE = 20
TITLE = 'MOD メニュー'
INFO = '前回の自動ハイスピード'
FOOTER = ['緑：項目　青：増減　黄：大きく増減', '赤 または 2+4+6+8：閉じる']
BOX = (40, 16, 472, 424)
X_LABEL, X_VALUE, Y_TITLE, Y_ITEM, DY = 60, 290, 26, 50, 23
Y_INFO, Y_FOOT = Y_ITEM + DY * len(ITEMS) + 6, Y_ITEM + DY * len(ITEMS) + 30


# ---- text -> rectangles -----------------------------------------------------------------------------------
def rects(text, size=16, font_path=FONT, dilate=0):
    """(rects [(x0, y0, x1, y1) exclusive], advance) of text drawn 1-bit at `size` px (optional outline dilation)."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    f = ImageFont.truetype(font_path, size)
    pad = dilate
    w = int(f.getlength(text)) + 4 + 2 * pad
    im = Image.new('L', (w, size + 6 + 2 * pad), 0)
    ImageDraw.Draw(im).text((pad, pad), text, font=f, fill=255)
    if dilate > 0:
        im = im.filter(ImageFilter.MaxFilter(2 * dilate + 1))
    px = im.load()
    runs = []
    for y in range(im.height):
        x = 0
        while x < w:
            if px[x, y] > 100:
                x0 = x
                while x < w and px[x, y] > 100:
                    x += 1
                runs.append((y, x0, x))
            else:
                x += 1
    out, open_ = [], {}                                 # merge runs that continue straight down
    for y, x0, x1 in runs:
        r = open_.pop((x0, x1), None)
        if r is not None and r[3] == y:
            r[3] = y + 1
        else:
            if r is not None:
                out.append(r)
            r = [x0, y, x1, y + 1]
        open_[(x0, x1)] = r
    out += open_.values()
    return [tuple(r) for r in out], int(round(f.getlength(text)))


def _mask_to_rects(mask):
    """2D bool/0-255 array -> merged (x0, y0, x1, y1) exclusive rects."""
    h, w = len(mask), len(mask[0])
    runs = []
    for y in range(h):
        row = mask[y]
        x = 0
        while x < w:
            if row[x]:
                x0 = x
                while x < w and row[x]:
                    x += 1
                runs.append((y, x0, x))
            else:
                x += 1
    out, open_ = [], {}
    for y, x0, x1 in runs:
        r = open_.pop((x0, x1), None)
        if r is not None and r[3] == y:
            r[3] = y + 1
        else:
            if r is not None:
                out.append(r)
            r = [x0, y, x1, y + 1]
        open_[(x0, x1)] = r
    out += open_.values()
    return [tuple(r) for r in out]


def native_hs_blob(ch, outline=False):
    """Build rect blob for one native HI-SPEED glyph (outline=True: rounded 3px dilation matching native black border)."""
    adv, rows = NATIVE_HS_GLYPHS[ch]
    h, w = len(rows), len(rows[0])
    pad = 3 if outline else 0
    grid = [[False] * (w + 2 * pad) for _ in range(h + 2 * pad)]
    for y, line in enumerate(rows):
        for x, c in enumerate(line):
            if c == '#':
                if not outline:
                    grid[y][x] = True
                else:
                    for dy in range(-3, 4):
                        for dx in range(-3, 4):
                            if dx * dx + dy * dy <= 10:          # rounded 3px border
                                grid[y + pad + dy][x + pad + dx] = True
    rs = _mask_to_rects(grid)
    return struct.pack('<HH', len(rs), adv) + b''.join(struct.pack('<4H', *r) for r in rs), len(rs)


def blob(text, size=16, font_path=FONT, dilate=0):
    rs, adv = rects(text, size, font_path, dilate=dilate)
    return struct.pack('<HH', len(rs), adv) + b''.join(struct.pack('<4H', *r) for r in rs), len(rs)


def _ins(elf, fo, va):
    return struct.unpack_from('<I', elf, fo(va))[0]


def _put(elf, fo, va, word, expect=None):
    if expect is not None:
        got = _ins(elf, fo, va)
        assert got == expect, 'mod %#x: %08x (expected %08x)' % (va, got, expect)
    struct.pack_into('<I', elf, fo(va), word & 0xffffffff)


def _hi(v):
    return ((v + 0x8000) >> 16) & 0xffff


def _lo(v):
    v &= 0xffff
    return v - 0x10000 if v >= 0x8000 else v


# ---- caves ported from the pnach (key beam / lane brightness), value load replaced -----------------------
BEAM_CAVE = [0x8E4800A0, 0x8E4900D0, 0x01284823, 0x240A01E0, 0x112A0004, 0x00000000, 0x240A0180, 0x152A0016,
             0x00000000, 0x8E4800A4, 0x8E4900D4, 0x01284823, 0x240A1340, 0x152A0010, 0x00000000, 0x8E4800C4,
             0x8E4900F4, 0x01284823, 0x1920000B, 0x00000000, 0x3C0A0010, 0x8D4AFF04, 0x240B0064, 0x016A5023,
             0x012A0018, 0x00005012, 0x014B001A, 0x00005012, 0x010A4021, 0xAE4800C4, 0x24030010, 0x0804E34C,
             0x00000000]
BEAM_LOAD = 20                          # index of lui t2,0x10 ; lw t2,-0xfc(t2)
LANE_CAVE = [0xAE4000FC, 0x8E4800C0, 0x8E4900C4, 0x8E4A00F0, 0x8E4B00F4, 0x340C77F0, 0x010C602B, 0x15800042,
             0x00000000, 0x340C6FF0, 0x012C602B, 0x1580003E, 0x00000000, 0x340C8801, 0x014C602B, 0x1180003A,
             0x00000000, 0x340C8A01, 0x016C602B, 0x11800036, 0x00000000, 0x01487823, 0x2DEC0F60, 0x15800032,
             0x00000000, 0x2DEC0F61, 0x1180002F, 0x00000000, 0x0169C023, 0x2F0C1000, 0x1580002B, 0x00000000,
             0x2F0C1501, 0x11800028, 0x00000000, 0x3C0C0010, 0x8D8CFA00, 0x240D0064]
LANE_LOAD = 35


def _lane_words():
    w = LANE_CAVE                       # then six colour words scaled by the value
    offs = [0xb0, 0xb4, 0xb8, 0xe0, 0xe4, 0xe8]
    out = w[:38]
    for o in offs:
        out += [0x8E480000 | o, 0x010C0018, 0x00004012, 0x010D001A, 0x00004012, 0xAE480000 | o]
    out += [0x0804E34E, 0x00000000]
    assert len(out) == (0xFFC30 - 0xFFB00) // 4, len(out)
    return out


def patch(elf, ext, fo, cfg, adj, bpm_tab=None, bpm_count=0, csel=None):
    """cfg: VA of the CFG_SIZE settings bytes inside the save data; adj: VA of the judge-adjust byte.
    bpm_tab: optional VA of u16[bpm_count] table holding each song's main/max/min BPM.
    csel: optional (grid_ver_va, cver_list) for green-button character version switching."""
    # ---- data
    st = ext.va(ext.alloc(STATE_SIZE, 16))
    dtab = ext.va(ext.put(b''.join(struct.pack('<d', i / 10) for i in range(101)), 16))
    dtab2 = ext.va(ext.put(b''.join(struct.pack('<d', max(i / 10 - 0.5, 1.2)) for i in range(101)), 16))
    nrect = 0

    def put_blob(text, size=16, font_path=FONT):
        nonlocal nrect
        b, n = blob(text, size, font_path)
        nrect += n
        return ext.va(ext.put(b, 4))

    def glyph_table(size, chars, font_path=FONT, dilate=0):
        nonlocal nrect
        tab = [0] * 128
        for c in chars:
            b, n = blob('±' if c == '\x7f' else c, size, font_path, dilate=dilate)
            tab[ord(c)] = ext.va(ext.put(b, 4))
        return ext.va(ext.put(struct.pack('<128I', *tab), 4))

    small = glyph_table(16, [chr(c) for c in range(0x20, 0x80)])

    def hs_glyph_table(outline=False):
        nonlocal nrect
        tab = [0] * 128
        for c in NATIVE_HS_GLYPHS:
            b, n = native_hs_blob(c, outline=outline)
            nrect += n
            tab[ord(c)] = ext.va(ext.put(b, 4))
        return ext.va(ext.put(struct.pack('<128I', *tab), 4))

    big = hs_glyph_table(outline=False)
    big_out = hs_glyph_table(outline=True)
    title, info = put_blob(TITLE), put_blob(INFO)
    footer = [put_blob(t) for t in FOOTER]
    fs_fast_b, fs_fast_n = blob('FAST', 15, FS_FONT)
    fs_fast_ob, fs_fast_on = blob('FAST', 15, FS_FONT, dilate=1)
    fs_slow_b, fs_slow_n = blob('SLOW', 15, FS_FONT)
    fs_slow_ob, fs_slow_on = blob('SLOW', 15, FS_FONT, dilate=1)
    nrect += fs_fast_n + fs_fast_on + fs_slow_n + fs_slow_on
    fs_fast = ext.va(ext.put(fs_fast_b, 4))
    fs_fast_out = ext.va(ext.put(fs_fast_ob, 4))
    fs_slow = ext.va(ext.put(fs_slow_b, 4))
    fs_slow_out = ext.va(ext.put(fs_slow_ob, 4))
    fast_hw = struct.unpack_from('<H', fs_fast_b, 2)[0] // 2
    slow_hw = struct.unpack_from('<H', fs_slow_b, 2)[0] // 2
    csel_gver, cver_list = csel if csel else (0, [])
    cver_tab = ext.va(ext.put(bytes(cver_list), 4)) if cver_list else 0
    cver_blobs = 0
    if cver_list:
        cblobs = [put_blob('◀ 緑ボタン：バージョン [ %s ] ▶' % CVER_NAMES.get(v, str(v)), 14) for v in cver_list]
        cver_blobs = ext.va(ext.put(struct.pack('<%dI' % len(cblobs), *cblobs), 4))
    items = bytearray()
    max_rect = nrect
    for label, kind, var, lo, hi, s1, s2, names in ITEMS:
        lab = put_blob(label)
        etab = 0
        if names:
            etab = ext.va(ext.put(struct.pack('<%dI' % len(names), *[put_blob(n) for n in names]), 4))
        addr = adj if var == 'adj' else cfg + var
        items += struct.pack('<IIBBhhBBI', lab, addr, kind, 0, lo, hi, s1, s2, etab)
    assert len(items) == ITEM_SIZE * len(ITEMS)
    itab = ext.va(ext.put(bytes(items), 4))
    # packet: every rect of the menu at most once plus the values (40 glyphs of <= 16 rects), 2 qwords each
    pkt_q = 16 + 2 * (nrect + 40 * 16) + 32
    pkt = ext.va(ext.alloc(16 * pkt_q, 64))
    defaults = bytearray(CFG_SIZE)
    for o, v in DEFAULTS.items():
        defaults[o] = v
    struct.pack_into('<H2xIIhhH', defaults, C_TARGET, TARGET_DEFAULT, 700000, 400000, SUDDEN_OFF, 0, 0)
    assert struct.unpack_from('<h', defaults, C_SUDDEN)[0] == SUDDEN_OFF
    dflt = ext.va(ext.put(bytes(defaults), 4))

    def build(base):
        a = Asm(base)
        L = a.label

        def lcfg(reg):
            a.li(reg, cfg)

        def lst(reg):
            a.li(reg, st)

        def save(regs, size):
            a.op('addiu', 'sp', 'sp', -size)
            for k, rg in enumerate(regs):
                a.op('sq', rg, 16 * k, 'sp')

        def restore(regs, size):
            for k, rg in enumerate(regs):
                a.op('lq', rg, 16 * k, 'sp')
            a.op('addiu', 'sp', 'sp', size)

        # ======== frame hook (jal from 0x142FD0): defaults, derived values, drawing
        FREGS = ['ra', 's0', 's1', 's2', 's3', 's4', 's5', 's6', 's7', 'a0', 'a2', 'a3', 'v0', 'v1']
        L('frame')
        save(FREGS, 16 * len(FREGS))
        lcfg('s0'); lst('s1')
        a.op('lbu', 't0', C_MAGIC, 's0'); a.op('addiu', 't1', 'zero', MAGIC)
        a.op('beq', 't0', 't1', 'fr_init'); a.nop()
        a.li('t2', dflt)
        for k in range(0, CFG_SIZE, 4):
            a.op('lw', 't3', k, 't2'); a.op('sw', 't3', k, 's0')
        a.li('t2', adj); a.op('sb', 'zero', 0, 't2')         # default timing adjust = 0 ms
        L('fr_init')
        a.op('lbu', 't0', C_SCORE, 's0')                   # score adds from the formula
        a.li('t1', 500000); a.li('t2', 100000)
        a.op('beq', 't0', 'zero', 'fr_sc'); a.nop()
        a.li('t1', 700000); a.li('t2', 400000)
        L('fr_sc')
        a.op('sw', 't1', C_GREAT, 's0'); a.op('sw', 't2', C_GOOD, 's0')
        a.op('lw', 's2', GP_FRAME, 'gp')
        # menu
        a.op('lbu', 't0', S_OPEN, 's1')
        a.op('beq', 't0', 'zero', 'fr_opt'); a.nop()
        a.op('lw', 't1', S_SEL, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 3)
        a.op('bne', 't1', 'zero', 'fr_menu'); a.nop()
        a.op('beq', 'zero', 'zero', 'fr_opt')
        a.op('sb', 'zero', S_OPEN, 's1')                   # left the music select: closed
        L('fr_menu')
        a.op('jal', 'begin'); a.nop()
        a.op('jal', 'menu'); a.nop()
        a.op('jal', 'finish'); a.nop()
        a.op('beq', 'zero', 'zero', 'fr_ret'); a.nop()
        # option screen hi-speed label
        L('fr_opt')
        a.op('lw', 't1', S_OPT, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 2)
        a.op('beq', 't1', 'zero', 'fr_play'); a.nop()
        a.op('lbu', 't1', C_HS1, 's0')
        a.op('beq', 't1', 'zero', 'fr_ret'); a.nop()
        a.op('jal', 'begin'); a.nop()
        a.op('jal', 'optlabel'); a.nop()
        a.op('jal', 'finish'); a.nop()
        a.op('beq', 'zero', 'zero', 'fr_ret'); a.nop()
        # play screen: SELECT toggles SUDDEN+ on/off; draw SUDDEN+ / ROOF / LIFT covers
        L('fr_play')
        a.op('lw', 't1', S_PLAY, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 3)
        a.op('beq', 't1', 'zero', 'fr_csel'); a.nop()
        a.op('lbu', 't0', S_SUD_INIT, 's1')
        a.op('bne', 't0', 'zero', 'fp_chk'); a.nop()
        a.op('addiu', 't0', 'zero', 1); a.op('sb', 't0', S_SUD_INIT, 's1'); a.op('sb', 't0', S_SUD_ON, 's1')
        L('fp_chk')
        a.li('t2', RAW_PAD0); a.op('lhu', 't0', 0, 't2')
        a.li('t2', RAW_PAD1); a.op('lhu', 't1', 0, 't2')
        a.op('or', 't3', 't0', 't1')                        # t3 = raw pressed (P1 | P2)
        a.op('andi', 't0', 't3', B_SELECT_RAW)
        a.op('beq', 't0', 'zero', 'fp_retry'); a.nop()
        a.op('lbu', 't0', S_SUD_ON, 's1'); a.op('xori', 't0', 't0', 1); a.op('sb', 't0', S_SUD_ON, 's1')
        # Quick retry: if C_RETRY != 0 and START pressed while holding (any of 1,3,5,7,9) + (any of 2,4,6,8)
        L('fp_retry')
        a.op('lbu', 't0', C_RETRY, 's0')
        a.op('beq', 't0', 'zero', 'fp_need'); a.nop()
        a.op('andi', 't0', 't3', B_START_RAW)
        a.op('beq', 't0', 'zero', 'fp_need'); a.nop()
        a.li('t2', POPN_ALL); a.op('lhu', 't0', 2, 't2')    # held pop'n buttons
        a.op('andi', 't1', 't0', B_ODD_POPN); a.op('beq', 't1', 'zero', 'fp_need'); a.nop()
        a.op('andi', 't1', 't0', B_EVEN_POPN); a.op('beq', 't1', 'zero', 'fp_need'); a.nop()
        a.op('addiu', 't0', 'zero', 1); a.op('sb', 't0', S_RETRY, 's1')
        L('fp_need')
        a.op('lhu', 't0', C_ROOF, 's0')
        a.op('lh', 't1', C_LIFT, 's0'); a.op('subu', 't1', 'zero', 't1'); a.op('or', 't0', 't0', 't1')
        a.op('lbu', 't2', S_SUD_ON, 's1')
        a.op('beq', 't2', 'zero', 'fp_go'); a.nop()
        a.op('lh', 't1', C_SUDDEN, 's0'); a.op('addiu', 't2', 'zero', SUDDEN_OFF)
        a.op('beq', 't1', 't2', 'fp_go'); a.nop()
        a.op('ori', 't0', 't0', 1)
        L('fp_go')
        a.op('bne', 't0', 'zero', 'fp_draw'); a.nop()
        for z in range(3):
            a.op('lbu', 't1', S_FS_DIR + z, 's1')
            a.op('beq', 't1', 'zero', f'fp_fsn{z}'); a.nop()
            a.op('lw', 't1', S_FS_FRAME + 4 * z, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', FS_DUR)
            a.op('bne', 't1', 'zero', 'fp_draw'); a.nop()
            L(f'fp_fsn{z}')
        a.op('beq', 'zero', 'zero', 'fr_ret'); a.nop()
        L('fp_draw')
        a.op('jal', 'begin'); a.nop()
        a.op('jal', 'playcover'); a.nop()
        a.op('jal', 'finish'); a.nop()
        a.op('beq', 'zero', 'zero', 'fr_ret'); a.nop()
        L('fr_csel')
        if cver_blobs:
            a.op('lw', 't1', S_CSEL, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 3)
            a.op('beq', 't1', 'zero', 'fr_ret'); a.nop()
            a.op('jal', 'begin'); a.nop()
            a.li('t8', NAVY); a.op('jal', 'color'); a.nop()
            a.op('addiu', 'a0', 'zero', 88); a.op('addiu', 'a1', 'zero', 6)
            a.op('addiu', 'a2', 'zero', 424); a.op('addiu', 'a3', 'zero', 28)
            a.op('jal', 'rect'); a.nop()
            a.li('t8', YELLOW); a.op('jal', 'color'); a.nop()
            a.op('lbu', 't0', S_CVER, 's1'); a.op('sll', 't0', 't0', 2)
            a.li('t1', cver_blobs); a.op('addu', 't1', 't1', 't0'); a.op('lw', 'a0', 0, 't1')
            a.op('lhu', 't2', 2, 'a0'); a.op('srl', 't2', 't2', 1)
            a.op('addiu', 'a1', 'zero', 256); a.op('subu', 'a1', 'a1', 't2')
            a.op('addiu', 'a2', 'zero', 9)
            a.op('jal', 'blob'); a.nop()
            a.op('jal', 'finish'); a.nop()
        L('fr_ret')
        restore(FREGS, 16 * len(FREGS))
        a.op('lw', 'a1', GP_FRAME, 'gp')
        a.op('jr', 'ra'); a.nop()

        # ---- begin: s5 = packet (uncached), s3 = cursor after the GIF tag; GS context 2 setup + PRIM sprite
        L('begin')
        a.li('s5', pkt | 0xa0000000)
        a.op('addiu', 's3', 's5', 16)

        def ad(lo_reg, hi_val, reg):
            a.op('sw', lo_reg, 0, 's3')
            a.li('t9', hi_val); a.op('sw', 't9', 4, 's3')
            a.op('addiu', 't9', 'zero', reg); a.op('sw', 't9', 8, 's3')
            a.op('sw', 'zero', 12, 's3'); a.op('addiu', 's3', 's3', 16)
        a.op('andi', 't0', 's2', 1); a.op('xori', 't0', 't0', FB_PARITY)
        a.op('addiu', 't1', 'zero', 0x38); a.op('movn', 't1', 'zero', 't0')
        a.li('t0', 0x02080000); a.op('or', 't0', 't0', 't1')
        ad('t0', 0, 0x4d)                                   # FRAME_2: FBP, FBW 8, PSMCT16
        a.op('addiu', 't0', 'zero', 0x70); ad('t0', 1, 0x4f)           # ZBUF_2 (masked)
        a.op('addiu', 't0', 'zero', 0x7000); ad('t0', 0x7200, 0x19)    # XYOFFSET_2
        a.li('t0', 0x01ff0000); ad('t0', 0x01bf0000, 0x41)             # SCISSOR_2 0..511, 0..447
        a.li('t0', 0x30000); ad('t0', 0, 0x48)                         # TEST_2: z always
        a.op('addiu', 't0', 'zero', 0x44); ad('t0', 0, 0x43)           # ALPHA_2: (Cs-Cd)*As + Cd
        a.op('addiu', 't0', 'zero', 0x206); ad('t0', 0, 0)             # PRIM: sprite, context 2
        a.op('jr', 'ra'); a.nop()

        # ---- color: t8 = ABGR
        L('color')
        a.op('sw', 't8', 0, 's3'); a.op('lui', 't9', 0x3f80); a.op('sw', 't9', 4, 's3')
        a.op('addiu', 't9', 'zero', 1); a.op('sw', 't9', 8, 's3'); a.op('sw', 'zero', 12, 's3')
        a.op('jr', 'ra')
        a.op('addiu', 's3', 's3', 16)

        # ---- rect: a0..a3 = x0, y0, x1, y1 (exclusive)
        L('rect')
        a.op('addiu', 't0', 'zero', 1)                     # one rect of a fake blob at S_TMP-4
        a.op('sh', 't0', S_TMP - 4, 's1')
        a.op('sh', 'a0', S_TMP, 's1'); a.op('sh', 'a1', S_TMP + 2, 's1')
        a.op('sh', 'a2', S_TMP + 4, 's1'); a.op('sh', 'a3', S_TMP + 6, 's1')
        a.op('addiu', 'a0', 's1', S_TMP - 4); a.op('addu', 'a1', 'zero', 'zero'); a.op('addu', 'a2', 'zero', 'zero')
        # fall through into blob

        # ---- blob: a0 = rect list, a1 = x, a2 = y (leaf; t0-t4)
        L('blob')
        a.op('lhu', 't0', 0, 'a0'); a.op('addiu', 't1', 'a0', 4)
        L('bl_loop')
        a.op('beq', 't0', 'zero', 'bl_ret'); a.nop()
        for k, (xo, yo) in enumerate(((0, 2), (4, 6))):
            a.op('lhu', 't2', xo, 't1'); a.op('addu', 't2', 't2', 'a1'); a.op('addiu', 't2', 't2', 0x700)
            a.op('sll', 't2', 't2', 4)
            a.op('lhu', 't3', yo, 't1'); a.op('addu', 't3', 't3', 'a2'); a.op('addiu', 't3', 't3', 0x720)
            a.op('sll', 't3', 't3', 20); a.op('or', 't2', 't2', 't3')
            a.op('sw', 't2', 16 * k, 's3'); a.op('sw', 'zero', 16 * k + 4, 's3')
            a.op('addiu', 't4', 'zero', 5); a.op('sw', 't4', 16 * k + 8, 's3'); a.op('sw', 'zero', 16 * k + 12, 's3')
        a.op('addiu', 's3', 's3', 32); a.op('addiu', 't1', 't1', 8)
        a.op('beq', 'zero', 'zero', 'bl_loop')
        a.op('addiu', 't0', 't0', -1)
        L('bl_ret')
        a.op('jr', 'ra'); a.nop()

        # ---- str: a0 = ASCII string, a1 = x, a2 = y, a3 = glyph table (t5-t7, ra in v1)
        L('str')
        a.move('v1', 'ra'); a.move('t5', 'a0'); a.move('t6', 'a1')
        L('st_loop')
        a.op('lbu', 't7', 0, 't5')
        a.op('beq', 't7', 'zero', 'st_ret'); a.nop()
        a.op('sll', 't7', 't7', 2); a.op('addu', 't7', 't7', 'a3'); a.op('lw', 'a0', 0, 't7')
        a.op('beq', 'a0', 'zero', 'st_next'); a.nop()
        a.move('a1', 't6')
        a.op('jal', 'blob'); a.nop()
        a.op('lhu', 't7', 2, 'a0'); a.op('addu', 't6', 't6', 't7')
        L('st_next')
        a.op('beq', 'zero', 'zero', 'st_loop')
        a.op('addiu', 't5', 't5', 1)
        L('st_ret')
        a.op('jr', 'v1'); a.nop()

        # ---- num: a0 = value >= 0 appended in decimal at s4 (t0-t3)
        L('num')
        a.op('addiu', 't1', 's1', S_TMP + 16); a.op('addiu', 't3', 'zero', 10)
        L('nm_div')
        a.op('divu', 'a0', 't3'); a.op('mflo', 'a0'); a.op('mfhi', 't2')
        a.op('addiu', 't2', 't2', 0x30); a.op('addiu', 't1', 't1', -1); a.op('sb', 't2', 0, 't1')
        a.op('bne', 'a0', 'zero', 'nm_div'); a.nop()
        a.op('addiu', 't0', 's1', S_TMP + 16)
        L('nm_copy')
        a.op('lbu', 't2', 0, 't1'); a.op('sb', 't2', 0, 's4'); a.op('addiu', 's4', 's4', 1)
        a.op('addiu', 't1', 't1', 1)
        a.op('bne', 't1', 't0', 'nm_copy'); a.nop()
        a.op('jr', 'ra'); a.nop()

        def ch(c):
            a.op('addiu', 't2', 'zero', ord(c)); a.op('sb', 't2', 0, 's4'); a.op('addiu', 's4', 's4', 1)

        def hs_text(vreg):                               # 'x' omitted: vreg / 10 '.' vreg % 10 at s4
            a.op('addiu', 't3', 'zero', 10); a.op('divu', vreg, 't3'); a.op('mflo', 'a0'); a.op('mfhi', 's7')
            a.op('jal', 'num'); a.nop()
            ch('.')
            a.move('a0', 's7'); a.op('jal', 'num'); a.nop()

        # ---- getv: a0 = item -> v0 (t0, t1)
        L('getv')
        a.op('lw', 't0', 4, 'a0'); a.op('lbu', 't1', 8, 'a0')
        a.op('addiu', 'v0', 'zero', K_NUM); a.op('beq', 't1', 'v0', 'gv_u16'); a.nop()
        a.op('addiu', 'v0', 'zero', K_SNUM); a.op('beq', 't1', 'v0', 'gv_s16'); a.nop()
        a.op('addiu', 'v0', 'zero', K_SUD); a.op('beq', 't1', 'v0', 'gv_s16'); a.nop()
        a.op('addiu', 'v0', 'zero', K_MS); a.op('beq', 't1', 'v0', 'gv_s8'); a.nop()
        a.op('jr', 'ra'); a.op('lbu', 'v0', 0, 't0')
        L('gv_u16')
        a.op('jr', 'ra'); a.op('lhu', 'v0', 0, 't0')
        L('gv_s16')
        a.op('jr', 'ra'); a.op('lh', 'v0', 0, 't0')
        L('gv_s8')
        a.op('jr', 'ra'); a.op('lb', 'v0', 0, 't0')

        # ---- menu (s0 cfg, s1 state, s3 packet)
        L('menu')
        a.move('s6', 'ra')
        a.li('t8', NAVY); a.op('jal', 'color'); a.nop()
        for reg, v in zip(('a0', 'a1', 'a2', 'a3'), BOX):
            a.op('addiu', reg, 'zero', v)
        a.op('jal', 'rect'); a.nop()
        a.li('t8', CYAN); a.op('jal', 'color'); a.nop()
        a.li('a0', title); a.op('addiu', 'a1', 'zero', X_LABEL); a.op('addiu', 'a2', 'zero', Y_TITLE)
        a.op('jal', 'blob'); a.nop()
        for k, fb in enumerate(footer):
            a.li('a0', fb); a.op('addiu', 'a1', 'zero', X_LABEL); a.op('addiu', 'a2', 'zero', Y_FOOT + 20 * k)
            a.op('jal', 'blob'); a.nop()
        a.op('addu', 's2', 'zero', 'zero')                  # item number
        L('mn_item')
        a.li('t8', WHITE); a.li('t0', YELLOW)
        a.op('lbu', 't1', S_CUR, 's1'); a.op('xor', 't1', 't1', 's2'); a.op('movz', 't8', 't0', 't1')
        a.op('jal', 'color'); a.nop()
        a.op('addiu', 't0', 'zero', ITEM_SIZE); a.op('mult', 's2', 't0'); a.op('mflo', 't0')
        a.li('s7', itab); a.op('addu', 's7', 's7', 't0')    # s7 = item (kept in a stack slot over hs_text)
        a.op('sw', 's7', S_TMP + 20, 's1')
        a.op('addiu', 't0', 'zero', DY); a.op('mult', 's2', 't0'); a.op('mflo', 't0')
        a.op('addiu', 't0', 't0', Y_ITEM); a.op('sw', 't0', S_TMP + 24, 's1')
        a.op('lw', 'a0', 0, 's7'); a.op('addiu', 'a1', 'zero', X_LABEL); a.move('a2', 't0')
        a.op('jal', 'blob'); a.nop()
        a.move('a0', 's7'); a.op('jal', 'getv'); a.nop()
        a.op('lbu', 't1', 8, 's7')
        a.op('bne', 't1', 'zero', 'mn_text'); a.nop()
        a.op('lw', 't0', 16, 's7'); a.op('sll', 'v0', 'v0', 2); a.op('addu', 't0', 't0', 'v0')
        a.op('lw', 'a0', 0, 't0'); a.op('addiu', 'a1', 'zero', X_VALUE); a.op('lw', 'a2', S_TMP + 24, 's1')
        a.op('jal', 'blob'); a.nop()
        a.op('beq', 'zero', 'zero', 'mn_next'); a.nop()
        L('mn_text')
        a.op('addiu', 's4', 's1', S_VBUF)
        a.op('addiu', 't2', 'zero', K_COOL); a.op('bne', 't1', 't2', 'mn_ms'); a.nop()
        ch('\x7f'); a.op('sll', 'v0', 'v0', 2)
        a.op('beq', 'zero', 'zero', 'mn_numms'); a.nop()
        L('mn_ms')
        a.op('addiu', 't2', 'zero', K_MS); a.op('bne', 't1', 't2', 'mn_sud'); a.nop()
        a.op('sll', 'v0', 'v0', 2)
        a.op('blez', 'v0', 'mn_neg'); a.nop()
        ch('+')
        L('mn_neg')
        a.op('bgez', 'v0', 'mn_numms'); a.nop()
        ch('-'); a.op('subu', 'v0', 'zero', 'v0')
        L('mn_numms')
        a.move('a0', 'v0'); a.op('jal', 'num'); a.nop()
        ch('m'); ch('s')
        a.op('beq', 'zero', 'zero', 'mn_draw'); a.nop()
        L('mn_sud')
        a.op('addiu', 't2', 'zero', K_SUD); a.op('bne', 't1', 't2', 'mn_snum'); a.nop()
        a.op('addiu', 't2', 'zero', SUDDEN_OFF); a.op('bne', 'v0', 't2', 'mn_sud_val'); a.nop()
        ch('O'); ch('F'); ch('F')
        a.op('beq', 'zero', 'zero', 'mn_draw'); a.nop()
        L('mn_sud_val')
        a.op('blez', 'v0', 'mn_sneg'); a.nop()
        ch('+')
        a.op('beq', 'zero', 'zero', 'mn_snum_go'); a.nop()
        L('mn_snum')
        a.op('addiu', 't2', 'zero', K_SNUM); a.op('bne', 't1', 't2', 'mn_plain'); a.nop()
        L('mn_sneg')
        a.op('bgez', 'v0', 'mn_snum_go'); a.nop()
        ch('-'); a.op('subu', 'v0', 'zero', 'v0')
        L('mn_snum_go')
        a.move('a0', 'v0'); a.op('jal', 'num'); a.nop()
        a.op('beq', 'zero', 'zero', 'mn_draw'); a.nop()
        L('mn_plain')
        a.move('a0', 'v0'); a.op('jal', 'num'); a.nop()
        a.op('lbu', 't1', 8, 's7'); a.op('addiu', 't2', 'zero', K_PCT)
        a.op('bne', 't1', 't2', 'mn_draw'); a.nop()
        ch('%')
        L('mn_draw')
        a.op('sb', 'zero', 0, 's4')
        a.op('addiu', 'a0', 's1', S_VBUF); a.op('addiu', 'a1', 'zero', X_VALUE); a.op('lw', 'a2', S_TMP + 24, 's1')
        a.li('a3', small); a.op('jal', 'str'); a.nop()
        L('mn_next')
        a.op('addiu', 's2', 's2', 1); a.op('slti', 't0', 's2', len(ITEMS))
        a.op('bne', 't0', 'zero', 'mn_item'); a.nop()
        # last auto hi-speed: "BPM 150  x4.0"
        a.op('lhu', 't0', S_LASTBPM, 's1')
        a.op('beq', 't0', 'zero', 'mn_ret'); a.nop()
        a.li('t8', GRAY); a.op('jal', 'color'); a.nop()
        a.li('a0', info); a.op('addiu', 'a1', 'zero', X_LABEL); a.op('addiu', 'a2', 'zero', Y_INFO)
        a.op('jal', 'blob'); a.nop()
        a.op('addiu', 's4', 's1', S_VBUF)
        ch('B'); ch('P'); ch('M'); ch(' ')
        a.op('lhu', 'a0', S_LASTBPM, 's1'); a.op('jal', 'num'); a.nop()
        ch(' '); ch(' '); ch('x')
        a.op('lbu', 'v0', S_LASTHS, 's1'); hs_text('v0')
        a.op('sb', 'zero', 0, 's4')
        a.op('addiu', 'a0', 's1', S_VBUF); a.op('addiu', 'a1', 'zero', X_VALUE); a.op('addiu', 'a2', 'zero', Y_INFO)
        a.li('a3', small); a.op('jal', 'str'); a.nop()
        L('mn_ret')
        a.op('jr', 's6'); a.nop()

        # ---- option screen label: native-style outlined pop'n digits ('×4.0'; native digits hidden in beam)
        L('optlabel')
        a.move('s6', 'ra')
        a.op('addiu', 's4', 's1', S_VBUF)
        ch('x')
        a.op('lbu', 'v0', C_HS1, 's0'); hs_text('v0')
        a.op('sb', 'zero', 0, 's4')
        a.li('t8', BLACK); a.op('jal', 'color'); a.nop()
        a.op('addiu', 'a0', 's1', S_VBUF); a.op('addiu', 'a1', 'zero', HS_LABEL_XY[0] - 3)
        a.op('addiu', 'a2', 'zero', HS_LABEL_XY[1] - 3)
        a.li('a3', big_out); a.op('jal', 'str'); a.nop()
        a.li('t8', 0x80fff618); a.op('jal', 'color'); a.nop()
        a.op('addiu', 'a0', 's1', S_VBUF); a.op('addiu', 'a1', 'zero', HS_LABEL_XY[0])
        a.op('addiu', 'a2', 'zero', HS_LABEL_XY[1])
        a.li('a3', big); a.op('jal', 'str'); a.nop()
        a.op('jr', 's6'); a.nop()

        # ---- playcover: SUDDEN+ (-270..+90 -> val+287 units) / ROOF (0..400 units) and LIFT (-200..0 -> -val units)
        # Classic 4:3 scale: 389 units = 338 px (Y_JUDGE), i.e. px = (units * 222) >> 8 (222 = 256 - 32 - 2).
        L('playcover')
        a.move('s6', 'ra')
        a.op('lhu', 's4', C_ROOF, 's0')                     # s4 = active top cover in pop'n units (0..400)
        a.op('addu', 's7', 'zero', 'zero')                  # s7 = 1 if SUDDEN+ dominates (cyan bar), else 0 (gray)
        a.op('lbu', 't0', S_SUD_ON, 's1')
        a.op('beq', 't0', 'zero', 'pc_top'); a.nop()
        a.op('lh', 't1', C_SUDDEN, 's0')
        a.op('addiu', 't2', 'zero', SUDDEN_OFF)
        a.op('beq', 't1', 't2', 'pc_top'); a.nop()
        a.op('addiu', 't1', 't1', 287)                      # SUDDEN+ units = val + 287 (17..377)
        a.op('slt', 't2', 's4', 't1')
        a.op('beq', 't2', 'zero', 'pc_top'); a.nop()
        a.move('s4', 't1'); a.op('addiu', 's7', 'zero', 1)
        L('pc_top')
        a.op('blez', 's4', 'pc_lift'); a.nop()
        # top_y = (s4 * 222) >> 8  (222 = 256 - 32 - 2; 389 -> 337 px, 400 -> 346 px covering judge line 338)
        a.op('sll', 't0', 's4', 5); a.op('sll', 't1', 's4', 1); a.op('addu', 't0', 't0', 't1')
        a.op('sll', 's4', 's4', 8); a.op('subu', 's4', 's4', 't0'); a.op('srl', 's4', 's4', 8)
        a.op('slti', 't0', 's4', 2); a.op('addiu', 't1', 'zero', 2); a.op('movn', 's4', 't1', 't0')
        a.li('t8', BLACK); a.op('jal', 'color'); a.nop()
        a.op('addiu', 'a0', 'zero', LANE_X0); a.op('addu', 'a1', 'zero', 'zero')
        a.op('addiu', 'a2', 'zero', LANE_X1); a.move('a3', 's4')
        a.op('jal', 'rect'); a.nop()
        a.li('t8', GRAY); a.li('t0', CYAN); a.op('movn', 't8', 't0', 's7')
        a.op('jal', 'color'); a.nop()
        a.op('addiu', 'a0', 'zero', LANE_X0); a.op('addiu', 'a1', 's4', -2)
        a.op('addiu', 'a2', 'zero', LANE_X1); a.move('a3', 's4')
        a.op('jal', 'rect'); a.nop()
        L('pc_lift')
        a.op('addu', 's7', 'zero', 'zero')                  # s7 = lift_px (for FAST/SLOW Y offset)
        a.op('lh', 's4', C_LIFT, 's0'); a.op('subu', 's4', 'zero', 's4')   # s4 = -LIFT (0..200)
        a.op('blez', 's4', 'pc_fs'); a.nop()
        a.op('sll', 't0', 's4', 5); a.op('sll', 't1', 's4', 1); a.op('addu', 't0', 't0', 't1')
        a.op('sll', 's4', 's4', 8); a.op('subu', 's4', 's4', 't0'); a.op('srl', 's4', 's4', 8)
        a.move('s7', 's4')
        a.op('addiu', 't0', 'zero', Y_JUDGE); a.op('subu', 's4', 't0', 's4')   # s4 = lifted judge Y
        a.li('t8', BLACK); a.op('jal', 'color'); a.nop()
        a.op('addiu', 'a0', 'zero', LANE_X0); a.op('addiu', 'a1', 's4', 10)
        a.op('addiu', 'a2', 'zero', LANE_X1); a.op('addiu', 'a3', 'zero', 370)
        a.op('jal', 'rect'); a.nop()
        # Per-zone (Left / Center / Right) FAST / SLOW indicators right above each judgment column
        # Enable GS alpha blending (PRIM = 0x246, ABE=1) for smooth fade-out synced with judgment text.
        L('pc_fs')
        a.op('addiu', 't0', 'zero', 0x246); ad('t0', 0, 0)
        a.op('addiu', 's4', 'zero', FS_Y); a.op('subu', 's4', 's4', 's7')
        a.op('slti', 't1', 's4', 8); a.op('addiu', 't2', 'zero', 8); a.op('movn', 's4', 't2', 't1')
        for z, zx in enumerate(FS_ZONE_X):
            a.op('lbu', 't0', S_FS_DIR + z, 's1')
            a.op('beq', 't0', 'zero', f'pc_fs_next{z}'); a.nop()
            a.op('lw', 't1', S_FS_FRAME + 4 * z, 's1'); a.op('subu', 't1', 's2', 't1')
            a.op('sltiu', 't2', 't1', FS_DUR)
            a.op('beq', 't2', 'zero', f'pc_fs_next{z}'); a.nop()
            # Compute alpha (0x80 during 0..FS_FADE-1, then linear fade (FS_DUR - age) * 12 down to 0)
            a.op('addiu', 's7', 'zero', 0x80)
            a.op('sltiu', 't2', 't1', FS_FADE)
            a.op('bne', 't2', 'zero', f'pc_fa{z}'); a.nop()
            a.op('addiu', 't2', 'zero', FS_DUR); a.op('subu', 't2', 't2', 't1')  # 1..10
            a.op('sll', 's7', 't2', 3); a.op('sll', 't2', 't2', 2); a.op('addu', 's7', 's7', 't2')  # *12
            L(f'pc_fa{z}')
            a.op('sll', 's7', 's7', 24)
            a.op('addiu', 't1', 'zero', 1); a.op('bne', 't0', 't1', f'pc_slow{z}'); a.nop()
            a.li('t8', 0x00602000); a.op('or', 't8', 't8', 's7'); a.op('jal', 'color'); a.nop()
            a.li('a0', fs_fast_out); a.op('addiu', 'a1', 'zero', zx - fast_hw - 1); a.op('addiu', 'a2', 's4', -1)
            a.op('jal', 'blob'); a.nop()
            a.li('t8', 0x00ffffa0); a.op('or', 't8', 't8', 's7'); a.op('jal', 'color'); a.nop()
            a.li('a0', fs_fast); a.op('addiu', 'a1', 'zero', zx - fast_hw); a.move('a2', 's4')
            a.op('jal', 'blob'); a.nop()
            a.op('beq', 'zero', 'zero', f'pc_fs_next{z}'); a.nop()
            L(f'pc_slow{z}')
            a.li('t8', 0x00000060); a.op('or', 't8', 't8', 's7'); a.op('jal', 'color'); a.nop()
            a.li('a0', fs_slow_out); a.op('addiu', 'a1', 'zero', zx - slow_hw - 1); a.op('addiu', 'a2', 's4', -1)
            a.op('jal', 'blob'); a.nop()
            a.li('t8', 0x008080ff); a.op('or', 't8', 't8', 's7'); a.op('jal', 'color'); a.nop()
            a.li('a0', fs_slow); a.op('addiu', 'a1', 'zero', zx - slow_hw); a.move('a2', 's4')
            a.op('jal', 'blob'); a.nop()
            L(f'pc_fs_next{z}')
        a.op('addiu', 't0', 'zero', 0x206); ad('t0', 0, 0)
        L('pc_ret')
        a.op('jr', 's6'); a.nop()

        # ---- finish: GIF tag (A+D, EOP) and DMA to the GIF (waits for VIF1 / GIF idle like the 13 patch)
        L('finish')
        a.op('subu', 't0', 's3', 's5'); a.op('srl', 't0', 't0', 4)     # qwords incl. the tag
        a.op('addiu', 't1', 't0', -1); a.op('ori', 't1', 't1', 0x8000)
        a.op('sw', 't1', 0, 's5'); a.op('lui', 't1', 0x1000); a.op('sw', 't1', 4, 's5')
        a.op('addiu', 't1', 'zero', 0xe); a.op('sw', 't1', 8, 's5'); a.op('sw', 'zero', 12, 's5')
        a.op('sync')

        def wait(reg_base, lab):
            a.li('t2', 0x100000)
            L(lab)
            a.op('lw', 't3', 0, reg_base); a.op('andi', 't3', 't3', 0x100)
            a.op('beq', 't3', 'zero', lab + '_ok'); a.nop()
            a.op('addiu', 't2', 't2', -1)
            a.op('bne', 't2', 'zero', lab); a.nop()
            L(lab + '_ok')
        a.li('t4', 0x10009000); wait('t4', 'fn_w1')
        a.li('t4', 0x1000a000); wait('t4', 'fn_w2')
        a.li('t1', pkt & 0x1fffffff); a.op('sw', 't1', 0x10, 't4'); a.op('sw', 't0', 0x20, 't4')
        a.op('sync')
        a.op('addiu', 't1', 'zero', 0x101); a.op('sw', 't1', 0, 't4')
        a.op('sync')
        wait('t4', 'fn_w3')
        a.op('jr', 'ra'); a.nop()

        # ======== music select frame handler wrapper: stamps S_SEL = GP_FRAME and clears S_RETRY
        L('sel')
        a.op('lui', 'at', _hi(st + S_SEL))
        a.op('lw', 't0', GP_FRAME, 'gp')
        a.op('sw', 't0', _lo(st + S_SEL), 'at')
        a.op('lui', 'at', _hi(st + S_RETRY))
        a.op('sb', 'zero', _lo(st + S_RETRY), 'at')
        a.op('j', SEL_HANDLER); a.nop()

        # ======== main-loop pad hook (jal at 0x142dc0, right after 0x142860 and BEFORE 0x13e800):
        # Handles MOD menu input on music select and zeroes ALL pad buffers BEFORE 0x13e800 copies them
        # into secondary buffers, so no select-screen task can ever see a button press.
        SREGS = ['ra', 's0', 's1', 's2']
        L('pad_hook')
        save(SREGS, 0x40)
        lcfg('s0'); lst('s1')
        a.op('lw', 't0', GP_FRAME, 'gp')
        a.op('lw', 't1', S_SEL, 's1'); a.op('subu', 't1', 't0', 't1'); a.op('sltiu', 't1', 't1', 3)
        a.op('beq', 't1', 'zero', 'sl_ret'); a.nop()
        a.li('t9', POPN_ALL)
        a.op('lhu', 't1', 2, 't9'); a.op('lhu', 't2', 0, 't9'); a.op('lhu', 't3', 6, 't9')
        a.op('andi', 't4', 't1', COMBO); a.op('xori', 't4', 't4', COMBO); a.op('sltiu', 't4', 't4', 1)
        a.op('lbu', 't5', S_PREV, 's1'); a.op('sb', 't4', S_PREV, 's1')
        a.op('beq', 't4', 'zero', 'sl_nocombo'); a.nop()
        a.op('bne', 't5', 'zero', 'sl_nocombo'); a.nop()
        a.op('lbu', 't6', S_OPEN, 's1'); a.op('xori', 't6', 't6', 1); a.op('sb', 't6', S_OPEN, 's1')
        a.op('beq', 'zero', 'zero', 'sl_zero'); a.nop()
        L('sl_nocombo')
        a.op('lbu', 't6', S_OPEN, 's1')
        a.op('beq', 't6', 'zero', 'sl_ret'); a.nop()
        a.op('or', 's2', 't2', 't3')                         # pressed or repeat
        a.op('andi', 't7', 't2', B_RED)
        a.op('beq', 't7', 'zero', 'sl_cur'); a.nop()
        a.op('beq', 'zero', 'zero', 'sl_zero')
        a.op('sb', 'zero', S_OPEN, 's1')
        L('sl_cur')
        a.op('lbu', 't7', S_CUR, 's1')
        a.op('andi', 't8', 's2', B_GL); a.op('beq', 't8', 'zero', 'sl_c1'); a.nop()
        a.op('addiu', 't7', 't7', -1); a.op('bgez', 't7', 'sl_c1'); a.nop()
        a.op('addiu', 't7', 'zero', len(ITEMS) - 1)
        L('sl_c1')
        a.op('andi', 't8', 's2', B_GR); a.op('beq', 't8', 'zero', 'sl_c2'); a.nop()
        a.op('addiu', 't7', 't7', 1); a.op('slti', 't8', 't7', len(ITEMS))
        a.op('bne', 't8', 'zero', 'sl_c2'); a.nop()
        a.op('addu', 't7', 'zero', 'zero')
        L('sl_c2')
        a.op('sb', 't7', S_CUR, 's1')
        a.op('andi', 't8', 't1', COMBO); a.op('addiu', 'v0', 't8', -1); a.op('and', 'v0', 'v0', 't8')
        a.op('bne', 'v0', 'zero', 'sl_zero'); a.nop()          # two or more of 2/4/6/8 held: no change
        a.op('addiu', 't0', 'zero', ITEM_SIZE); a.op('mult', 't7', 't0'); a.op('mflo', 't0')
        a.li('a0', itab); a.op('addu', 'a0', 'a0', 't0')
        a.op('lbu', 't4', 14, 'a0'); a.op('lbu', 't5', 15, 'a0')
        a.op('addu', 'a1', 'zero', 'zero')
        for bit, reg, sign in ((B_BL, 't4', -1), (B_BR, 't4', 1), (B_YL, 't5', -1), (B_YR, 't5', 1)):
            lab = 'sl_d%x' % bit
            a.op('andi', 't8', 's2', bit); a.op('beq', 't8', 'zero', lab); a.nop()
            a.op('addu' if sign > 0 else 'subu', 'a1', 'a1', reg)
            L(lab)
        a.op('beq', 'a1', 'zero', 'sl_zero'); a.nop()
        # value + a1 (enum: wrap, number: clamp)
        a.op('jal', 'getv'); a.nop()
        a.op('lw', 't0', 4, 'a0'); a.op('lbu', 't1', 8, 'a0')
        a.op('lh', 't2', 10, 'a0'); a.op('lh', 't3', 12, 'a0')
        a.op('addu', 'v0', 'v0', 'a1')
        a.op('bne', 't1', 'zero', 'sl_clamp'); a.nop()
        a.op('slt', 't4', 'v0', 't2'); a.op('movn', 'v0', 't3', 't4')
        a.op('slt', 't4', 't3', 'v0')
        a.op('beq', 'zero', 'zero', 'sl_store')
        a.op('movn', 'v0', 't2', 't4')
        L('sl_clamp')
        a.op('slt', 't4', 'v0', 't2'); a.op('movn', 'v0', 't2', 't4')
        a.op('slt', 't4', 't3', 'v0'); a.op('movn', 'v0', 't3', 't4')
        L('sl_store')
        a.op('addiu', 't4', 'zero', K_NUM); a.op('beq', 't1', 't4', 'sl_sh'); a.nop()
        a.op('addiu', 't4', 'zero', K_SNUM); a.op('beq', 't1', 't4', 'sl_sh'); a.nop()
        a.op('addiu', 't4', 'zero', K_SUD); a.op('beq', 't1', 't4', 'sl_sh'); a.nop()
        a.op('beq', 'zero', 'zero', 'sl_zero')
        a.op('sb', 'v0', 0, 't0')
        L('sl_sh')
        a.op('beq', 'zero', 'zero', 'sl_zero')
        a.op('sh', 'v0', 0, 't0')
        L('sl_zero')                                         # no task on the select screen sees any button
        a.li('t9', POPN_PAD)
        for k in range(0, 0x30, 8):
            a.op('sd', 'zero', k, 't9')
        L('sl_ret')
        a.op('jal', PAD_ORIG); a.nop()
        restore(SREGS, 0x40)
        a.op('jr', 'ra'); a.nop()

        # ======== option screen input wrapper (jal 0x147b60 sites): blue = P1 hi-speed in 0.1 steps
        L('opt')
        save(SREGS, 0x40)
        lcfg('s0'); lst('s1')
        a.op('lw', 't0', GP_FRAME, 'gp')
        a.op('lw', 't1', S_OPT, 's1'); a.op('sw', 't0', S_OPT, 's1')
        # On the first frame entering the option screen in auto mode, pre-fill C_HS1 & OPT_WORD
        # with the nearest 0.1 hi-speed for the selected song's main BPM so the player can adjust it.
        if bpm_tab is not None and bpm_count > 0:
            a.op('subu', 't1', 't0', 't1'); a.op('sltiu', 't1', 't1', 3)
            a.op('bne', 't1', 'zero', 'op_auto_done'); a.nop()
            a.op('lbu', 't1', C_MODE, 's0')
            a.op('beq', 't1', 'zero', 'op_auto_done'); a.nop()
            a.li('t2', CUR_SONG_ID); a.op('lw', 't2', 0, 't2')
            a.op('sltiu', 't3', 't2', bpm_count)
            a.op('beq', 't3', 'zero', 'op_auto_done'); a.nop()
            # bpm_tab entry = 3 x u16 (main, max, min) -> offset = song_id * 6 + (mode - 1) * 2
            a.op('sll', 't3', 't2', 2); a.op('sll', 't2', 't2', 1); a.op('addu', 't2', 't2', 't3')
            a.op('addiu', 't1', 't1', -1); a.op('sll', 't1', 't1', 1); a.op('addu', 't2', 't2', 't1')
            a.li('t3', bpm_tab); a.op('addu', 't3', 't3', 't2')
            a.op('lhu', 't9', 0, 't3')
            a.op('blez', 't9', 'op_auto_done'); a.nop()
            a.op('lhu', 'v0', C_TARGET, 's0')                # hs = (target * 20 / bpm + 1) / 2
            a.op('sll', 'v1', 'v0', 4); a.op('sll', 'v0', 'v0', 2); a.op('addu', 'v0', 'v0', 'v1')
            a.op('divu', 'v0', 't9'); a.op('mflo', 'v0')
            a.op('addiu', 'v0', 'v0', 1); a.op('srl', 't4', 'v0', 1)
            a.op('slti', 'v0', 't4', 10); a.op('addiu', 'v1', 'zero', 10); a.op('movn', 't4', 'v1', 'v0')
            a.op('slti', 'v0', 't4', 101); a.op('addiu', 'v1', 'zero', 100); a.op('movz', 't4', 'v1', 'v0')
            a.op('sb', 't4', C_HS1, 's0')
            a.op('sb', 't4', S_LASTHS, 's1'); a.op('sh', 't9', S_LASTBPM, 's1')
            a.op('addiu', 'v0', 'zero', 1); a.op('sb', 'v0', S_OPT_AUTO, 's1')
            # Sync OPT_WORD native hi-speed bit to nearest lower native step
            a.op('addiu', 't6', 't4', -15); a.op('slt', 'v0', 't6', 'zero'); a.op('movn', 't6', 'zero', 'v0')
            a.op('addiu', 'v0', 'zero', 5); a.op('divu', 't6', 'v0'); a.op('mflo', 't6')
            a.op('slti', 'v0', 't6', 10); a.op('addiu', 'v1', 'zero', 9); a.op('movz', 't6', 'v1', 'v0')
            a.op('addiu', 't5', 'zero', 4); a.op('sllv', 't5', 't5', 't6')
            a.li('t7', OPT_WORD); a.op('lw', 'v0', 0, 't7')
            a.op('addiu', 'v1', 'zero', -0x1ffd); a.op('and', 'v0', 'v0', 'v1'); a.op('or', 'v0', 'v0', 't5')
            a.op('sw', 'v0', 0, 't7')
            L('op_auto_done')
        # Always keep OPT_WORD native hi-speed bit non-zero while C_HS1 != 0 so the game renders
        # the 'HI-SPEED' capsule (not 'HI-SPEED OFF') cleanly underneath our '×X.Y' label.
        a.op('lbu', 't4', C_HS1, 's0')
        a.op('beq', 't4', 'zero', 'op_sync_done'); a.nop()
        a.op('addiu', 't6', 't4', -15); a.op('slt', 'v0', 't6', 'zero'); a.op('movn', 't6', 'zero', 'v0')
        a.op('addiu', 'v0', 'zero', 5); a.op('divu', 't6', 'v0'); a.op('mflo', 't6')
        a.op('slti', 'v0', 't6', 10); a.op('addiu', 'v1', 'zero', 9); a.op('movz', 't6', 'v1', 'v0')
        a.op('addiu', 't5', 'zero', 4); a.op('sllv', 't5', 't5', 't6')
        a.li('t7', OPT_WORD); a.op('lw', 'v0', 0, 't7')
        a.op('addiu', 'v1', 'zero', -0x1ffd); a.op('and', 'v0', 'v0', 'v1'); a.op('or', 'v0', 'v0', 't5')
        a.op('sw', 'v0', 0, 't7')
        L('op_sync_done')
        a.li('t9', POPN_ALL)
        a.op('lhu', 't1', 2, 't9'); a.op('lhu', 't2', 0, 't9')
        a.op('andi', 't1', 't1', B_BL | B_BR); a.op('andi', 't2', 't2', B_BL | B_BR)
        a.op('addu', 'a1', 'zero', 'zero')
        a.op('addiu', 'v0', 'zero', B_BL); a.op('bne', 't1', 'v0', 'op_d1'); a.nop()
        a.op('addiu', 'a1', 'zero', -1)
        L('op_d1')
        a.op('addiu', 'v0', 'zero', B_BR); a.op('bne', 't1', 'v0', 'op_d2'); a.nop()
        a.op('addiu', 'a1', 'zero', 1)
        L('op_d2')
        a.op('beq', 'a1', 'zero', 'op_reset'); a.nop()
        a.op('lbu', 't3', S_REP, 's1')
        a.op('beq', 't2', 'zero', 'op_hold'); a.nop()
        a.op('beq', 'zero', 'zero', 'op_step')
        a.op('addu', 't3', 'zero', 'zero')
        L('op_hold')
        a.op('addiu', 't3', 't3', 1); a.op('slti', 'v0', 't3', REP_DELAY)
        a.op('bne', 'v0', 'zero', 'op_save'); a.nop()
        a.op('addiu', 't3', 't3', -REP_INT)
        L('op_step')
        a.op('lbu', 't4', C_HS1, 's0')
        a.op('bgtz', 'a1', 'op_inc'); a.nop()
        a.op('addiu', 't4', 't4', -1)                          # down: OFF -> 10.0, 1.0 -> OFF
        a.op('slt', 'v0', 't4', 'zero'); a.op('addiu', 'v1', 'zero', 100); a.op('movn', 't4', 'v1', 'v0')
        a.op('xori', 'v0', 't4', 9); a.op('movz', 't4', 'zero', 'v0')
        a.op('beq', 'zero', 'zero', 'op_set'); a.nop()
        L('op_inc')
        a.op('addiu', 't4', 't4', 1)                           # up: OFF -> 1.0, 10.0 -> OFF
        a.op('xori', 'v0', 't4', 1); a.op('addiu', 'v1', 'zero', 10); a.op('movz', 't4', 'v1', 'v0')
        a.op('xori', 'v0', 't4', 101); a.op('movz', 't4', 'zero', 'v0')
        L('op_set')
        a.op('sb', 't4', C_HS1, 's0')
        a.op('addu', 't5', 'zero', 'zero')                   # the game's option bits: nearest lower step
        a.op('beq', 't4', 'zero', 'op_word'); a.nop()
        a.op('addiu', 't6', 't4', -15); a.op('slt', 'v0', 't6', 'zero'); a.op('movn', 't6', 'zero', 'v0')
        a.op('addiu', 'v0', 'zero', 5); a.op('divu', 't6', 'v0'); a.op('mflo', 't6')
        a.op('slti', 'v0', 't6', 10); a.op('addiu', 'v1', 'zero', 9); a.op('movz', 't6', 'v1', 'v0')
        a.op('addiu', 't5', 'zero', 4); a.op('sllv', 't5', 't5', 't6')
        L('op_word')
        a.li('t7', OPT_WORD); a.op('lw', 'v0', 0, 't7')
        a.op('addiu', 'v1', 'zero', -0x1ffd); a.op('and', 'v0', 'v0', 'v1'); a.op('or', 'v0', 'v0', 't5')
        a.op('sw', 'v0', 0, 't7')
        L('op_save')
        a.op('beq', 'zero', 'zero', 'op_clear')
        a.op('sb', 't3', S_REP, 's1')
        L('op_reset')
        a.op('sb', 'zero', S_REP, 's1')
        L('op_clear')                                        # the game's own blue actions: none
        a.li('t7', POPN_PAD); a.op('addiu', 't8', 'zero', 12)
        L('op_cl')
        a.op('lhu', 'v0', 0, 't7'); a.op('andi', 'v0', 'v0', 0xffff & ~(B_BL | B_BR)); a.op('sh', 'v0', 0, 't7')
        a.op('addiu', 't8', 't8', -1)
        a.op('bne', 't8', 'zero', 'op_cl')
        a.op('addiu', 't7', 't7', 2)
        # Sync the native P1 HI-SPEED white-outlined label object (0x1aa241c): state 2 = ON, state 7 = OFF.
        a.li('t7', OPT_HS_OBJ); a.op('lw', 's2', 0, 't7')
        a.op('beq', 's2', 'zero', 'op_ui_done'); a.nop()
        a.move('a0', 's2'); a.op('jal', OPT_OBJ_GET); a.nop()
        a.op('beq', 'v0', 'zero', 'op_ui_done'); a.nop()
        a.op('lw', 't0', 0x64, 'v0')
        a.op('addiu', 't1', 'zero', 7)
        a.op('lbu', 't4', C_HS1, 's0')
        a.op('beq', 't4', 'zero', 'op_ui_off'); a.nop()
        a.op('bne', 't0', 't1', 'op_ui_done'); a.nop()
        a.move('a0', 's2'); a.op('jal', OPT_OBJ_SHOW); a.op('addiu', 'a1', 'zero', 2)
        a.op('beq', 'zero', 'zero', 'op_ui_done'); a.nop()
        L('op_ui_off')
        a.op('beq', 't0', 't1', 'op_ui_done'); a.nop()
        a.move('a0', 's2'); a.op('jal', OPT_OBJ_HIDE); a.op('addiu', 'a1', 'zero', 7)
        L('op_ui_done')
        a.op('jal', OPT_INPUT); a.nop()
        restore(SREGS, 0x40)
        a.op('jr', 'ra'); a.nop()

        # ======== speed (jal at 0x175830; its delay slot already stored the game's double at (s2)).
        # s4 = player, s2 = the player's speed double.  Free: v0 v1 a0 a2 a3 t0-t9; must return a1 = 0x1aa0000.
        L('speed')
        a.op('lui', 'a1', 0x1aa)
        lcfg('t0'); lst('t1')
        a.op('sll', 't2', 's4', 2); a.op('addu', 't2', 't2', 's4'); a.op('addu', 't2', 't2', 't0')
        a.op('lbu', 't2', C_HS1, 't2')                       # P1 C_HS1, P2 C_HS2 (= C_HS1 + 5)
        a.op('lbu', 'a3', C_MODE, 't0')
        a.op('beq', 'a3', 'zero', 'sp_have'); a.nop()
        # If the player opened the option screen for this song, keep the value shown/adjusted there.
        a.op('lbu', 't3', S_OPT_AUTO, 't1')
        a.op('beq', 't3', 'zero', 'sp_calc_auto'); a.nop()
        a.op('sb', 'zero', S_OPT_AUTO, 't1')
        a.op('beq', 'zero', 'zero', 'sp_have'); a.nop()
        L('sp_calc_auto')
        # auto: 1 = MAIN BPM (longest played), 2 = MAX BPM, 3 = MIN BPM
        a.op('lw', 't4', GP_BPMS, 'gp')
        a.op('beq', 't4', 'zero', 'sp_have'); a.nop()
        a.op('lh', 't5', 0x408, 't4')
        a.op('blez', 't5', 'sp_have'); a.nop()
        a.op('lw', 't6', 0x428, 't4'); a.op('srl', 't6', 't6', 2)
        a.op('addiu', 't7', 't4', 8)
        a.op('addu', 't8', 'zero', 'zero'); a.op('addu', 't9', 'zero', 'zero')
        a.op('addiu', 'v0', 'zero', 1); a.op('beq', 'a3', 'v0', 'sp_loop'); a.nop()
        a.op('addiu', 'v0', 'zero', 2); a.op('beq', 'a3', 'v0', 'sp_max_loop'); a.nop()
        # mode 3: MIN BPM
        a.li('t9', 0x7fff)
        L('sp_min_loop')
        a.op('lh', 'v0', 0xc, 't7')
        a.op('blez', 'v0', 'sp_min_skip'); a.nop()
        a.op('slt', 'a2', 'v0', 't9'); a.op('movn', 't9', 'v0', 'a2')
        L('sp_min_skip')
        a.op('addiu', 't5', 't5', -1)
        a.op('bgtz', 't5', 'sp_min_loop')
        a.op('addiu', 't7', 't7', 0x10)
        a.li('v0', 0x7fff); a.op('beq', 't9', 'v0', 'sp_have'); a.nop()
        a.op('beq', 'zero', 'zero', 'sp_bpm_ok'); a.nop()
        # mode 2: MAX BPM
        L('sp_max_loop')
        a.op('lh', 'v0', 0xc, 't7')
        a.op('slt', 'a2', 't9', 'v0'); a.op('movn', 't9', 'v0', 'a2')
        a.op('addiu', 't5', 't5', -1)
        a.op('bgtz', 't5', 'sp_max_loop')
        a.op('addiu', 't7', 't7', 0x10)
        a.op('beq', 'zero', 'zero', 'sp_bpm_ok'); a.nop()
        # mode 1: MAIN BPM (longest played)
        L('sp_loop')
        a.op('lw', 'v0', 8, 't7')
        a.op('addiu', 't5', 't5', -1)
        a.op('beq', 't5', 'zero', 'sp_last')
        a.move('v1', 't6')
        a.op('lw', 'v1', 0x18, 't7')
        L('sp_last')
        a.op('subu', 'v0', 'v1', 'v0')
        a.op('slt', 'a2', 't8', 'v0')
        a.op('beq', 'a2', 'zero', 'sp_skip'); a.nop()
        a.move('t8', 'v0'); a.op('lh', 't9', 0xc, 't7')
        L('sp_skip')
        a.op('bgtz', 't5', 'sp_loop')
        a.op('addiu', 't7', 't7', 0x10)
        L('sp_bpm_ok')
        a.op('blez', 't9', 'sp_have'); a.nop()
        a.op('lhu', 'v0', C_TARGET, 't0')                    # hs = (target * 20 / bpm + 1) / 2
        a.op('sll', 'v1', 'v0', 4); a.op('sll', 'v0', 'v0', 2); a.op('addu', 'v0', 'v0', 'v1')
        a.op('divu', 'v0', 't9'); a.op('mflo', 'v0')
        a.op('addiu', 'v0', 'v0', 1); a.op('srl', 't2', 'v0', 1)
        a.op('slti', 'v0', 't2', 10); a.op('addiu', 'v1', 'zero', 10); a.op('movn', 't2', 'v1', 'v0')
        a.op('slti', 'v0', 't2', 101); a.op('addiu', 'v1', 'zero', 100); a.op('movz', 't2', 'v1', 'v0')
        a.op('sb', 't2', S_LASTHS, 't1'); a.op('sh', 't9', S_LASTBPM, 't1')
        L('sp_have')
        a.op('sll', 't3', 's4', 2); a.op('addu', 't3', 't3', 't1')
        a.op('beq', 't2', 'zero', 'sp_ret')                  # OFF: the game's own value
        a.op('sw', 'zero', S_OVR, 't3')
        a.op('addiu', 'v0', 'zero', 1); a.op('sw', 'v0', S_OVR, 't3')
        a.op('sll', 't4', 't2', 3)
        a.li('t5', dtab); a.op('addu', 't5', 't5', 't4'); a.op('ld', 'v1', 0, 't5'); a.op('sd', 'v1', 0, 's2')
        a.li('t5', dtab2); a.op('addu', 't5', 't5', 't4'); a.op('ld', 'v1', 0, 't5')
        a.op('sll', 't6', 's4', 3); a.op('addu', 't6', 't6', 't1'); a.op('sd', 'v1', S_SP2, 't6')
        L('sp_ret')
        a.op('jr', 'ra'); a.nop()

        # ======== type >= 10 objects (j at 0x174990, delay slot lui v1,0x3333 done): s1 = player, keep v0
        L('speed2')
        lst('a1')
        a.op('sll', 'a0', 's1', 2); a.op('addu', 'a0', 'a0', 'a1'); a.op('lw', 'a0', S_OVR, 'a0')
        a.op('bne', 'a0', 'zero', 'sp2_ovr'); a.nop()
        a.op('j', SPEED2_BACK)
        a.op('lui', 'a0', 0x3ff3)
        L('sp2_ovr')
        a.op('sll', 'a0', 's1', 3); a.op('addu', 'a0', 'a0', 'a1')
        a.op('j', SPEED2_DONE)
        a.op('ld', 's0', S_SP2, 'a0')

        # ======== gameplay frame stamp (jal at 0x173960 / 0x173b9c -> v1, 0x173fe8 -> v0):
        # Stamps S_PLAY = GP_FRAME so frame() and beam() know gameplay is active.  Returns 0x1520000 unchanged.
        def emit_stamp(name, dst):
            L(name)
            a.op('lui', 'at', _hi(st + S_PLAY))
            a.op('lw', dst, GP_FRAME, 'gp')
            a.op('sw', dst, _lo(st + S_PLAY), 'at')
            a.op('jr', 'ra')
            a.op('lui', dst, Y_JUDGE)

        emit_stamp('lift_v1', 'v1')
        emit_stamp('lift_v0', 'v0')

        # ======== COOL (jal at 0x179E2C): v0 = 1 when -N <= s1 <= N
        L('cool')
        a.op('lui', 'at', _hi(cfg + C_COOL)); a.op('lbu', 'at', _lo(cfg + C_COOL), 'at')
        a.op('slt', 'v0', 'at', 's1')
        a.op('bne', 'v0', 'zero', 'cl_out'); a.nop()
        a.op('subu', 'at', 'zero', 'at'); a.op('slt', 'v0', 's1', 'at')
        a.op('jr', 'ra'); a.op('xori', 'v0', 'v0', 1)
        L('cl_out')
        a.op('jr', 'ra'); a.op('addu', 'v0', 'zero', 'zero')

        # ======== FAST/SLOW capture (j at 0x179EC4): s1 = cur_time - note_time (<0 FAST, >0 SLOW),
        # s2 = judge, 0xf(s0) = lane (0..8 -> zone 0=L, 1=C, 2=R).  Clobbers ONLY at and v0.
        L('fastslow')
        a.op('lui', 'at', _hi(cfg + C_FS)); a.op('lbu', 'at', _lo(cfg + C_FS), 'at')
        a.op('beq', 'at', 'zero', 'fs_done'); a.nop()
        a.op('addiu', 'v0', 'zero', 1); a.op('bne', 'at', 'v0', 'fs_chk0'); a.nop()
        a.op('addiu', 'v0', 'zero', 2); a.op('beq', 's2', 'v0', 'fs_clr'); a.nop()
        L('fs_chk0')
        a.op('beq', 's1', 'zero', 'fs_clr'); a.nop()
        # zone (0, 1, 2) from lane = lbu 0xf(s0) -> store dir (1=FAST, 2=SLOW) at S_FS_DIR + zone
        a.op('lbu', 'v0', 0xf, 's0')
        a.op('sltiu', 'at', 'v0', 3); a.op('bne', 'at', 'zero', 'fs_dz0'); a.nop()
        a.op('sltiu', 'at', 'v0', 6); a.op('bne', 'at', 'zero', 'fs_dz1'); a.nop()
        a.op('beq', 'zero', 'zero', 'fs_dz_go'); a.op('addiu', 'at', 'zero', 2)
        L('fs_dz0')
        a.op('beq', 'zero', 'zero', 'fs_dz_go'); a.op('addu', 'at', 'zero', 'zero')
        L('fs_dz1')
        a.op('addiu', 'at', 'zero', 1)
        L('fs_dz_go')
        a.li('v0', st + S_FS_DIR); a.op('addu', 'at', 'at', 'v0')
        a.op('slt', 'v0', 's1', 'zero')                       # 1 if s1 < 0 (FAST), 0 if s1 > 0 (SLOW)
        a.op('subu', 'v0', 'zero', 'v0'); a.op('addiu', 'v0', 'v0', 2)  # 1 = FAST, 2 = SLOW
        a.op('sb', 'v0', 0, 'at')
        # store GP_FRAME at S_FS_FRAME + 4 * zone
        a.op('lbu', 'v0', 0xf, 's0')
        a.op('sltiu', 'at', 'v0', 3); a.op('bne', 'at', 'zero', 'fs_fz0'); a.nop()
        a.op('sltiu', 'at', 'v0', 6); a.op('bne', 'at', 'zero', 'fs_fz1'); a.nop()
        a.op('beq', 'zero', 'zero', 'fs_fz_go'); a.op('addiu', 'at', 'zero', 8)
        L('fs_fz0')
        a.op('beq', 'zero', 'zero', 'fs_fz_go'); a.op('addu', 'at', 'zero', 'zero')
        L('fs_fz1')
        a.op('addiu', 'at', 'zero', 4)
        L('fs_fz_go')
        a.li('v0', st + S_FS_FRAME); a.op('addu', 'at', 'at', 'v0')
        a.op('lw', 'v0', GP_FRAME, 'gp'); a.op('sw', 'v0', 0, 'at')
        a.op('beq', 'zero', 'zero', 'fs_done'); a.nop()
        # Clear zone when overwritten by COOL (when C_FS==1) or exact 0 ms hit
        L('fs_clr')
        a.op('lbu', 'v0', 0xf, 's0')
        a.op('sltiu', 'at', 'v0', 3); a.op('bne', 'at', 'zero', 'fs_cz0'); a.nop()
        a.op('sltiu', 'at', 'v0', 6); a.op('bne', 'at', 'zero', 'fs_cz1'); a.nop()
        a.op('beq', 'zero', 'zero', 'fs_cz_go'); a.op('addiu', 'at', 'zero', 2)
        L('fs_cz0')
        a.op('beq', 'zero', 'zero', 'fs_cz_go'); a.op('addu', 'at', 'zero', 'zero')
        L('fs_cz1')
        a.op('addiu', 'at', 'zero', 1)
        L('fs_cz_go')
        a.li('v0', st + S_FS_DIR); a.op('addu', 'at', 'at', 'v0')
        a.op('sb', 'zero', 0, 'at')
        L('fs_done')
        a.op('sltiu', 'at', 's2', 7)
        a.op('bne', 'at', 'zero', 'fs_taken'); a.nop()
        a.op('j', FS_HOOK + 12); a.nop()
        L('fs_taken')
        a.op('j', 0x179ee8)
        a.op('sltiu', 'v0', 's2', 6)

        # ======== judge adjust on the option screen: shown / 4 (towards 0)
        L('adjdisp')
        a.op('lb', 'v1', -0x6f34, 'gp')
        a.op('sra', 'at', 'v1', 31); a.op('srl', 'at', 'at', 30); a.op('addu', 'v1', 'v1', 'at')
        a.op('j', ADJ_DISP + 8)
        a.op('sra', 'v1', 'v1', 2)

        # ======== key beam / lane caves (+ unified LIFT shift for all play-lane sprites)
        L('beam')
        for k, w in enumerate(BEAM_CAVE[:30]):
            if k == BEAM_LOAD:
                a.op('lui', 't2', _hi(cfg + C_BEAM))
            elif k == BEAM_LOAD + 1:
                a.op('lbu', 't2', _lo(cfg + C_BEAM), 't2')
            else:
                a.word(w)
        # Unified LIFT shift: shifts notes, measure lines, judge line, bombs, judge text, combo, key beams
        a.op('lui', 't0', _hi(cfg + C_LIFT)); a.op('lh', 't0', _lo(cfg + C_LIFT), 't0')
        a.op('bgez', 't0', 'bm_opt'); a.nop()
        a.op('lui', 't1', _hi(st + S_PLAY)); a.op('lw', 't1', _lo(st + S_PLAY), 't1')
        a.op('lw', 't2', GP_FRAME, 'gp'); a.op('subu', 't2', 't2', 't1')
        a.op('sltiu', 't2', 't2', 3); a.op('beq', 't2', 'zero', 'bm_opt'); a.nop()
        a.op('lw', 't1', 0xc0, 's2'); a.op('lw', 't2', 0xf0, 's2')
        a.op('ori', 't3', 'zero', 0x7780); a.op('sltu', 't3', 't1', 't3')
        a.op('bne', 't3', 'zero', 'bm_done'); a.nop()         # x0 < 0x7780 (left of lane)
        a.op('ori', 't3', 'zero', 0x87e0); a.op('sltu', 't3', 't3', 't2')
        a.op('bne', 't3', 'zero', 'bm_done'); a.nop()         # x1 > 0x87e0 (right of lane)
        a.op('subu', 't3', 't2', 't1')                        # t3 = width
        a.op('lw', 't1', 0xc4, 's2'); a.op('lw', 't2', 0xf4, 's2')
        a.op('ori', 't0', 'zero', 0x7100); a.op('sltu', 't0', 't1', 't0')
        a.op('bne', 't0', 'zero', 'bm_done'); a.nop()         # y0 < 0x7100
        a.op('ori', 't0', 'zero', 0x8880); a.op('sltu', 't0', 't1', 't0')
        a.op('beq', 't0', 'zero', 'bm_done'); a.nop()         # y0 >= 0x8880 (groove gauge / HUD)
        # exclude lane background (width >= 0xf00 and height >= 0x1000)
        a.op('sltiu', 't0', 't3', 0xf00); a.op('bne', 't0', 'zero', 'bm_shift'); a.nop()
        a.op('subu', 't3', 't2', 't1')                        # t3 = height
        a.op('sltiu', 't0', 't3', 0x1000); a.op('beq', 't0', 'zero', 'bm_done'); a.nop()
        L('bm_shift')
        a.op('lui', 't0', _hi(cfg + C_LIFT)); a.op('lh', 't0', _lo(cfg + C_LIFT), 't0')
        a.op('subu', 't0', 'zero', 't0')                      # t0 = -LIFT (1..200)
        a.op('sll', 't3', 't0', 5); a.op('sll', 't1', 't0', 1); a.op('addu', 't3', 't3', 't1')
        a.op('sll', 't0', 't0', 8); a.op('subu', 't0', 't0', 't3'); a.op('srl', 't0', 't0', 8)
        a.op('sll', 't0', 't0', 4)                            # lift_gs = lift_px << 4
        a.op('lw', 't1', 0xc4, 's2'); a.op('subu', 't1', 't1', 't0'); a.op('sw', 't1', 0xc4, 's2')
        a.op('lw', 't2', 0xf4, 's2'); a.op('subu', 't2', 't2', 't0'); a.op('sw', 't2', 0xf4, 's2')
        a.op('beq', 'zero', 'zero', 'bm_done'); a.nop()
        # Option screen: hide ONLY the separate native 45x26 '×1.0..×6.0' sprite (x0 >= 380 / 0x87c0),
        # leaving the blue capsule pill and 'HI-SPEED' label completely intact underneath!
        L('bm_opt')
        a.op('lui', 't0', _hi(cfg + C_HS1)); a.op('lbu', 't0', _lo(cfg + C_HS1), 't0')
        a.op('beq', 't0', 'zero', 'bm_done'); a.nop()
        a.op('lui', 't1', _hi(st + S_OPT)); a.op('lw', 't1', _lo(st + S_OPT), 't1')
        a.op('lw', 't2', GP_FRAME, 'gp'); a.op('subu', 't2', 't2', 't1')
        a.op('sltiu', 't2', 't2', 2); a.op('beq', 't2', 'zero', 'bm_done'); a.nop()
        a.op('lw', 't1', 0xc4, 's2'); a.op('lw', 't2', 0xf4, 's2')
        a.op('ori', 't3', 'zero', 0x7d80); a.op('sltu', 't3', 't1', 't3')
        a.op('bne', 't3', 'zero', 'bm_done'); a.nop()         # y0 < 184
        a.op('ori', 't3', 'zero', 0x8000); a.op('sltu', 't3', 't3', 't2')
        a.op('bne', 't3', 'zero', 'bm_done'); a.nop()         # y1 > 224
        a.op('lw', 't1', 0xc0, 's2'); a.op('lw', 't2', 0xf0, 's2')
        a.op('ori', 't3', 'zero', 0x87c0); a.op('sltu', 't3', 't1', 't3')
        a.op('bne', 't3', 'zero', 'bm_done'); a.nop()         # x0 < 380 (keep blue pill & HI-SPEED intact)
        a.op('ori', 't3', 'zero', 0x8c80); a.op('sltu', 't3', 't3', 't2')
        a.op('bne', 't3', 'zero', 'bm_done'); a.nop()         # x1 > 456
        a.op('sw', 't1', 0xf0, 's2')                          # hide native '×1.0..×6.0' sprite (x1 = x0)
        L('bm_done')
        a.op('addiu', 'v1', 'zero', 0x10)
        a.op('j', 0x138d30); a.nop()

        # ======== 4-vertex quad LIFT shift (j at 0x13820c, s1 = quad packet): shifts hit bombs / effects!
        # Vertex (X, Y) at (0xd0,0xd4), (0x100,0x104), (0x130,0x134), (0x160,0x164).  Free: t0, t1, t2, v1.
        L('quad_lift')
        a.op('lui', 't0', _hi(cfg + C_LIFT)); a.op('lh', 't0', _lo(cfg + C_LIFT), 't0')
        a.op('bgez', 't0', 'ql_done'); a.nop()
        a.op('lui', 't1', _hi(st + S_PLAY)); a.op('lw', 't1', _lo(st + S_PLAY), 't1')
        a.op('lw', 't2', GP_FRAME, 'gp'); a.op('subu', 't2', 't2', 't1')
        a.op('sltiu', 't2', 't2', 3); a.op('beq', 't2', 'zero', 'ql_done'); a.nop()
        # Center X = (x0 + x1 + x2 + x3) >> 2 inside play lane (128..380 -> 0x7800..0x87c0)
        a.op('lw', 't1', 0xd0, 's1'); a.op('lw', 't2', 0x100, 's1'); a.op('addu', 't1', 't1', 't2')
        a.op('lw', 't2', 0x130, 's1'); a.op('addu', 't1', 't1', 't2')
        a.op('lw', 't2', 0x160, 's1'); a.op('addu', 't1', 't1', 't2'); a.op('srl', 't1', 't1', 2)
        a.op('ori', 't2', 'zero', 0x7800); a.op('sltu', 'v1', 't1', 't2')
        a.op('bne', 'v1', 'zero', 'ql_done'); a.nop()
        a.op('ori', 't2', 'zero', 0x87c0); a.op('sltu', 'v1', 't2', 't1')
        a.op('bne', 'v1', 'zero', 'ql_done'); a.nop()
        # Center Y = (y0 + y1 + y2 + y3) >> 2 inside play lane (0..360 -> 0x7200..0x8880)
        a.op('lw', 't1', 0xd4, 's1'); a.op('lw', 't2', 0x104, 's1'); a.op('addu', 't1', 't1', 't2')
        a.op('lw', 't2', 0x134, 's1'); a.op('addu', 't1', 't1', 't2')
        a.op('lw', 't2', 0x164, 's1'); a.op('addu', 't1', 't1', 't2'); a.op('srl', 't1', 't1', 2)
        a.op('ori', 't2', 'zero', 0x7100); a.op('sltu', 'v1', 't1', 't2')
        a.op('bne', 'v1', 'zero', 'ql_done'); a.nop()
        a.op('ori', 't2', 'zero', 0x8880); a.op('sltu', 'v1', 't1', 't2')
        a.op('beq', 'v1', 'zero', 'ql_done'); a.nop()
        # lift_gs = ((-LIFT * 222) >> 8) << 4
        a.op('subu', 't0', 'zero', 't0')
        a.op('sll', 't1', 't0', 5); a.op('sll', 't2', 't0', 1); a.op('addu', 't1', 't1', 't2')
        a.op('sll', 't0', 't0', 8); a.op('subu', 't0', 't0', 't1'); a.op('srl', 't0', 't0', 8)
        a.op('sll', 't0', 't0', 4)
        for yoff in (0xd4, 0x104, 0x134, 0x164):
            a.op('lw', 't1', yoff, 's1'); a.op('subu', 't1', 't1', 't0'); a.op('sw', 't1', yoff, 's1')
        L('ql_done')
        a.op('addiu', 'v1', 'zero', 0x10)
        a.op('j', 0x138210); a.nop()

        # ======== Quick Retry hook (j at 0x177348, epilogue of 0x1771d0):
        # If S_RETRY != 0, clear it and tail-call 0x1771d0(saved_a0) to restart the song immediately.
        L('retry_hook')
        a.op('lui', 't0', _hi(st + S_RETRY)); a.op('lbu', 't1', _lo(st + S_RETRY), 't0')
        a.op('beq', 't1', 'zero', 'rt_exit'); a.nop()
        a.op('sb', 'zero', _lo(st + S_RETRY), 't0')
        a.op('ld', 'ra', 0x10, 'sp'); a.op('lq', 's0', 0, 'sp')
        a.op('lw', 'a0', -0x76e0, 'gp')
        a.op('j', PLAY_MAIN)
        a.op('addiu', 'sp', 'sp', 32)
        L('rt_exit')
        a.op('ld', 'ra', 0x10, 'sp'); a.op('lq', 's0', 0, 'sp')
        a.op('lb', 'v0', -0x75e4, 'gp')
        a.op('jr', 'ra')
        a.op('addiu', 'sp', 'sp', 32)

        # ======== Free Mode COOL ON/OFF persistence (jal at 0x19f9f4 and 0x1a06e4)
        L('free_cool_load')
        a.op('lui', 't0', _hi(cfg + C_FREE_COOL)); a.op('lbu', 't1', _lo(cfg + C_FREE_COOL), 't0')
        a.op('sltu', 't1', 'zero', 't1')
        a.op('jr', 'ra')
        a.op('sw', 't1', GP_FREE_COOL, 'gp')

        L('free_cool_save')
        a.op('lw', 't1', GP_FREE_COOL, 'gp')
        a.op('sltu', 't1', 'zero', 't1')
        a.op('lui', 't0', _hi(cfg + C_FREE_COOL)); a.op('sb', 't1', _lo(cfg + C_FREE_COOL), 't0')
        a.op('jr', 'ra')
        a.op('lui', 'v1', 0x1a)

        # ======== Character select green-button version switching (if csel is enabled)
        if csel_gver and cver_tab:
            # Grid filter hook (j at 0x18598c, nop at 0x185990): s7 = grid row index, s3 = row ptr, s6 = dst ptr
            L('csel_grid_filter')
            a.op('lui', 't0', _hi(st + S_CVER)); a.op('lbu', 't0', _lo(st + S_CVER), 't0')
            a.li('t1', cver_tab); a.op('addu', 't1', 't1', 't0'); a.op('lbu', 't0', 0, 't1')
            a.op('beq', 't0', 'zero', 'cg_keep'); a.nop()          # 0 = ALL
            a.li('t1', csel_gver); a.op('addu', 't1', 't1', 's7'); a.op('lbu', 't1', 0, 't1')
            a.op('beq', 't1', 'zero', 'cg_keep'); a.nop()          # 0 = random row (always keep)
            a.op('beq', 't1', 't0', 'cg_keep'); a.nop()
            a.op('j', 0x1859f0); a.nop()                           # skip this row
            L('cg_keep')
            a.move('s2', 's3'); a.move('s1', 's6')
            a.op('j', 0x185994); a.nop()

            # 1P char select input hook (jal at 0x184e94): green L/R switches version and rebuilds grid
            L('csel_input')
            a.op('lui', 't0', _hi(st + S_CSEL))
            a.op('lw', 't1', GP_FRAME, 'gp'); a.op('sw', 't1', _lo(st + S_CSEL), 't0')
            a.li('t2', POPN_ALL); a.op('lhu', 't2', 0, 't2')       # pressed buttons
            a.op('andi', 't3', 't2', B_GL | B_GR)
            a.op('bne', 't3', 'zero', 'ci_chg'); a.nop()
            a.op('j', CSEL_IN_ORIG); a.nop()
            L('ci_chg')
            a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
            a.op('lui', 't0', _hi(st + S_CVER)); a.op('lbu', 't1', _lo(st + S_CVER), 't0')
            a.op('andi', 't3', 't2', B_GL)
            a.op('beq', 't3', 'zero', 'ci_inc'); a.nop()
            a.op('addiu', 't1', 't1', -1)
            a.op('bgez', 't1', 'ci_set'); a.nop()
            a.op('addiu', 't1', 'zero', len(cver_list) - 1)
            a.op('beq', 'zero', 'zero', 'ci_set'); a.nop()
            L('ci_inc')
            a.op('addiu', 't1', 't1', 1)
            a.op('slti', 't3', 't1', len(cver_list))
            a.op('bne', 't3', 'zero', 'ci_set'); a.nop()
            a.op('addu', 't1', 'zero', 'zero')
            L('ci_set')
            a.op('sb', 't1', _lo(st + S_CVER), 't0')
            a.op('jal', CSEL_BUILD_GRID); a.nop()
            a.op('jal', CSEL_BUILD_NODES); a.nop()
            a.op('addu', 'a0', 'zero', 'zero')
            a.op('jal', CSEL_RESET_CUR); a.op('addu', 'a1', 'zero', 'zero')
            a.op('ld', 'ra', 0, 'sp'); a.op('addiu', 'sp', 'sp', 16)
            a.op('jr', 'ra'); a.op('addu', 'v0', 'zero', 'zero')
        L('lane')
        for k, w in enumerate(_lane_words()):
            if k == LANE_LOAD:
                a.op('lui', 't4', _hi(cfg + C_LANE))
            elif k == LANE_LOAD + 1:
                a.op('lbu', 't4', _lo(cfg + C_LANE), 't4')
            else:
                a.word(w)
        return a

    size = len(build(0x100000).assemble())
    base = ext.va(ext.alloc(size, 16))
    a = build(base)
    ext.b[base - ext.va(0):base - ext.va(0) + size] = a.assemble()
    A = a.addr

    # ---- hooks
    _put(elf, fo, FRAME_HOOK, jal_word(A('frame')), 0x8f8586b8)
    _put(elf, fo, PAD_HOOK, jal_word(A('pad_hook')), jal_word(PAD_ORIG))
    assert _ins(elf, fo, SEL_HANDLER_LUI) == 0x3c04001c and _ins(elf, fo, SEL_HANDLER_ADDIU) == 0x2484c8f0
    _put(elf, fo, SEL_HANDLER_LUI, 0x3c040000 | _hi(A('sel')))
    _put(elf, fo, SEL_HANDLER_ADDIU, 0x24840000 | (_lo(A('sel')) & 0xffff))
    for v in OPT_CALLS:
        _put(elf, fo, v, jal_word(A('opt')), jal_word(OPT_INPUT))
    _put(elf, fo, SPEED_STORE, jal_word(A('speed')), 0x3c0501aa)
    assert _ins(elf, fo, SPEED_STORE + 4) == 0xfe430000          # sd v1, (s2) in the delay slot
    _put(elf, fo, SPEED2, j_word(A('speed2')), 0x3c043ff3)
    assert _ins(elf, fo, SPEED2 + 4) == 0x3c033333
    for va in LIFT_V1_SITES:
        _put(elf, fo, va, jal_word(A('lift_v1')), 0x3c030152)
    for va in LIFT_V0_SITES:
        _put(elf, fo, va, jal_word(A('lift_v0')), 0x3c020152)
    for k, (w, old) in enumerate(((jal_word(A('cool')), 0x2a22fffc), (0, 0x14400024), (0x10400023, 0),
                                  (0, 0x2a210005), (0, 0x10200021), (0, 0))):
        _put(elf, fo, COOL_SITE + 4 * k, w, old)
    assert _ins(elf, fo, COOL_SITE + 0x18) == 0x1000001f           # b 0x179ec4 ; addiu s2, zero, 2
    _put(elf, fo, FS_HOOK, j_word(A('fastslow')), 0x2e410007)
    _put(elf, fo, FS_HOOK + 4, 0, 0x54200007)
    for va, var, old in ((SCORE_GREAT, C_GREAT, (0x3c020007, 0x3442a120)),
                         (SCORE_GOOD, C_GOOD, (0x3c020001, 0x344286a0))):
        _put(elf, fo, va, 0x3c020000 | _hi(cfg + var), old[0])
        _put(elf, fo, va + 4, 0x8c420000 | (_lo(cfg + var) & 0xffff), old[1])
    for va, old in zip(ADJ_MUL, (0x00021080, 0x00021080, 0x00021880)):
        _put(elf, fo, va, old & ~0x7c0, old)
    for va, w in ADJ_RANGE.items():
        assert _ins(elf, fo, va) >> 16 == w >> 16, hex(va)
        _put(elf, fo, va, w)
    _put(elf, fo, ADJ_DISP, j_word(A('adjdisp')), 0x838390cc)
    _put(elf, fo, BEAM_HOOK, j_word(A('beam')), 0x24030010)
    _put(elf, fo, QUAD_HOOK, j_word(A('quad_lift')), 0x24030010)
    _put(elf, fo, RETRY_HOOK, j_word(A('retry_hook')), 0xdfbf0010)
    _put(elf, fo, RETRY_HOOK + 4, 0, 0x7bb00000)
    _put(elf, fo, FREE_COOL_INIT, jal_word(A('free_cool_load')), 0xaf808cb0)
    _put(elf, fo, FREE_COOL_SAVE, jal_word(A('free_cool_save')), 0x3c03001a)
    if csel_gver and cver_tab:
        _put(elf, fo, CSEL_GRID_HOOK, j_word(A('csel_grid_filter')), 0x0260902d)
        _put(elf, fo, CSEL_GRID_HOOK + 4, 0, 0x02c0882d)
        _put(elf, fo, CSEL_IN_HOOK, jal_word(A('csel_input')), jal_word(CSEL_IN_ORIG))
    _put(elf, fo, LANE_HOOK, j_word(A('lane')), 0xae4000fc)
    for va, new_w, old_w in PROG_PATCHES:
        _put(elf, fo, va, new_w, old_w)
    print('mod: code %#x (%d bytes), settings %#x, packet %#x (%d qwords, %d text rects)' %
          (base, size, cfg, pkt, pkt_q, nrect))
