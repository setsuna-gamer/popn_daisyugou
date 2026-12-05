"""Prototype stage 3: add several pop'n 13 songs to pop'n 14, beyond the 113-record song loop.

usage: python proto_stage3.py <popn14.iso> <popn13.iso> <out.iso> [--songs13 all|i,j,...] [--clone N [--cat-test]]

Music select categories per series version (1-3 ... 13, CS) are added as new kinds (categories.py,
REPORT.md 4.11); pop'n 13 songs go to their first version (songs13.py).  Song sprites and new character
icons are streamed into cache cells (songsprites.py, REPORT.md 4.12).

Song numbering (REPORT.md 4.8): pop'n 14 has songs 0..0x70 (#0x70 = hidden test dummy) and 14 "random"
records 0x71..0x7E that are addressed by their table index.  Here the songs become 0..N-1 (the first new
song replaces the dummy #0x70, the others follow) and the random records move to N..N+13:
  * song table -> ext (N + 14 records), all 93 lui references repointed
  * song-count constants: 0x71 -> N (37 sites), 0x72 -> N+1 (13), 0x70 (loops that skipped the dummy) -> N (4)
  * save data: the three per-song arrays (+0xa58 0x60/song, +0x34b8 0x40/song, +0x50f8 0xC/song) move to
    the end of the save, which moves to ext together with its I/O buffer and grows; the memory-card
    directory is renamed so the original pop'n 14 save is never touched
  * three stack arrays sized by the song count get a larger frame
Everything else (sprites, previews, backgrounds, characters, character select) as in stage 2, per song.
New SD.DAT files go to the very end of the disc (SD table -> ext, a gap entry covers the space between).
"""
import sys, os, struct, shutil, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iso import Iso
from tex import Page
from proto_stage1 import chart_info, find_dirrec, fo
from proto_stage2 import (ELF_NAME, SD_TAB_OFF, SD_TAB_N, SD_DESC_PTR, SDP_TAB_OFF, SDP_TAB_N, SDP_DESC_PTR,
                          IMG_TAB_OFF, IMG_N, IMG_DESC_PTR, ROW_VA, ROW_SIZE, ROWS, ROW_REFS,
                          CHAR_VA, CHAR_SIZE, CHARS, CHAR_REFS, CHAR_BOUNDS, CHAR_REF_WORDS, CHAR_ENTRY_WORD,
                          CHAR_STR_WORDS, CHAR_ICON_WORDS, SHEET_ICON, HEAP_LUI_VA, HEAP_ADDIU_VA, BSS_END,
                          SBRK_PTR_VA, SHEET_TITLE, SHEET_ARTIST, SHEET_GENRE, SHEET_BANNER,
                          GRID_VA, GRID_ROWS, GRID_LUI, GRID_USE, GRID_BOUNDS, SEL_NODES, SEL_BUF, SEL_COUNT,
                          SEL_REFS, SEL_STRIDE, SEL_STRIDE2,
                          ins_get, ins_set_imm, ins_target, point, move_refs, read_entry, SpriteDef, blit,
                          set_file_lba, P13, build_image)
import p14_refs as R
import p14_refs_sel as RS
import modmenu as MOD
import fontext as FX
import p14_refs_cat as RC
from categories import CATEGORIES, NONE as CAT_NONE, category_of, add_icons as add_cat_icons, icons_native as cat_icons_native, place_icons as place_cat_icons, _free_slots as cat_free_slots
import songs13 as S13
import songs12 as S12
import songs11 as S11
import songs10 as S10
from popn10 import P10
import songs9 as S9
from popn9 import P9
import songs8 as S8
from popn8 import P8
import songs7 as S7
from popn7 import P7
import songsbh as SB
from popnbh import PBH
import songs5 as S5
from popn5 import P5
import songs6 as S6
from popn6 import P6
import songs4 as S4
from popn4 import P4
import songs3 as S3
from popn3 import P3
import songs2 as S2
from popn2 import P2
import songs1 as S1
from popn1 import P1
import songs_anim as SA
from popn_anim import PAnim
import songs_disney as SD
from popn_disney import PDisney
import songs_pmp as SP
from popn_pmp import PMP
import songs_pmp2 as SP2
from popn_pmp2 import PMP2, DiscPMP2, vp_bank_to_wp02, at3_to_bgm14_pmp2, patch_container_slots
from ps1char import assign_ps1_chars
import unicodedata
import hslabel as HL
import rrandom as RRAND
import charver as CV
import songsprites as SS
import genrefont as GF
import hostfs as HFS
from mips import Asm, j_word

EXT_VA = BSS_END
SONG_VA, SONG_REC, SONGS0, RANDOMS = 0x23ead0, 0x58, 0x71, 14
DUMMY = 0x70                                       # hidden test record, becomes the first new song
SD_LUI, SD_USE = 0x12c364, 0x12c36c                # code reference to the SD sector table
# song-count constants (REPORT.md 4.8); each is checked before it is changed
COUNT_71 = [0x1417ac, 0x143980, 0x143f4c, 0x143ff4, 0x15d988, 0x1693b4, 0x169734, 0x16985c, 0x175ec4,
            0x175f14, 0x175f44, 0x1884ac, 0x1886c4, 0x188a80, 0x18937c, 0x18946c, 0x18957c, 0x1c412c,
            0x1c4748, 0x1c47d0, 0x1c4904, 0x1c4a44, 0x1c4b54, 0x1c4bdc, 0x1c50c8, 0x1c74b4, 0x1c750c,
            0x1c7acc, 0x1cb724, 0x1cedf8, 0x1d1d18, 0x1d5134, 0x1d51f8, 0x1d523c, 0x1d68c4, 0x1d6914, 0x1ddb9c]
COUNT_72 = [0x19b2e8, 0x1c6908, 0x1c69c0, 0x1c6a44, 0x1c6aec, 0x1c6b74, 0x1c6d70, 0x1c6e30, 0x1c6ea8,
            0x1c6f64, 0x1c6fdc, 0x1d49f4, 0x1d5120]
COUNT_70 = [0x146624, 0x19120c, 0x1913c4, 0x1d530c]
# save data
SAVE_VA, SAVE_IO_VA, SAVE_SIZE = 0x1a53a40, 0x1a5a0f0, 0x6028
JUDGE_ADJ_VA = 0x1a53af4                            # judge adjust (s8) in the save data
SAVE_ARRAYS = [(0xa58, 0x60), (0x34b8, 0x40), (0x50f8, 0xc)]      # (offset, bytes per song)
SAVE_SIZE_SITES = [0x140340, 0x140368, 0x14054c, 0x14056c, 0x1405b8, 0x1405d8, 0x140618, 0x140638,
                   0x140690, 0x1406d4, 0x140744, 0x140764, 0x140798, 0x1407b8, 0x14168c]   # addiu a2, zero, 0x6028
SAVE_FILE_ENTRY = 0x24cc68                         # memory-card file table: size, clusters (1 KB)
SAVE_DIR_OLD, SAVE_DIR_NEW = b'BISLPM-66742popn14', b'BISLPM-66742popnmx'
# lui/addiu pairs that build the save base and add an array offset later (array index, users)
SAVE_SPLIT = {0x156b88: 0, 0x156ba4: 0, 0x156bd0: 1, 0x156bf8: 0, 0x175efc: 2, 0x1a62cc: 1, 0x1d8908: 0, 0x1d8920: 1}
# stack arrays sized by the song count: (prologue, epilogues, base users, old base, memset size site, element)
# Users are every `addiu r, sp, base` and every load/store through `sp + index` (offset base + k).
# 0x1c7440 (most-played ranking) has no memset; with more than ~150 songs it overwrote its caller's ra.
STACK_ARRAYS = [(0x143e10, [0x14410c], [0x143ec8, 0x143f00, 0x143f78, 0x144038], 0xe0, 0x143ed4, 0xc),
                (0x1465a0, [0x1466e4], [0x1465c0, 0x1465e0, 0x14666c], 0x50, 0x1465cc, 4),
                (0x191000, [0x191448], [0x1910c4, 0x191114, 0x191248, 0x191250, 0x191280, 0x191400, 0x191408],
                 0xa0, 0x1910d0, 0x18),
                (0x1c7440, [0x1c7564], [0x1c7468, 0x1c74d4, 0x1c752c], 0x60, None, 4)]
# a song-id list kept in the save (114 ids at +0x5e38, count at +0x6000; copy of the second folder list)
SAVE_LIST, SAVE_LIST_IDS, SAVE_LIST_SIZE_SITE = 0x5e38, 0x1c8, 0x1d5948
# The memory-card code (struct 0x1aee1c0, 0x6480 bytes) copies the save into its own buffer at struct +0x448
# (0x6028 bytes: 0xc05 doublewords), keeps a checksum byte at +0x6468 (buffer offset 0x6020) and writes / reads
# the file size from the file table.  With a larger save the copy was short (the file got the memory after the
# buffer) and a read overflowed it.  The buffer moves to ext, 64 KB aligned with a size of whole 64 KB, so that
# its start and end are one `lui`; the checksum becomes its last byte (addressed from the end pointer).
MC_LUI_START = [0x1e9724, 0x1e9750, 0x1e98d0, 0x1e9f98, 0x1ea054, 0x1ea1a0]   # addiu rt, s1/s3, 0x448
MC_LUI_END = [0x1e95ac, 0x1e9e48]                                             # addiu rt, s1/s3, 0x6470
MC_COUNT = [0x1e972c, 0x1ea1a8]                                               # addiu v1, zero, 0xc05
# checksum byte (+0x6468): save side from v0 = end (-1) / v1 = end - 1 (0); load side from fp = end (-1)
MC_SUM = {0x1e9754: ('v0', -1), 0x1e9864: ('v1', 0), 0x1ea040: ('fp', -1), 0x1ea064: ('fp', -1),
          0x1ea160: ('fp', -1), 0x1ea164: ('fp', -1), 0x1ea178: ('fp', -1)}
# EX charts (slot 3) are selectable only after unlocking (0x1886a0: global flag 0x1ce740, play points against
# the table 0x21c9d0, per-song conditions).  The merged game makes them available from the start: after the
# mode check (0x1413d0) the slot-3 path returns 1 (`jal 0x182450; move a0, s1` -> `b 0x188a50; li v0, 1`).
EX_UNLOCK = 0x188878
# Songs: 0x188a70(song) decides whether a song can be selected.  After the range check and flag 0x80000000
# (records never shown) it asks 0x1d0d50 (ee'MALL songs 45..90: bought?) and, for songs with flags
# 0x1b000000 (pop'n 14's new / hidden songs), the global unlock, the save's unlock state and per-song
# conditions.  The merged game unlocks all: `jal 0x1d0d50; nop` -> `b 0x188c20; li v0, 1`.
SONG_UNLOCK = 0x188ad0
# ee'MALL (songs 45..90): 0x1d0d50 = bought? (bit in the save's u64 at +0x6018), 0x1d0c50 = can be bought.
# All count as bought: 0x1d0d50 -> `jr ra; li v0, 1`, 0x1d0c50 -> `jr ra; li v0, 0`.
EEMALL_BOUGHT, EEMALL_BUYABLE = 0x1d0d50, 0x1d0c50
MC_FIRST_WORD = 0x1ea188      # lw v0, 0x448(s3); beql v0, zero, 0x1ea1a0; <lui a0, save>  -> stub
# music select folder state (REPORT.md 4.10): four song lists of 0x1d4 bytes after a 0x5cc header
SELG_VA, SELG_SIZE, SELG_HDR, SELG_BLOCK, SELG_IDS = 0x1ae6a70, 0xd1c, 0x5cc, 0x1d4, 0x1c8
SELG_SIZE_ALL = [0x1d5aa4]                                             # memset of the whole structure
SELG_SIZE_IDS = [0x1d52a8, 0x19bb60]                                   # memset / memcpy of the ids of a list
SELG_SIZE_BLOCK = [0x1d5928, 0x1d59a8, 0x1d5a24, 0x1d5a50, 0x199d9c, 0x199db8, 0x19af34, 0x19b180, 0x19b624]
# list of the available songs (0x71 words), filled by the loop at 0x1ddb68
SELX_VA, SELX_SIZE_SITE = 0x1ae78f0, 0x1ddb5c
# The per-SD-song row number is a u8 at record +0x50.  It is also written as a u16 to the unused record
# word +0x08 and every reader of +0x50 (all `lbu`, base = record or record + 0x50) becomes an `lhu` of +0x08.
ROW_FIELD, ROW_FIELD_NEW = 0x50, 0x08
# Folder contents: 8 list kinds x 6 lists of 16-byte entries, cleared by unrolled loops in 0x1c7d00 and
# registered with their capacity from the data table 0x21f9d0.  Songs beyond a list's capacity are left out
# of the folder, so every capacity grows with the song count.
# (bound slti, step, tail entries, lui, user, stride addiu, capacity)
FOLDER_KINDS = [(0x1c7e70, 6, 0, 0x1c7d9c, 0x1c7dcc, 0x1c8220, 36),
                (0x1c7ec8, 8, 0, 0x1c7da4, 0x1c7dd4, 0x1c8228, 80),
                (0x1c7f80, 8, 2, 0x1c7da8, 0x1c7db0, 0x1c8230, 50),
                (0x1c7f30, 5, 0, 0x1c7d90, 0x1c7d98, 0x1c822c, 20),
                (0x1c8000, 8, 6, 0x1c7dc0, 0x1c7dc8, 0x1c8234, 350),
                (0x1c80a0, 8, 6, 0x1c7dd8, 0x1c7ddc, 0x1c8238, 150),
                (0x1c8140, 5, 0, 0x1c7de4, 0x1c7de8, 0x1c823c, 15),
                (0x1c8190, 8, 7, 0x1c7df0, 0x1c7df4, 0x1c8244, 55)]
FOLDER_CAP_TABLE, FOLDER_LISTS, FOLDER_ENTRY, FOLDER_CAP_MAX = 0x21f9d0, 6, 0x10, 0x7fff // 0x10
RAM32 = False
# crt0 SetupThread: main thread stack size (`lui a2, 0x10` = 1 MB at the top of RAM).  The heap ends where
# the stack begins, so a smaller stack gives the heap room for everything moved into ext.
STACK_SIZE_LUI, STACK_SIZE_OLD, STACK_SIZE_NEW = 0x1001a0, 0x10, 0x4000   # 1 MB -> 16 KB (about 8 KB is used):
# `lui a2, 0x10` becomes `addiu a2, zero, 0x4000`.  Only with --ram32: by default the game uses PCSX2's 128 MB
# EE RAM (EmuCore ExtraMemory): SetupThread gets an explicit stack at the top of 128 MB instead of -1 (= top of
# 32 MB), and SetupHeap(-1) lets the heap run up to that stack.
STACK_ADDR_LUI, STACK_ADDR_ADDIU, RAM128_STACK = 0x10019c, 0x1001b0, 0x8000000 - 0x100000
# Keysound bank load buffer (gp - 0x7b0c, originally 0x0095c3c0..0x00f8c9c0 = 6.19 MB).
# PSP (portable / portable 2) banks resampled to 44.1 kHz reach up to ~17 MB and overflow 0x0095c3c0 into
# the sample manager table at 0x00f8c9c0+, freezing on song start.  In 128 MB mode, move it to 0x06000000
# (30 MB free before the 1 MB main stack at 0x07e00000..0x07f00000).
BANK_BUF_LUI, BANK_BUF_ADDIU, RAM128_BANK_BUF = 0x12c2a4, 0x12c2ac, 0x06000000
# The game thread (entry 0x142700, created by 0x1430c0) runs on a malloc'ed stack of 0x8000 bytes; the stack
# arrays above live on it, so it grows by their added size (rounded to 64 KB so that one `lui` loads it).
# 0x1430c0 creates both the game thread and the loader thread (0x135200), so both stacks grow.
THREAD_STACK_SITES, THREAD_STACK_OLD = [0x1430d4, 0x1430e0], 0x8000     # ori a0 / v0, zero, 0x8000
THREAD_STACK_MARGIN = 0x200000                    # 128 MB mode; the folder sort (0x1c7000) recurses per entry
# Character ids: u8 at record +0x20 / +0x21, read by these (lb / lbu; VA -> field).  With more than 255
# characters they become u16 at +0x24 / +0x26 (unused in pop'n 14) and the reads lh / lhu.
CHAR_READS = {0x140894: 0x20, 0x14ba98: 0x21, 0x14bac4: 0x20, 0x188478: 0x20, 0x188484: 0x21, 0x1a47ec: 0x20,
              0x1d1fb0: 0x21, 0x1d1fdc: 0x20, 0x1d68a8: 0x20, 0x1d68f8: 0x21}
CHAR_FIELD_NEW = {0x20: 0x24, 0x21: 0x26}
# The 1P / 2P character of the coming song (from the song record, character select, ...) is kept as u8 at
# 0x1a533d8 / 0x1a533d9 (0x1a533da..db unused; `sw zero, 0x33d8` clears all four).  They become u16 at
# 0x1a533d8 / 0x1a533da: every lb / lbu / sb (base lui 0x1a5) turns into lhu / lhu / sh -- the old values were
# unsigned bytes (0xce = character 206; lb readers mask with 0xff), so they stay unsigned.  Values stored there
# from other byte variables (the saved default character, per-scene copies) would be cut to 8 bits: those
# variables are widened too.
# 場面ごとの控え（gp 相対の 1 バイト、後ろの詰めものは未使用）→ u16: -0x7254 / -0x7253 = 対戦の 1P / 2P（2P は -0x7252 へ）、
# -0x7250 = 1 人用、-0x7068 / -0x706c = 0x1d6050 / 0x1d5c68 の場面。
CHAR_GP_SITES = [0x1b11bc, 0x1b11d0, 0x1b12a4, 0x1b1344, 0x1b1350, 0x1b13e0, 0x1b1fd0, 0x1b1fd4, 0x1b1fe0, 0x1b2170,
                 0x1d6084, 0x1d6154, 0x1d5cd0, 0x1d5f98, 0x1d6078]
CHAR_GP_NEW = {0x8dac: 0x8dac, 0x8dad: 0x8dae, 0x8db0: 0x8db0, 0x8f98: 0x8f98, 0x8f94: 0x8f94}
# デフォルトキャラ（OPTION 画面）: セーブデータ +0xb5 の 1 バイト → 未使用の +0xba の u16（+0xb9〜0xbb は詰めもの）。
# +0xb5 は以前のセーブ・新規データ（0x1437ac が 0xce を書く）からの受け渡しに残し、modmenu のフレーム処理が +0xba へ移す。
DEFAULT_CHAR_SITES = [0x140488, 0x140720, 0x175a44, 0x175ce4, 0x1945a0, 0x194624, 0x19467c, 0x19725c, 0x1b1fa8,
                      0x1de9ac, 0x1e00c8, 0x1e141c, 0x1e2708]
DEFAULT_CHAR_MOVE = 0xba - 0xb5
# 立ち絵の読み込み 0x186b20 は、場面の記録の +0x18（語で書かれる）を 1 バイトで読む（キャラセレクトを開いた直後の立ち絵）
CHAR_WORD_READS = [0x186b70, 0x186be8]
# Character select current 1P/2P character (u8[2] at gp-0x757c/b + 2 bytes padding -> u16[2] at gp-0x757c/a).
# Previously 0x1869a4/0x186a70 used signed `lb`, which sign-extended ids >= 128 (e.g. random 0xce -> 0xffce)
# into 0x182260 (widened to 0xffff) and froze character select on a black screen!
CSEL_CHAR_PATCHES = (
    (0x1861fc, 0x00131040, 0x27828a84),   # addiu v0, gp, -0x757c -> sll v0, s3, 1
    (0x186200, 0x005c8021, 0x00538021),   # addu s0, v0, s3 -> addu s0, v0, gp
    (0x186208, 0x96148a84, 0x92140000),   # lbu s4, 0(s0) -> lhu s4, -0x757c(s0)
    (0x186238, 0x96038a84, 0x82030000),   # lb v1, 0(s0) -> lhu v1, -0x757c(s0)
    (0x186254, 0xa6028a84, 0xa2020000),   # sb v0, 0(s0) -> sh v0, -0x757c(s0)
    (0x1869a4, 0x97858a84, 0x83858a84),   # lb a1, -0x757c(gp) -> lhu a1, -0x757c(gp)
    (0x186a10, 0x97858a84, 0x93858a84),   # lbu a1, -0x757c(gp) -> lhu a1, -0x757c(gp)
    (0x186a70, 0x97858a86, 0x83858a85),   # lb a1, -0x757b(gp) -> lhu a1, -0x757a(gp)
    (0x186adc, 0x97858a86, 0x93858a85),   # lbu a1, -0x757b(gp) -> lhu a1, -0x757a(gp)
    (0x186c30, 0x00041040, 0x27828a84),   # get_csel_char(a0): sll v0, a0, 1
    (0x186c34, 0x005c1021, 0x00441021),   # addu v0, v0, gp
    (0x186c3c, 0x94428a84, 0x80420000),   # lb v0, 0(v0) -> lhu v0, -0x757c(v0)
    (0x186c40, 0x00041840, 0x27838a84),   # set_csel_char(a0, a1): sll v1, a0, 1
    (0x186c44, 0x007c1821, 0x00641821),   # addu v1, v1, gp
    (0x186c4c, 0xa4658a84, 0xa0650000),   # sb a1, 0(v1) -> sh a1, -0x757c(v1)
)
PLAYER_CHAR_SITES = [
    0x1404a0, 0x1404a4, 0x1406fc, 0x14070c, 0x14072c, 0x146c20, 0x146ca4, 0x147598, 0x1491a0, 0x1491b4, 0x1491e0,
    0x14bb3c, 0x14bb84, 0x14d17c, 0x14d1e4, 0x14d254, 0x14d2bc, 0x14d384, 0x14d3e8, 0x14d458, 0x14d4c0, 0x1560cc,
    0x15610c, 0x157694, 0x157c1c, 0x16bc84, 0x16bc98, 0x16f8d8, 0x16f8f0, 0x175960, 0x175974, 0x175a48, 0x175acc,
    0x175aec, 0x175bf8, 0x175ce8, 0x175d54, 0x175d74, 0x175dd4, 0x176244, 0x17624c, 0x1914e8, 0x19cb1c, 0x19d3e4,
    0x19d454, 0x19dd1c, 0x19dd24, 0x19dd2c, 0x19dd3c, 0x19fbe0, 0x1a0c4c, 0x1a0c54, 0x1a0c5c, 0x1a0c6c, 0x1a1204,
    0x1a1274, 0x1b11c0, 0x1b11d4, 0x1b12bc, 0x1b13dc, 0x1b5204, 0x1b97c8, 0x1b9c5c, 0x1d1300, 0x1d15e8, 0x1d1b64,
    0x1d1ca8, 0x1d5cd4, 0x1d5d54, 0x1d6060, 0x1d6074, 0x1d6088, 0x1d60d8, 0x1d60e0, 0x1d6164, 0x1d640c, 0x1d644c,
    0x1d64b8, 0x1d6500, 0x1d6540, 0x1d65ac, 0x1d6628, 0x1d68ac, 0x1d68fc, 0x1d6964, 0x1d6ff0, 0x1d77ec, 0x1e04f8,
    0x1e2908, 0x1e2910]
PLAYER_CHAR_NEW = {0x33d8: 0x33d8, 0x33d9: 0x33da}
# the same through a pointer to 0x1a533c0 (+0x18 / +0x19)
PLAYER_CHAR_SITES_PTR = [0x14ba68, 0x14baa0, 0x14bac8, 0x187828, 0x18782c, 0x1b1fb8, 0x1b1fdc, 0x1b1fe4, 0x1b1fe8,
                         0x1b201c, 0x1b2028, 0x1d1f74, 0x1d1fb8, 0x1d1fe0, 0x1b215c, 0x1b21ec, 0x1b21f4, 0x1b2200,
                         0x1b220c, 0x1b2470, 0x1b2478, 0x1d5f8c, 0x1d5f90]
PLAYER_CHAR_NEW_PTR = {0x18: 0x18, 0x19: 0x1a}
# Character ids masked to a byte before use: 0x140870(song, character) before comparing with the song's
# character, and before indexing the character table (0x1820b0 / 0x182260: intro sheet; 0x1a68e0 / 0x1a6930: name
# etc.; 0x183e44 / 5c: default characters; 0x188370; 0x1d6b70; ...).  `andi .., 0xff` -> `andi .., 0xffff`.
CHAR_BYTE_MASKS = [0x140870, 0x1820cc, 0x18227c, 0x183e44, 0x183e5c, 0x188384, 0x1a68e0, 0x1a6930, 0x1d6b70,
                   0x185304, 0x185308, 0x185394, 0x185398, 0x185410, 0x1859ac, 0x186668,
                   0x183cc4, 0x183d28, 0x1b12c4, 0x1d6be8, 0x1d6c10,
                   0x185a48,                         # 0x185a40: is the character's sheet loaded
                   0x14920c, 0x1492a4]               # intro screen: 1820b0(song, 1P / 2P character)
ROW_READS = [0x175e9c, 0x1824e0, 0x182540, 0x1825d0, 0x182630, 0x182690, 0x188720, 0x1a457c]
# Music select categories (REPORT.md 4.11): 8 kinds, one more per entry of categories.CATEGORIES.
# Every kind-indexed table moves to ext (references in p14_refs_cat.py); loops over the kinds get the new
# count; the song filter 0x1c5170 answers kinds >= 8 from a per-song category table.
KINDS0 = 8
# IMAGE entry -> texture slot map (1 byte per entry, 0xff = not loaded): 0x450 bytes before the page buffers,
# 0x400 of them set to 0xff by 0x13cec0.  More than ~1100 entries overflow it: it moves to ext.
SLOTMAP_VA, SLOTMAP_SIZE, SLOTMAP_INIT_BOUND = 0xfc1bb0, 0x4000, 0x13cf08
# The sprite function 0x13b900 (character animation on the play screen, ...) rejects sheets >= 0x400.
SPRITE_SHEET_BOUND = 0x13b908
SLOTMAP_REFS = [(0x13a444, 0x13a450), (0x13a4a4, 0x13a4b0), (0x13a9f0, 0x13a9f4), (0x13aa8c, 0x13aa90),
                (0x13ab14, 0x13ab18), (0x13ac18, 0x13ac28), (0x13aca4, 0x13acac), (0x13ad34, 0x13ad40),
                (0x13ad98, 0x13ada0), (0x13af30, 0x13af38), (0x13b040, 0x13b048), (0x13b130, 0x13b138),
                (0x13b21c, 0x13b228), (0x13b754, 0x13b760), (0x13b830, 0x13b838), (0x13b978, 0x13b988),
                (0x13c368, 0x13c36c), (0x13cee0, 0x13cef0)]
CAT_CAROUSEL, CAT_FOLDER, CAT_PTRS = 0x1ae6690, 0x1ae66c0, 0x1ad4a50      # 4 / 0xc / 0x18 bytes per kind
CAT_ICON61, CAT_ICON18 = 0x21f730, 0x220320                               # 8 bytes per kind
CAT_SORTED = [0x21fa00, 0x21fa30]                                          # kind lists, 8 terminates
CAT_KIND_LOOPS = [0x1c5a28, 0x1c7594, 0x1c7ae0, 0x1c7c50, 0x1c7cc8, 0x1c8270, 0x1c83b4, 0x1ca688, 0x1ca6d8,
                  0x1ca944, 0x1ca998, 0x1ca9b0, 0x1caa38, 0x1cc3f4, 0x1cc424, 0x1cc478]   # slti x, 8
# The carousel is filled in kind order by the loop at 0x1cc38c (kinds with songs only); right after it,
# `jal 0x1c7130` (a0 set in its delay slot) is redirected to a stub that reorders the filled carousel:
# 1-3 .. 13, 14 NEW, 15, Secret, My Best, TV ANIME, CS, BEMANI, ee'MALL, Level, Name, RANDOM (wraps around).
CAT_CAROUSEL_DONE, CAT_CAROUSEL_NEXT = 0x1cc400, 0x1c7130
CAT_CLEAR, CAT_CLEAR_CALL = 0x1c7d10, 0x1cc370
# The music select draws a song's crossover band (record +0x34 via 0x1823b0, sprite table 0x21f630) at
# 0x1bf734.  It is shown in the BEMANI category only: the call goes to a stub that returns 0 (no band)
# unless the current carousel kind (0x1ca5b0(0)) is BEMANI.
BAND_CALL, BAND_GET, CAT_CURRENT = 0x1bf734, 0x1823b0, 0x1ca5b0      # clears the original kinds' lists before a rebuild
CAT_FILTER = 0x1c5170                 # (song, mode, kind) -> song shows in that kind (flag test)
CAT_FRAME = (0x1ca660, 0x1caa6c, 0x90, 0x70)   # prologue, epilogue, frame, array sp+0x70 + 4 * kind
SHEET_CAT, SHEET_CAT2 = 61, 18
# (sheet, page, free area x0 y0 x1 y1, icon height).  The game uploads a fixed set of pages per sheet, so
# the icons go into unused parts of existing pages (a new page is not loaded).
# Carousel icons (sheet 61 table): (sprite, sheet) per kind, at the size of the game's own icons.
# (sheet, page, [(area, category keys)])
# Only pages that are in VRAM when the carousel is drawn work: the game re-uploads pages into a few VRAM slots
# per draw, and icons on sheet 5 / 71 pages showed other textures (sheet 61 bars) or black.  The free parts
# of sheet 61 page 3 and of the music select background (IMAGE entry 1, page 4 below y 320) hold 10 icons at
# full size; with BEMANI and 15 (12 total) every icon is scaled to 88% (the largest scale at which all fit).
CAT_ICON_SCALE = 0.72
CAT_CAROUSEL_AREAS = [(SHEET_CAT, 3, [((316, 0, 512, 512), ['6-7', 'bemani', '16', '1-3', 'cs', '12', '9']),
                                      ((0, 332, 316, 512), ['15', '8', '10', '19', '4-5', '11'])]),
                      (1, 4, [((0, 322, 512, 512), ['17', '18', '20', '13'])])]
CAT_ICON_AREAS = [(SHEET_CAT2, 1, (0, 366, 512, 512), 46)]


class Ext:
    """Second PT_LOAD segment right after .bss, filled front to back."""
    def __init__(self):
        self.b = bytearray()
        self.holes = []                                 # [start, end) gaps left by aligned reservations

    def reserve_aligned(self, n, align):
        """n bytes at a VA aligned to `align`; the gap before them is filled later by put() / string()."""
        pad = -self.va(len(self.b)) % align
        if pad:
            self.holes.append([len(self.b), len(self.b) + pad])
        self.b += bytes(pad)
        return self.alloc(n, 16)

    def alloc(self, n, align=16):
        self.b += bytes(-len(self.b) % align)
        o = len(self.b); self.b += bytes(n)
        return o

    def put(self, data, align=16):
        for h in self.holes:                            # standalone tables and strings may go into a gap
            o = h[0] + (-h[0] % align)
            if o + len(data) <= h[1]:
                self.b[o:o + len(data)] = data; h[0] = o + len(data)
                return o
        o = self.alloc(len(data), align); self.b[o:o + len(data)] = data
        return o

    def va(self, o):
        return EXT_VA + o

    def string(self, s):
        return self.va(self.put(bytes(s) + b'\0', 4))


def set_imm_checked(elf, v, op, old, new):
    i = ins_get(elf, v)
    assert i >> 26 == op and i & 0xffff == old & 0xffff, 'unexpected instruction at %x: %08x' % (v, i)
    ins_set_imm(elf, v, new)


def relocate(elf, groups, new_target):
    """Repoint lui-based references.  groups: [(lui VA, [user VAs])].  Luis that share a user (different
    paths into one instruction) form one component and get one common upper half."""
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x
    owner = {}
    for lui, users in groups:
        find(lui)
        for u in users:
            if u in owner:
                parent[find(lui)] = find(owner[u])
            else:
                owner[u] = lui
    comps = {}
    for lui, users in groups:
        c = comps.setdefault(find(lui), [set(), set()])
        c[0].add(lui); c[1].update(users)
    for luis, users in comps.values():
        users = sorted(users)
        olds = [ins_target(elf, owner[u], u) for u in users]
        news = [new_target(u, t) for u, t in zip(users, olds)]
        lo, hi = min(news), max(news)
        up = ((lo + hi) // 2 + 0x8000) >> 16
        for u, t in zip(users, news):
            d = t - (up << 16)
            assert -0x8000 <= d < 0x8000, 'luis %s: targets too far apart' % [hex(x) for x in luis]
            ins_set_imm(elf, u, d & 0xffff)
        for lui in luis:
            assert ins_get(elf, lui) >> 26 == 0x0f
            ins_set_imm(elf, lui, up)
    return len(comps)


def free_rect(subs, sdef, w, h, taken):
    """First area of w x h that no sprite uses and that has a single colour (pages scanned in order)."""
    rects = [sdef.rect(i) for i in range(sdef.n)] + taken
    rects = [r for r in rects if r[2] and r[0] != 0xffff]
    for p in range(1, len(subs)):
        if len(subs[p]) < 0x410 + 512 * 512:
            continue
        page = Page(subs[p]); base = (p - 1) * 512; px = bytes(page.px)
        for y in range(0, page.h - h + 1, 2):
            for x in range(0, page.w - w + 1, 4):
                gy = base + y
                if any(x < r[0] + r[2] and r[0] < x + w and gy < r[1] + r[3] and r[1] < gy + h for r in rects):
                    continue
                row = px[y * page.w + x:y * page.w + x + w]
                if row.count(row[0]) != w:
                    continue
                if all(px[(y + k) * page.w + x:(y + k) * page.w + x + w] == row for k in range(1, h)):
                    return (x, gy, w, h)
    raise RuntimeError('no free %dx%d area' % (w, h))


def add_sprites(raw, songs, new_entries):
    """Title / artist / genre / banner sprite for every song: new rects in free areas of each sheet."""
    out = [dict() for _ in songs]
    for sheet, off, key in ((SHEET_TITLE, 0x10, 'title'), (SHEET_ARTIST, 0x18, 'artist'),
                            (SHEET_GENRE, 0x38, 'genre'), (SHEET_BANNER, 0x40, 'banner')):
        subs = read_entry(raw(sheet)); sdef = SpriteDef(subs[0]); taken = []
        for k, s in enumerate(songs):
            src, sr = s.sprite(off)
            w, h = sr[2], sr[3]
            try:
                r = free_rect(subs, sdef, w, h, taken)
            except RuntimeError:
                r = free_rect(subs, sdef, min(w, 152), h, taken)
            taken.append(r)
            out[k][key] = sdef.append(r)
            blit(subs, r, src, sr)
        subs[0] = bytes(sdef.d); new_entries[sheet] = subs
        print('sheet #%d: %s sprites %s' % (sheet, key, [o[key] for o in out]))
    return out


def add_icons(raw, chars13, songs13, new_entries):
    """32x32 icons of the new characters into free cells of icon sheet #4."""
    subs = read_entry(raw(SHEET_ICON)); sdef = SpriteDef(subs[0]); taken = []; out = []
    for w, s in zip(chars13, songs13):
        idx, sheet = w[CHAR_ICON_WORDS[0]], w[CHAR_ICON_WORDS[1]] >> 16
        src = s.entry(sheet)
        r = free_rect(subs, sdef, 32, 32, taken); taken.append(r)
        out.append(sdef.append(r))
        blit(subs, r, src, SpriteDef(src[0]).rect(idx))
    subs[0] = bytes(sdef.d); new_entries[SHEET_ICON] = subs
    print('icons: sheet #%d sprites %s' % (SHEET_ICON, out))
    return out


def patch_song_count(elf, n):
    for v in COUNT_71:
        i = ins_get(elf, v)
        assert i >> 26 in (0x09, 0x0a) and i & 0xffff == 0x71, hex(v)   # addiu / slti
        ins_set_imm(elf, v, n)
    for v in COUNT_72:
        set_imm_checked(elf, v, 0x0a, 0x72, n + 1)
    for v in COUNT_70:
        set_imm_checked(elf, v, 0x0a, 0x70, n)


def patch_stack_arrays(elf, n):
    grow = sum(n * elem + 15 & ~15 for *_, elem in STACK_ARRAYS)
    size = THREAD_STACK_OLD + grow + (0x4000 if RAM32 else THREAD_STACK_MARGIN)
    size += -size % 0x10000
    for v in THREAD_STACK_SITES:
        i = ins_get(elf, v)
        assert i >> 26 == 0x0d and (i >> 21) & 31 == 0 and i & 0xffff == THREAD_STACK_OLD, hex(v)
        struct.pack_into('<I', elf, fo(v), (0x0f << 26) | (i & 0x001f0000) | (size >> 16))   # lui rt, size >> 16
    print('game thread stack: %#x bytes' % size)
    for pro, epis, users, base, mset, elem in STACK_ARRAYS:
        frame = -struct.unpack('<h', struct.pack('<H', ins_get(elf, pro) & 0xffff))[0]
        new_frame = frame + (n * elem + 15 & ~15)
        assert new_frame < 0x8000
        # nothing in the function may address the caller's frame (offsets >= frame from sp)
        for v in range(pro, epis[-1] + 8, 4):
            i = ins_get(elf, v)
            if (i >> 21) & 31 == 29 and i >> 26 in (0x20, 0x21, 0x23, 0x24, 0x25, 0x27, 0x28, 0x29, 0x2b, 0x37, 0x3f, 0x31, 0x39):
                assert (i & 0xffff) < frame, 'caller frame access at %x' % v
        set_imm_checked(elf, pro, 0x09, -frame, -new_frame)
        for v in epis:
            set_imm_checked(elf, v, 0x09, frame, new_frame)
        for v in users:
            i = ins_get(elf, v)
            assert base <= i & 0xffff < base + 8, hex(v)
            ins_set_imm(elf, v, frame + (i & 0xffff) - base)   # the array now sits in the added top part
        if mset is not None:
            set_imm_checked(elf, mset, 0x09, SONGS0 * elem, n * elem)


def set_size(elf, v, old, new):
    """`addiu rt, zero, old` -> load the constant `new` in one instruction (addiu / ori / lui)."""
    i = ins_get(elf, v)
    assert i >> 26 == 0x09 and (i >> 21) & 31 == 0 and i & 0xffff == old & 0xffff, 'unexpected at %x: %08x' % (v, i)
    rt = (i >> 16) & 31
    if new < 0x8000:
        i = (0x09 << 26) | (rt << 16) | new
    elif new < 0x10000:
        i = (0x0d << 26) | (rt << 16) | new             # ori: no sign extension
    else:
        assert new & 0xffff == 0, hex(new)
        i = (0x0f << 26) | (rt << 16) | (new >> 16)     # lui
    struct.pack_into('<I', elf, fo(v), i)


def save_list_cap(n):
    return n + RANDOMS + 2                              # song-id lists: every song, every random, terminator


# 選曲の長押しジャンプで進む曲数（u8 0x1ad4975）→ u16 0x1ad4976（未使用。初期化で 0 にするだけの 0x1c4564 がある）。
# 1 バイトのままだと、同じ 5 レベル帯に 256 曲以上あるとき数が一周して終わらず、フリーズした（実機で再現、REPORT 4.54）
SEL_STEP_SITES = [0x1bbaa0, 0x1bbab8, 0x1bbb84, 0x1bbb9c, 0x1bc138, 0x1bc190, 0x1bc1a0, 0x1bc1a4, 0x1bc25c, 0x1bc288,
                  0x1bc2ec, 0x1bc318, 0x1cf5f4, 0x1cf60c, 0x1cf6b4, 0x1cf6cc, 0x1d005c, 0x1d0074, 0x1d0084, 0x1d0088,
                  0x1d0114, 0x1d0140]


def patch_sel_step(elf):
    widen = {0x24: 0x25, 0x28: 0x29}                       # lbu -> lhu, sb -> sh
    for v in SEL_STEP_SITES:
        i = ins_get(elf, v)
        assert i >> 26 in widen and i & 0xffff == 0x4975, '%x: %08x' % (v, i)
        struct.pack_into('<I', elf, fo(v), (widen[i >> 26] << 26) | (i & 0x03ff0000) | 0x4976)


def patch_select(elf, ext, n):
    """Music select folder state -> ext with every song list widened to save_list_cap(n) ids, and the
    list of available songs -> ext with n entries."""
    cap = save_list_cap(n)
    block = 4 * cap + (SELG_BLOCK - SELG_IDS)
    size = SELG_HDR + 4 * block
    starts = [SELG_HDR + k * SELG_BLOCK for k in range(4)]

    def gmap(off):
        if off < SELG_HDR:
            return off
        k = min((off - SELG_HDR) // SELG_BLOCK, 3)
        r = off - starts[k]
        assert 0 <= r < SELG_BLOCK, hex(off)
        return SELG_HDR + k * block + (r if r < SELG_IDS else 4 * cap + r - SELG_IDS)

    g = ext.va(ext.alloc(size))
    relocate(elf, RS.SELG_REFS, lambda u, t: g + gmap(t - SELG_VA))
    want = {}
    for pc, e, h, i in RS.SELG_ACCESS:
        if e is not None:
            new = gmap(e + i) - gmap(e)
        elif h >= SELG_HDR:                             # base = (moved) list pointer + index
            new = gmap(h + i) - gmap(h)
        else:                                           # base = structure + index: the immediate picks the list
            k = min(range(4), key=lambda k: abs(i - starts[k]))
            assert abs(i - starts[k]) <= 0x20, hex(pc)
            new = SELG_HDR + k * block + i - starts[k]
        assert want.setdefault(pc, new) == new, 'conflicting offsets at %x' % pc
    for pc, new in want.items():
        old = ins_get(elf, pc) & 0xffff
        assert -0x8000 <= new < 0x8000
        if old != new & 0xffff:
            ins_set_imm(elf, pc, new & 0xffff)
    set_size(elf, SELG_SIZE_ALL[0], SELG_SIZE, size)
    for v in SELG_SIZE_IDS:
        set_size(elf, v, SELG_IDS, 4 * cap)
    for v in SELG_SIZE_BLOCK:
        set_size(elf, v, SELG_BLOCK, block)
    x = ext.va(ext.alloc(4 * n))
    relocate(elf, RS.SELX_REFS, lambda u, t: x + t - SELX_VA)
    set_size(elf, SELX_SIZE_SITE, 4 * SONGS0, 4 * n)
    print('select: folder lists of %d ids at %#x (%#x bytes), song list at %#x' % (cap, g, size, x))


def patch_folders(elf, ext, n):
    caps = []
    for k, (bound, step, tail, lui, use, stride, cap) in enumerate(FOLDER_KINDS):
        want = FOLDER_CAP_MAX if not RAM32 else min(max(cap, -(-cap * n // SONGS0)), FOLDER_CAP_MAX)   # 128 MB: room
        m = -(-(want - tail) // step)
        while tail + step * m > FOLDER_CAP_MAX:
            m -= 1
        new = tail + step * m
        assert new >= cap
        i = ins_get(elf, bound)
        old_x = i & 0xffff                              # loop clears `step` entries while index < x, then `tail`
        assert i >> 26 == 0x0a and step * -(-old_x // step) + tail == cap, hex(bound)
        ins_set_imm(elf, bound, new - tail)
        set_imm_checked(elf, stride, 0x09, cap * FOLDER_ENTRY, new * FOLDER_ENTRY)
        assert struct.unpack_from('<i', elf, fo(FOLDER_CAP_TABLE) + 4 * k)[0] == cap
        struct.pack_into('<i', elf, fo(FOLDER_CAP_TABLE) + 4 * k, new)
        point(elf, lui, use, ext.va(ext.alloc(FOLDER_LISTS * new * FOLDER_ENTRY)))
        caps.append(new)
    print('folder list capacities:', caps)


def patch_rows(elf):
    for v in ROW_READS:
        i = ins_get(elf, v)
        assert i >> 26 == 0x24, hex(v)                  # lbu
        imm = i & 0xffff
        assert imm in (0, ROW_FIELD), hex(v)
        new = imm - ROW_FIELD + ROW_FIELD_NEW
        struct.pack_into('<I', elf, fo(v), (0x25 << 26) | (i & 0x03ff0000) | (new & 0xffff))   # lhu


def _i(op, rs, rt, imm):
    return (op << 26) | (rs << 21) | (rt << 16) | (imm & 0xffff)


def _r(rs, rt, rd, funct):
    return (rs << 21) | (rt << 16) | (rd << 11) | funct


def _hi_lo(v):
    lo = v & 0xffff
    return ((v - (lo - 0x10000 if lo >= 0x8000 else lo)) >> 16) & 0xffff, lo


def patch_categories(elf, ext, cats, bem, icons61, icons18):
    """Add one music select category kind per categories.CATEGORIES entry.
    cats: category byte per song (categories.NONE = none); bem: 1 per song in the BEMANI category (songs can be
    in it and in a version category); iconsXX: (sprite, sheet) of the new icons."""
    new = len(CATEGORIES)
    K = KINDS0 + new
    bem_kind = [c[0] for c in CATEGORIES].index('bemani')
    counts = [sum(bem) if c == bem_kind else cats.count(c) for c in range(new)]
    # tables: carousel (K words + count + cursor), folder table, list pointers, capacities, icons
    car = ext.va(ext.alloc(4 * K + 4))
    fold = ext.va(ext.alloc(0xc * K))
    caps_old = list(struct.unpack_from('<8i', elf, fo(FOLDER_CAP_TABLE)))
    caps = caps_old + [c + 2 for c in counts]
    ptrs = bytearray(0x18 * K)
    lists_lo = ext.va(ext.alloc(0, 16))
    for k in range(KINDS0, K):              # new kinds are never cleared by 0x1c7d10; their buffers are static
        for j in range(FOLDER_LISTS):
            struct.pack_into('<I', ptrs, 0x18 * k + 4 * j, ext.va(ext.alloc(caps[k] * FOLDER_ENTRY)))
    lists_hi = ext.va(ext.alloc(0, 16))
    # The lists are rebuilt by OR-ing each song's chart mask into its entry (0x1c7570), after 0x1c7d10 has
    # cleared the original kinds.  The new kinds' buffers must be cleared too, or a rebuild (after a play)
    # mixes in the mask of the song that was at that position before (EX shown for songs without EX).
    # Its only call (0x1cc370) goes to a stub that zeroes them first.
    c = Asm(ext.va(ext.alloc(0x40, 16)))
    c.li('t0', lists_lo); c.li('t1', lists_hi)
    c.label('c_loop')
    c.op('sq', 'zero', 0, 't0')
    c.op('addiu', 't0', 't0', 16)
    c.op('bne', 't0', 't1', 'c_loop'); c.nop()
    c.op('j', CAT_CLEAR); c.nop()
    code = c.assemble()
    ext.b[c.base - EXT_VA:c.base - EXT_VA + len(code)] = code
    assert ins_get(elf, CAT_CLEAR_CALL) == (3 << 26) | (CAT_CLEAR >> 2)
    struct.pack_into('<I', elf, fo(CAT_CLEAR_CALL), (3 << 26) | (c.base >> 2))
    ptrs = ext.va(ext.put(ptrs))
    capt = ext.va(ext.put(struct.pack('<%di' % K, *caps)))
    sorted_kinds = [0, 1, 2, 7] + list(range(KINDS0, K)) + [K]
    sorted_new = [ext.va(ext.put(struct.pack('<%dI' % len(sorted_kinds), *sorted_kinds))) for _ in CAT_SORTED]
    for old, n_ in zip(CAT_SORTED, sorted_new):
        assert list(struct.unpack_from('<5I', elf, fo(old))) == [0, 1, 2, 7, 8]
    icon_tabs = []
    for va, ids in ((CAT_ICON61, icons61), (CAT_ICON18, icons18)):
        t = bytearray(elf[fo(va):fo(va) + 8 * KINDS0])
        for s, sheet in ids:
            t += struct.pack('<4H', s, 0, 0, sheet)
        icon_tabs.append(ext.va(ext.put(t)))
    cat_tab = ext.va(ext.put(bytes(cats) + b'\xff'))
    bem_tab = ext.va(ext.put(bytes(bem) + b'\0'))

    def carousel(u, t):
        o = t - CAT_CAROUSEL
        return car + o if o < 4 * KINDS0 else car + 4 * K + o - 4 * KINDS0
    relocate(elf, RC.CAROUSEL_REFS, carousel)
    for refs, old, newt in ((RC.FOLDER_REFS, CAT_FOLDER, fold), (RC.PTRS_REFS, CAT_PTRS, ptrs),
                            (RC.CAPS_REFS, FOLDER_CAP_TABLE, capt), (RC.SORTED_A_REFS, CAT_SORTED[0], sorted_new[0]),
                            (RC.SORTED_B_REFS, CAT_SORTED[1], sorted_new[1]), (RC.ICON61_REFS, CAT_ICON61, icon_tabs[0]),
                            (RC.ICON18_REFS, CAT_ICON18, icon_tabs[1])):
        relocate(elf, refs, lambda u, t, old=old, newt=newt: newt + t - old)
    for v in CAT_KIND_LOOPS:
        set_imm_checked(elf, v, 0x0a, KINDS0, K)
    pro, epi, frame, arr = CAT_FRAME                    # stack array indexed by kind
    grow = -(-(arr + 4 * K - frame) // 16) * 16
    if grow > 0:
        set_imm_checked(elf, pro, 0x09, -frame, -(frame + grow))
        set_imm_checked(elf, epi, 0x09, frame, frame + grow)
    # filter: kinds < 8 run the original code; BEMANI tests the per-song BEMANI byte; other kinds >= 8 compare
    # the song's category byte
    f = Asm(ext.va(ext.alloc(0x80, 16)))
    f.op('andi', 'v1', 'a2', 0xff)
    f.op('sltiu', 'at', 'v1', KINDS0)
    f.op('beq', 'at', 'zero', 'f_new'); f.nop()
    f.op('j', CAT_FILTER + 8)
    f.op('addiu', 'sp', 'sp', -0x20)                    # (original first instruction)
    f.label('f_new')
    f.op('addiu', 'at', 'zero', KINDS0 + bem_kind)
    f.op('bne', 'v1', 'at', 'f_cat'); f.nop()
    f.li('at', bem_tab); f.op('addu', 'at', 'at', 'a0'); f.op('lbu', 'v0', 0, 'at')
    f.op('jr', 'ra')
    f.op('sltu', 'v0', 'zero', 'v0')
    f.label('f_cat')
    f.li('at', cat_tab); f.op('addu', 'at', 'at', 'a0'); f.op('lbu', 'v0', 0, 'at')
    f.op('addiu', 'v1', 'v1', -KINDS0)
    f.op('xor', 'v0', 'v0', 'v1')
    f.op('jr', 'ra')
    f.op('sltiu', 'v0', 'v0', 1)
    code = f.assemble()
    ext.b[f.base - EXT_VA:f.base - EXT_VA + len(code)] = code
    stub = f.base
    assert ins_get(elf, CAT_FILTER) == _i(0x09, 29, 29, -0x20) and ins_get(elf, CAT_FILTER + 4) == _i(0x0c, 6, 3, 0xff)
    struct.pack_into('<II', elf, fo(CAT_FILTER), (2 << 26) | (stub >> 2), 0)
    # crossover band: BEMANI category only
    b = Asm(ext.va(ext.alloc(0x60, 16)))
    b.op('addiu', 'sp', 'sp', -0x20)
    b.op('sd', 'ra', 0, 'sp'); b.op('sd', 'a0', 8, 'sp')
    b.op('jal', CAT_CURRENT)
    b.op('addu', 'a0', 'zero', 'zero')
    b.op('andi', 'v0', 'v0', 0xff)
    b.op('addiu', 'at', 'zero', KINDS0 + bem_kind)
    b.op('bne', 'v0', 'at', 'b_none'); b.nop()
    b.op('ld', 'a0', 8, 'sp'); b.op('ld', 'ra', 0, 'sp')
    b.op('j', BAND_GET)
    b.op('addiu', 'sp', 'sp', 0x20)
    b.label('b_none')
    b.op('ld', 'ra', 0, 'sp')
    b.op('addiu', 'sp', 'sp', 0x20)
    b.op('jr', 'ra')
    b.op('addu', 'v0', 'zero', 'zero')
    code = b.assemble()
    ext.b[b.base - EXT_VA:b.base - EXT_VA + len(code)] = code
    assert ins_get(elf, BAND_CALL) == (3 << 26) | (BAND_GET >> 2)
    struct.pack_into('<I', elf, fo(BAND_CALL), (3 << 26) | (b.base >> 2))
    # carousel order
    keys = [k for k, _, _ in CATEGORIES]
    cs, bk = KINDS0 + keys.index('cs'), KINDS0 + keys.index('bemani')
    post14 = [KINDS0 + keys.index(k) for k in ('15', '16', '17', '18', '19', '20')]
    # 1-3 .. 13, 14 NEW, 15..20, Secret, My Best, TV ANIME, CS, BEMANI, ee'MALL, Level, Name, RANDOM
    order = [k for k in range(KINDS0, K) if k not in set(post14) | {cs, bk}] + [1] + post14 + [2, 3, 0, cs, bk, 7, 4, 5, 6]
    assert sorted(order) == list(range(K))
    otab = ext.va(ext.put(bytes(order)))
    tmp = ext.va(ext.alloc(4 * K))
    a = Asm(ext.va(ext.alloc(0x100, 16)))
    a.li('t0', car); a.op('lh', 't1', 4 * K, 't0')     # t1 = count
    a.li('t2', otab); a.li('t3', tmp)
    a.op('addiu', 't4', 'zero', K)                     # order entries left
    a.op('addu', 't5', 'zero', 'zero')                 # out count
    a.label('o_kind')
    a.op('lbu', 't6', 0, 't2')
    a.op('addu', 't7', 'zero', 'zero')
    a.label('o_scan')
    a.op('beq', 't7', 't1', 'o_next'); a.nop()
    a.op('sll', 't8', 't7', 2); a.op('addu', 't8', 't8', 't0'); a.op('lw', 't9', 0, 't8')
    a.op('bne', 't9', 't6', 'o_scan')
    a.op('addiu', 't7', 't7', 1)
    a.op('sll', 't8', 't5', 2); a.op('addu', 't8', 't8', 't3'); a.op('sw', 't6', 0, 't8')
    a.op('addiu', 't5', 't5', 1)
    a.label('o_next')
    a.op('addiu', 't4', 't4', -1)
    a.op('bgtz', 't4', 'o_kind')
    a.op('addiu', 't2', 't2', 1)
    a.op('addu', 't7', 'zero', 'zero')                 # copy back
    a.label('o_copy')
    a.op('beq', 't7', 't5', 'o_done'); a.nop()
    a.op('sll', 't8', 't7', 2); a.op('addu', 't9', 't8', 't3'); a.op('lw', 't9', 0, 't9')
    a.op('addu', 't8', 't8', 't0'); a.op('sw', 't9', 0, 't8')
    a.op('beq', 'zero', 'zero', 'o_copy')
    a.op('addiu', 't7', 't7', 1)
    a.label('o_done')
    a.op('j', CAT_CAROUSEL_NEXT); a.nop()
    code = a.assemble()
    ext.b[a.base - EXT_VA:a.base - EXT_VA + len(code)] = code
    assert ins_get(elf, CAT_CAROUSEL_DONE) == (3 << 26) | (CAT_CAROUSEL_NEXT >> 2)
    struct.pack_into('<I', elf, fo(CAT_CAROUSEL_DONE), (3 << 26) | (a.base >> 2))
    print('categories: %d kinds, songs per new kind %s, filter stub %#x, carousel order %s' % (K, counts, stub, order))


def save_size(n):
    """(used bytes, buffer size) of the save data for n songs.  Above 64 KB the size is rounded to 64 KB so
    that every size constant stays one instruction."""
    cap = save_list_cap(n)
    body = SAVE_SIZE + (-SAVE_SIZE % 16)
    used = body + sum(n * e for _, e in SAVE_ARRAYS) + 4 * cap + 4 + MOD.CFG_SIZE   # + mod settings
    new_size = used + 1                                 # + the memory-card checksum byte (last byte)
    return used, new_size + (-new_size % 0x10000)


def patch_save(elf, ext, n, mcb_o):
    """Save data and its I/O buffer -> ext, per-song arrays and the song-id list appended after the original
    layout.  mcb_o: the memory-card buffer, reserved 64 KB aligned at the start of ext (ext.reserve_aligned)."""
    cap = save_list_cap(n)
    body = SAVE_SIZE + (-SAVE_SIZE % 16)
    used, new_size = save_size(n)
    save = ext.va(ext.alloc(new_size)); io = ext.va(ext.alloc(new_size))
    mcb = ext.va(mcb_o)
    assert mcb % 0x10000 == 0
    arr, at = [], save + body
    for off, e in SAVE_ARRAYS:
        arr.append(at); at += n * e
    lst = at; at += 4 * cap + 4
    mod_cfg = at; at += MOD.CFG_SIZE                    # mod menu settings (saved with the game data)
    assert at <= save + new_size

    def new_target(use, t):
        if use in SAVE_SPLIT:                           # base pointer; the array offset is added later
            assert t == SAVE_VA, hex(use)
            k = SAVE_SPLIT[use]
            return arr[k] - SAVE_ARRAYS[k][0]
        off = t - SAVE_VA
        for k, (a, e) in enumerate(SAVE_ARRAYS):
            if a <= off < a + SONGS0 * e:
                return arr[k] + off - a
        if SAVE_LIST <= off < SAVE_LIST + SAVE_LIST_IDS:
            return lst + off - SAVE_LIST
        if SAVE_LIST + SAVE_LIST_IDS <= off < SAVE_LIST + SAVE_LIST_IDS + 4:
            return lst + 4 * cap + off - SAVE_LIST - SAVE_LIST_IDS
        return save + off

    relocate(elf, R.SAVE_REFS, new_target)
    relocate(elf, R.SAVE_IO_REFS, lambda u, t: io + t - SAVE_IO_VA)
    for v in SAVE_SIZE_SITES:
        set_size(elf, v, SAVE_SIZE, new_size)
    set_size(elf, SAVE_LIST_SIZE_SITE, SAVE_LIST_IDS + 4, 4 * cap + 4)
    assert struct.unpack_from('<II', elf, fo(SAVE_FILE_ENTRY)) == (SAVE_SIZE, 0x19)
    struct.pack_into('<II', elf, fo(SAVE_FILE_ENTRY), new_size, (new_size + 1023) // 1024)
    patch_mc_buffer(elf, ext, mcb, new_size)
    lo, hi = fo(0x24c000), fo(0x24d000)
    cnt = elf[lo:hi].count(SAVE_DIR_OLD)
    elf[lo:hi] = elf[lo:hi].replace(SAVE_DIR_OLD, SAVE_DIR_NEW)
    print('save: %#x bytes (%#x used) at %#x (I/O %#x, memory card %#x), arrays %s, directory renamed (%d strings)' %
          (new_size, used, save, io, mcb, [hex(a) for a in arr], cnt))
    return mod_cfg, save + (JUDGE_ADJ_VA - SAVE_VA)


def patch_mc_buffer(elf, ext, mcb, size):
    """Memory-card buffer -> mcb (64 KB aligned, size whole 64 KB), checksum = its last byte."""
    from mips import REGS
    for v in MC_LUI_START + MC_LUI_END:
        i = ins_get(elf, v)
        assert i >> 26 == 0x09 and i & 0xffff == (0x448 if v in MC_LUI_START else 0x6470), 'mc %x: %08x' % (v, i)
        rt = (i >> 16) & 31
        t = mcb if v in MC_LUI_START else mcb + size
        struct.pack_into('<I', elf, fo(v), _i(0x0f, 0, rt, t >> 16))
    for v in MC_COUNT:
        set_size(elf, v, 0xc05, size // 8)
    for v, (base, off) in MC_SUM.items():
        i = ins_get(elf, v)
        assert i >> 26 in (0x24, 0x28) and i & 0xffff == 0x6468, 'mc sum %x: %08x' % (v, i)
        struct.pack_into('<I', elf, fo(v), (i & 0xfc1f0000) | (REGS[base] << 21) | (off & 0xffff))
    # first-word check: v0 = *(u32 *)mcb; == 0 -> 0x1ea1a0 (with the save pointer load in between)
    v = MC_FIRST_WORD
    assert ins_get(elf, v) == 0x8e620448 and ins_get(elf, v + 4) == 0x50400004 and ins_get(elf, v + 8) >> 16 == 0x3c04
    a = Asm(ext.va(ext.alloc(0x20, 16)))
    a.word(_i(0x0f, 0, 2, mcb >> 16))                  # lui v0, hi(mcb)
    a.op('lw', 'v0', 0, 'v0')
    a.op('bne', 'v0', 'zero', 'mc_fail'); a.nop()
    a.word(ins_get(elf, v + 8))                        # lui a0, hi(save)  (already relocated)
    a.op('j', v + 0x18); a.nop()                       # 0x1ea1a0
    a.label('mc_fail')
    a.op('j', v + 12); a.nop()                         # 0x1ea194
    code = a.assemble()
    ext.b[a.base - EXT_VA:a.base - EXT_VA + len(code)] = code
    struct.pack_into('<II', elf, fo(v), (2 << 26) | (a.base >> 2), 0)


def dedup_chars_by_costume(elf14, raw14, chars, tv=()):
    """Deduplicate same-name + same-costume characters across versions, always keeping the newest version.

    Same costume is identified by matching debut version bits (w[1] & 0x7fff, w[37] for PSP 15..20)
    AND 32x32 icon RGB MAE < 12.0 across different source games (different costumes of the same
    character have different debut version bits and/or icon MAE >> 12, so they remain separate).
    Returns (known_p14_map, alias_to_newer_key, kept_chars, icon_src_list).
    """
    import numpy as np
    from PIL import Image

    def flat(im):                                      # 透明部分の隠れた色で違う絵と判定しないよう、灰色に重ねて比べる
        bg = Image.new('RGBA', (32, 32), (90, 90, 90, 255))
        bg.alpha_composite(im.convert('RGBA').resize((32, 32), Image.LANCZOS))
        return np.asarray(bg.convert('RGB'), dtype=np.float32)

    # 1. Index pop'n 14 native characters by (w[1] & 0x7fff, 0)
    sh_cache14 = {}
    buckets = {}
    for c in range(CHARS):
        w = struct.unpack_from('<44I', elf14, fo(CHAR_VA) + c * CHAR_SIZE)
        vb = w[1] & 0x7fff
        if not vb:
            continue
        sh = w[CHAR_ICON_WORDS[1]] >> 16
        if sh not in sh_cache14:
            subs = read_entry(raw14(sh))
            sh_cache14[sh] = (subs, SpriteDef(subs[0]))
        subs, sd = sh_cache14[sh]
        buckets.setdefault((vb & 0x3fff, 0), []).append((14, c, flat(SS._rgba(subs, sd.rect(w[CHAR_ICON_WORDS[0]])))))

    # 2. Process imported characters newest-version-first
    def ver_prio(v):
        return {16: 20, 15: 19, 13: 13, 12: 12, 11: 11, 10: 10, 9: 9, 8: 8, 7: 7, 70: 6.5}.get(v, v)

    # 置き換え先（SAME_COSTUME）が決まってから見るように、置き換えるキャラは最後に回す
    ordered = sorted(chars, key=lambda x: (x[0] in CV.SAME_COSTUME, -ver_prio(x[0][0])))
    known, alias, kept, kept_icons = {}, {}, [], []
    for key, rec, s in ordered:
        w = struct.unpack_from('<44I', rec, 0)
        vb, v37 = w[1] & 0x3fff, w[37] if 15 <= w[37] <= 20 else 0
        if hasattr(s, 'char_icon_im'):
            ico_src = s.char_icon_im(key[1])
            im = ico_src
        elif w[CHAR_ICON_WORDS[0]] == 0xffff:
            # Enemy/remix-only character with no icon sprite on disc: crop 32x32 face/upper-body from own portrait
            port_sh = w[11] >> 16
            if port_sh:
                pe = s.entry(port_sh)
                pr = SpriteDef(pe[0]).rect(0)
                pim = SS._rgba(pe, pr)
                bb = pim.getbbox()
                spr = pim.crop(bb) if bb else pim
                iw, ih = spr.size
                csz = min(iw, ih)
                im = spr.crop(((iw - csz) // 2, 0, (iw + csz) // 2, csz)).resize((32, 32), Image.LANCZOS)
            else:
                im = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
            ico_src = im
        else:
            src_e = s.entry(w[CHAR_ICON_WORDS[1]] >> 16)
            rect = SpriteDef(src_e[0]).rect(w[CHAR_ICON_WORDS[0]])
            ico_src = (src_e, rect)
            im = SS._rgba(src_e, rect)
        arr = flat(im)

        matched = None
        if (vb or v37) and key not in CV.CURATED and key not in CV.HARIAI:
            best_d = 8.0 if key in tv else 12.0        # 版権衣装は通常の衣装と似た顔が多いので厳しく
            for ref_ver, ref_id, ref_arr in buckets.get((vb, v37), ()):
                if ref_ver == key[0] or ref_ver != 14 and (ref_id in tv) != (key in tv):     # 版権衣装は通常の衣装と別
                    continue
                d = float(np.mean(np.abs(arr - ref_arr)))
                if d < best_d:
                    best_d = d
                    matched = (ref_ver, ref_id)

        same = CV.SAME_COSTUME.get(key)
        if same is not None and same[0] == 14:
            matched = same
        elif same is not None and same in alias:       # 置き換え先も重複なら、その先
            matched = (same[0], alias[same])
        elif same is not None and same in known:
            matched = (14, known[same])
        elif same is not None and any(k == same for k, _, _ in kept):
            matched = (same[0], same)
        if matched is not None:
            if matched[0] == 14:
                known[key] = matched[1]
            else:
                alias[key] = matched[1]
        else:
            kept.append((key, rec, s))
            kept_icons.append(ico_src)
            if (vb or v37) and key not in CV.HARIAI_NEW:
                buckets.setdefault((vb, v37), []).append((key[0], key, arr))
    return known, alias, kept, kept_icons


def native_tv_chars(elf14):
    """純正 14 の版権曲（曲の記録 +0x30 のビット 4）のキャラ番号。"""
    out = set()
    for k in range(DUMMY):
        r = elf14[fo(SONG_VA) + k * SONG_REC:fo(SONG_VA) + (k + 1) * SONG_REC]
        if struct.unpack_from('<I', r, 0x30)[0] & 4:
            out |= {r[0x20], r[0x21]}
    return out


def build_csel_rows(elf14, raw14, song_chars, extra_char_rows, src_by_ver, char_id, fam_of, tv, debut, icon_src,
                    new_keys, cs_keys, native_tv=()):
    """キャラセレクトの行のリスト [(キャラ番号のリスト, 緑ボタンの枠, 同名キャラのまとまり, 初出の作品)]。

    1 行 = 1 つの衣装（1P / 2P の色違い）。並びは通常のミミ・ニャミ（新しい作品から）、その後は作品の新しい順で、
    作品の中はその作品のキャラセレクトの順（charver.grid_rows。アイコンの絵で照合し、なければ名前）。"""
    import numpy as np
    from PIL import Image
    import popn7, popn8, popn9, popn10
    from proto_stage2 import SOURCES

    def arr(im):
        bg = Image.new('RGBA', (32, 32), (90, 90, 90, 255))
        bg.alpha_composite(im.convert('RGBA').resize((32, 32), Image.LANCZOS))
        return np.asarray(bg.convert('RGB'), dtype=np.float32)
    # 統合後のキャラ番号ごとの情報
    vers, fams, icons, tv_ids, key_of, cache = {}, {}, {}, set(), {}, {}
    for c in range(CHARS):
        w = struct.unpack_from('<44I', elf14, fo(CHAR_VA) + c * CHAR_SIZE)
        vers[c] = next((v for v in range(1, 15) if w[1] >> (v - 1) & 1), 14)
        o = fo(w[0])
        fams[c] = CV.family(14, c, elf14[o:elf14.index(b'\0', o)].decode('cp932', 'replace'))
        key_of[c] = (14, c)
        sh = w[CHAR_ICON_WORDS[1]] >> 16
        if sh not in cache:
            subs = read_entry(raw14(sh))
            cache[sh] = (subs, SpriteDef(subs[0]))
        icons[c] = arr(SS._rgba(cache[sh][0], cache[sh][1].rect(w[CHAR_ICON_WORDS[0]])))
    cs_ids = {c for c in range(CHARS) if CV.is_cs(14, c, ()) and c not in native_tv}
    tv_ids |= set(native_tv)
    for key, ico in zip(new_keys, icon_src):
        c = char_id[key]
        vers[c], fams[c], key_of[c] = debut[key], fam_of[key], key
        icons[c] = arr(ico if isinstance(ico, Image.Image) else SS._rgba(*ico))
        if key in tv:
            tv_ids.add(c)
        elif key in cs_keys:
            cs_ids.add(c)
    # ---- 衣装の組（1P / 2P）を作る
    units, done = [], set()

    def add_unit(ids):
        """ids を、作品が変わる所・2 つずつの組で名前が変わる所で分けて登録する（登録済みは飛ばす）。"""
        part = []
        for c in dict.fromkeys(ids):
            if c in done:
                continue
            if part and (key_of[c] in CV.SPLIT or key_of[part[-1]] in CV.SPLIT or vers[c] != vers[part[-1]] or (c in cs_ids) != (part[-1] in cs_ids)
                         or (c in tv_ids) != (part[-1] in tv_ids) or fams[c] != fams[part[-1]] and len(part) % 2 == 0):
                units.append(part)
                part = []
            part.append(c)
            done.add(c)
        if part:
            units.append(part)
    for r in range(1, GRID_ROWS):
        add_unit([c for c in struct.unpack_from('<8h', elf14, fo(GRID_VA) + 16 * r) if c >= 0])
    done.add(struct.unpack_from('<h', elf14, fo(GRID_VA))[0])      # ランダム
    disc_rows = {}                                     # 作品 -> キャラセレクトの行（ディスクのキャラ番号）
    for v in (13, 12, 11, 10, 9, 8, 7):
        src = src_by_ver.get(v)
        if src is not None:
            disc_rows[v] = CV.grid_rows(v, src.elf)
            for row in disc_rows[v]:
                # 版権衣装は曲ごとに別枠（下の song_chars で）。ディスクの行は別の作品の衣装が並ぶことがある
                add_unit([char_id[v, c] for c in row if (v, c) in char_id and char_id[v, c] not in tv_ids])
    for row_keys, _ in extra_char_rows:
        add_unit([char_id[k] for k in sorted(row_keys)])
    for cs in song_chars:
        ks = sorted(set(cs))
        pair = len(ks) == 2 and ks[0][0] == ks[1][0] and ks[1][1] - ks[0][1] in (1, 3, 10000)
        if pair and ks[0] in tv and ks[1] in tv:
            ia, ib = char_id[ks[0]], char_id[ks[1]]
            if ia not in done and ib not in done:
                fams[ib] = fams[ia]
        if len(ks) == 1 or pair and (fams[char_id[ks[0]]] == fams[char_id[ks[1]]]):
            add_unit([char_id[k] for k in ks])
        else:                                          # 2 人の別キャラ
            for k in ks:
                add_unit([char_id[k]])
    # 同じ衣装の色違い（11 のウラ譜面）と、同じ衣装の PS1 版は、1 つの行にまとめる
    def extra_color(u):
        k = key_of[u[0]]
        return (k[0] in (5, 6, 50, 60, 71) and k not in CV.CURATED or k[0] == 11 and 147 <= k[1] <= 159)    # PS1 / ウラ)
    merged = [list(u) for u in units if not extra_color(u)]
    for u in units:
        if extra_color(u):
            t = None
            if u[0] not in tv_ids:
                t = next((m for m in merged if fams[m[0]] == fams[u[0]] and vers[m[0]] == vers[u[0]]
                          and (m[0] in cs_ids) == (u[0] in cs_ids) and len(m) + len(u) <= 8 and m[0] not in tv_ids), None)
            if t is not None:
                t.extend(u)
            else:
                merged.append(list(u))
    # ---- 各作品のキャラセレクトの並び（照合用: アイコンと名前）
    rd = {10: popn10.char11, 9: popn9.char9, 8: popn8.char8, 7: popn7.char7}
    disc_seq = {}
    for v, rows_v in disc_rows.items():
        src, seq, sheets = src_by_ver[v], [], {}
        for row in rows_v:
            ims, fm = [], []
            for c in row:
                try:
                    if v in rd:
                        w = struct.unpack('<44I', rd[v](src.elf, c))
                    else:
                        csz = SOURCES[v].get('char_size', CHAR_SIZE)
                        o = SOURCES[v]['char'] + c * csz
                        w = struct.unpack('<44I', (bytes(src.elf[o:o + csz]) + bytes(CHAR_SIZE))[:CHAR_SIZE])
                    fm.append(CV.family(v, c, src.cstr(w[0]).decode('cp932', 'replace') if w[0] else ''))
                    sh = w[CHAR_ICON_WORDS[1]] >> 16
                    if sh not in sheets:
                        subs = src.entry(sh)
                        sheets[sh] = (subs, SpriteDef(subs[0]))
                    ims.append(arr(SS._rgba(sheets[sh][0], sheets[sh][1].rect(w[CHAR_ICON_WORDS[0]]))))
                except (struct.error, IndexError, KeyError, ValueError, AssertionError):
                    continue
            seq.append((row, ims, fm))
        first = next((k for k, (_, _, fm) in enumerate(seq) if any(f in ('MIMI', 'NYAMI') for f in fm)), 0)
        disc_seq[v] = seq[first:] + seq[:first]        # 画面は輪なので、ミミ・ニャミの所から始める

    def rank_in(v, u):
        """作品 v のキャラセレクトでの順番（なければ None）。"""
        if v == 14:
            return u[0] if u[0] < CHARS else None
        best = None
        for k, (row, ims, _) in enumerate(disc_seq.get(v, ())):
            if any(char_id.get((v, r)) in u for r in row):
                return k
            if u[0] in tv_ids:                         # 版権衣装の絵は通常の衣装と似ているので照合しない
                continue
            for a_i in ims:
                d = float(np.abs(a_i - icons[u[0]]).mean())
                if d < 14 and (best is None or d < best[0]):
                    best = (d, k)
        if best is not None:
            return best[1]
        if u[0] in tv_ids:
            return None
        return next((k for k, (_, _, fm) in enumerate(disc_seq.get(v, ())) if fams[u[0]] in fm), None)

    def sort_key(u):
        k = sort_key0(u)
        # CS・版権は最後（中は作品の新しい順）
        return (3,) + k[1:] if u[0] in tv_ids else (2,) + k[1:] if u[0] in cs_ids else k

    def sort_key0(u):
        c, v = u[0], vers[u[0]]
        if fams[c] in ('MIMI', 'NYAMI') and c not in tv_ids and key_of[c] not in CV.NOT_NORMAL:
            return (0, -v, 0 if fams[c] == 'MIMI' else 1, c, 0)
        if v >= 15:                                    # PSP: 記録の順
            return (1, -v, {16: 0, 15: 1}.get(key_of[c][0], 2), key_of[c][1], 0)
        order = [(0, rank_in(v, u))]
        if v <= 6:
            order = [(0, CV.p6_rank(fams[c]) if c not in tv_ids else None), (1, rank_in(7, u))] + [(k, rank_in(k, u)) for k in range(8, 14)]
        else:
            order += [(k, rank_in(k, u)) for k in range(v + 1, 14)]
        for n_o, r in order:
            if r is not None:
                return (1, -v, n_o, r, c)
        return (1, -v, 99, key_of[c][0], key_of[c][1])
    return [(u, CV.TV if u[0] in tv_ids else CV.CS if u[0] in cs_ids else vers[u[0]], fams[u[0]] if u[0] not in tv_ids else 'tv%d' % u[0], vers[u[0]])
            for u in sorted(merged, key=sort_key)]


def attach_char_sprites(new_chars, words, icon_src, port, remap, add_entry):
    """Move every added character's nameplate (and missing face icons) into its main sheet.

    The play screen loads only the main sheet (record word 13), where all pop'n 14 characters keep their
    nameplate; a reference to any other sheet draws a garbage sprite (a purple square over the lanes) and
    no name.  Affected sources: pop'n 7 / BEST HITS! / pop'n 8 (separate nameplate sheet) and the
    converted PSP / PS1 characters, whose face references (words 6 / 8) also have to be real face sprites.
    Words 14+2j are action numbers (pointer-table index of action slot j), not sprites: left alone.
    pop'n 7..10 and BEST HITS! records have no face references into the main sheet (char11_words assumes
    sprites 1 / 2, often body parts that then show beside the song title): they get their own 32x32 icon.
    icon_src: per character, its icon as an image or (sheet subfiles, rect).
    Rewrites words 2/3 and 6/8 and ports each patched main sheet."""
    from PIL import Image
    import charbuild as CB
    sheets = {}                                       # (source game, main entry) -> [(source, character id, words)]
    for ((_, cid), _, s), w, ico in zip(new_chars, words, icon_src):
        sheets.setdefault((s.ver, w[CHAR_ENTRY_WORD]), []).append((s, cid, w, ico))
    n_np, n_face = 0, 0
    for (k, _, _), w in zip(new_chars, words):         # 曲中の映像のキャラ: 判定・FEVER でも動きを変えない
        for slot, act in CV.MOVIE_ACTS.get(k, {}).items():
            w[14 + 2 * slot] = act
    for key, users in sheets.items():
        main = key[1]
        images, patches = [], []                      # patches: (words, sprite word numbers, image index)
        for s, cid, w, ico in users:
            converted = hasattr(s, 'char_icon_im')
            if w[3] == 0:
                nm = s.cstr(w[0]).decode('cp932', 'replace') if w[0] and hasattr(s, 'cstr') else ''
                official = s.char_nameplate_im(cid) if hasattr(s, 'char_nameplate_im') else None
                plate = CB.nameplate_cell(nm or ' ', official)
            elif w[3] >> 16 != main:
                subs = s.entry(w[3] >> 16)
                plate = SS._rgba(subs, SpriteDef(subs[0]).rect(w[2] & 0xffff))
            else:
                plate = None
            if plate is not None:
                patches.append((w, (2,), len(images))); images.append(plate); n_np += 1
                w[3] = main << 16
            if converted or s.ver in (7, 8, 9, 10, 70):
                face = (ico if isinstance(ico, Image.Image) else SS._rgba(*ico)).convert('RGBA')
                if face.size != (32, 32):
                    face = face.resize((32, 32), Image.LANCZOS)
                patches.append((w, (6, 8), len(images))); images.append(face); n_face += 1
        if not images:
            continue
        blob = users[0][0].raw(main)
        blob, numbers = CB.attach_sprites(blob, images, old_box=users[0][0].ver in (7, 8, 9, 10, 70))
        for w, targets, i in patches:
            for k in targets:
                w[k] = numbers[i]
        assert key not in remap
        remap[key] = add_entry(blob)                  # port() now returns the patched sheet
    print('character sheets: %d nameplates and %d face icons moved into main sheets' % (n_np, n_face))


def song_key(genre, notes):
    """Identity of a song across versions: normalised genre name + NORMAL / HYPER note counts."""
    t = unicodedata.normalize('NFKC', genre.decode('cp932', 'replace'))
    t = ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in t)
    return ''.join(c for c in t if c.isalnum()).upper(), notes


def chart_notes(container):
    ci = chart_info(container)
    return tuple(ci[k][0] if ci[k] else 0 for k in (0, 1))


def known_songs(iso14, songs):
    """song_key of pop'n 14's songs (charts from its row table) and of the songs imported so far."""
    i14 = Iso(iso14); r = i14.find('/' + ELF_NAME); e = i14.read(r['lba'], r['size'])
    out = set()
    for k in range(DUMMY):
        o = fo(SONG_VA) + k * SONG_REC
        g = e[fo(struct.unpack_from('<I', e, o)[0]):].split(b'\0')[0]
        ro = fo(ROW_VA) + e[o + ROW_FIELD] * ROW_SIZE
        out.add(song_key(g, (struct.unpack_from('<H', e, ro)[0], struct.unpack_from('<H', e, ro + 20)[0])))
    for s in songs:
        out.add(song_key(s.genre, chart_notes(s.sd_files[1])))
    return out


def patch_char_fields(elf):
    """Character ids: u8 at record +0x20 / +0x21 -> u16 at +0x24 / +0x26 (all readers)."""
    for v, field in CHAR_READS.items():
        i = ins_get(elf, v)
        op, imm = i >> 26, i & 0xffff
        assert op in (0x20, 0x24), hex(v)                  # lb / lbu
        new_imm = imm + CHAR_FIELD_NEW[field] - field
        struct.pack_into('<I', elf, fo(v), ((op + 1) << 26) | (i & 0x03ff0000) | (new_imm & 0xffff))


def patch_player_chars(elf):
    """1P / 2P character of the coming song: u8 at 0x1a533d8 / d9 -> u16 at 0x1a533d8 / da."""
    widen = {0x20: 0x25, 0x24: 0x25, 0x28: 0x29}           # lb / lbu -> lhu, sb -> sh
    for sites, new in ((PLAYER_CHAR_SITES, PLAYER_CHAR_NEW), (PLAYER_CHAR_SITES_PTR, PLAYER_CHAR_NEW_PTR)):
        for v in sites:
            i = ins_get(elf, v)
            op, imm = i >> 26, i & 0xffff
            assert op in widen and imm in new, 'unexpected instruction at %x: %08x' % (v, i)
            struct.pack_into('<I', elf, fo(v), (widen[op] << 26) | (i & 0x03ff0000) | new[imm])
    for v in CHAR_GP_SITES:
        i = ins_get(elf, v)
        assert i >> 26 in widen and (i >> 21) & 31 == 28 and i & 0xffff in CHAR_GP_NEW, '%x: %08x' % (v, i)
        struct.pack_into('<I', elf, fo(v), (widen[i >> 26] << 26) | (i & 0x03ff0000) | CHAR_GP_NEW[i & 0xffff])
    for v in CHAR_WORD_READS:
        i = ins_get(elf, v)
        assert i >> 26 == 0x24 and i & 0xffff == 0x18, '%x: %08x' % (v, i)
        struct.pack_into('<I', elf, fo(v), (0x25 << 26) | (i & 0x03ffffff))
    for v in DEFAULT_CHAR_SITES:                           # セーブデータの移動（patch_save）の後
        i = ins_get(elf, v)
        lo = (i + DEFAULT_CHAR_MOVE) & 0xffff
        assert i >> 26 in widen and lo % 2 == 0, '%x: %08x' % (v, i)
        struct.pack_into('<I', elf, fo(v), (widen[i >> 26] << 26) | (i & 0x03ff0000) | lo)
    for v, new_w, old_w in CSEL_CHAR_PATCHES:
        assert ins_get(elf, v) == old_w, 'unexpected csel insn at %x: %08x' % (v, ins_get(elf, v))
        struct.pack_into('<I', elf, fo(v), new_w)
    for v in CHAR_BYTE_MASKS:
        set_imm_checked(elf, v, 0x0c, 0xff, 0xffff)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('iso14', help="pop'n 14 FEVER! base ISO")
    ap.add_argument('out_or_iso13', help="output ISO path (or pop'n 13 ISO for legacy 3-argument syntax)")
    ap.add_argument('out_legacy', nargs='?', default=None, help='output ISO path (legacy 3-argument syntax)')
    ap.add_argument('--iso13', help="pop'n 13 カーニバル image (optional)")
    ap.add_argument('--songs13', default='all', help="pop'n 13 song table indices (comma list) or 'all'")
    ap.add_argument('--iso12', help="pop'n 12 いろは image: its songs are added after pop'n 13's")
    ap.add_argument('--isopmp', help="pop'n music portable (PSP) ISO: AC15 / portable / TV songs (needs --iso9)")
    ap.add_argument('--songspmp', default='all', help="pop'n portable DAT[12] indices (comma list) or 'all' (test)")
    ap.add_argument('--isopmp2', help="pop'n music portable 2 (PSP) ISO: AC16..20 / portable 2 songs (needs --iso9)")
    ap.add_argument('--dlcpmp2', help="pop'n music portable 2 DLC directory (e.g. path/to/psp/GAME/ULJM05959)")
    ap.add_argument('--songspmp2', default='all', help="pop'n portable 2 song IDs (comma list) or 'all' (test)")
    ap.add_argument('--iso11', help="pop'n 11 image: its songs are added after pop'n 12's")
    ap.add_argument('--iso10', help="pop'n 10 image: its songs are added after pop'n 11's")
    ap.add_argument('--iso9', help="pop'n 9 image: its songs are added after pop'n 10's")
    ap.add_argument('--iso6', help="pop'n music 6 (PS1) BIN image: only the songs no other release has (needs --iso9)")
    ap.add_argument('--iso5', help="pop'n music 5 (PS1) BIN image: its songs come after BEST HITS! (needs --iso9)")
    ap.add_argument('--iso4', help="pop'n music 4 (PS1) BIN image: its songs come after pop'n 5 (needs --iso9)")
    ap.add_argument('--iso3', help="pop'n music 3 (PS1) BIN image: its songs come after pop'n 4 (needs --iso9)")
    ap.add_argument('--iso2', help="pop'n music 2 (PS1) BIN image: includes all pop'n 1 songs (needs --iso9)")
    ap.add_argument('--iso1', help="pop'n music 1 (PS1) BIN image (optional; lowest priority before pop'n 6)")
    ap.add_argument('--isoanim', help="pop'n music アニメーションメロディ (PS1) BIN image (optional)")
    ap.add_argument('--isodisney', help="pop'n music ディズニーチューンズ (PS1) BIN image (optional)")
    ap.add_argument('--isobh', help="pop'n BEST HITS! image (.bin): its songs come last (needs --iso9)")
    ap.add_argument('--iso7', help="pop'n 7 image: its songs are added after pop'n 8's (needs --iso9)")
    ap.add_argument('--iso8', help="pop'n 8 image: its songs are added after pop'n 9's (needs --iso9: stand-in characters)")
    ap.add_argument('--ram32', action='store_true',
                    help="stay within the real PS2's 32 MB (default: PCSX2's 128 MB RAM mode, ExtraMemory = true)")
    ap.add_argument('--songs10', default='all', help="pop'n 10 song table indices (comma list) or 'all' (test)")
    ap.add_argument('--clone', type=int, default=0,
                    help="test: append this many copies of pop'n 14 songs (same data, new song ids)")
    ap.add_argument('--cat-test', action='store_true', help='test: put the copies into the new categories in turn')
    ap.add_argument('--clone-hidden', action='store_true', help='test: mark the copies hidden (+0x32 |= 0x8000)')
    ap.add_argument('--locked', action='store_true', help="keep pop'n 14's unlocking (EX charts, ee'MALL, hidden songs)")
    ap.add_argument('--entry-pad', type=int, default=0,
                    help='test: N empty IMAGE entries before the character sheets (pushes them to high numbers)')
    ap.add_argument('--official-banners', action='store_true',
                    help='use official in-game banners/genre logos from the source ISOs (skip assets/banners* and RemyWiki)')
    ap.add_argument('--remy-banners', action='store_true',
                    help='fetch banners from RemyWiki (cached in build/cache/remy_banners_v2/), ignoring local assets/banners*')
    ap.add_argument('--hostfs', action='store_true',
                    help='write a PCSX2 HostFS folder (patched ELF + loose data files) to the output path instead of an ISO')
    a = ap.parse_args()
    import fonts
    fonts.require()
    if a.out_legacy is not None:
        a.iso13 = a.out_or_iso13
        a.out = a.out_legacy
    else:
        a.out = a.out_or_iso13
    if a.hostfs and (os.path.isfile(a.out) or a.out.lower().endswith('.iso')):
        ap.error('--hostfs needs a folder as the output path')
    import remybanners as RB
    RB.set_mode('official' if a.official_banners else ('remy' if a.remy_banners else 'auto'))
    global RAM32
    RAM32 = a.ram32
    songs, origins = [], []
    if a.iso13:
        idx13 = S13.SONGS if a.songs13 == 'all' else [int(x) for x in a.songs13.split(',')]
        songs = [P13(a.iso13, index=i) for i in idx13]
        origins = [S13.ORIGIN[i] for i in idx13]
        print("pop'n 13: %d songs" % len(songs))
    have = known_songs(a.iso14, songs)                 # older / lower-quality versions: already present songs are skipped
    notes = {k[1] for k in have if k[1] != (0, 0)}
    genres = {k[0] for k in have}                      # normalised genre names of already present songs
    _stand_in_cache = {}

    def get_stand_in(idx):
        if a.iso9:
            if idx not in _stand_in_cache:
                _stand_in_cache[idx] = P9(a.iso9, idx)
            return _stand_in_cache[idx]
        return songs[0] if songs else None

    # Import priority ordered by audio & asset quality (highest -> lowest):
    #   PS2 native 44.1 kHz (14 base -> 13 -> 12 -> 11 -> 10 -> 9 -> 8 -> 7 -> BEST HITS!)
    #   -> PSP ATRAC3+ (portable 2 -> portable 1)
    #   -> PS1 CD-XA (5 -> 4 -> 3 -> 2 -> 1 -> 6; pop'n 6 last due to lowest audio quality)
    for ver, path, mod in ((12, a.iso12, S12), (11, a.iso11, S11), (10, a.iso10, S10),
                           (9, a.iso9, S9), (8, a.iso8, S8), (7, a.iso7, S7), (7, a.isobh, SB),
                           (16, a.isopmp2, SP2), (15, a.isopmp, SP),
                           (5, a.iso5, S5), (4, a.iso4, S4), (3, a.iso3, S3), (2, a.iso2, S2), (1, a.iso1, S1), (6, a.iso6, S6),
                           (41, a.isoanim, SA), (42, a.isodisney, SD)):
        if not path:
            continue
        added, dup = 0, []
        sel = {16: a.songspmp2, 15: a.songspmp, 10: a.songs10, 9: os.environ.get('SONGS9', 'all')}.get(ver, 'all')   # test subsets
        song_list = mod.SONGS if sel == 'all' else [int(x) for x in sel.split(',')]
        if mod is SP2 and not a.dlcpmp2:
            song_list = [i for i in song_list if i <= 86]
        for i in song_list:
            st = get_stand_in(getattr(mod, 'STAND_IN', 29))
            s = (PMP2(path, i, st, a.dlcpmp2) if mod is SP2
                 else PMP(path, i, st) if mod is SP
                 else P10(path, i, mod.GENRE[i]) if ver == 10 else P9(path, i, mod.TITLE.get(i)) if ver == 9
                 else P8(path, i, st) if ver == 8
                 else PBH(path, i, st) if mod is SB
                 else P5(path, i, st) if mod is S5
                 else P6(path, i, st) if mod is S6
                 else P4(path, i, st) if mod is S4
                 else P3(path, i, st) if mod is S3
                 else P2(path, i, st) if mod is S2
                 else P1(path, i, st) if mod is S1
                 else PAnim(path, i, st) if mod is SA
                 else PDisney(path, i, st) if mod is SD
                 else P7(path, i, mod.GENRE[i], mod.TITLE[i], st) if ver == 7
                 else P13(path, index=i, ver=ver))
            key = song_key(s.genre, chart_notes(s.sd_files[1]))
            alias_genres = [song_key(g.encode('cp932'), (0, 0))[0] for g in getattr(mod, 'GENRE_ALIASES', {}).get(i, ())]
            is_dup = key in have
            if not is_dup and i not in getattr(mod, 'NOT_DUP', ()) and not getattr(mod, 'UNIQUE', False):
                if (5 <= ver <= 10 or 15 <= ver <= 20) and key[1] != (0, 0) and key[1] in notes:
                    is_dup = True
                elif ver <= 8 and (key[0] in genres or any(ag in genres for ag in alias_genres)):
                    is_dup = True
            if is_dup:
                dup.append('%d %s' % (i, s.genre.decode('cp932')))
                continue
            have.add(key)
            if key[1] != (0, 0):
                notes.add(key[1])
            genres.add(key[0])
            for ag in alias_genres:
                genres.add(ag)
            s.band = mod.BAND.get(i, 0)
            s.genre_display = getattr(mod, 'GENRE_DISPLAY', {}).get(i)
            songs.append(s); origins.append(SB.ORIGIN_OVERRIDE.get(i, SB.GROUP_ORIGIN[s.group]) if mod is SB else mod.ORIGIN[i]); added += 1
        lbl = ('portable 2' if mod is SP2 else 'portable' if mod is SP else 'BEST HITS!' if mod is SB
               else 'Animelo' if mod is SA else 'Disney Tunes' if mod is SD else ver)
        print("pop'n %s: %d songs, %d already present: %s" % (lbl, added, len(dup), ', '.join(dup)))
    assign_ps1_chars(songs, iso1=a.iso1, old_isos={1: a.iso1, 2: a.iso2, 3: a.iso3, 4: a.iso4})

    # ---- Merge PMP2 extra charts (EX / H+EX) into existing imported songs (per-slot bank+BGM via slot_sd)
    native_extras = []
    if a.isopmp2:
        disc2 = DiscPMP2.get(a.isopmp2, a.dlcpmp2)
        for sid, (g_full, slot_specs) in SP2.EXTRA_CHARTS.items():
            g_b = g_full.encode('cp932')
            tgt = next((s for s in songs if s.genre == g_b and s.ver != 16), None)
            if tgt is None:
                native_extras.append((sid, g_b, slot_specs))
                continue
            bk2 = vp_bank_to_wp02(disc2.song_bank_ac(sid))
            bgm2 = at3_to_bgm14_pmp2(disc2.song_bgm_at3(sid))
            slot_evs = {slot: disc2.build_9btn_events(sid, diff) for slot, diff in slot_specs}
            tgt.sd_files[1] = patch_container_slots(tgt.sd_files[1], slot_evs)
            bk_off = len(tgt.sd_files)
            tgt.sd_files.extend([bk2, bgm2])
            bgm_off = bk_off + 1
            slot_sd = dict(getattr(tgt, 'slot_sd', {}))
            lv = bytearray(tgt.levels)
            meta2 = disc2.song_meta(sid)
            for slot, diff in slot_specs:
                slot_sd[slot] = (bk_off, bgm_off)
                lv[slot] = meta2['lv'][{'N': 4, 'H': 5, 'EX': 6}[diff]]
            tgt.slot_sd = slot_sd
            tgt.levels = bytes(lv)
            print("PMP2 extra charts -> imported %s (ver %s): %s" % (g_full, tgt.ver, [d for _, d in slot_specs]))
    n_songs = DUMMY + len(songs) + a.clone             # new song count N
    ids = list(range(DUMMY, n_songs))

    i14 = Iso(a.iso14)
    elf_r = i14.find('/' + ELF_NAME)
    elf = bytearray(i14.read(elf_r['lba'], elf_r['size']))
    elf14 = bytes(elf)
    sd = i14.find('/SD.DAT'); img = i14.find('/IMAGE.DAT'); sdp = i14.find('/SDP.DAT')
    sd_secs = sd['size'] // 2048
    disc_secs = os.path.getsize(a.iso14) // 2048
    ext = Ext()
    mcb_o = ext.reserve_aligned(save_size(n_songs)[1], 0x10000)   # first: its alignment gap is filled later

    # ---- IMAGE.DAT: category icons, song sprite cache, icons; backgrounds and character sheets appended
    itab = struct.unpack_from('<%dI' % (IMG_N + 1), elf, IMG_TAB_OFF)
    raw = lambda n: i14.read(img['lba'] + itab[n], (itab[n + 1] - itab[n]) * 2048)
    new_entries = {}
    ported, remap = [], {}                             # (source game, entry) -> 14 entry

    def add_entry(blob):
        ported.append(blob + bytes(-len(blob) % 2048))
        return IMG_N + len(ported) - 1

    def port(s, n):
        if (s.ver, n) not in remap:
            remap[s.ver, n] = add_entry(s.raw(n))
        return remap[s.ver, n]
    # category icons: carousel (sheet 61 table, (sprite, sheet) per category), then sheet 18
    native, keys, car_icons = cat_icons_native(CAT_ICON_SCALE), [c[0] for c in CATEGORIES], {}
    for sheet, page_no, spec in CAT_CAROUSEL_AREAS:
        subs = new_entries.get(sheet) or read_entry(raw(sheet)); sdef = SpriteDef(subs[0])
        placed = place_cat_icons(subs, sdef, page_no, [(area, [(keys.index(c), native[keys.index(c)]) for c in cs])
                                                       for area, cs in spec])
        new_entries[sheet] = subs
        car_icons.update({k: (v, sheet) for k, v in placed.items()})
        print('sheet #%d page %d: category icons %s' % (sheet, page_no, placed))
    assert len(car_icons) == len(CATEGORIES), 'category icons missing'
    cat_icons = [[car_icons[k] for k in range(len(CATEGORIES))]]
    for sheet, page_no, area, h in CAT_ICON_AREAS:
        subs = read_entry(raw(sheet)); sdef = SpriteDef(subs[0])
        cat_icons.append([(v, sheet) for v in add_cat_icons(subs, sdef, page_no, area, h)]); new_entries[sheet] = subs
        print('sheet #%d: category icons %s' % (sheet, cat_icons[-1]))
    # characters: pop'n 14's own where it has them, the others are added
    chars = []                                         # (key, record bytes, song) of every imported character
    chars_seen = set()
    song_chars = []                                    # per song: keys (source game, id) of its two characters
    for s in songs:
        cs = []
        src = getattr(s, 'char_src', s)                # pop'n 8 and older: characters borrowed from another game
        for c, rec in zip(s.char_ids, s.chars):
            if (src.ver, c) not in chars_seen:
                chars_seen.add((src.ver, c))
                chars.append(((src.ver, c), rec, src))
            cs.append((src.ver, c))
        song_chars.append(cs)
    # Also add series-specific playable Mimi & Nyami from every included disc (not tied to imported songs)
    extra_char_rows = []                               # [(keys_list, debut_ver), ...]
    extra_keys = set()                                 # 通常衣装のミミ・ニャミ（版権曲が使っていても版権衣装にしない）
    src_by_ver = {}
    for s in songs:
        src = getattr(s, 'char_src', s)
        src_by_ver.setdefault(src.ver, src)
    def _add_extra_pair(src, cids, recs, debut_ver):
        row_keys = []
        for c, rec in zip(cids, recs):
            if (src.ver, c) not in chars_seen:
                chars_seen.add((src.ver, c))
                chars.append(((src.ver, c), rec, src))
            row_keys.append((src.ver, c))
        if row_keys:
            extra_char_rows.append((row_keys, debut_ver))
            extra_keys.update(row_keys)
    # pop'n 13 / 12 / 11 (P13 SOURCES)
    from proto_stage2 import SOURCES
    for v_m, pairs in ((13, ((0, 1), (2, 3))), (12, ((0, 1), (2, 3))), (11, ((78, 79), (54, 55)))):
        src = src_by_ver.get(v_m)
        if src is None:
            continue
        cf = SOURCES[v_m]
        csz = cf.get('char_size', CHAR_SIZE)
        for pair in pairs:
            recs = []
            for c in pair:
                r = bytearray(src.elf[cf['char'] + c * csz:cf['char'] + (c + 1) * csz])
                if len(r) < CHAR_SIZE:
                    r += bytes(CHAR_SIZE - len(r))
                recs.append(bytes(r))
            _add_extra_pair(src, pair, recs, v_m)
    # pop'n 10 / 9 / 8 / 7 / BEST HITS! (pop'n 1 costume)
    import popn10, popn9, popn8, popn7, popnbh
    if 10 in src_by_ver:
        src = src_by_ver[10]
        for pair in ((99, 100), (65, 66)):
            _add_extra_pair(src, pair, [popn10.char11(src.elf, c) for c in pair], 10)
    if 9 in src_by_ver:
        src = src_by_ver[9]
        for pair, dv in (((128, 129), 9), ((80, 81), 9), ((78, 79), 6), ((208, 209), 5)):
            recs = []
            for c in pair:
                r = bytearray(popn9.char9(src.elf, c))
                struct.pack_into('<I', r, 4, 1 << (dv - 1))
                recs.append(bytes(r))
            _add_extra_pair(src, pair, recs, dv)
    if 8 in src_by_ver:
        src = src_by_ver[8]
        for pair in ((21, 22), (19, 20)):
            _add_extra_pair(src, pair, [popn8.char8(src.elf, c, 1 << 7) for c in pair], 8)
    if 7 in src_by_ver:
        src = src_by_ver[7]
        for pair in ((15, 16), (13, 14)):
            _add_extra_pair(src, pair, [popn7.char7(src.elf, c, 1 << 6) for c in pair], 7)
    if 70 in src_by_ver:
        src = src_by_ver[70]
        for pair, nm in (((2, 3), 'ミミ'), ((0, 1), 'ニャミ')):
            nptr = 0x70010000 + pair[0]
            src._vnames[nptr] = nm.encode('cp932', 'replace')
            _add_extra_pair(src, pair, [popnbh.charbh(src.elf, c, 1 << 0, name_ptr=nptr) for c in pair], 1)
    # 担当曲がなくても選べる衣装（マリィ・キングなど。charver.EXTRA_*）
    if 70 in src_by_ver:
        src = src_by_ver[70]
        for pair, nm, dv in CV.EXTRA_BH:
            nptr = 0x70020000 + pair[0]
            src._vnames[nptr] = nm.encode('cp932')
            _add_extra_pair(src, pair, [popnbh.charbh(src.elf, c, 1 << (dv - 1), name_ptr=nptr) for c in pair], dv)
    readers = {7: popn7.char7, 8: popn8.char8, 9: popn9.char9, 10: popn10.char11}
    for v_m, groups in CV.EXTRA_PS2.items():
        src = src_by_ver.get(v_m)
        if src is None:
            continue
        for ids_m in groups:
            if v_m == 11:
                cf, csz = SOURCES[11], SOURCES[11].get('char_size', CHAR_SIZE)
                recs = [(bytes(src.elf[cf['char'] + c * csz:cf['char'] + (c + 1) * csz]) + bytes(CHAR_SIZE))[:CHAR_SIZE]
                        for c in ids_m]
            else:
                recs = [readers[v_m](src.elf, c) for c in ids_m]
            _add_extra_pair(src, ids_m, recs, v_m)
    # PMP1 (pop'n 15 Mimi) & PMP2 (pop'n 16 Mimi & Nyami)
    if 15 in src_by_ver and hasattr(src_by_ver[15], 'extra_mimi_nyami'):
        src = src_by_ver[15]
        for cids, recs, dv in src.extra_mimi_nyami():
            _add_extra_pair(src, cids, recs, dv)
    if 15 in src_by_ver and hasattr(src_by_ver[15], 'extra_costumes'):
        src = src_by_ver[15]
        for cids, recs, dv in src.extra_costumes():
            _add_extra_pair(src, cids, recs, dv)
    if 16 in src_by_ver and hasattr(src_by_ver[16], 'extra_mimi_nyami'):
        src = src_by_ver[16]
        for cids, recs, dv in src.extra_mimi_nyami():
            _add_extra_pair(src, cids, recs, dv)
    # PS1 pop'n 5 Nyami (#527 + nameplate) & pop'n 6 Mimi (#689/690 + official icons #1447/1448)
    if a.iso5 or a.iso6:
        from ps1char import extra_ps1_mimi_nyami
        for vsrc, cids, recs, dv in extra_ps1_mimi_nyami(a.iso5, a.iso6):
            _add_extra_pair(vsrc, cids, recs, dv)
    if a.iso2 or a.iso3 or a.iso4:
        from ps1char import extra_old_mimi_nyami
        for vsrc, cids, recs, dv in extra_old_mimi_nyami({2: a.iso2, 3: a.iso3, 4: a.iso4}):
            _add_extra_pair(vsrc, cids, recs, dv)
    if a.iso6:
        from ps1char import apply_p6_icons
        apply_p6_icons(chars, a.iso6, a.iso5)
    # 衣装ごとの初出を記録に書く（キャラセレクトの作品の数字と、緑ボタンの絞り込みの両方がこれを使う）
    char_origins = {}
    for cs, o in zip(song_chars, origins):
        for c in cs:
            char_origins.setdefault(c, []).append(o)
    char_fam, char_tv, char_debut = {}, set(), {}
    for n_c, ((cv, cid), rec, src) in enumerate(chars):
        w0, w1 = struct.unpack_from('<2I', rec, 0)
        w37 = struct.unpack_from('<I', rec, 37 * 4)[0]
        cname = src.cstr(w0).decode('cp932', 'replace') if w0 else ''
        orgs = char_origins.get((cv, cid), [])
        dv = CV.debut(cv, cid, cname, w1, w37, orgs, 7 if cv == 70 else None)
        char_debut[cv, cid] = dv
        if (cv, cid) in CV.EXTRA_TV or orgs and all(o == 'tv' for o in orgs) and (cv, cid) not in extra_keys:
            char_tv.add((cv, cid))                     # 版権衣装: 同名キャラとは別枠
            char_fam[cv, cid] = 'tv:%s:%s' % (cv, cid)
        else:
            char_fam[cv, cid] = CV.family(cv, cid, cname)
        if dv <= 14:
            rec = bytearray(rec)
            struct.pack_into('<I', rec, 4, (w1 & ~0x3fff) | 1 << (dv - 1))
            chars[n_c] = ((cv, cid), bytes(rec), src)
    known, char_alias, new_chars, icon_src = dedup_chars_by_costume(elf14, raw, chars, char_tv)
    print("characters: %d used, %d in pop'n 14, %d deduped to newer version, %d added" % (
        len(chars), len(known), len(char_alias), len(new_chars)))
    words = [list(struct.unpack_from('<44I', r)) for _, r, _ in new_chars]
    # CS 曲が初出の衣装: 作品の表示（w[37] の下位 16 ビット）と緑ボタンは「CS」
    cs_keys = {k for k, _, _ in new_chars if CV.is_cs(k[0], k[1], char_origins.get(k, []))}
    for (k, _, _), w in zip(new_chars, words):
        if k[0] in (15, 16):                           # PSP: 枠の外を切り取る（純正の印 0x20。0x15f2b0、REPORT 4.60）
            w[37] |= 0x20 << 16
        if k in char_tv or k in cs_keys:
            w[37] = w[37] & ~0xffff | (CV.TV if k in char_tv else CV.CS)
    # character sheets and backgrounds first: they keep low entry numbers (see REPORT.md 4.12)
    for _ in range(a.entry_pad):
        add_entry(bytes(2048))
    attach_char_sprites(new_chars, words, icon_src, port, remap, add_entry)
    for (_, _, s), w in zip(new_chars, words):
        w[CHAR_ENTRY_WORD] = port(s, w[CHAR_ENTRY_WORD])
        for k in CHAR_REF_WORDS:
            if w[k] & 0xffff == 0 and w[k]:
                w[k] = port(s, w[k] >> 16) << 16
    bg = [port(getattr(s, 'bg_src', s), s.bg) for s in songs]
    print("pop'n 13 IMAGE entries ported: %d (%d..%d)" % (len(remap), IMG_N, IMG_N + len(ported) - 1))
    # list names (genre): pop'n 12-13 keep their own images (same lettering as 14); pop'n 11 and older
    # as well as pop'n portable (ver 15) are redrawn in a single unified pop'n 14-matched gothic font (genrefont.py)
    genre_ims = [SS._rgba(*s.sprite(0x38)) if 12 <= s.ver <= 13
                 else GF.render(getattr(s, 'genre_display', None) or s.genre.decode('cp932'))
                 for s in songs]
    print('list names: %d native (12-13), %d redrawn (<=11/portable)' % (
        sum(1 for s in songs if 12 <= s.ver <= 13), sum(1 for s in songs if not (12 <= s.ver <= 13))))
    if a.isopmp or a.isopmp2:
        # When PMP/PMP2 (pop'n 15+) is imported, pop'n 14 is no longer the latest title:
        # 1) Remove NEW badge on pop'n 14 AC/CS songs (0x1c41e4: `and v1, v0, v1` -> `move v1, zero`)
        #    while preserving ee'MALL badge (bit 3) and keeping pop'n 14 songs in the '14' category.
        assert ins_get(elf, 0x1c41e4) == 0x00431824, hex(ins_get(elf, 0x1c41e4))
        struct.pack_into('<I', elf, fo(0x1c41e4), 0x0000182d)
        # 2) Recolor pop'n 14 AC (yellow) & CS (magenta) genre list text to grayscale (renders black)
        #    on sheet 5 pages 1..2, leaving cyan (ee'MALL) and white/grey untouched.
        subs5 = list(new_entries.get(5) or read_entry(raw(5)))
        for pno in (1, 2):
            pg_b = bytearray(subs5[pno])
            for ci in range(256):
                po = 0x10 + ci * 4
                r, g, b, al = pg_b[po], pg_b[po + 1], pg_b[po + 2], pg_b[po + 3]
                if al > 0 and max(r, g, b) >= 10 and ((r > b + 15 and g > b + 15) or (r > g + 15 and b > g + 15)):
                    v = max(r, g, b)
                    pg_b[po] = pg_b[po + 1] = pg_b[po + 2] = v
            subs5[pno] = bytes(pg_b)
        new_entries[5] = subs5
        print("pop'n 14 NEW badge removed & genre text turned black (PMP/PMP2 imported)")
        # 3) Character select version emblems for pop'n 15..20: the series title logos (not the category
        #    images) on the free bottom-right area of sheet 6 page 1 (the char select UI page), and hook
        #    0x183e90 to select sprite (base_spr + w[37] - 15) when 15 <= char_tab[id].w[37] <= 20.
        #    An extra page on sheet 6 is NOT safe: the game only reserves VRAM for the sheet's original
        #    page, so the extra page was overwritten by the selected character's portrait (the emblem showed
        #    a blank card for some characters, e.g. pop'n 16 Nyami).
        from PIL import Image as _PILImage
        import categories as CAT
        subs6 = list(new_entries.get(6) or read_entry(raw(6)))

        class _TailRects:                              # rects appended at the very end of sub 0 (index = (len-16)/8),
            def __init__(self, d):                     # as before: no existing offset in sub 0 moves
                assert (len(d) - 16) % 8 == 0
                self.d = bytearray(d)

            def append(self, r):
                self.d += struct.pack('<4H', *r)
                return (len(self.d) - 16) // 8 - 1
        rects6 = _TailRects(subs6[0])
        logos, src_logos = [], []
        for vi, ver_n in enumerate(range(15, 21)):
            # 作品のタイトルロゴ（カテゴリ画像ではなく）。取れないときだけカテゴリ画像で代用
            lim = CAT.version_logo(ver_n) or CAT._load_icon(str(ver_n), '%d.png' % ver_n)
            lim = lim.convert('RGBA')
            src_logos.append((vi, lim))
        src_logos.append((CV.CS - 15, CAT.cs_emblem()))
        src_logos.append((CV.TV - 15, CAT.cs_emblem('TV', (235, 60, 120, 255))))
        # 空き領域 (106..512, 432..512) に 2 段で入る大きさ（純正の数字は高さ 46）
        for wmax in range(132, 95, -2):
            logos = []
            for vi, lim in src_logos:
                sc = min(wmax / max(1, lim.width), 39.0 / max(1, lim.height))
                lw, lh = max(2, int(round(lim.width * sc))), max(2, int(round(lim.height * sc)))
                logos.append((vi, lim.resize((lw, lh), _PILImage.LANCZOS)))
            try:
                if len(CAT._shelf(logos, (106, 432, 512, 512))) == len(logos):
                    break
            except AssertionError:
                continue
        print('char select logos: max width %d' % wmax)
        ids6 = place_cat_icons(subs6, rects6, 1, [((106, 432, 512, 512), logos)], ncolors=72)
        csel_ver_base = ids6[0]
        assert [ids6[k] for k in range(8)] == list(range(csel_ver_base, csel_ver_base + 8)), ids6
        new_entries[6] = subs6
        n_pg6 = 0
        assert ins_get(elf, 0x183e90) == 0x8c430000 and ins_get(elf, 0x183e94) == 0x30620001
        def csel_ver_hook(va):
            ha = Asm(va)
            ha.op('lhu', 't0', 0x90, 'v0')                     # char_tab[a0].w[37] の下位 (15..20, 21 = CS, 0)
            ha.op('addiu', 't1', 't0', -15)
            ha.op('sltiu', 't2', 't1', 8)                      # 15..20, 21 = CS, 22 = TV
            ha.op('beq', 't2', 'zero', 'orig'); ha.nop()
            ha.op('lui', 'v1', 6)                              # sheet 6
            ha.op('addiu', 'v0', 't1', csel_ver_base)          # sprite csel_ver_base + (ver - 15)
            ha.word(0x0003183c)                                # dsll32 v1, v1, 0  (sheet 6 << 48)
            ha.word(j_word(0x18401c))                          # jump to sprite draw
            ha.op('or', 's0', 'v0', 'v1')                      # delay slot: s0 = (6 << 48) | sprite
            ha.label('orig')
            ha.word(0x8c430000)                                # original 0x183e90: lw v1, 0(v0)
            ha.word(j_word(0x183e98))                          # return to 0x183e98
            ha.word(0x30620001)                                # delay slot: original 0x183e94: andi v0, v1, 1
            return ha.assemble()
        hook_len = len(csel_ver_hook(0x100000))
        hook_o = ext.alloc(hook_len, 4)                    # always at the end (put() may fill a hole)
        hva = ext.va(hook_o)
        hook_code = csel_ver_hook(hva)
        assert len(hook_code) == hook_len
        ext.b[hook_o:hook_o + hook_len] = hook_code
        struct.pack_into('<I', elf, fo(0x183e90), j_word(hva))
        struct.pack_into('<I', elf, fo(0x183e94), 0)
        print("char select version logos 15..20 added on sheet 6 page %d (sprites %d..%d)" % (
            n_pg6 + 1, csel_ver_base, csel_ver_base + 5))
    spr, cache_kinds = SS.build(raw, read_entry, SpriteDef, songs, new_entries, add_entry, cat_free_slots,
                                genre_ims)
    # icons of the new characters: cached like the song sprites (icon sheet #4 has 34 free cells only)
    icon_idx, icon_kind = SS.build_icons(raw, read_entry, SpriteDef, icon_src, new_entries, add_entry, cat_free_slots)
    cache_kinds.append(icon_kind)
    subs1 = list(new_entries.get(FX.SHEET) or read_entry(raw(FX.SHEET)))
    added = FX.add(elf, fo, ext, point, subs1, [s.comment for s in songs])
    new_entries[FX.SHEET] = subs1
    print('comment font: %d glyphs added' % len(added))
    rr_sprites = RRAND.build(raw, read_entry, SpriteDef, new_entries)           # R-RANDOM の絵（シート 69 / 70 / 642 / 634）
    print('IMAGE entries: %d new' % len(ported))
    image_blob, new_itab = build_image(raw, new_entries, ported)
    o = ext.put(struct.pack('<%dI' % len(new_itab), *new_itab))
    struct.pack_into('<I', elf, IMG_DESC_PTR, ext.va(o))

    # ---- SD.DAT: new files at the end of the disc; table -> ext (one gap entry first)
    tab = list(struct.unpack_from('<%dI' % SD_TAB_N, elf, SD_TAB_OFF))
    assert tab[-1] == sd_secs
    sd_new, banks = [], []
    secs = lambda b: (len(b) + 2047) // 2048
    sd_slot = len(tab)                                 # tab index of the gap entry
    tab.append(0)                                      # gap end (= start of the first new file), set later
    for s in songs:
        banks.append(sd_slot + len(sd_new))            # first SD file of this song (bank0; chart is +1, bgm0 is +2)
        sd_new.extend(s.sd_files)
    # Extra PMP2 charts targeting native pop'n 14 songs (e.g. #93 アニメヒロイン EX)
    native_patches = []
    if native_extras:
        disc2 = DiscPMP2.get(a.isopmp2, a.dlcpmp2)
        orig_songs_raw = elf[fo(SONG_VA):fo(SONG_VA) + DUMMY * SONG_REC]
        for sid, g_b, slot_specs in native_extras:
            nk = None
            for k0 in range(DUMMY):
                gva = struct.unpack_from('<I', orig_songs_raw, k0 * SONG_REC)[0]
                if gva and elf[fo(gva):elf.index(b'\0', fo(gva))] == g_b:
                    nk = k0
                    break
            if nk is None:
                print("PMP2 extra charts: target %s not in this build (skipped)" % g_b.decode('cp932'))
                continue
            orig_row = orig_songs_raw[nk * SONG_REC + ROW_FIELD]
            orig_ch_idx = struct.unpack_from('<I', orig_songs_raw, nk * SONG_REC + 0x4c)[0]
            orig_ch = i14.read(sd['lba'] + tab[orig_ch_idx], (tab[orig_ch_idx + 1] - tab[orig_ch_idx]) * 2048)
            bk2 = vp_bank_to_wp02(disc2.song_bank_ac(sid))
            bgm2 = at3_to_bgm14_pmp2(disc2.song_bgm_at3(sid))
            slot_evs = {slot: disc2.build_9btn_events(sid, diff) for slot, diff in slot_specs}
            new_ch = patch_container_slots(orig_ch, slot_evs)
            new_bk_idx = sd_slot + len(sd_new)
            sd_new.extend([bk2, new_ch, bgm2])
            native_patches.append((nk, orig_row, new_bk_idx, new_bk_idx + 1, new_bk_idx + 2, new_ch, slot_specs, disc2.song_meta(sid)))
            print("PMP2 extra charts -> native pop'n 14 #%d %s: %s" % (nk, g_b.decode('cp932'), [d for _, d in slot_specs]))
    for f in sd_new:
        tab.append(0)
    sd_tab_o = ext.alloc(len(tab) * 4)

    # ---- SDP.DAT: previews appended, table -> ext
    stab = list(struct.unpack_from('<%dI' % SDP_TAB_N, elf, SDP_TAB_OFF))
    assert stab[-1] == sdp['size'] // 2048
    previews = []
    for s in songs:
        previews.append(len(stab) - 1); stab.append(stab[-1] + secs(s.preview))
    o = ext.put(struct.pack('<%dI' % len(stab), *stab))
    struct.pack_into('<I', elf, SDP_DESC_PTR, ext.va(o))
    sdp_blob = i14.read(sdp['lba'], sdp['size']) + b''.join(s.preview + bytes(-len(s.preview) % 2048) for s in songs)

    # ---- characters: table -> ext
    ctab = bytearray(elf[fo(CHAR_VA):fo(CHAR_VA) + CHARS * CHAR_SIZE])
    native_tv = native_tv_chars(elf14)
    for c in range(CHARS):                             # 純正 14 の CS 曲・版権曲のキャラ
        if c in native_tv or CV.is_cs(14, c, ()):
            w37 = struct.unpack_from('<I', ctab, c * CHAR_SIZE + 37 * 4)[0]
            struct.pack_into('<I', ctab, c * CHAR_SIZE + 37 * 4, w37 & ~0xffff | (CV.TV if c in native_tv else CV.CS))
    char_id = dict(known)
    for ci, ((key, _, s), w) in enumerate(zip(new_chars, words)):
        w[CHAR_ICON_WORDS[0]], w[CHAR_ICON_WORDS[1]] = icon_idx[ci], SHEET_ICON << 16
        for k in CHAR_STR_WORDS:
            w[k] = ext.string(s.cstr(w[k]) if w[k] else b'')   # pop'n 11 records have no text words
        char_id[key] = len(ctab) // CHAR_SIZE
        ctab += struct.pack('<44I', *w)
    for key, target in char_alias.items():
        char_id[key] = char_id[target]
    n_chars = len(ctab) // CHAR_SIZE
    assert n_chars < 0x8000
    char_tab = ext.va(ext.put(ctab))
    relocate(elf, R.CHAR_TAB_REFS, lambda u, t: char_tab + t - CHAR_VA)
    for v in CHAR_BOUNDS:
        set_imm_checked(elf, v, 0x0a, CHARS, n_chars)

    # ---- character select: rows (one per costume), version byte per row for the green buttons, colour chain
    char_rows = build_csel_rows(elf14, raw, song_chars, extra_char_rows, src_by_ver, char_id, char_fam, char_tv,
                                char_debut, icon_src, [k for k, _, _ in new_chars], cs_keys, native_tv)
    grid = bytearray(elf14[fo(GRID_VA):fo(GRID_VA) + 16])          # row 0 = random (always visible)
    grid_ver = [0]
    chains = {}                                                    # 同名キャラのまとまり -> [(作品, 行の順, ids)]
    for k, (ids_, _, fam, ver_c) in enumerate(char_rows):
        chains.setdefault(fam, []).append((ver_c, k, ids_))
    for ids_, ver_r, fam, _ in char_rows:
        row_ids = list(ids_)
        if len(row_ids) == 1 and len(chains[fam]) > 1:
            row_ids *= 2                                           # 色が 1 つの行は黄ボタンが効かないので 2 つ並べる
        grid += struct.pack('<8h', *(row_ids + [-1] * (8 - len(row_ids))))
        grid_ver.append(ver_r)
    # 黄ボタン: 左 = 古い作品の衣装へ、右 = 新しい作品の衣装へ（キャラ番号 -> 前 / 次のキャラ番号）
    prv, nxt = list(range(n_chars)), list(range(n_chars))
    for parts in chains.values():
        seq = list(dict.fromkeys(c for _, _, ids_ in sorted(parts) for c in ids_))
        for k, c in enumerate(seq):
            prv[c], nxt[c] = seq[k - 1], seq[(k + 1) % len(seq)]
    chain_va = ext.va(ext.put(struct.pack('<%dH' % (2 * n_chars), *(prv + nxt)), 4))
    rows = len(grid) // 16
    assert len(grid_ver) == rows
    # 同名キャラ（版権を除く）は、一覧（ALL・作品の枠）ごとに 1 行だけ出す: 初出が新しい衣装、同じなら並びが先のもの
    # grid_ver の 0x80 = ALL では出さない、0x40 = 作品の枠では出さない。csel_rep = キャラ番号 -> 出る行の先頭のキャラ
    rep_all, rep_ver = list(range(n_chars)), list(range(n_chars))
    vis_all, vis_ver = set(), set()
    groups = {}
    for k, (ids_, ver_r, fam, ver_c) in enumerate(char_rows):
        for scope in ('all', ver_r):
            key = (scope, 'tv%d' % k if ver_r == CV.TV else fam)
            if key not in groups or ver_c > char_rows[groups[key]][3]:
                groups[key] = k
    for k, (ids_, ver_r, fam, ver_c) in enumerate(char_rows):
        key = 'tv%d' % k if ver_r == CV.TV else fam
        ka, kv = groups['all', key], groups[ver_r, key]
        for c in ids_:
            rep_all[c], rep_ver[c] = char_rows[ka][0][0], char_rows[kv][0][0]
        (vis_all.add(k) if ka == k else None, vis_ver.add(k) if kv == k else None)
    grid_flag = [0] + [ver_r | (0 if k in vis_all else 0x80) | (0 if k in vis_ver else 0x40) for k, (_, ver_r, _, _) in enumerate(char_rows)]
    grid_ver_va = ext.va(ext.put(bytes(grid_flag), 4))
    csel_rep = ext.va(ext.put(struct.pack('<%dH' % (2 * n_chars), *(rep_all + rep_ver)), 4))
    print('char select: %d rows in ALL, %d in the versions' % (len(vis_all), len(vis_ver)))
    for (scope, fam), k0 in sorted(groups.items(), key=lambda x: str(x[0])):
        ks = [k for k, r in enumerate(char_rows) if r[2] == fam and scope in ('all', r[1])]
        if len(ks) > 1:
            print('  group %s %s: show %s of %s' % (scope, fam, (char_rows[k0][0][0], char_rows[k0][3]), [(char_rows[k][0][0], char_rows[k][3]) for k in ks]))
    cver_list = [0] + sorted({v for v in grid_ver if v > 0}, key=lambda v: {CV.CS: 0, CV.TV: 1}.get(v, -v))   # CS・TV は最後
    # 緑ボタンで切り替えたときに選ぶキャラ（その枠の先頭 = ミミ）
    cver_first = [next(row_[0][0] for k, row_ in enumerate(char_rows) if (k in vis_all if v == 0 else row_[1] == v and k in vis_ver)) for v in cver_list]
    cver_first_va = ext.va(ext.put(struct.pack('<%dH' % len(cver_first), *cver_first), 4))
    print('char select: %d rows across versions %s' % (rows, cver_list))
    point(elf, GRID_LUI, GRID_USE, ext.va(ext.put(grid)))
    for v in GRID_BOUNDS:
        set_imm_checked(elf, v, 0x0a, GRID_ROWS, rows)
    stride, old_stride = rows * 0xc, GRID_ROWS * 0xc
    nodes = ext.va(ext.alloc(2 * stride + 0x10)); buf = ext.va(ext.alloc(rows * 0x20)); count = ext.va(ext.alloc(4))
    for lui_va, use_va in SEL_REFS:
        t = ins_target(elf, lui_va, use_va)
        if t < SEL_NODES + old_stride - 8:
            nt = nodes + (t - SEL_NODES)
        elif t < SEL_BUF:
            nt = nodes + stride + (t - SEL_NODES - old_stride)
        elif t < SEL_COUNT:
            nt = buf + (t - SEL_BUF)
        else:
            nt = count
        point(elf, lui_va, use_va, nt)
    for v in SEL_STRIDE:
        set_imm_checked(elf, v, 0x09, old_stride, stride)
    set_imm_checked(elf, SEL_STRIDE2, 0x29, old_stride + 2, stride + 2)

    # ---- per-SD-song rows -> ext (+1 row per song)
    rows_b = bytearray(elf[fo(ROW_VA):fo(ROW_VA) + ROWS * ROW_SIZE]) + bytes(len(songs) * ROW_SIZE)
    for k, s in enumerate(songs):
        info = chart_info(s.sd_files[1])
        # pop'n 13 keeps a 30-note placeholder chart in the slots of charts a song does not have (EX of
        # many songs); pop'n 14 leaves those row slots empty, which is what marks the chart as missing
        info = [None if k < 4 and not s.levels[k] else v for k, v in enumerate(info)]
        # a missing battle chart (pop'n 9 LONG songs: none, or a 3-note placeholder) is NORMAL's.  A song
        # without HYPER keeps it missing (empty row slot, level 0), as on its own disc
        if not s.levels[4] or not info[4] or info[4][0] <= 3:
            info[4] = info[0]
        for slot, v in enumerate(info[:5] + [info[4], None, None]):
            if v:
                b_off, g_off = getattr(s, 'slot_sd', {}).get(slot, (0, 2))
                struct.pack_into('<HHHHHHIHH', rows_b, (ROWS + k) * ROW_SIZE + slot * 20,
                                 v[0], v[1], v[2], v[3], v[4], v[5], banks[k] + b_off, banks[k] + g_off, 0)
    for nk, orig_row, new_bk, new_ch_idx, new_bgm, new_ch, slot_specs, meta2 in native_patches:
        info = chart_info(new_ch)
        for slot, diff in slot_specs:
            v = info[slot]
            struct.pack_into('<HHHHHHIHH', rows_b, orig_row * ROW_SIZE + slot * 20,
                             v[0], v[1], v[2], v[3], v[4], v[5], new_bk, new_bgm, 0)
    move_refs(elf, ROW_REFS, ROW_VA, ROW_SIZE, ext.va(ext.put(rows_b)))

    # ---- song table -> ext: songs 0..N-1, then the random records
    old = elf[fo(SONG_VA):fo(SONG_VA) + (SONGS0 + RANDOMS) * SONG_REC]
    template = bytearray(old[DUMMY * SONG_REC:(DUMMY + 1) * SONG_REC])
    stab_b = bytearray(old[:DUMMY * SONG_REC])
    for nk, orig_row, new_bk, new_ch_idx, new_bgm, new_ch, slot_specs, meta2 in native_patches:
        o = nk * SONG_REC
        struct.pack_into('<I', stab_b, o + 0x4c, new_ch_idx)
        for slot, diff in slot_specs:
            if slot == 3:
                fl = struct.unpack_from('<H', stab_b, o + 0x32)[0] | 0x0010
                struct.pack_into('<H', stab_b, o + 0x32, fl)
            stab_b[o + 0x51 + slot] = meta2['lv'][{'N': 4, 'H': 5, 'EX': 6}[diff]]
    for k, s in enumerate(songs):
        r = bytearray(template)
        # ジャンル名の文字列は名前順の並べ替えに使われる: 漢字は読み・ひらがなはカタカナ（一覧の画像は元の表記）
        struct.pack_into('<II', r, 0, ext.string(GF.sort_genre(s.genre)), ext.string(s.comment))
        for kd in cache_kinds[:len(SS.CELLS)]:         # sprite refs: cache marker, sheet unchanged
            struct.pack_into('<IHH', r, kd['off'], spr[k][kd['key']], 0, kd['sheet'])
        c1, c2 = char_id[song_chars[k][0]], char_id[song_chars[k][-1]]
        r[0x20], r[0x21] = c1 & 0xff, c2 & 0xff
        struct.pack_into('<HH', r, CHAR_FIELD_NEW[0x20], c1, c2)
        struct.pack_into('<H', r, 0x2e, bg[k])
        # +0x30: ee'MALL / TV & anime folder; +0x32 chart flags; no crossover band (+0x34)
        band = s.band                                   # crossover band 1..9 (10, 11: no band image)
        struct.pack_into('<HHH', r, 0x30, S13.flags30(origins[k]), 0x00d0 if s.levels[3] else 0x00c0,
                         band if 1 <= band <= 9 else 0)
        struct.pack_into('<II', r, 0x48, previews[k], banks[k] + 1)
        r[ROW_FIELD] = (ROWS + k) & 0xff
        struct.pack_into('<H', r, ROW_FIELD_NEW, ROWS + k)
        lv = bytearray(s.levels)
        for k, src in ((4, 0), (5, 1 if lv[1] else 0)):  # battle levels taken from NORMAL / HYPER (rows above)
            if not lv[k] or s.levels[4] == 0:
                lv[k] = lv[src]
        r[0x51:0x57] = lv; r[0x57] = 0
        stab_b += r
    print("songs #%d..#%d: pop'n 13 songs" % (ids[0], ids[0] + len(songs) - 1))
    for k in range(a.clone):                           # test copies of the original songs
        r = bytearray(old[(k % DUMMY) * SONG_REC:(k % DUMMY + 1) * SONG_REC])
        if a.clone_hidden:
            r[0x33] |= 0x80
        stab_b += r
    stab_b += old[SONGS0 * SONG_REC:]
    assert len(stab_b) == (n_songs + RANDOMS) * SONG_REC
    for k in range(n_songs + RANDOMS):                 # row number as u16 at +0x08, characters as u16
        o = k * SONG_REC
        if stab_b[o + ROW_FIELD_NEW:o + ROW_FIELD_NEW + 4] == bytes(4):
            stab_b[o + ROW_FIELD_NEW] = stab_b[o + ROW_FIELD]
        if stab_b[o + 0x24:o + 0x28] == bytes(4):
            struct.pack_into('<HH', stab_b, o + 0x24, stab_b[o + 0x20], stab_b[o + 0x21])
    song_tab = ext.va(ext.put(stab_b))
    relocate(elf, R.SONG_TAB_REFS, lambda u, t: song_tab + t - SONG_VA)
    patch_song_count(elf, n_songs)
    patch_stack_arrays(elf, n_songs)
    mod_cfg, mod_adj = patch_save(elf, ext, n_songs, mcb_o)
    patch_select(elf, ext, n_songs)
    patch_sel_step(elf)
    patch_folders(elf, ext, n_songs)
    patch_rows(elf)
    patch_char_fields(elf)
    patch_player_chars(elf)
    if not a.locked:                                   # EX charts, ee'MALL and hidden songs from the start
        assert ins_get(elf, EX_UNLOCK) == 0x0c060914 and ins_get(elf, EX_UNLOCK + 4) == 0x0220202d
        struct.pack_into('<II', elf, fo(EX_UNLOCK), 0x10000000 | ((0x188a50 - EX_UNLOCK - 4) >> 2), 0x24020001)
        assert ins_get(elf, SONG_UNLOCK) == 0x0c074354 and ins_get(elf, SONG_UNLOCK + 4) == 0
        struct.pack_into('<II', elf, fo(SONG_UNLOCK), 0x10000000 | ((0x188c20 - SONG_UNLOCK - 4) >> 2), 0x24020001)
        for v, ret in ((EEMALL_BOUGHT, 1), (EEMALL_BUYABLE, 0)):
            assert ins_get(elf, v) == 0x2882002d                       # slti v0, a0, 0x2d
            struct.pack_into('<II', elf, fo(v), 0x03e00008, 0x24020000 | ret)
    # songs from another BEMANI game (crossover band) are in the BEMANI category (bem below) and in the
    # category of their first pop'n appearance; pop'n 14's own CS-original songs (+0x30 == 0x0002, #97..#107)
    # appear in both 14 NEW (original kind 1) and CS
    cs_cat = category_of('cs')
    cats = [cs_cat if struct.unpack_from('<H', stab_b, k * SONG_REC + 0x30)[0] == 0x0002 else CAT_NONE
            for k in range(DUMMY)] + [category_of(o) for o in origins]
    if a.cat_test:                                     # test: spread the copies over the new categories
        cats += [k % len(CATEGORIES) for k in range(a.clone)]
    else:
        cats += [CAT_NONE] * a.clone
    bem = [int(1 <= struct.unpack_from('<H', stab_b, k * SONG_REC + 0x34)[0] <= 9) for k in range(len(cats))]
    patch_categories(elf, ext, cats, bem, *cat_icons)
    # slot map -> ext, sized for every IMAGE entry
    assert len(new_itab) - 1 <= SLOTMAP_SIZE
    smap = ext.va(ext.alloc(SLOTMAP_SIZE))
    for lui_va, use_va in SLOTMAP_REFS:
        assert ins_target(elf, lui_va, use_va) == SLOTMAP_VA, hex(use_va)
        point(elf, lui_va, use_va, smap)
    set_imm_checked(elf, SLOTMAP_INIT_BOUND, 0x0a, 0x400, SLOTMAP_SIZE)
    set_imm_checked(elf, SPRITE_SHEET_BOUND, 0x0a, 0x400, SLOTMAP_SIZE)
    # 128 MB: the list names and character icons are kept in memory (no disc reads on category / char select)
    SS.patch_runtime(elf, ext, cache_kinds, ins_get, fo, smap, mem_kinds=() if RAM32 else ('genre', 'icon'))
    # options: hi-speed in 0.1 steps (option screen), mod menu (music select, 2+4+6+8), beam / lane / judge
    def _song_bpms(chart):
        offs = struct.unpack_from('<8I', chart, 0)
        a0, b0 = offs[0], offs[1] if offs[1] > offs[0] else len(chart)
        bpms, end_t = [], 0
        for j in range(a0, b0 - 7, 8):
            t, _, ty, v = struct.unpack_from('<IBBH', chart, j)
            if t < 0x7fff0000:
                if t > end_t:
                    end_t = t
                if ty == 4 and v > 0:
                    bpms.append((t, v))
        if not bpms:
            return (0, 0, 0)
        best_dur, best_bpm = -1, bpms[0][1]
        for idx_b, (bt, bv) in enumerate(bpms):
            nt = bpms[idx_b + 1][0] if idx_b + 1 < len(bpms) else end_t
            dur = nt - bt
            if dur > best_dur:
                best_dur, best_bpm = dur, bv
        vals = [bv for _, bv in bpms]
        return (best_bpm, max(vals), min(vals))

    song_bpms = []
    for k0 in range(DUMMY):
        ch_i = struct.unpack_from('<I', stab_b, k0 * SONG_REC + 0x4c)[0]
        if 0 < ch_i < SD_TAB_N - 1 and tab[ch_i + 1] > tab[ch_i]:
            ch_b = i14.read(sd['lba'] + tab[ch_i], (tab[ch_i + 1] - tab[ch_i]) * 2048)
            song_bpms.append(_song_bpms(ch_b))
        else:
            song_bpms.append((0, 0, 0))
    for s in songs:
        song_bpms.append(_song_bpms(s.sd_files[1]))
    for k0 in range(a.clone):
        song_bpms.append(song_bpms[k0 % DUMMY])
    bpm_tab_va = ext.va(ext.put(b''.join(struct.pack('<3H', *b) for b in song_bpms), 4))
    MOD.patch(elf, ext, fo, mod_cfg, mod_adj, bpm_tab_va, len(song_bpms), csel=(grid_ver_va, cver_list, chain_va, n_chars, buf, cver_first_va, csel_rep),
              hs_labels=HL.build(raw, read_entry, SpriteDef, new_entries), slotmap=smap, rr_sprites=rr_sprites)

    # ---- HostFS: virtual disc code and its extent table in ext (before the heap start is fixed)
    if a.hostfs:                                       # SD files + IMAGE, SDP and the small files of the disc
        hfs = HFS.HostFS(elf, ext, fo, len(tab) + HFS.FILE_TAB_N + 2)

    # ---- ext segment, heap after it; a smaller main-thread stack keeps the heap as large as before
    assert ins_get(elf, STACK_SIZE_LUI) == 0x3c060000 | STACK_SIZE_OLD
    assert ins_get(elf, STACK_ADDR_LUI) == 0x3c050000 and ins_get(elf, STACK_ADDR_ADDIU) == 0x24a5ffff
    if a.ram32:
        struct.pack_into('<I', elf, fo(STACK_SIZE_LUI), 0x24060000 | STACK_SIZE_NEW)
    else:                                               # 1 MB stack (as the original) at the top of 128 MB
        point(elf, STACK_ADDR_LUI, STACK_ADDR_ADDIU, RAM128_STACK)
        assert ins_get(elf, BANK_BUF_LUI) == 0x3c020096 and ins_get(elf, BANK_BUF_ADDIU) == 0x2442c3c0
        point(elf, BANK_BUF_LUI, BANK_BUF_ADDIU, RAM128_BANK_BUF)
    print('memory: %s' % ('32 MB' if a.ram32 else '128 MB (PCSX2 ExtraMemory), main stack at %#x, bank buf at %#x'
                          % (RAM128_STACK, RAM128_BANK_BUF)))
    ext.alloc(int(os.environ.get('EXT_PAD', '0'), 0), 64)   # test: EXT_PAD bytes of empty ext (heap headroom)
    ext_size = len(ext.b)
    point(elf, HEAP_LUI_VA, HEAP_ADDIU_VA, EXT_VA + ext_size)
    assert struct.unpack_from('<I', elf, fo(SBRK_PTR_VA))[0] == BSS_END
    struct.pack_into('<I', elf, fo(SBRK_PTR_VA), EXT_VA + ext_size)

    # ---- disc layout: ELF, IMAGE.DAT, SDP.DAT, new SD files after the original end
    struct.pack_into('<I', elf, SD_DESC_PTR, ext.va(sd_tab_o))
    point(elf, SD_LUI, SD_USE, ext.va(sd_tab_o))
    ph2 = struct.unpack_from('<I', elf, 0x1c)[0] + 32
    assert struct.unpack_from('<I', elf, ph2 + 8)[0] == BSS_END and struct.unpack_from('<I', elf, ph2 + 16)[0] == 0
    elf += bytes(-len(elf) % 16)
    seg_off = len(elf); elf += ext.b
    struct.pack_into('<8I', elf, ph2, 1, seg_off, EXT_VA, EXT_VA, ext_size, ext_size, 6, 16)
    elf_lba = disc_secs
    img_lba = elf_lba + secs(elf)
    sdp_lba = img_lba + secs(image_blob)
    sd_lba = sdp_lba + secs(sdp_blob)
    at = sd_lba - sd['lba']
    for k, f in enumerate([None] + sd_new):
        if f is None:
            tab[sd_slot] = at
        else:
            at += secs(f); tab[sd_slot + k] = at
    sd_total = at
    # the table lives in ext, which is already in the ELF: write it there
    struct.pack_into('<%dI' % len(tab), elf, seg_off + sd_tab_o, *tab)
    set_file_lba(elf, sd['lba'], sd['lba'], sd_total)
    set_file_lba(elf, img['lba'], img_lba, secs(image_blob))
    set_file_lba(elf, sdp['lba'], sdp_lba, secs(sdp_blob))
    print('ext: %#x bytes, songs %d (randoms %d..%d)' % (ext_size, n_songs, n_songs, n_songs + RANDOMS - 1))

    if a.hostfs:                                       # same LBAs as the ISO, mapped to loose files
        labels = HFS.song_labels(elf14, fo, SONG_VA, SONG_REC, DUMMY, songs, banks,
                                 [(p[0], p[2:5]) for p in native_patches])
        hfs.write(a.out, i14, elf, fo, seg_off, tab, sd_slot, sd_new, sd['lba'],
                  img_lba, image_blob, sdp_lba, sdp_blob, labels)
        return

    if not os.path.exists(a.out):
        print('copying image ...')
        shutil.copyfile(a.iso14, a.out)
    with open(a.out, 'r+b') as f:
        end = disc_secs
        for name, blob in ((ELF_NAME, bytes(elf)), ('IMAGE.DAT', image_blob), ('SDP.DAT', sdp_blob)):
            f.seek(end * 2048); f.write(blob + bytes(-len(blob) % 2048))
            r = find_dirrec(f, i14, name)
            f.seek(r + 2); f.write(struct.pack('<I', end) + struct.pack('>I', end) + struct.pack('<I', len(blob)) + struct.pack('>I', len(blob)))
            print('%s -> LBA %d (%d bytes)' % (name, end, len(blob)))
            end += secs(blob)
        assert end == sd_lba
        for x in sd_new:
            f.seek(end * 2048); f.write(x + bytes(-len(x) % 2048)); end += secs(x)
        # ISO 9660 sizes are 32-bit: above 4 GB the directory shows a capped size (the game reads SD.DAT by
        # the sector numbers of its own file table, which holds the real extent)
        r = find_dirrec(f, i14, 'SD.DAT'); size = min(sd_total * 2048, 0xfffff800)
        f.seek(r + 10); f.write(struct.pack('<I', size) + struct.pack('>I', size))
        f.truncate(end * 2048)
        f.seek(16 * 2048 + 80); f.write(struct.pack('<I', end) + struct.pack('>I', end))
    print('written', a.out, 'sectors', end)


if __name__ == '__main__':
    for _s in (sys.stdout, sys.stderr):                    # リダイレクト先の文字コードにない字で止まらないように
        if hasattr(_s, 'reconfigure'):
            _s.reconfigure(errors='replace', line_buffering=True)
    main()
