"""Options and the mod menu (pop'n 14 ELF patches; code and data in the ext segment).

Hi-speed in 0.1 steps (option screen)
  On the play option screen the blue buttons change P1's hi-speed in 0.1 steps (left blue down, right blue up,
  held = repeat): x1.0 .. x10.0, and 10.0 <-> 1.0 wrap (no OFF: the game's OFF is x1.2).  The value is cfg[C_HS1] (P2's 0: the game's own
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
Mod menu (music select, pop'n buttons 2+4+6 together)
  green = item, blue = -/+, yellow = -/+ more, red (or 2+4+6) = close.  While it is open the select screen
  gets no input (the pad state arrays are cleared before its frame handler runs).
  Items: hi-speed mode (option value / auto), auto target, key beam length, lane brightness, timing adjust
  (1 ms steps), score formula, COOL window (±25 ms or pop'n 14 standard).
Drawing: as the pop'n 13 hi-speed label patch: after the vsync (0x142FD0) a GIF packet of flat sprites (A+D,
GS context 2) is sent by DMA; the text is pre-rendered (BIZ UDGothic Bold) into rectangles.
Settings live in the save data (save_size reserves CFG_SIZE bytes) so they are kept on the memory card;
without the magic byte (new data / older save) the defaults are written.
Ported from the earlier pnach patches (popn14-summary.md): key beam length (cave of 0x138D2C), lane
brightness (0x138D34), judge adjust in 4 ms steps, score formula, COOL window.
"""
import struct
from mips import Asm, j_word, jal_word
import hslabel as HL
import songsprites as SS
from fonts import pick, JP_BOLD, SANS_BLACK

CFG_SIZE = 0x20
C_MAGIC, C_MODE, C_HS1, C_COOL, C_SCORE, C_BEAM, C_LANE, C_HS2, C_TARGET, C_GREAT, C_GOOD, C_SUDDEN, C_LIFT, C_ROOF, C_FS, C_RETRY, C_FREE_COOL = \
    0, 1, 2, 3, 4, 5, 6, 7, 8, 0xc, 0x10, 0x14, 0x16, 0x18, 0x1a, 0x1b, 0x1c
C_LANG = 0x1e                           # MOD の表示の言語（0 = 日本語、1 = 英語。以前のセーブでは未使用の 0）
C_AUTOSAVE = 0x1d                       # 1 曲ごとのオートセーブ（0 = OFF。以前のセーブでは未使用の 0）
C_COOL_MODE = 0xa                       # COOL 判定幅: 0 = ±COOL_MS（ms 単位で判定）、1 = 14 標準（純正の ±4 単位）。ユーザー指定、REPORT 4.73
COOL_MS = 25                            # 以前のセーブ（0xa は未使用の 0）も ±25 ms になる
C_RRAND = 0x1f                          # R-RANDOM（ビット 0 = 1P。ゲームのオプションは RANDOM 0x2000 のまま。以前のセーブでは 0）
MAGIC = 0x53
DEFAULTS = {C_MAGIC: MAGIC, C_MODE: 0, C_HS1: 10, C_COOL: 6, C_SCORE: 1, C_BEAM: 100, C_LANE: 100, C_HS2: 0, C_FS: 1, C_RETRY: 1}
TARGET_DEFAULT = 600
# SUDDEN+ / ROOF の単位: 14 のレーンの高さ（曲名の帯の下 ROOF_Y0 から判定線まで）= 328（ユーザー指定。以前は 388 基準）
LANE_UNITS = 328
SUDDEN_MIN, SUDDEN_MAX = -200, 90       # SUDDEN+: -205 = OFF、-200..+90（カバー = 値 + SUDDEN_BASE = 27..317）
SUDDEN_OFF = SUDDEN_MIN - 5             # OFF から 5 進めると -200
SUDDEN_BASE = 227                       # 以前（388 基準、値 + 287）と同じく、+90 で判定線の手前に 11 残る
SUDDEN_OFF_OLD = -271                   # 以前のセーブの OFF。-270..-206 は -200 にそろえる
ROOF_MAX = 340                          # ROOF: 0..340（以前の 400 / 388 と同じく判定線より 12 下まで覆える）

# runtime state (not saved): S_FS_FRAME = 3 x u32 (0x70..0x7b), S_FS_DIR = 3 x u8 (0x7c..0x7e), S_RETRY = u8 (0x7f)
# S_CSEL = u32 (0x80, last frame in char select), S_CVER = u8 (0x84, selected char version index)
S_OPEN, S_CUR, S_PREV, S_REP, S_SEL, S_OPT, S_LASTHS, S_LASTBPM, S_SP2, S_OPT_AUTO, S_SUD_INIT, S_SUD_ON, S_OVR, S_PLAY, S_TMP, S_VBUF, S_FS_FRAME, S_FS_DIR, S_RETRY, S_CSEL, S_CVER = \
    0, 1, 2, 3, 4, 8, 0xc, 0xe, 0x90, 0x1c, 0x1d, 0x1e, 0x20, 0x28, 0x30, 0x40, 0x70, 0x7c, 0x7f, 0x80, 0x84
# S_SP2 は 8 バイト × 2（1P / 2P、0x90..0x9f）。以前の 0x10 では 2P 分が 0x18..0x1f の S_SUD_INIT / S_SUD_ON を毎フレーム
# 壊し、SUDDEN+ を SELECT で外しても次のフレームで ON に戻っていた
STATE_SIZE = 0xb0
S_HSNOW = 0x8b                          # u8: プレイ中の曲の 1P のハイスピード x 10
HS_MIN = 10                             # 1.0 から。OFF はない（ゲームの OFF は 1.0 倍ではなく 1.2 倍、0x175818）
HS_BIT = 4 << HL.STEP                   # ゲームのハイスピードの段（絵を書き換える ×2.5 に固定）
HS_REC = 24
S_YPREV, S_YCAND, S_YFINE, S_YFRAME = 0x8c, 0x8d, 0x8e, 0xa4   # 選曲の黄ボタン: 前の状態、単押しの候補、細かい単位で跳ぶ間 1（u8）、押した時刻（u32）
S_COVER = 0xa0                          # u32: LIFT のカバーを描画リストに入れたフレーム
S_SELPREV = 0x85                        # u8: 前のフレームで SELECT を押していたか
S_FS_CNT = 0x86                         # u16 FAST 回数, u16 SLOW 回数（曲ごと。選曲画面とクイックリトライで 0）
S_RR_HOLD, S_RR = 0xa8, 0xa9              # u8 リザルトのクイックリトライ: 同時押しを続けたフレーム数（閉じている間はその経過）、状態（2 = タイルを閉じている、1 = 閉じ終えた）
S_RR_OK = 0xaa                          # u8 リザルトのクイックリトライ: 戻れる場所から呼ばれたリザルトの間 1
S_AS_BUSY = 0x8a                        # u8 オートセーブ: 0 = なし、1 = 準備 / 後始末、2 = 保存中（カードの状態を進める）
FSR_BOX = (300, 414, 496, 438)           # リザルト画面の右下（黄色の枠の内側）の黒い帯と、その中の文字の位置
FSR_FAST_X, FSR_SLOW_X, FSR_Y = 308, 404, 418
# リザルトの場面のハンドラ（0x14fbc0 .. 0x152d50、対戦などは 0x157630 以降）の番地の範囲
RESULT_LO, RESULT_HI = 0x14f000, 0x15a000
# リザルトのクイックリトライ（REPORT 4.60）: リザルトの場面（1 人用）のハンドラの範囲、場面の終わりの印、成績の画面の繰り返し
RR_LO, RR_HI, RR_DONE, RR_FRAMES = 0x14fbc0, 0x152ec4, -0x7914, 15
RR_LOOP, RR_STEP, RR_EXIT = 0x14bd3c, 0x152ed0, 0x14be00
RR_TICK_HOOK, SCENE_GRAB, WIPE, WIPE_FRAMES = 0x142e48, 0x13c790, 0x1291c0, 30     # 場面のハンドラの直後（画面を控える所）、タイルの開閉 (0 = 閉じる, 経過, 6)
GRAB_REQ, GRAB_DONE, FRAME_WAIT = 0x13c7d0, 0x13c760, 0x1430b0                    # 画面を控える (1)、控え終えたか、1 フレーム待つ
RESULT_RUN, OPT_ENTER, OPT_ENTER_ORIG = 0x14bcc0, 0x146a28, 0x13bac0
PLAYINFO, PLAYINFO_SIZE, MEMCPY = 0x1a533c0, 0x678, 0x124620      # 曲・段・成績などの構造体
# リザルトを呼ぶ所 -> (状態の変数, 値), 続きの番地。オプション画面の前に戻す。'free' は +8 に s0 / s1 を書き戻す
RR_SITES = ((0x13ed88, ('a0', 1), 0x13edf8), (0x13ef80, ('s1', 1), 0x13f018), (0x13f5e0, ('s0', 1), 0x13f708),
            (0x13fac8, None, 0x13fa70), (0x175ba8, ('free', 's0'), 0x175b60), (0x175dac, ('free', 's1'), 0x175d80))
GP_HANDLER, GP_FADE, GP_FADE_TO = -0x7940, -0x79c4, -0x79c8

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
COMBO = B_YL | B_BL | B_BR              # buttons 2 + 4 + 6
REP_DELAY, REP_INT = 18, 3              # blue held on the option screen: repeat after 18 frames, every 3

# hook sites (original words checked)
FRAME_HOOK = 0x142fd0                   # lw a1, -0x7948(gp)
PAD_HOOK, PAD_ORIG = 0x142dc0, 0x13e800 # main-loop pad post-update (runs before ALL tasks!)
SEL_HANDLER_LUI, SEL_HANDLER_ADDIU, SEL_HANDLER = 0x1bd044, 0x1bd04c, 0x1bc8f0
OPT_CALLS, OPT_INPUT = (0x149c94, 0x149bfc), 0x147b60
OPT_HS_OBJ, OPT_OBJ_GET, OPT_OBJ_SHOW = 0x1aa241c, 0x1346d0, 0x1347e0
# 選曲画面の黄ボタン（REPORT 4.52）: ジャンプ 0x1bc0a0（5 / 6 = レベル順の前 / 次、7 / 8 = 名前順の前 / 次）の単位は、
# レベル ÷ 5（0x1c9b80）と五十音の行（0x1c9ae0）。単押し（離したとき）で 1 レベル・1 文字ずつ跳ぶ。長押しは元のまま
JUMP, JUMP_LEVEL_SITES, JUMP_NAME_SITES = 0x1bc0a0, (0x1bc168, 0x1bc200), (0x1bc17c, 0x1bc290)
JUMP_LEVEL, JUMP_NAME, LEVEL_GET = 0x1c9b80, 0x1c9ae0, 0x1826c0
SEL_INPUT_SITE, SEL_INPUT, SEL_KIND, BTN_LAMP = 0x1bca38, 0x1ba8f0, 0x1ca5b0, 0x12a530
SEL_MOVE, PAD_TYPE = 0x1ad4970, 0x1a52f94   # u8 選曲一覧の動き（0 = 止まっている）、コントローラーの種類（2 = ポップン）
KIND_LEVEL, KIND_NAME, YEL_TAP = 4, 5, 20   # YEL_TAP フレーム以上押すとゲームの長押しのジャンプになる
OPT_HANDLER = 0x1495d0                  # 曲決定後の画面（HERE WE GO! / オプション）の場面のハンドラ
SPEED_STORE = 0x175830                  # lui a1, 0x1aa (delay slot of the jal: sd v1, (s2))
SPEED2 = 0x174990                       # lui a0, 0x3ff3 (type >= 10 objects' speed from the bits)
SPEED2_DONE, SPEED2_BACK = 0x174a68, 0x174998
LIFT_V1_SITES = (0x173960, 0x173b9c)    # lui v1, 0x152 (note Y origin = 338 << 16)
LIFT_V0_SITES = (0x173fe8,)             # lui v0, 0x152
# R-RANDOM（REPORT 4.69）: オプション語の 0xe000 = RANDOM 0x2000 / S-RANDOM 0x4000 / MIRROR 0x8000。
# 1 人用のオプション画面の切り替え（逆 0x143390 / 順 0x143410）を OFF → RANDOM → R-RANDOM → MIRROR → S-RANDOM にする（ユーザー指定）。
# 対戦（モード 0x1a533c1 == 3）は 0x1477e4 側の別の呼び出しなので純正のまま
RAND_CYCLE_SITES = {0x1479d0: (0x143390, 4), 0x1479f0: (0x143410, 1)}        # 番地: (純正, 進める数 mod 5)
PLAY_MODE, MODE_BATTLE = 0x1a533c1, 3
# レーンの対応表 0x1aa3bf0（9 x s16）を混ぜる所: 9 ボタン 0x172a80、5 ボタン 0x1728b0（レーン 2..6）。乱数 0x17ba20(100)
RAND_LANE9, RAND_LANE9_ORIG = 0x173098, 0x172a80
RAND_LANE5, RAND_LANE5_ORIG = 0x1730ac, 0x1728b0
RNG = 0x17ba20
# オプションの絵: 0x148da8 `b 0x148dd8 ; ld a0, 0x1c0(t4)`（RANDOM の絵の指定 = (シート << 48) | 絵の番号）。s0 = プレイヤー
RAND_DISP, RAND_DISP_BACK = 0x148da8, 0x148dd8
# プレイ画面の右下（1P のオプション語だけを見る）: RAN / MIR / S-RAN の絵の指定を表から読む所。
# シート: (`b 戻り先` の番地, 戻り先, 元の命令, 絵の指定が入るレジスタ（遅延スロットの ld）, RAN の絵の番号)
RAND_HUD = {642: (0x167ef0, 0x168018, 0x10000049, 'a1', 72),     # 表 0x22b710
            634: (0x166e84, 0x167690, 0x10000202, 't0', 112)}    # 表 0x22b820
LANE_X0, LANE_X1 = 131, 379             # play lane horizontal bounds (covers all 9 lanes incl. right white lane)
Y_JUDGE = 338                           # native judge line Y (0x152)
DRAW_LIST, LIFT_COVER_PRIO = 0x1a61330, 0x37
ROOF_Y0 = 30                            # 曲名の帯のすぐ下。ROOF / SUDDEN+ のカバーはここから下（40 では曲名（画面の
                                        # y 21〜33）との間にすき間が残り、ノーツが見えた: 実機のスクリーンショットで計測）
COOL_SITE = 0x179e2c
# COOL を ms 単位で判定する（REPORT 4.73）。ゲームの判定のずれは 4 ms 単位（時計とノーツの時刻を >> 2 してから引く）。
# 判定の前に時計（ms）を控え、レーンのずれを記録するところで ms のずれも記録して、COOL の比較に使う。
# 時計を渡す呼び出し: (番地, 時計のレジスタ, 呼び先)。遅延スロットは srl a0, 時計, 2。後の 2 つは表示・イベント処理（タイミング調整）
CLK_SITES = ((0x1d58c0, 's0', 0x17a6c0), (0x1779cc, 's0', 0x17a810), (0x177fc4, 's1', 0x17a810),
             (0x178184, 's0', 0x17ce50), (0x1d5520, 's0', 0x17ce50))
# レーンのずれを記録するところ: addu v1, v1, a0 ; sh s0, 0(v1)（a0 = レーン × 8、a2 = ノーツ、s0 = ずれ）
COOL_REC_SITES = (0x17a134, 0x17a338)
FS_HOOK = 0x179ec4                      # sltiu at, s2, 7 ; bnel at, zero, 0x179ee8 (all hit judgments converge)
FS_DUR = 24                             # FAST/SLOW total duration in frames (matches judgment text ~0.4 s)
FS_FADE = 14                            # frame age when alpha fade-out starts (14..23 -> 10-frame smooth fade)
FS_Y = 242                              # base Y above 3-column judgment text (8px higher for clean gap)
FS_ZONE_X = (174, 255, 336)             # X centers of Left / Center / Right judgment columns
SCORE_GREAT, SCORE_GOOD = 0x1798c0, 0x1798f0
BEAM_HOOK, LANE_HOOK, QUAD_HOOK = 0x138d2c, 0x138d34, 0x13820c
RETRY_HOOK, PLAY_MAIN = 0x177348, 0x1771d0  # epilogue of main gameplay runner (0x1771d0)
# 1 曲ごとのオートセーブ（画面なし、REPORT 4.44）: リザルト（0x14bcc0）の最初、成績をセーブデータに書く 0x156820 の
# 直後に保存用のスレッドを作り、リザルトを動かしたまま裏で保存する。スレッドはゲームのもの（0x1430c0）と同じ優先度 10 で、
# 保存処理の待ちは 0x1430b0（RotateThreadReadyQueue）なので、リザルトと交代で進む。
#   SAVE_OPEN = メモリーカード構造体の初期化と sceMcInit、SAVE_BODY(1) = 保存の本体、SAVE_CLOSE = sceMcEnd
#   SAVE_PUMP = カードの状態を 1 段進める。保存画面では描画ハンドラ（フレームループ側のスレッド）が毎フレーム呼ぶ。
#   呼ばないと SAVE_BODY は待ちから戻らない。ここではフレームのフックから呼ぶ
# リザルトの終わりの前（AS_JOIN_SITES）で保存が終わるのを待つ（ゲームの保存画面と重ならないように）
SAVE_BODY, SAVE_OPEN, SAVE_CLOSE, SAVE_PUMP = 0x1e9570, 0x1ea430, 0x1ea410, 0x1ea3d0
# セーブの「オートセーブ ON」バイト（元は 0x1a53aec）。セーブデータは統合版で移しているので、判定調整のバイト
# （元は 0x1a53af4。移した後の番地が patch() の adj で渡される）からの差で求める
AUTOSAVE_ON_FROM_ADJ = 0x1a53aec - 0x1a53af4
AS_RESULT_SITE, RESULT_INIT = 0x14bcfc, 0x156820
AS_JOIN_SITES, RESULT_END = (0x14bdd8, 0x14be00), 0x1345e0
THREAD_YIELD, THREAD_CREATE, THREAD_START, THREAD_EXIT_DELETE = 0x1430b0, 0x10b4a0, 0x10c7e0, 0x10b4e0
AS_STACK = 0x4000
FREE_COOL_INIT, FREE_COOL_SAVE = 0x19f9f4, 0x1a06e4  # Free Mode COOL flag reset / submenu close
GUIDE_HOOK, GUIDE_TAB = 0x129690, 0x25c2d0             # 画面の下のボタンの案内（←→ で選ぶ画面用）。表: 使うボタンのビット、ボタンごとの絵の番号
GUIDE_UP, GUIDE_DOWN = 7, 8                            # 絵の番号: ↑・↓
GUIDE_FLASH = 0x12a530                                 # a0 = ボタンのビット: 案内のボタンを光らせる
SE_PLAY, SE_CURSOR = 0x12ea10, 0x10020002              # a0 = SE の番号。番号は青・黄で動かしたとき（0x184ed4）と同じ
CSEL_TICK_HOOK = 0x184e80                              # キャラセレクト中、毎フレーム通る所（スクロール中も）
CSEL_GRID_HOOK, CSEL_IN_HOOK = 0x18598c, 0x184e94    # char select grid filter / 1P input hook
CSEL_BUILD_GRID, CSEL_BUILD_NODES, CSEL_RESET_CUR, CSEL_IN_ORIG = 0x185900, 0x185630, 0x185a40, 0x186280
CSEL_SET_CHAR = 0x186630                               # a0 = プレイヤー、a1 = キャラ番号: 選び直して立ち絵を読む
CSEL_COLOR = 0x185b60                                  # 色の切り替え (a0 = プレイヤー, a1 = +1 右黄 / -1 左黄)
CSEL_FIND_SET = 0x186680                                # キャラを選び直すとき（0x186630）に行を探す所
CSEL_FIND_SITES = (0x186108, 0x186124)                 # 開いたときに今のキャラの行を探す (a0 = キャラ番号, a1 = プレイヤー)
CSEL_CUR_GP = -0x7588                                  # プレイヤーごとの今の行のノード (+0 行, +2 列)
ADJ_MUL = (0x174b20, 0x174b34, 0x17be44)
# タイミング調整を読む呼び出し（jal 0x1e2ad0 / 0x1e2ae0）。1 ms 刻みにするため、ずらす量（4 ms 単位）を
# floor(時計 / 4) − floor((時計 − 調整 ms) / 4) で返す処理に替える（REPORT 4.73）
ADJ_GET_SITES = ((0x174b18, 0x1e2ad0), (0x174b2c, 0x1e2ae0), (0x17be30, 0x1e2ae0))
C_ADJ_FINE = 0xb                        # タイミング調整の端数（0..3 ms）。調整 ms = セーブの判定調整バイト × 4 + これ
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

FB_PARITY = 1                           # FRAME FBP = 0x38 when (frame counter & 1) == FB_PARITY, else 0

FONT = pick('BIZ-UDGothicB.ttc', 'YuGothB.ttc', 'meiryob.ttc', 'msgothic.ttc', *JP_BOLD)
FS_FONT = pick('ariblk.ttf', 'arialbd.ttf', *SANS_BLACK, *JP_BOLD)
WHITE, YELLOW, CYAN, RED, GRAY, NAVY, BLACK = 0x80ffffff, 0x8000ffff, 0x80ffff00, 0x802020ff, 0x80a0a0a0, 0x80501c10, 0x80000000

# menu items: label, kind, value (cfg offset or 'adj'), min, max, small step, big step, enum names
K_ENUM, K_NUM, K_PCT, K_MS, K_COOL, K_SNUM, K_SUD = 0, 2, 3, 4, 5, 6, 7
ITEMS = [
    ('ハイスピード', K_ENUM, C_MODE, 0, 3, 1, 1, ['オプション画面の値', '自動（メインBPM）', '自動（MAX BPM）', '自動（MIN BPM）']),
    ('自動の目標値（BPM×倍率）', K_NUM, C_TARGET, 100, 2000, 10, 100, None),
    ('SUDDEN+（SELECT切替）', K_SUD, C_SUDDEN, SUDDEN_OFF, SUDDEN_MAX, 5, 20, None),
    ('LIFT（-200〜0）', K_SNUM, C_LIFT, -200, 0, 5, 20, None),
    ('ROOF（0〜%d）' % ROOF_MAX, K_NUM, C_ROOF, 0, ROOF_MAX, 5, 20, None),
    ('FAST/SLOW 表示', K_ENUM, C_FS, 0, 2, 1, 1, ['OFF', 'ON（GREAT以下）', 'ON（COOL含む）']),
    ('クイックリトライ', K_ENUM, C_RETRY, 0, 1, 1, 1, ['OFF', 'ON（白緑赤+黄青で中断）']),
    ('1 曲ごとのオートセーブ', K_ENUM, C_AUTOSAVE, 0, 1, 1, 1, ['OFF', 'ON（オートセーブON時）']),
    ('キービームの長さ', K_PCT, C_BEAM, 0, 100, 1, 10, None),
    ('レーン背景の明るさ', K_PCT, C_LANE, 0, 100, 1, 10, None),
    ('タイミング調整', K_MS, 'adj', -240, 240, 1, 4, None),
    ('スコア計算式', K_ENUM, C_SCORE, 0, 1, 1, 1, ['14 標準', '現行（GREAT 0.7 / GOOD 0.4）']),
    ('COOL 判定幅', K_ENUM, C_COOL_MODE, 0, 1, 1, 1, ['±%dms' % COOL_MS, '14 標準（±16ms）']),
    ('言語 / Language', K_ENUM, C_LANG, 0, 1, 1, 1, ['日本語', 'English']),
]
# 英語の表示: 項目の順に (名前, 選択肢)
ITEMS_EN = [
    ('Hi-speed', ['Option screen value', 'Auto (main BPM)', 'Auto (MAX BPM)', 'Auto (MIN BPM)']),
    ('Auto target (BPM x speed)', None), ('SUDDEN+ (SELECT: on/off)', None), ('LIFT (-200 to 0)', None),
    ('ROOF (0 to %d)' % ROOF_MAX, None), ('FAST/SLOW', ['OFF', 'ON (GREAT or below)', 'ON (incl. COOL)']),
    ('Quick retry', ['OFF', 'ON (odd+even+START)']), ('Autosave after each song', ['OFF', 'ON (if autosave is on)']),
    ('Key beam length', None), ('Lane brightness', None), ('Timing adjust', None),
    ('Score formula', ['pop\'n 14', 'Current (0.7 / 0.4)']), ('COOL window', ['±%dms' % COOL_MS, "pop'n 14 standard (±16ms)"]),
    ('言語 / Language', ['日本語', 'English']),
]
assert len(ITEMS_EN) == len(ITEMS) and all(len(e[1] or ()) == len(i[7] or ()) for e, i in zip(ITEMS_EN, ITEMS))
ITEM_SIZE = 20
TITLE = 'MOD メニュー'
INFO = '前回の自動ハイスピード'
FOOTER = ['緑：項目　青：増減　黄：大きく増減', '赤 または 2+4+6：閉じる']
TITLE_EN, INFO_EN = 'MOD MENU', 'Last auto hi-speed'
FOOTER_EN = ['Green: item  Blue: +/-  Yellow: +/- more', 'Red or 2+4+6: close']
BOX = (40, 16, 472, 424)
X_LABEL, X_VALUE, Y_TITLE, Y_ITEM, DY = 60, 290, 26, 50, 22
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


def patch(elf, ext, fo, cfg, adj, bpm_tab=None, bpm_count=0, csel=None, hs_labels=None, slotmap=0, rr_sprites=None):
    """cfg: VA of the CFG_SIZE settings bytes inside the save data; adj: VA of the judge-adjust byte.
    bpm_tab: optional VA of u16[bpm_count] table holding each song's main/max/min BPM.
    csel: optional (grid_ver_va, cver_list, chain_va, n_chars, csel_buf_va, cver_first_va, csel_rep_va) for green-button character version switching."""
    # ---- data
    st = ext.va(ext.alloc(STATE_SIZE, 16))
    dms = ext.va(ext.alloc(8 + 9 * 8, 16))                  # COOL: +0 時計（ms）、+8 + レーン × 8 ずれ（ms）
    as_par = ext.alloc(0x30, 16)                            # オートセーブのスレッドの ThreadParam
    as_stk = ext.va(ext.alloc(AS_STACK, 16))
    rr_bak = ext.va(ext.alloc(PLAYINFO_SIZE, 16))           # オプション画面に入ったときの PLAYINFO の控え
    dtab = ext.va(ext.put(b''.join(struct.pack('<d', i / 10) for i in range(101)), 16))
    dtab2 = ext.va(ext.put(b''.join(struct.pack('<d', min(i / 10, max(i / 10 - 0.5, 1.2))) for i in range(101)), 16))
    nrect = 0

    def put_blob(text, size=16, font_path=FONT):
        nonlocal nrect
        b, n = blob(text, size, font_path)
        nrect += n
        return ext.va(ext.put(b, 4))

    def put_rects(rs):
        nonlocal nrect
        nrect += len(rs)
        return ext.va(ext.put(struct.pack('<HH', len(rs), 0) + b''.join(struct.pack('<4H', *r) for r in rs), 4))

    def glyph_table(size, chars, font_path=FONT, dilate=0):
        nonlocal nrect
        tab = [0] * 128
        for c in chars:
            b, n = blob('±' if c == '\x7f' else c, size, font_path, dilate=dilate)
            tab[ord(c)] = ext.va(ext.put(b, 4))
        return ext.va(ext.put(struct.pack('<128I', *tab), 4))

    small = glyph_table(16, [chr(c) for c in range(0x20, 0x80)])

    # ハイスピードの値の絵（hslabel.py）: 項目 = u16 シート、u16 ページ（0 から）、u32 位置の表、u32 絵、u32 ピクセル数、
    # シートの印（u16 ページ数、u16 定義の +4、u32 定義の +0xc）
    recs = b''
    for sh, pno, offs, ims, _, sig in hs_labels or ():
        recs += struct.pack('<HHIIIHHI', sh, pno - 1, ext.va(ext.put(offs, 4)), ext.va(ext.put(b''.join(ims), 4)), len(ims[0]),
                            *sig)
    hs_n = len(hs_labels or ())
    hs_opt = min(len(HL.OPT), hs_n)
    hs_tab = ext.va(ext.put(recs or bytes(HS_REC), 4))
    # R-RANDOM: 状態 0 OFF、1 RANDOM、2 R-RANDOM、3 MIRROR、4 S-RANDOM -> オプション語のビット
    rr_bits = ext.va(ext.put(struct.pack('<5I', 0, 0x2000, 0x2000, 0x8000, 0x4000), 4))
    title, info = (put_blob(TITLE), put_blob(TITLE_EN)), (put_blob(INFO), put_blob(INFO_EN))      # (日本語, 英語)
    footer = [(put_blob(t), put_blob(e)) for t, e in zip(FOOTER, FOOTER_EN)]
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
    csel_gver, cver_list, csel_chain, csel_nchars, csel_buf, csel_first, csel_rep = csel if csel else (0, [], 0, 0, 0, 0, 0)
    cver_tab = ext.va(ext.put(bytes(cver_list), 4)) if cver_list else 0
    itabs = []                                           # 項目の表（日本語, 英語。文字のほかは同じ）
    for texts in ([(i[0], i[7]) for i in ITEMS], ITEMS_EN):
        items = bytearray()
        for (label, names), (_, kind, var, lo, hi, s1, s2, _) in zip(texts, ITEMS):
            lab = put_blob(label)
            etab = 0
            if names:
                etab = ext.va(ext.put(struct.pack('<%dI' % len(names), *[put_blob(n) for n in names]), 4))
            addr = adj if var == 'adj' else cfg + var
            items += struct.pack('<IIBBhhBBI', lab, addr, kind, 0, lo, hi, s1, s2, etab)
        assert len(items) == ITEM_SIZE * len(ITEMS)
        itabs.append(ext.va(ext.put(bytes(items), 4)))
    itab = itabs[0]
    # packet: every rect of the menu at most once plus the values (40 glyphs of <= 16 rects), 2 qwords each
    pkt_q = 16 + 2 * (nrect + 40 * 16) + 32
    pkt = ext.va(ext.alloc(16 * pkt_q, 64))
    defaults = bytearray(CFG_SIZE)
    for o, v in DEFAULTS.items():
        defaults[o] = v
    struct.pack_into('<H2xIIhhH', defaults, C_TARGET, TARGET_DEFAULT, 700000, 400000, SUDDEN_OFF, 0, 0)
    assert struct.unpack_from('<h', defaults, C_SUDDEN)[0] == SUDDEN_OFF
    dflt = ext.va(ext.put(bytes(defaults), 4))

    # 名前順の見出しの表: SJIS 0x83xx（カタカナ）の下位バイト -> 見出し（小さい字・濁点は元の字にまとめる）
    kana = bytearray(256)
    kana_fix = {0x62: 0x63, 0x94: 0x45, 0x95: 0x4a, 0x96: 0x50, 0x8e: 0x8f}       # ッ ヴ ヵ ヶ ヮ（見出しの字の番号）
    for lo in range(0x40, 0x97):
        g = lo
        if lo <= 0x49:                                  # ァア〜ォオ
            g = lo | 1
        elif lo <= 0x61:                                # カガ〜チヂ
            g = lo & ~1
        elif 0x63 <= lo <= 0x68:                        # ツヅテデトド
            g = 0x63 + (lo - 0x63) // 2 * 2
        elif 0x6e <= lo <= 0x7c:                        # ハバパ〜ホボポ
            g = 0x6e + (lo - 0x6e) // 3 * 3
        elif 0x83 <= lo <= 0x88:                        # ャヤ〜ョヨ
            g = lo | 1 if lo & 1 else lo
            g = 0x84 + (lo - 0x83) // 2 * 2
        kana[lo] = kana_fix.get(lo, g)
    kana_tab = ext.va(ext.put(bytes(kana), 4))
    name_code = [_ins(elf, fo, JUMP_NAME + 4 * k) for k in range(14)]         # 曲のジャンル名の先頭 2 バイト -> a1
    assert name_code[-1] == 0x00832821 and name_code[6] == 0x34028394, hex(name_code[-1])

    def build(base):
        a = Asm(base)
        L = a.label

        def lcfg(reg):
            a.li(reg, cfg)

        def lst(reg):
            a.li(reg, st)

        def by_lang(reg, pair):                         # reg = pair[言語]（s0 = cfg、t0 / t1 を壊す）
            a.li(reg, pair[0]); a.li('t1', pair[1])
            a.op('lbu', 't0', C_LANG, 's0'); a.op('movn', reg, 't1', 't0')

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
        # SUDDEN+ / ROOF: 以前のセーブ（388 基準）の値を今の範囲に（OFF -271 は OFF、ほかの小さい値は -200、ROOF は上限）
        a.op('lh', 't0', C_SUDDEN, 's0'); a.op('slti', 't1', 't0', SUDDEN_OFF)
        a.op('beq', 't1', 'zero', 'fr_sud'); a.nop()
        a.op('addiu', 't1', 't0', -SUDDEN_OFF_OLD)
        a.op('addiu', 't0', 'zero', SUDDEN_MIN); a.op('addiu', 't2', 'zero', SUDDEN_OFF); a.op('movz', 't0', 't2', 't1')
        a.op('sh', 't0', C_SUDDEN, 's0')
        L('fr_sud')
        a.op('lhu', 't0', C_ROOF, 's0'); a.op('sltiu', 't1', 't0', ROOF_MAX + 1)
        a.op('bne', 't1', 'zero', 'fr_roof'); a.nop()
        a.op('addiu', 't0', 'zero', ROOF_MAX); a.op('sh', 't0', C_ROOF, 's0')
        L('fr_roof')
        a.op('lbu', 't0', C_HS1, 's0'); a.op('slti', 't1', 't0', HS_MIN)      # 以前のセーブの OFF（0）を 1.0 に
        a.op('addiu', 't2', 'zero', HS_MIN); a.op('movn', 't0', 't2', 't1'); a.op('sb', 't0', C_HS1, 's0')
        # デフォルトキャラ: セーブデータの元の 1 バイト（+0xb5）に値が入っていたら（以前のセーブ・新規データ）、
        # 2 バイトの置き場所（+0xba）へ移して 0xff の印にする（proto_stage3.DEFAULT_CHAR_SITES）
        a.li('t2', adj); a.op('lbu', 't0', 1, 't2'); a.op('addiu', 't1', 'zero', 0xff)
        a.op('beq', 't0', 't1', 'fr_dch'); a.nop()
        a.op('sh', 't0', 6, 't2'); a.op('sb', 't1', 1, 't2')
        L('fr_dch')
        a.op('lbu', 't0', C_SCORE, 's0')                   # score adds from the formula
        a.li('t1', 500000); a.li('t2', 100000)
        a.op('beq', 't0', 'zero', 'fr_sc'); a.nop()
        a.li('t1', 700000); a.li('t2', 400000)
        L('fr_sc')
        a.op('sw', 't1', C_GREAT, 's0'); a.op('sw', 't2', C_GOOD, 's0')
        # オートセーブ中: カードの状態を 1 段進める（保存画面の描画ハンドラの代わり）
        a.op('lbu', 't0', S_AS_BUSY, 's1'); a.op('addiu', 't1', 'zero', 2)
        a.op('bne', 't0', 't1', 'fr_nopump'); a.nop()
        a.op('jal', SAVE_PUMP); a.nop()
        L('fr_nopump')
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
        # ハイスピードの値: 純正の ×2.5 の絵（テクスチャの控え）を実際の値に書き換える（hslabel.py）
        L('fr_opt')
        a.op('lw', 't1', S_SEL, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 3)
        a.op('beq', 't1', 'zero', 'fr_nosel'); a.nop()
        # 選曲画面: ゲームの値を常に ON（×2.5 の段）にしておく
        a.li('t7', OPT_WORD); a.op('lw', 'v0', 0, 't7')
        a.op('addiu', 'v1', 'zero', -0x1ffd); a.op('and', 'v0', 'v0', 'v1'); a.op('ori', 'v0', 'v0', HS_BIT)
        a.op('sw', 'v0', 0, 't7')
        a.op('beq', 'zero', 'zero', 'fr_label'); a.nop()
        L('fr_nosel')
        # 曲決定後の画面（オプションを開く前・開いている間・決定後のどれも 0x1495d0）
        a.op('lw', 't1', GP_HANDLER, 'gp'); a.li('t0', OPT_HANDLER)
        a.op('bne', 't0', 't1', 'fr_play'); a.nop()
        a.op('lw', 't1', S_OPT, 's1'); a.op('sw', 's2', S_OPT, 's1')
        a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 3)
        a.op('bne', 't1', 'zero', 'fr_label'); a.nop()
        # 画面の最初: 自動ハイスピードなら、曲の BPM から値を決めて見せる（オプション画面で変えられる）
        a.op('sb', 'zero', S_OPT_AUTO, 's1')
        if bpm_tab is not None and bpm_count > 0:
            a.op('lbu', 't1', C_MODE, 's0')
            a.op('beq', 't1', 'zero', 'fr_label'); a.nop()
            a.li('t2', CUR_SONG_ID); a.op('lw', 't2', 0, 't2')
            a.op('sltiu', 't3', 't2', bpm_count)
            a.op('beq', 't3', 'zero', 'fr_label'); a.nop()
            # bpm_tab entry = 3 x u16 (main, max, min) -> offset = song_id * 6 + (mode - 1) * 2
            a.op('sll', 't3', 't2', 2); a.op('sll', 't2', 't2', 1); a.op('addu', 't2', 't2', 't3')
            a.op('addiu', 't1', 't1', -1); a.op('sll', 't1', 't1', 1); a.op('addu', 't2', 't2', 't1')
            a.li('t3', bpm_tab); a.op('addu', 't3', 't3', 't2')
            a.op('lhu', 't9', 0, 't3')
            a.op('blez', 't9', 'fr_label'); a.nop()
            a.op('lhu', 'v0', C_TARGET, 's0')                # hs = (target * 20 / bpm + 1) / 2
            a.op('sll', 'v1', 'v0', 4); a.op('sll', 'v0', 'v0', 2); a.op('addu', 'v0', 'v0', 'v1')
            a.op('divu', 'v0', 't9'); a.op('mflo', 'v0')
            a.op('addiu', 'v0', 'v0', 1); a.op('srl', 't4', 'v0', 1)
            a.op('slti', 'v0', 't4', HS_MIN); a.op('addiu', 'v1', 'zero', HS_MIN); a.op('movn', 't4', 'v1', 'v0')
            a.op('slti', 'v0', 't4', 101); a.op('addiu', 'v1', 'zero', 100); a.op('movz', 't4', 'v1', 'v0')
            a.op('sb', 't4', C_HS1, 's0')
            a.op('sb', 't4', S_LASTHS, 's1'); a.op('sh', 't9', S_LASTBPM, 's1')
            a.op('addiu', 'v0', 'zero', 1); a.op('sb', 'v0', S_OPT_AUTO, 's1')
        L('fr_label')
        for k in range(hs_opt):
            a.li('a0', hs_tab + HS_REC * k); a.op('lbu', 'a1', C_HS1, 's0')
            a.op('jal', 'hslabel'); a.nop()
        a.op('beq', 'zero', 'zero', 'fr_ret'); a.nop()
        # play screen: SELECT toggles SUDDEN+ on/off; draw SUDDEN+ / ROOF / LIFT covers
        L('fr_play')
        a.op('lw', 't1', S_PLAY, 's1'); a.op('subu', 't1', 's2', 't1'); a.op('sltiu', 't1', 't1', 3)
        a.op('beq', 't1', 'zero', 'fr_fsr'); a.nop()
        for k in range(hs_opt, hs_n):
            a.li('a0', hs_tab + HS_REC * k); a.op('lbu', 'a1', S_HSNOW, 's1')
            a.op('jal', 'hslabel'); a.nop()
        a.op('lbu', 't0', S_SUD_INIT, 's1')
        a.op('bne', 't0', 'zero', 'fp_chk'); a.nop()
        a.op('addiu', 't0', 'zero', 1); a.op('sb', 't0', S_SUD_INIT, 's1'); a.op('sb', 't0', S_SUD_ON, 's1')
        L('fp_chk')
        a.li('t2', RAW_PAD0); a.op('lhu', 't0', 0, 't2')
        a.li('t2', RAW_PAD1); a.op('lhu', 't1', 0, 't2')
        a.op('or', 't3', 't0', 't1')                        # t3 = raw pressed (P1 | P2)
        # SELECT で SUDDEN+ の ON / OFF: 押し始めの 1 回だけ切り替える（+0 / +2 のどちらで押下が出ても、
        # 押している間に毎フレーム切り替わって状態が運任せになるのを防ぐ。実機: SELECT で付け外しできなかった）
        a.op('or', 't4', 't3', 'zero')
        a.li('t2', RAW_PAD0); a.op('lhu', 't0', 2, 't2'); a.op('or', 't4', 't4', 't0')
        a.li('t2', RAW_PAD1); a.op('lhu', 't0', 2, 't2'); a.op('or', 't4', 't4', 't0')
        a.op('andi', 't4', 't4', B_SELECT_RAW)
        a.op('lbu', 't0', S_SELPREV, 's1')
        a.op('sltu', 't4', 'zero', 't4')
        a.op('sb', 't4', S_SELPREV, 's1')                   # 押している = 1
        a.op('beq', 't4', 'zero', 'fp_retry'); a.nop()
        a.op('bne', 't0', 'zero', 'fp_retry'); a.nop()      # 前のフレームも押していた: 切り替えない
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
        # リザルト画面: FAST/SLOW 表示が ON なら、リザルトの場面が動いていて画面のフェード中でないときだけ、その曲の
        # FAST / SLOW の回数を右下に出す（前後のローディングでは場面のハンドラがないので出ない）
        L('fr_fsr')
        # リザルトのクイックリトライ: （白・緑・赤）のどれかと（黄・青）のどれかを同時に押し続けたら、リザルトを終えてオプションへ
        a.op('lbu', 't0', C_RETRY, 's0'); a.op('beq', 't0', 'zero', 'fr_rr_end'); a.nop()
        a.op('lbu', 't0', S_RR, 's1'); a.op('bne', 't0', 'zero', 'fr_ret'); a.nop()      # 閉じている間は何も重ねない
        a.op('lbu', 't0', S_RR_OK, 's1'); a.op('beq', 't0', 'zero', 'fr_rr_no'); a.nop()
        a.op('lw', 't1', GP_HANDLER, 'gp'); a.li('t2', RR_LO); a.op('subu', 't1', 't1', 't2')
        a.li('t2', RR_HI - RR_LO); a.op('sltu', 't1', 't1', 't2'); a.op('beq', 't1', 'zero', 'fr_rr_no'); a.nop()
        a.op('lw', 't1', GP_FADE, 'gp'); a.op('lw', 't2', GP_FADE_TO, 'gp')
        a.op('bne', 't1', 't2', 'fr_rr_no'); a.nop()
        a.li('t2', POPN_ALL); a.op('lhu', 't0', 2, 't2')
        a.op('andi', 't1', 't0', B_ODD_POPN); a.op('beq', 't1', 'zero', 'fr_rr_no'); a.nop()
        a.op('andi', 't1', 't0', B_EVEN_POPN); a.op('beq', 't1', 'zero', 'fr_rr_no'); a.nop()
        a.op('lbu', 't0', S_RR_HOLD, 's1'); a.op('addiu', 't0', 't0', 1); a.op('sb', 't0', S_RR_HOLD, 's1')
        a.op('slti', 't1', 't0', RR_FRAMES); a.op('bne', 't1', 'zero', 'fr_rr_end'); a.nop()
        a.op('addiu', 't0', 'zero', 2); a.op('sb', 't0', S_RR, 's1'); a.op('sb', 'zero', S_RR_HOLD, 's1')
        a.op('beq', 'zero', 'zero', 'fr_rr_end'); a.nop()
        L('fr_rr_no')
        a.op('sb', 'zero', S_RR_HOLD, 's1')
        L('fr_rr_end')
        a.op('lbu', 't0', C_FS, 's0'); a.op('beq', 't0', 'zero', 'fr_csel'); a.nop()
        a.op('lw', 't1', GP_HANDLER, 'gp')
        a.li('t2', RESULT_LO); a.op('subu', 't1', 't1', 't2')
        a.li('t2', RESULT_HI - RESULT_LO); a.op('sltu', 't1', 't1', 't2')
        a.op('beq', 't1', 'zero', 'fr_csel'); a.nop()
        a.op('lw', 't1', GP_FADE, 'gp'); a.op('lw', 't2', GP_FADE_TO, 'gp')
        a.op('bne', 't1', 't2', 'fr_csel'); a.nop()
        a.op('jal', 'begin'); a.nop()
        a.op('jal', 'fsresult'); a.nop()
        a.op('jal', 'finish'); a.nop()
        a.op('beq', 'zero', 'zero', 'fr_ret'); a.nop()
        L('fr_csel')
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
        a.op('addiu', 'v0', 'zero', K_MS); a.op('beq', 't1', 'v0', 'gv_ms'); a.nop()
        a.op('jr', 'ra'); a.op('lbu', 'v0', 0, 't0')
        L('gv_ms')                                       # タイミング調整（ms）= 判定調整バイト × 4 + 端数
        a.op('lb', 'v0', 0, 't0'); a.op('sll', 'v0', 'v0', 2)
        a.op('lui', 'at', _hi(cfg + C_ADJ_FINE)); a.op('lbu', 'at', _lo(cfg + C_ADJ_FINE), 'at')
        a.op('jr', 'ra'); a.op('addu', 'v0', 'v0', 'at')
        L('gv_u16')
        a.op('jr', 'ra'); a.op('lhu', 'v0', 0, 't0')
        L('gv_s16')
        a.op('jr', 'ra'); a.op('lh', 'v0', 0, 't0')

        # ---- menu (s0 cfg, s1 state, s3 packet)
        L('menu')
        a.move('s6', 'ra')
        a.li('t8', NAVY); a.op('jal', 'color'); a.nop()
        for reg, v in zip(('a0', 'a1', 'a2', 'a3'), BOX):
            a.op('addiu', reg, 'zero', v)
        a.op('jal', 'rect'); a.nop()
        a.li('t8', CYAN); a.op('jal', 'color'); a.nop()
        by_lang('a0', title); a.op('addiu', 'a1', 'zero', X_LABEL); a.op('addiu', 'a2', 'zero', Y_TITLE)
        a.op('jal', 'blob'); a.nop()
        for k, fb in enumerate(footer):
            by_lang('a0', fb); a.op('addiu', 'a1', 'zero', X_LABEL); a.op('addiu', 'a2', 'zero', Y_FOOT + 20 * k)
            a.op('jal', 'blob'); a.nop()
        a.op('addu', 's2', 'zero', 'zero')                  # item number
        L('mn_item')
        a.li('t8', WHITE); a.li('t0', YELLOW)
        a.op('lbu', 't1', S_CUR, 's1'); a.op('xor', 't1', 't1', 's2'); a.op('movz', 't8', 't0', 't1')
        a.op('jal', 'color'); a.nop()
        a.op('addiu', 't0', 'zero', ITEM_SIZE); a.op('mult', 's2', 't0'); a.op('mflo', 't0')
        a.move('t2', 't0'); by_lang('s7', itabs); a.op('addu', 's7', 's7', 't2')    # s7 = item (kept in a stack slot over hs_text)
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
        ch('\x7f')                                        # COOL 判定幅は ms の値そのまま
        a.op('beq', 'zero', 'zero', 'mn_numms'); a.nop()
        L('mn_ms')
        a.op('addiu', 't2', 'zero', K_MS); a.op('bne', 't1', 't2', 'mn_sud'); a.nop()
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
        by_lang('a0', info); a.op('addiu', 'a1', 'zero', X_LABEL); a.op('addiu', 'a2', 'zero', Y_INFO)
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

        # ---- hslabel: a0 = 表の項目（シート、ページ、位置の表、絵、ピクセル数）、a1 = 値 x 10（10 未満なら何もしない）
        # シートが載っていれば、そのページの控えに値の絵を書く
        L('hslabel')
        a.op('addiu', 't0', 'a1', -HL.V_MIN); a.op('sltiu', 't1', 't0', HL.V_MAX - HL.V_MIN + 1)
        a.op('beq', 't1', 'zero', 'hl_ret'); a.nop()
        a.op('lhu', 't1', 0, 'a0'); a.li('t2', slotmap); a.op('addu', 't2', 't2', 't1'); a.op('lbu', 't2', 0, 't2')
        a.op('addiu', 't1', 'zero', 0xff); a.op('beq', 't1', 't2', 'hl_ret'); a.nop()
        a.op('sll', 't1', 't2', 3); a.op('addu', 't1', 't1', 't2'); a.op('sll', 't1', 't1', 2)
        a.li('t2', SS.SLOTS); a.op('addu', 't1', 't1', 't2')
        # シート → スロットの表は古い値が残るので、今そのスロットにあるのがこのシートか、定義の値で確かめる
        a.op('lw', 't2', 0xc, 't1'); a.op('lhu', 't3', 16, 'a0'); a.op('bne', 't2', 't3', 'hl_ret'); a.nop()
        a.op('lw', 't2', 8, 't1'); a.op('lhu', 't3', 18, 'a0'); a.op('bne', 't2', 't3', 'hl_ret'); a.nop()
        a.op('lw', 't2', 4, 't1'); a.op('lw', 't3', 0x14, 't1'); a.op('subu', 't2', 't2', 't3')
        a.op('lw', 't3', 20, 'a0'); a.op('bne', 't2', 't3', 'hl_ret'); a.nop()
        a.op('lw', 't1', 0x10, 't1')                                                          # 先頭のページ
        a.op('lhu', 't2', 2, 'a0'); a.op('addu', 't1', 't1', 't2')
        a.op('sltiu', 't2', 't1', 32); a.op('beq', 't2', 'zero', 'hl_ret'); a.nop()
        a.li('t2', SS.PAGE_SIZE); a.op('mult', 't1', 't2'); a.op('mflo', 't1')
        a.li('t2', SS.PAGEBUF + 0x410); a.op('addu', 't1', 't1', 't2')
        a.op('lw', 't2', 4, 'a0'); a.op('lw', 't3', 8, 'a0'); a.op('lw', 't4', 12, 'a0')      # 位置、絵、個数
        a.op('mult', 't0', 't4'); a.op('mflo', 't0'); a.op('addu', 't3', 't3', 't0')
        L('hl_loop')
        a.op('lw', 't5', 0, 't2'); a.op('addu', 't5', 't5', 't1')
        a.op('lbu', 't6', 0, 't3'); a.op('sb', 't6', 0, 't5')
        a.op('addiu', 't2', 't2', 4); a.op('addiu', 't4', 't4', -1)
        a.op('bgtz', 't4', 'hl_loop')
        a.op('addiu', 't3', 't3', 1)
        L('hl_ret')
        a.op('jr', 'ra'); a.nop()

        # ---- R-RANDOM（REPORT 4.69）
        # 切り替え: a0 = オプション語 -> v0。t9 = 進める数（1 = 順、4 = 逆）。R-RANDOM は cfg の C_RRAND のビット 0
        for k_, (site, (orig, step)) in enumerate(sorted(RAND_CYCLE_SITES.items())):
            L('rr_cyc%d' % k_)
            a.op('beq', 'zero', 'zero', 'rc_go'); a.op('addiu', 't9', 'zero', step)
        L('rc_go')
        a.li('t2', cfg); a.op('lbu', 't3', C_RRAND, 't2'); a.op('andi', 't3', 't3', 1)
        a.op('andi', 't1', 'a0', 0x2000)
        a.op('beq', 't1', 'zero', 'rc_n2'); a.nop()
        a.op('beq', 'zero', 'zero', 'rc_next'); a.op('addiu', 't0', 't3', 1)          # 1 RANDOM / 2 R-RANDOM
        L('rc_n2')
        a.op('andi', 't1', 'a0', 0x8000)
        a.op('bne', 't1', 'zero', 'rc_next'); a.op('addiu', 't0', 'zero', 3)
        a.op('andi', 't1', 'a0', 0x4000)
        a.op('bne', 't1', 'zero', 'rc_next'); a.op('addiu', 't0', 'zero', 4)
        a.move('t0', 'zero')
        L('rc_next')
        a.op('addu', 't0', 't0', 't9'); a.op('slti', 't1', 't0', 5)
        a.op('bne', 't1', 'zero', 'rc_set'); a.nop()
        a.op('addiu', 't0', 't0', -5)
        L('rc_set')
        a.li('t1', rr_bits); a.op('sll', 't4', 't0', 2); a.op('addu', 't1', 't1', 't4'); a.op('lw', 't1', 0, 't1')
        a.op('andi', 't4', 'a0', 0xe000); a.op('xor', 'v0', 'a0', 't4'); a.op('or', 'v0', 'v0', 't1')
        a.op('xori', 't1', 't0', 2); a.op('sltiu', 't1', 't1', 1)
        a.op('lbu', 't3', C_RRAND, 't2'); a.op('andi', 't3', 't3', 0xfe); a.op('or', 't3', 't3', 't1')
        a.op('sb', 't3', C_RRAND, 't2')
        a.op('jr', 'ra'); a.nop()

        # レーン: RANDOM（0x2000）で R-RANDOM のときだけ、表を混ぜる代わりに、元の並びか左右反転した並びを回す（2n-1 通り）。
        # それ以外は純正へ（a0 = 表、a1 = 比べる表、ra はそのまま）
        for nm, n_, base_, orig in (('rr_lane9', 9, 0, RAND_LANE9_ORIG), ('rr_lane5', 5, 2, RAND_LANE5_ORIG)):
            L(nm)
            a.li('t8', orig); a.op('addiu', 't9', 'zero', n_)
            a.op('beq', 'zero', 'zero', 'rl_go'); a.op('addiu', 't7', 'zero', base_)
        L('rl_go')
        a.li('t0', OPT_WORD); a.op('lw', 't0', 0, 't0'); a.op('andi', 't0', 't0', 0x2000)
        a.op('beq', 't0', 'zero', 'rl_nat'); a.nop()
        a.li('t0', cfg); a.op('lbu', 't0', C_RRAND, 't0'); a.op('andi', 't0', 't0', 1)
        a.op('beq', 't0', 'zero', 'rl_nat'); a.nop()
        a.op('addiu', 'sp', 'sp', -48)
        a.op('sd', 'ra', 0, 'sp'); a.op('sd', 'a0', 8, 'sp'); a.op('sd', 't9', 16, 'sp'); a.op('sd', 't7', 24, 'sp')
        a.op('jal', RNG); a.op('addiu', 'a0', 'zero', 100)
        a.op('ld', 'ra', 0, 'sp'); a.op('ld', 'a0', 8, 'sp'); a.op('ld', 't9', 16, 'sp'); a.op('ld', 't7', 24, 'sp')
        a.op('addiu', 'sp', 'sp', 48)
        # 2n-1 通り（元の並びを 1..n-1 ずらす、または左右反転を 0..n-1 ずらす。元の並びそのものは除く）から 1 つ
        a.op('andi', 'v0', 'v0', 0xffff); a.op('sll', 't0', 't9', 1); a.op('addiu', 't0', 't0', -1)
        a.op('divu', 'v0', 't0'); a.op('mfhi', 't1')
        a.op('addiu', 't0', 't9', -1)                                                     # t0 = n-1
        a.op('slt', 't5', 't1', 't0'); a.op('xori', 't5', 't5', 1)                         # t5 = 1: 反転
        a.op('subu', 't6', 't1', 't0'); a.op('addiu', 't1', 't1', 1)
        a.op('movn', 't1', 't6', 't5')                                                    # t1 = k
        a.move('t2', 'zero')
        L('rl_loop')
        a.move('t3', 't2')
        a.op('beq', 't5', 'zero', 'rl_nm'); a.nop()
        a.op('subu', 't3', 't0', 't2')                                                    # 反転: n-1-i
        L('rl_nm')
        a.op('addu', 't3', 't3', 't1'); a.op('slt', 't4', 't3', 't9')
        a.op('bne', 't4', 'zero', 'rl_ok'); a.nop()
        a.op('subu', 't3', 't3', 't9')
        L('rl_ok')
        a.op('addu', 't3', 't3', 't7')                                                    # 表[base + i] = base + (i または n-1-i + k) mod n
        a.op('addu', 't4', 't2', 't7'); a.op('sll', 't4', 't4', 1); a.op('addu', 't4', 't4', 'a0')
        a.op('sh', 't3', 0, 't4')
        a.op('addiu', 't2', 't2', 1); a.op('slt', 't4', 't2', 't9')
        a.op('bne', 't4', 'zero', 'rl_loop'); a.nop()
        a.op('jr', 'ra'); a.nop()
        L('rl_nat')
        a.op('jr', 't8'); a.nop()

        # 絵: 遅延スロットで a0 = RANDOM の絵の指定。1P・対戦でない・R-RANDOM なら同じシートの R-RANDOM の絵にする
        # （v1 / at はこの後で使われない）
        L('rr_disp')
        a.op('bne', 's0', 'zero', 'rd_ret'); a.nop()
        a.li('v1', PLAY_MODE); a.op('lbu', 'v1', 0, 'v1'); a.op('xori', 'v1', 'v1', MODE_BATTLE)
        a.op('beq', 'v1', 'zero', 'rd_ret'); a.nop()
        a.li('v1', cfg); a.op('lbu', 'v1', C_RRAND, 'v1'); a.op('andi', 'v1', 'v1', 1)
        a.op('beq', 'v1', 'zero', 'rd_ret'); a.nop()
        a.op('dsrl32', 'v1', 'a0', 16)                                                    # シート
        for k_, (sheet, idx) in enumerate(sorted((rr_sprites or {}).items())):
            if sheet in RAND_HUD:
                continue
            a.op('addiu', 'at', 'zero', sheet)
            a.op('bne', 'v1', 'at', 'rd_s%d' % k_); a.nop()
            a.op('dsll32', 'v1', 'v1', 16); a.op('beq', 'zero', 'zero', 'rd_ret'); a.op('ori', 'a0', 'v1', idx)
            L('rd_s%d' % k_)
        L('rd_ret')
        a.op('j', RAND_DISP_BACK); a.nop()

        # プレイ画面の右下: 遅延スロットで reg = 絵の指定。RAN の絵で、対戦でなく R-RANDOM なら R-RAN の絵にする
        # （戻り先ですぐ v1 を書き換えるので v1 / at を使う）
        for sheet, (site, back, _, reg, ran) in sorted(RAND_HUD.items()):
            if sheet not in (rr_sprites or {}):
                continue
            L('rr_hud%d' % sheet)
            a.li('v1', PLAY_MODE); a.op('lbu', 'v1', 0, 'v1'); a.op('xori', 'v1', 'v1', MODE_BATTLE)
            a.op('beq', 'v1', 'zero', 'rh_ret%d' % sheet); a.nop()
            a.li('v1', cfg); a.op('lbu', 'v1', C_RRAND, 'v1'); a.op('andi', 'v1', 'v1', 1)
            a.op('beq', 'v1', 'zero', 'rh_ret%d' % sheet); a.nop()
            a.op('addiu', 'at', 'zero', sheet); a.op('dsll32', 'at', 'at', 16)
            a.op('ori', 'v1', 'at', ran)
            a.op('bne', 'v1', reg, 'rh_ret%d' % sheet); a.nop()
            a.op('ori', reg, 'at', rr_sprites[sheet])
            L('rh_ret%d' % sheet)
            a.op('j', back); a.nop()

        # ---- fsresult: リザルト画面の下に「FAST n」「SLOW n」（色は判定位置の FAST / SLOW 表示と同じ）
        L('fsresult')
        a.move('s6', 'ra')
        a.li('t8', BLACK); a.op('jal', 'color'); a.nop()
        for reg, v in zip(('a0', 'a1', 'a2', 'a3'), FSR_BOX):
            a.op('addiu', reg, 'zero', v)
        a.op('jal', 'rect'); a.nop()
        for k, (label, x, col) in enumerate((('FAST ', FSR_FAST_X, 0x80ffffa0), ('SLOW ', FSR_SLOW_X, 0x808080ff))):
            a.op('addiu', 's4', 's1', S_VBUF)
            for c in label:
                ch(c)
            a.op('lhu', 'a0', S_FS_CNT + 2 * k, 's1'); a.op('jal', 'num'); a.nop()
            a.op('sb', 'zero', 0, 's4')
            a.li('t8', col); a.op('jal', 'color'); a.nop()
            a.op('addiu', 'a0', 's1', S_VBUF); a.op('addiu', 'a1', 'zero', x)
            a.op('addiu', 'a2', 'zero', FSR_Y)
            a.li('a3', small); a.op('jal', 'str'); a.nop()
        a.op('jr', 's6'); a.nop()

        # ---- playcover: SUDDEN+ (-200..+90 -> val+227 units) / ROOF (0..340 units) and LIFT (-200..0 -> -val units)
        # Classic 4:3 scale: 389 units = 338 px (Y_JUDGE), i.e. px = (units * 222) >> 8 (222 = 256 - 32 - 2).
        L('playcover')
        a.move('s6', 'ra')
        a.op('lhu', 's4', C_ROOF, 's0')                     # s4 = active top cover in units (0..340、328 = 判定線)
        a.op('addu', 's7', 'zero', 'zero')                  # s7 = 1 if SUDDEN+ dominates (cyan bar), else 0 (gray)
        a.op('lbu', 't0', S_SUD_ON, 's1')
        a.op('beq', 't0', 'zero', 'pc_top'); a.nop()
        a.op('lh', 't1', C_SUDDEN, 's0')
        a.op('addiu', 't2', 'zero', SUDDEN_OFF)
        a.op('beq', 't1', 't2', 'pc_top'); a.nop()
        a.op('addiu', 't1', 't1', SUDDEN_BASE)              # SUDDEN+ units = val + 227 (27..317)
        a.op('slt', 't2', 's4', 't1')
        a.op('beq', 't2', 'zero', 'pc_top'); a.nop()
        a.move('s4', 't1'); a.op('addiu', 's7', 'zero', 1)
        L('pc_top')
        a.op('blez', 's4', 'pc_lift'); a.nop()
        # カバーは曲名の帯の下（ROOF_Y0）から: bottom_y = ROOF_Y0 + s4 - (s4 >> 4)（= s4 × 15/16。328 -> 337・340 -> 349 px。
        # 判定線 338 までの 308 px が 328 単位。以前は 388 単位で (s4 * 203) >> 8。
        # 以前は y = 0 から塗っていて、ROOF / SUDDEN+ でプレイ画面上の曲名が隠れていた）
        a.op('srl', 't0', 's4', 4); a.op('subu', 's4', 's4', 't0')
        a.op('addiu', 's4', 's4', ROOF_Y0)
        a.op('slti', 't0', 's4', ROOF_Y0 + 2); a.op('bne', 't0', 'zero', 'pc_lift'); a.nop()
        a.li('t8', BLACK); a.op('jal', 'color'); a.nop()
        a.op('addiu', 'a0', 'zero', LANE_X0); a.op('addiu', 'a1', 'zero', ROOF_Y0)
        a.op('addiu', 'a2', 'zero', LANE_X1); a.move('a3', 's4')
        a.op('jal', 'rect'); a.nop()
        # 下端の線は SUDDEN+ のとき（水色）だけ。ROOF は全部黒で線なし（ユーザー指定）
        a.op('beq', 's7', 'zero', 'pc_lift'); a.nop()
        a.li('t8', WHITE)                                   # SUDDEN+ の下端の線は白（ユーザー指定）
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
        a.op('lui', 'at', _hi(st + S_FS_CNT))
        a.op('sh', 'zero', _lo(st + S_FS_CNT), 'at')       # FAST / SLOW の回数を 0 に
        a.op('sh', 'zero', _lo(st + S_FS_CNT + 2), 'at')
        a.op('j', SEL_HANDLER); a.nop()

        # ======== 選曲の入力（止まっているとき、0x1bca38）: 黄ボタンの単押しで 1 つ先 / 前の見出しへ
        YREGS = ['ra', 's1', 's2']
        L('sel_input')
        save(YREGS, 0x30)
        a.op('jal', SEL_INPUT); a.nop()
        lst('s1'); a.op('lw', 's2', GP_FRAME, 'gp')
        a.li('t9', POPN_ALL); a.op('lhu', 't1', 2, 't9')
        a.li('t2', PAD_TYPE); a.op('lw', 't2', 0, 't2'); a.op('addiu', 't3', 'zero', 2)
        a.op('beq', 't2', 't3', 'yl_pad'); a.nop()
        a.li('t2', RAW_PAD0); a.op('lhu', 't2', 2, 't2')       # ほかのコントローラー: L1 / R1
        a.op('andi', 't3', 't2', 4); a.op('srl', 't3', 't3', 1); a.op('or', 't1', 't1', 't3')
        a.op('andi', 't3', 't2', 8); a.op('sll', 't3', 't3', 4); a.op('or', 't1', 't1', 't3')
        L('yl_pad')
        a.op('andi', 't1', 't1', B_YL | B_YR)
        a.op('lbu', 't2', S_YPREV, 's1'); a.op('sb', 't1', S_YPREV, 's1')
        a.op('addiu', 't3', 'zero', B_YL | B_YR)
        a.op('beq', 't1', 't3', 'yl_cancel'); a.nop()          # 同時押し（譜面の切り替え）は単押しではない
        a.op('beq', 't1', 'zero', 'yl_up'); a.nop()
        a.op('bne', 't2', 'zero', 'yl_ret'); a.nop()
        a.op('sb', 't1', S_YCAND, 's1'); a.op('sw', 's2', S_YFRAME, 's1')
        a.op('beq', 'zero', 'zero', 'yl_ret'); a.nop()
        L('yl_up')
        a.op('lbu', 't1', S_YCAND, 's1')
        a.op('beq', 't1', 'zero', 'yl_ret'); a.op('sb', 'zero', S_YCAND, 's1')
        a.op('lw', 't2', S_YFRAME, 's1'); a.op('subu', 't2', 's2', 't2'); a.op('sltiu', 't2', 't2', YEL_TAP)
        a.op('beq', 't2', 'zero', 'yl_ret'); a.nop()
        a.li('t2', SEL_MOVE); a.op('lbu', 't2', 0, 't2')
        a.op('lbu', 't3', S_OPEN, 's1'); a.op('or', 't2', 't2', 't3')
        a.op('bne', 't2', 'zero', 'yl_ret'); a.nop()
        a.op('sltiu', 's2', 't1', B_YR); a.op('xori', 's2', 's2', 1)               # 0 = 左（前）、1 = 右（次）
        a.op('jal', SEL_KIND); a.op('addu', 'a0', 'zero', 'zero')
        a.op('andi', 'v0', 'v0', 0xff)
        a.op('addiu', 'a0', 's2', 5); a.op('addiu', 't1', 'zero', KIND_LEVEL)
        a.op('beq', 'v0', 't1', 'yl_jump'); a.nop()
        a.op('addiu', 'a0', 's2', 7); a.op('addiu', 't1', 'zero', KIND_NAME)
        a.op('bne', 'v0', 't1', 'yl_ret'); a.nop()
        L('yl_jump')
        a.op('addiu', 't1', 'zero', 1); a.op('sb', 't1', S_YFINE, 's1')
        a.op('jal', JUMP); a.nop()
        a.op('sb', 'zero', S_YFINE, 's1')
        a.op('addiu', 'a0', 'zero', B_YL); a.op('addiu', 't1', 'zero', B_YR); a.op('movn', 'a0', 't1', 's2')
        a.op('jal', BTN_LAMP); a.nop()
        a.op('beq', 'zero', 'zero', 'yl_ret'); a.nop()
        L('yl_cancel')
        a.op('sb', 'zero', S_YCAND, 's1')
        L('yl_ret')
        restore(YREGS, 0x30)
        a.op('jr', 'ra'); a.nop()

        # ジャンプの単位: レベルそのもの（a0 = 曲、a1 = 譜面）。単押しでなければ元の単位
        L('jump_level')
        a.op('lui', 't0', _hi(st + S_YFINE)); a.op('lbu', 't0', _lo(st + S_YFINE), 't0')
        a.op('bne', 't0', 'zero', 'jl_fine'); a.nop()
        a.op('j', JUMP_LEVEL); a.nop()
        L('jl_fine')
        a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
        a.op('jal', LEVEL_GET); a.nop()
        a.op('slt', 't0', 'v0', 'zero'); a.op('movn', 'v0', 'zero', 't0')
        a.op('ld', 'ra', 0, 'sp'); a.op('addiu', 'sp', 'sp', 16)
        a.op('jr', 'ra'); a.op('andi', 'v0', 'v0', 0xff)

        # ジャンプの単位: ジャンル名の先頭の字（カタカナは表でまとめる、英字は大文字に、ほかは上位バイトごと）
        L('jump_name')
        a.op('lui', 't0', _hi(st + S_YFINE)); a.op('lbu', 't0', _lo(st + S_YFINE), 't0')
        a.op('bne', 't0', 'zero', 'jn_fine'); a.nop()
        a.op('j', JUMP_NAME); a.nop()
        L('jn_fine')
        for w in name_code:
            a.word(w)
        a.op('srl', 't0', 'a1', 8); a.op('andi', 't1', 'a1', 0xff)
        a.op('addiu', 't2', 'zero', 0x83); a.op('bne', 't0', 't2', 'jn_eng'); a.nop()
        a.li('t2', kana_tab); a.op('addu', 't2', 't2', 't1')
        a.op('jr', 'ra'); a.op('lbu', 'v0', 0, 't2')
        L('jn_eng')
        a.op('addiu', 't2', 'zero', 0x82); a.op('bne', 't0', 't2', 'jn_other'); a.nop()
        a.op('slti', 't2', 't1', 0x59); a.op('bne', 't2', 'zero', 'jn_other'); a.nop()      # 数字はまとめる
        a.op('slti', 't2', 't1', 0x81); a.op('addiu', 't3', 't1', -0x21); a.op('movz', 't1', 't3', 't2')
        a.op('jr', 'ra'); a.op('ori', 'v0', 't1', 0x8200)
        L('jn_other')
        a.op('jr', 'ra'); a.op('ori', 'v0', 't0', 0x4000)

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
        a.op('addiu', 't4', 'zero', K_MS); a.op('beq', 't1', 't4', 'sl_ms'); a.nop()
        a.op('beq', 'zero', 'zero', 'sl_zero')
        a.op('sb', 'v0', 0, 't0')
        L('sl_ms')                                           # タイミング調整: floor(ms / 4) と端数 0..3 に分けて保存
        a.op('sra', 't4', 'v0', 2); a.op('sb', 't4', 0, 't0')
        a.op('andi', 't4', 'v0', 3); a.li('t5', cfg + C_ADJ_FINE)
        a.op('beq', 'zero', 'zero', 'sl_zero')
        a.op('sb', 't4', 0, 't5')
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
        # ゲームの段は常に ON（×2.5）: 'HI-SPEED' の絵が出て、値の絵は hslabel が書き換える
        a.li('t7', OPT_WORD); a.op('lw', 'v0', 0, 't7')
        a.op('addiu', 'v1', 'zero', -0x1ffd); a.op('and', 'v0', 'v0', 'v1'); a.op('ori', 'v0', 'v0', HS_BIT)
        a.op('sw', 'v0', 0, 't7')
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
        a.op('addiu', 't4', 't4', -1)                          # down: 1.0 -> 10.0
        a.op('slti', 'v0', 't4', HS_MIN); a.op('addiu', 'v1', 'zero', 100); a.op('movn', 't4', 'v1', 'v0')
        a.op('beq', 'zero', 'zero', 'op_set'); a.nop()
        L('op_inc')
        a.op('addiu', 't4', 't4', 1)                           # up: 10.0 -> 1.0
        a.op('xori', 'v0', 't4', 101); a.op('addiu', 'v1', 'zero', HS_MIN); a.op('movz', 't4', 'v1', 'v0')
        L('op_set')
        a.op('sb', 't4', C_HS1, 's0')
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
        # Sync the native P1 HI-SPEED white-outlined label object (0x1aa241c): state 7 (OFF) -> 2 (ON).
        a.li('t7', OPT_HS_OBJ); a.op('lw', 's2', 0, 't7')
        a.op('beq', 's2', 'zero', 'op_ui_done'); a.nop()
        a.move('a0', 's2'); a.op('jal', OPT_OBJ_GET); a.nop()
        a.op('beq', 'v0', 'zero', 'op_ui_done'); a.nop()
        a.op('lw', 't0', 0x64, 'v0')
        a.op('addiu', 't1', 'zero', 7)
        a.op('bne', 't0', 't1', 'op_ui_done'); a.nop()
        a.move('a0', 's2'); a.op('jal', OPT_OBJ_SHOW); a.op('addiu', 'a1', 'zero', 2)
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
        a.op('slti', 'v0', 't2', HS_MIN); a.op('addiu', 'v1', 'zero', HS_MIN); a.op('movn', 't2', 'v1', 'v0')
        a.op('slti', 'v0', 't2', 101); a.op('addiu', 'v1', 'zero', 100); a.op('movz', 't2', 'v1', 'v0')
        a.op('sb', 't2', S_LASTHS, 't1'); a.op('sh', 't9', S_LASTBPM, 't1')
        L('sp_have')
        a.op('bne', 's4', 'zero', 'sp_p2'); a.nop()
        a.op('beq', 't2', 'zero', 'sp_p2')                   # まだ設定が入っていない: ゲームの値のまま
        a.op('sb', 't2', S_HSNOW, 't1')                      # 1P: 表示用の値とゲームの値（×2.5 の段）
        a.op('addiu', 'a2', 'zero', HS_BIT)
        a.li('t7', OPT_WORD); a.op('lw', 'v0', 0, 't7')
        a.op('addiu', 'v1', 'zero', -0x1ffd); a.op('and', 'v0', 'v0', 'v1'); a.op('or', 'v0', 'v0', 'a2')
        a.op('sw', 'v0', 0, 't7')
        L('sp_p2')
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
            a.op('beq', 'zero', 'zero', 'lift_cover')
            a.op('lui', dst, Y_JUDGE)

        emit_stamp('lift_v1', 'v1')
        emit_stamp('lift_v0', 'v0')

        # LIFT のカバー（判定ラインの下の黒い四角）を、ゲームの描画リスト（0x1a61330）の優先順位 LIFT_COVER_PRIO に入れる
        # （レーンの絵 0x38 より手前、ゲージ 0x35 / 0x36・判定文字 0x23・ボム 0x1f より奥）。最前面に描くとボムの下半分が
        # 隠れる。1 フレームに 1 回。at 以外のレジスタは変えない。パケットの形はゲームの塗りつぶし（0x1a61380 のもの）と同じ
        L('lift_cover')
        a.op('lui', 'at', _hi(cfg + C_LIFT)); a.op('lh', 'at', _lo(cfg + C_LIFT), 'at')
        a.op('bltz', 'at', 'lc_go'); a.nop()
        a.op('jr', 'ra'); a.nop()
        L('lc_go')
        CR = ['t0', 't1', 't2', 't3']
        save(CR, 0x40)
        a.li('t0', st); a.op('lw', 't1', GP_FRAME, 'gp'); a.op('lw', 't2', S_COVER, 't0')
        a.op('beq', 't1', 't2', 'lc_ret'); a.nop()
        a.op('sw', 't1', S_COVER, 't0')
        a.op('subu', 't0', 'zero', 'at')                    # 0..200
        a.op('sll', 't1', 't0', 5); a.op('sll', 't2', 't0', 1); a.op('addu', 't1', 't1', 't2')
        a.op('sll', 't0', 't0', 8); a.op('subu', 't0', 't0', 't1'); a.op('srl', 't0', 't0', 8)    # 持ち上げた px
        a.op('addiu', 't1', 'zero', Y_JUDGE + 10); a.op('subu', 't1', 't1', 't0')
        a.op('sll', 't1', 't1', 4); a.op('addiu', 't1', 't1', 0x7200)                            # 上端 y（GS 座標）
        a.li('t0', DRAW_LIST); a.op('lw', 't2', 0xc, 't0'); a.op('lw', 't3', 4, 't0')
        a.op('addiu', 't3', 't3', 16 * LIFT_COVER_PRIO)
        a.op('addiu', 'at', 't2', 0x90); a.op('sw', 'at', 0xc, 't0')
        a.li('t0', 0x20000008); a.op('sw', 't0', 0, 't2')
        a.op('lw', 't0', 4, 't3'); a.op('sw', 't0', 4, 't2'); a.op('sw', 't2', 4, 't3')
        words = {0x10: 0x8001, 0x14: 0x70a34000, 0x18: 0x04141eee, 0x20: 0x44, 0x28: 0x42, 0x30: 0x01ff0000,
                 0x34: 0x01bf0000, 0x38: 0x40, 0x48: 0x22, 0x5c: 0x80, 0x60: 0x7000 + 16 * LANE_X0, 0x68: 0x10,
                 0x7c: 0x80, 0x80: 0x7000 + 16 * LANE_X1, 0x84: 0x7200 + 16 * 380, 0x88: 0x10}
        for o in range(8, 0x90, 4):
            if o == 0x64:
                a.op('sw', 't1', o, 't2')
            elif o in words:
                a.li('t0', words[o]); a.op('sw', 't0', o, 't2')
            else:
                a.op('sw', 'zero', o, 't2')
        L('lc_ret')
        restore(CR, 0x40)
        a.op('jr', 'ra'); a.nop()

        # ======== COOL (jal at 0x179E2C): v0 = 1 で COOL
        # C_COOL_MODE = 1: 純正と同じ -4 <= s1 <= 4（4 ms 単位）。0: -COOL_MS <= d <= COOL_MS（d = ms のずれ、s3 の下位 16 ビット = レーン）
        L('cool')
        a.op('lui', 'at', _hi(cfg + C_COOL_MODE)); a.op('lbu', 'at', _lo(cfg + C_COOL_MODE), 'at')
        a.op('beq', 'at', 'zero', 'cl_ms'); a.nop()
        a.op('addiu', 'at', 'zero', 4); a.op('slt', 'v0', 'at', 's1')
        a.op('bne', 'v0', 'zero', 'cl_out'); a.nop()
        a.op('slti', 'v0', 's1', -4)
        a.op('jr', 'ra'); a.op('xori', 'v0', 'v0', 1)
        L('cl_ms')
        a.op('addiu', 'at', 'zero', COOL_MS)
        a.op('andi', 't0', 's3', 0xffff); a.op('sll', 't0', 't0', 3)
        a.op('lui', 't1', _hi(dms + 8)); a.op('addu', 't1', 't1', 't0'); a.op('lw', 't0', _lo(dms + 8), 't1')
        a.op('slt', 'v0', 'at', 't0')
        a.op('bne', 'v0', 'zero', 'cl_out'); a.nop()
        a.op('subu', 'at', 'zero', 'at'); a.op('slt', 'v0', 't0', 'at')
        a.op('jr', 'ra'); a.op('xori', 'v0', 'v0', 1)
        L('cl_out')
        a.op('jr', 'ra'); a.op('addu', 'v0', 'zero', 'zero')
        # 判定の前に時計（ms）を控えてから元の呼び先へ
        for k, (_, reg, dst) in enumerate(CLK_SITES):
            L('cool_clk%d' % k)
            a.op('lui', 'at', _hi(dms)); a.op('sw', reg, _lo(dms), 'at')
            a.op('j', dst); a.nop()
        # タイミング調整のずらす量（4 ms 単位）: v0 = floor(時計 / 4) − floor((時計 − 調整 ms) / 4)。at・v0・v1 だけ使う
        L('adj_units')
        a.op('lui', 'at', _hi(adj)); a.op('lb', 'v1', _lo(adj), 'at'); a.op('sll', 'v1', 'v1', 2)
        a.op('lui', 'at', _hi(cfg + C_ADJ_FINE)); a.op('lbu', 'at', _lo(cfg + C_ADJ_FINE), 'at')
        a.op('addu', 'v1', 'v1', 'at')
        a.op('lui', 'at', _hi(dms)); a.op('lw', 'at', _lo(dms), 'at')
        a.op('subu', 'v1', 'at', 'v1'); a.op('sra', 'v1', 'v1', 2)
        a.op('srl', 'at', 'at', 2)
        a.op('jr', 'ra'); a.op('subu', 'v0', 'at', 'v1')
        # レーンのずれの記録（元の sh s0, 0(v1)）に、ms のずれ（時計 − ノーツの譜面の時刻）を足す
        L('cool_rec')
        a.op('sh', 's0', 0, 'v1')
        a.op('lw', 't0', 4, 'a2'); a.op('lw', 't0', 0, 't0')
        a.op('lui', 't1', _hi(dms)); a.op('lw', 't1', _lo(dms), 't1')
        a.op('subu', 't0', 't1', 't0')
        a.op('lui', 't1', _hi(dms + 8)); a.op('addu', 't1', 't1', 'a0')
        a.op('jr', 'ra'); a.op('sw', 't0', _lo(dms + 8), 't1')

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
        # 回数: S_FS_CNT + 2 * (dir - 1) の u16 を 1 増やす（リザルトに表示）
        a.op('sll', 'at', 'v0', 1)
        a.li('v0', st + S_FS_CNT - 2); a.op('addu', 'at', 'at', 'v0')
        a.op('lhu', 'v0', 0, 'at'); a.op('addiu', 'v0', 'v0', 1); a.op('sh', 'v0', 0, 'at')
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
        # LIFT で動かすのは優先順位（描画リストの番号、呼び出し元から 0x190(sp)）で選んだものだけ:
        # ノーツ 0x3c・キービーム 0x3e・判定ライン 0x42・判定文字 0x23・ボム 0x1f（対戦は 0x0f）など。
        # レーン背景・ロゴ・ボタン（0x52）、曲名（0x58）、枠（0x59）、READY 等（0x1e 以下）、ゲージ（0x30〜0x38）は動かさない
        def lift_scissor(sp_off, pk, lab):
            # ボム（0x1f / 0x0f）の描画範囲（パケット +0x80 の SCISSOR、+0x84 = y0）は元の位置のボムの上端から下だけなので、
            # 持ち上げた分だけ y0 も上げる（そのままだと上半分が切れる）。t0 = lift << 4
            a.op('lw', 't1', sp_off, 'sp'); a.op('addiu', 't2', 'zero', 0x1f); a.op('beq', 't1', 't2', lab); a.nop()
            a.op('addiu', 't2', 'zero', 0x0f); a.op('bne', 't1', 't2', lab + '_no'); a.nop()
            L(lab)
            a.op('lhu', 't1', 0x84, pk); a.op('srl', 't2', 't0', 4); a.op('subu', 't1', 't1', 't2')
            a.op('slt', 't2', 't1', 'zero'); a.op('movn', 't1', 'zero', 't2'); a.op('sh', 't1', 0x84, pk)
            L(lab + '_no')

        def lift_prio(sp_off, ok, ng):
            a.op('lw', 't1', sp_off, 'sp')
            a.op('addiu', 't2', 't1', -0x1f); a.op('sltiu', 't2', 't2', 0x30 - 0x1f)
            a.op('bne', 't2', 'zero', ok); a.nop()
            a.op('addiu', 't2', 't1', -0x39); a.op('sltiu', 't2', 't2', 0x50 - 0x39)
            a.op('bne', 't2', 'zero', ok); a.nop()
            a.op('addiu', 't2', 'zero', 0x0f); a.op('bne', 't1', 't2', ng); a.nop()
            L(ok)

        a.op('lui', 't0', _hi(cfg + C_LIFT)); a.op('lh', 't0', _lo(cfg + C_LIFT), 't0')
        a.op('bgez', 't0', 'bm_opt'); a.nop()
        a.op('lui', 't1', _hi(st + S_PLAY)); a.op('lw', 't1', _lo(st + S_PLAY), 't1')
        a.op('lw', 't2', GP_FRAME, 'gp'); a.op('subu', 't2', 't2', 't1')
        a.op('sltiu', 't2', 't2', 3); a.op('beq', 't2', 'zero', 'bm_opt'); a.nop()
        lift_prio(0x190, 'bm_prio', 'bm_done')
        for v in (0x1f, 0x0f):                              # ボムはレーンの左右にはみ出す: 範囲を見ずに動かす
            a.op('addiu', 't2', 'zero', v); a.op('beq', 't1', 't2', 'bm_shift'); a.nop()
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
        lift_scissor(0x190, 's2', 'bm_sc')
        a.op('lw', 't1', 0xc4, 's2'); a.op('subu', 't1', 't1', 't0'); a.op('sw', 't1', 0xc4, 's2')
        a.op('lw', 't2', 0xf4, 's2'); a.op('subu', 't2', 't2', 't0'); a.op('sw', 't2', 0xf4, 's2')
        a.op('beq', 'zero', 'zero', 'bm_done'); a.nop()
        L('bm_opt')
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
        lift_prio(0x220, 'ql_prio', 'ql_done')
        for v in (0x1f, 0x0f):
            a.op('addiu', 't2', 'zero', v); a.op('beq', 't1', 't2', 'ql_shift'); a.nop()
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
        L('ql_shift')
        # lift_gs = ((-LIFT * 222) >> 8) << 4
        a.op('subu', 't0', 'zero', 't0')
        a.op('sll', 't1', 't0', 5); a.op('sll', 't2', 't0', 1); a.op('addu', 't1', 't1', 't2')
        a.op('sll', 't0', 't0', 8); a.op('subu', 't0', 't0', 't1'); a.op('srl', 't0', 't0', 8)
        a.op('sll', 't0', 't0', 4)
        lift_scissor(0x220, 's1', 'ql_sc')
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
        a.op('lui', 't0', _hi(st + S_FS_CNT))              # やり直し: FAST / SLOW の回数を 0 に
        a.op('sh', 'zero', _lo(st + S_FS_CNT), 't0'); a.op('sh', 'zero', _lo(st + S_FS_CNT + 2), 't0')
        a.op('ld', 'ra', 0x10, 'sp'); a.op('lq', 's0', 0, 'sp')
        a.op('lw', 'a0', -0x76e0, 'gp')
        a.op('j', PLAY_MAIN)
        a.op('addiu', 'sp', 'sp', 32)
        L('rt_exit')
        a.op('ld', 'ra', 0x10, 'sp'); a.op('lq', 's0', 0, 'sp')
        a.op('lb', 'v0', -0x75e4, 'gp')
        a.op('jr', 'ra')
        a.op('addiu', 'sp', 'sp', 32)

        # ======== リザルトのクイックリトライ
        L('rr_enter')                                      # オプション画面の最初: PLAYINFO を控える
        a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
        a.li('a0', rr_bak); a.li('a1', PLAYINFO); a.op('jal', MEMCPY); a.op('addiu', 'a2', 'zero', PLAYINFO_SIZE)
        a.op('ld', 'ra', 0, 'sp'); a.op('j', OPT_ENTER_ORIG); a.op('addiu', 'sp', 'sp', 16)
        L('rr_loop')                                       # リザルトの画面の繰り返し: 決まったら残りを飛ばす
        a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
        a.op('lui', 't0', _hi(st + S_RR)); a.op('lbu', 't0', _lo(st + S_RR), 't0')
        a.op('bne', 't0', 'zero', 'rr_wait'); a.nop()
        a.op('jal', RR_STEP); a.nop()
        a.op('lui', 't0', _hi(st + S_RR)); a.op('lbu', 't0', _lo(st + S_RR), 't0')
        a.op('bne', 't0', 'zero', 'rr_wait'); a.nop()
        a.op('ld', 'ra', 0, 'sp'); a.op('jr', 'ra'); a.op('addiu', 'sp', 'sp', 16)
        L('rr_wait')                                       # 純正の場面が先に終わったら、タイルが閉じるまで待つ
        a.op('lui', 't0', _hi(st + S_RR)); a.op('lbu', 't0', _lo(st + S_RR), 't0')
        a.op('addiu', 't1', 'zero', 1); a.op('beq', 't0', 't1', 'rr_skip'); a.nop()
        a.op('jal', FRAME_WAIT); a.nop()
        a.op('beq', 'zero', 'zero', 'rr_wait'); a.nop()
        L('rr_skip')
        a.op('addiu', 'sp', 'sp', 16)
        a.op('j', RR_EXIT); a.op('addu', 's0', 'zero', 'zero')
        L('rr_tick')                                       # 毎フレーム、場面を描いた後: 純正と同じ「LET'S FEVER」のタイルを閉じる
        a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
        a.op('lui', 't0', _hi(st + S_RR)); a.op('lbu', 't0', _lo(st + S_RR), 't0')
        a.op('addiu', 't1', 'zero', 2); a.op('bne', 't0', 't1', 'rr_tick_end'); a.nop()
        a.op('lui', 't0', _hi(st + S_RR_HOLD)); a.op('lbu', 'a1', _lo(st + S_RR_HOLD), 't0')
        a.op('addiu', 'a1', 'a1', 1); a.op('sb', 'a1', _lo(st + S_RR_HOLD), 't0')
        a.op('addu', 'a0', 'zero', 'zero'); a.op('jal', WIPE); a.op('addiu', 'a2', 'zero', 6)
        a.op('lui', 't0', _hi(st + S_RR_HOLD)); a.op('lbu', 't0', _lo(st + S_RR_HOLD), 't0')
        a.op('addiu', 't1', 'zero', WIPE_FRAMES); a.op('sltu', 't2', 't0', 't1')
        a.op('bne', 't2', 'zero', 'rr_tick_end'); a.nop()
        a.op('bne', 't0', 't1', 'rr_tick_chk'); a.nop()
        a.op('jal', GRAB_REQ); a.op('addiu', 'a0', 'zero', 1)      # 閉じた画面を控える（次の場面が開くまで表示される）
        a.op('beq', 'zero', 'zero', 'rr_tick_end'); a.nop()
        L('rr_tick_chk')
        a.op('jal', GRAB_DONE); a.nop()
        a.op('beq', 'v0', 'zero', 'rr_tick_end'); a.nop()
        a.op('lui', 't0', _hi(st + S_RR)); a.op('addiu', 't1', 'zero', 1); a.op('sb', 't1', _lo(st + S_RR), 't0')
        a.op('lui', 't0', _hi(st + S_RR_HOLD)); a.op('sb', 'zero', _lo(st + S_RR_HOLD), 't0')
        a.op('addiu', 't1', 'zero', 2); a.op('sw', 't1', RR_DONE, 'gp')
        L('rr_tick_end')
        a.op('ld', 'ra', 0, 'sp'); a.op('j', SCENE_GRAB); a.op('addiu', 'sp', 'sp', 16)
        L('rr_restore')                                    # オプションに入ったときの状態へ（選んだオプションは残す）
        a.op('addiu', 'sp', 'sp', -32); a.op('sd', 'ra', 0, 'sp')
        a.li('t0', PLAYINFO)
        a.op('lw', 't1', 0x10, 't0'); a.op('sw', 't1', 8, 'sp'); a.op('lw', 't1', 0x14, 't0'); a.op('sw', 't1', 12, 'sp')
        a.li('a1', rr_bak); a.li('a0', PLAYINFO); a.op('jal', MEMCPY); a.op('addiu', 'a2', 'zero', PLAYINFO_SIZE)
        a.li('t0', PLAYINFO)
        a.op('lw', 't1', 8, 'sp'); a.op('sw', 't1', 0x10, 't0'); a.op('lw', 't1', 12, 'sp'); a.op('sw', 't1', 0x14, 't0')
        a.op('lui', 't0', _hi(st + S_RR)); a.op('sb', 'zero', _lo(st + S_RR), 't0')
        a.op('lui', 't0', _hi(st + S_FS_CNT))
        a.op('sh', 'zero', _lo(st + S_FS_CNT), 't0'); a.op('sh', 'zero', _lo(st + S_FS_CNT + 2), 't0')
        a.op('ld', 'ra', 0, 'sp'); a.op('jr', 'ra'); a.op('addiu', 'sp', 'sp', 32)
        for k_, (_, back, target) in enumerate(RR_SITES):
            L('rr_call%d' % k_)
            a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
            a.op('lui', 't0', _hi(st + S_RR)); a.op('sb', 'zero', _lo(st + S_RR), 't0')
            a.op('lui', 't0', _hi(st + S_RR_OK)); a.op('addiu', 't1', 'zero', 1); a.op('sb', 't1', _lo(st + S_RR_OK), 't0')
            a.op('jal', RESULT_RUN); a.nop()
            a.op('lui', 't0', _hi(st + S_RR_OK)); a.op('sb', 'zero', _lo(st + S_RR_OK), 't0')
            a.op('lui', 't0', _hi(st + S_RR)); a.op('lbu', 't0', _lo(st + S_RR), 't0')
            a.op('bne', 't0', 'zero', 'rr_go%d' % k_); a.op('ld', 'ra', 0, 'sp')
            a.op('jr', 'ra'); a.op('addiu', 'sp', 'sp', 16)
            L('rr_go%d' % k_)
            a.op('jal', 'rr_restore'); a.op('addiu', 'sp', 'sp', 16)
            if back and back[0] == 'free':
                a.li('t0', PLAYINFO); a.op('sw', back[1], 8, 't0')
            elif back:
                a.op('addiu', back[0], 'zero', back[1])
            a.op('j', target); a.nop()

        # ======== 1 曲ごとのオートセーブ
        # リザルトの最初（jal 0x156820 の代わり）: 成績を書いた後、MOD の設定とゲームのオートセーブが両方 ON なら
        # 保存用のスレッドを始める
        def busy(reg):
            a.op('lui', 't0', _hi(st + S_AS_BUSY)); a.op('sb', reg, _lo(st + S_AS_BUSY), 't0')

        L('as_result')
        a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
        a.op('jal', RESULT_INIT); a.nop()
        for va in (cfg + C_AUTOSAVE, adj + AUTOSAVE_ON_FROM_ADJ):
            a.op('lui', 't0', _hi(va)); a.op('lbu', 't1', _lo(va), 't0')
            a.op('beq', 't1', 'zero', 'as_out'); a.nop()
        a.op('lui', 't0', _hi(st + S_AS_BUSY)); a.op('lbu', 't1', _lo(st + S_AS_BUSY), 't0')
        a.op('bne', 't1', 'zero', 'as_out'); a.nop()
        a.op('addiu', 't1', 'zero', 1); busy('t1')
        a.li('a0', ext.va(as_par)); a.op('sw', 'gp', 0x10, 'a0')
        a.op('jal', THREAD_CREATE); a.nop()
        a.op('slt', 't1', 'v0', 'zero'); a.op('bne', 't1', 'zero', 'as_fail'); a.nop()
        a.move('a0', 'v0')
        a.op('jal', THREAD_START); a.op('addu', 'a1', 'zero', 'zero')
        a.op('slt', 't1', 'v0', 'zero'); a.op('beq', 't1', 'zero', 'as_out'); a.nop()
        L('as_fail')
        busy('zero')
        L('as_out')
        a.op('ld', 'ra', 0, 'sp')
        a.op('jr', 'ra'); a.op('addiu', 'sp', 'sp', 16)

        # 保存用のスレッドの本体
        L('as_thread')
        a.op('addiu', 'sp', 'sp', -16)
        a.op('jal', SAVE_OPEN); a.nop()
        a.op('addiu', 't1', 'zero', 2); busy('t1')
        a.op('jal', SAVE_BODY); a.op('addiu', 'a0', 'zero', 1)
        a.op('addiu', 't1', 'zero', 1); busy('t1')
        a.op('jal', SAVE_CLOSE); a.nop()
        busy('zero')
        a.op('j', THREAD_EXIT_DELETE); a.nop()

        # リザルトの終わり（jal 0x1345e0 の代わり）: 保存が終わるまで待つ
        L('as_join')
        a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp')
        L('as_wait')
        a.op('lui', 't0', _hi(st + S_AS_BUSY)); a.op('lbu', 't1', _lo(st + S_AS_BUSY), 't0')
        a.op('beq', 't1', 'zero', 'as_done'); a.nop()
        a.op('jal', THREAD_YIELD); a.nop()
        a.op('beq', 'zero', 'zero', 'as_wait'); a.nop()
        L('as_done')
        a.op('ld', 'ra', 0, 'sp')
        a.op('j', RESULT_END); a.op('addiu', 'sp', 'sp', 16)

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
            a.li('t1', csel_gver); a.op('addu', 't1', 't1', 's7'); a.op('lbu', 't1', 0, 't1')
            a.op('beq', 't1', 'zero', 'cg_keep'); a.nop()          # 0 = random row (always keep)
            a.op('bne', 't0', 'zero', 'cg_ver'); a.nop()
            a.op('andi', 't1', 't1', 0x80)                         # 0 = ALL: 同名キャラは新しい衣装の行だけ
            a.op('beq', 't1', 'zero', 'cg_keep'); a.nop()
            a.op('j', 0x1859f0); a.nop()                           # skip this row
            L('cg_ver')                                            # 0x40 = 同じ枠に同名キャラの新しい衣装がある
            a.op('andi', 't1', 't1', 0x7f)
            a.op('beq', 't1', 't0', 'cg_keep'); a.nop()
            a.op('j', 0x1859f0); a.nop()                           # skip this row
            L('cg_keep')
            a.move('s2', 's3'); a.move('s1', 's6')
            a.op('j', 0x185994); a.nop()

            # 色の切り替え（黄ボタン）: 行の中ではなく、同じキャラの衣装を作品順につないだ表（csel_chain:
            # 前の番号 u16 x n、次の番号 u16 x n）で動かす。今の行のセルを次のキャラに書き換える。
            # 2 人が同じ行にいるときに相手のキャラまで変わらないよう、列はプレイヤーごとに分ける
            def cc_nodes():
                a.op('addiu', 't1', 'gp', CSEL_CUR_GP)
                a.op('sll', 't0', 'a0', 2); a.op('addu', 't0', 't1', 't0'); a.op('lw', 't2', 0, 't0')   # 自分のノード
                a.op('xori', 't3', 'a0', 1)
                a.op('sll', 't0', 't3', 2); a.op('addu', 't0', 't1', 't0'); a.op('lw', 't4', 0, 't0')   # 相手のノード
                a.li('t5', csel_buf)
                a.op('lh', 't6', 0, 't2'); a.op('sll', 't7', 't6', 5); a.op('addu', 't5', 't5', 't7')   # 行の先頭
            L('csel_place')                                        # 今の行に出すキャラを a1 にする (a0 = プレイヤー)
            cc_nodes()
            a.op('beq', 'zero', 'zero', 'cc_opp'); a.move('t8', 'a1')
            L('csel_color')
            cc_nodes()
            a.op('lh', 't7', 2, 't2'); a.op('sll', 't7', 't7', 2); a.op('addu', 't7', 't5', 't7')
            a.op('lw', 't7', 0, 't7')                                                        # 今のキャラ
            a.li('t8', csel_chain)
            a.op('slt', 't9', 'a1', 'zero'); a.op('bne', 't9', 'zero', 'cc_tab'); a.nop()
            a.li('t9', csel_chain + 2 * csel_nchars); a.move('t8', 't9')
            L('cc_tab')
            a.op('sll', 't7', 't7', 1); a.op('addu', 't8', 't8', 't7'); a.op('lhu', 't8', 0, 't8')  # 次のキャラ
            L('cc_opp')
            a.op('beq', 't4', 'zero', 'cc_set'); a.nop()
            a.op('lh', 't9', 0, 't4'); a.op('bne', 't9', 't6', 'cc_set'); a.nop()
            a.op('lh', 't9', 2, 't4'); a.op('sll', 't9', 't9', 2); a.op('addu', 't9', 't5', 't9')
            a.op('lw', 't9', 0, 't9')                                                        # 相手のキャラ
            a.op('sll', 't7', 't3', 2); a.op('addu', 't7', 't5', 't7'); a.op('sw', 't9', 0, 't7')
            a.op('sh', 't3', 2, 't4')
            L('cc_set')
            a.op('sll', 't7', 'a0', 2); a.op('addu', 't7', 't5', 't7'); a.op('sw', 't8', 0, 't7')
            a.op('sh', 'a0', 2, 't2')
            a.op('jr', 'ra'); a.nop()

            # 今のキャラ (a0) の行を探す (a1 = プレイヤー)。同名キャラのまとまりで行が出ていない衣装なら、まとまりの行へ
            # 移り、その行に出すキャラをこの衣装にする。v0 = 見つかったか
            L('csel_locate')
            a.op('addiu', 'sp', 'sp', -32); a.op('sd', 'ra', 0, 'sp')
            a.op('sd', 'a0', 8, 'sp'); a.op('sd', 'a1', 16, 'sp')
            a.op('jal', CSEL_RESET_CUR); a.nop()
            a.op('bne', 'v0', 'zero', 'csl_out'); a.nop()
            a.op('ld', 'a0', 8, 'sp'); a.op('ld', 'a1', 16, 'sp')
            a.op('sltiu', 't0', 'a0', csel_nchars); a.op('beq', 't0', 'zero', 'csl_out'); a.nop()
            a.li('t1', csel_rep)
            a.op('lui', 't0', _hi(st + S_CVER)); a.op('lbu', 't0', _lo(st + S_CVER), 't0')
            a.op('beq', 't0', 'zero', 'csl_tab'); a.nop()
            a.op('addiu', 't1', 't1', 2 * csel_nchars)             # 作品の枠のまとまり
            L('csl_tab')
            a.op('sll', 't2', 'a0', 1); a.op('addu', 't1', 't1', 't2'); a.op('lhu', 't1', 0, 't1')
            a.op('beq', 't1', 'a0', 'csl_out'); a.op('addu', 'v0', 'zero', 'zero')
            a.op('jal', CSEL_RESET_CUR); a.move('a0', 't1')
            a.op('beq', 'v0', 'zero', 'csl_out'); a.nop()
            a.op('ld', 'a0', 16, 'sp')
            a.op('jal', 'csel_place'); a.op('ld', 'a1', 8, 'sp')
            a.op('addiu', 'v0', 'zero', 1)
            L('csl_out')
            a.op('ld', 'ra', 0, 'sp')
            a.op('jr', 'ra'); a.op('addiu', 'sp', 'sp', 32)

            # 開いたとき、今のキャラが絞り込んだ一覧にいなければ、絞り込みを ALL に戻して探し直す
            L('csel_find')
            a.op('addiu', 'sp', 'sp', -32); a.op('sd', 'ra', 0, 'sp')
            a.op('sd', 'a0', 8, 'sp'); a.op('sd', 'a1', 16, 'sp')
            a.op('jal', 'csel_locate'); a.nop()
            a.op('bne', 'v0', 'zero', 'cf_out'); a.nop()
            a.op('lui', 't0', _hi(st + S_CVER)); a.op('lbu', 't1', _lo(st + S_CVER), 't0')
            a.op('beq', 't1', 'zero', 'cf_out'); a.nop()
            a.op('sb', 'zero', _lo(st + S_CVER), 't0')
            a.op('jal', CSEL_BUILD_GRID); a.nop()
            a.op('jal', CSEL_BUILD_NODES); a.nop()
            a.move('a0', 's1')                                 # 作り直すと 1P の位置も消えるので、1P から探し直す
            a.op('jal', 'csel_locate'); a.op('addu', 'a1', 'zero', 'zero')
            a.op('ld', 'a0', 8, 'sp')
            a.op('jal', 'csel_locate'); a.op('ld', 'a1', 16, 'sp')
            L('cf_out')
            a.op('ld', 'ra', 0, 'sp')
            a.op('jr', 'ra'); a.op('addiu', 'sp', 'sp', 32)

            # 1P char select input hook (jal at 0x184e94): green L/R switches version and rebuilds grid
            L('csel_tick')                                     # 画面が出ている印（入力の処理はスクロール中は呼ばれない）
            a.op('lui', 't0', _hi(st + S_CSEL))
            a.op('lw', 't1', GP_FRAME, 'gp'); a.op('sw', 't1', _lo(st + S_CSEL), 't0')
            a.op('lui', 'v0', 0x1ad)
            a.op('j', CSEL_TICK_HOOK + 8); a.nop()
            L('csel_input')
            a.li('t2', POPN_ALL); a.op('lhu', 't2', 0, 't2')       # pressed buttons
            a.op('andi', 't3', 't2', B_GL | B_GR)
            a.op('bne', 't3', 'zero', 'ci_chg'); a.nop()
            a.op('j', CSEL_IN_ORIG); a.nop()
            L('ci_chg')
            a.op('addiu', 'sp', 'sp', -16); a.op('sd', 'ra', 0, 'sp'); a.op('sd', 't3', 8, 'sp')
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
            # その枠の先頭のキャラ（ミミ）を選ぶ
            a.op('lui', 't0', _hi(st + S_CVER)); a.op('lbu', 't1', _lo(st + S_CVER), 't0')
            a.li('t2', csel_first); a.op('sll', 't1', 't1', 1); a.op('addu', 't2', 't2', 't1')
            a.op('lhu', 'a1', 0, 't2')
            a.op('jal', CSEL_SET_CHAR); a.op('addu', 'a0', 'zero', 'zero')
            a.li('a0', SE_CURSOR); a.op('jal', SE_PLAY); a.nop()
            a.op('jal', GUIDE_FLASH); a.op('ld', 'a0', 8, 'sp')          # 押した緑を光らせる（純正のボタンと同じ）
            a.op('ld', 'ra', 0, 'sp'); a.op('addiu', 'sp', 'sp', 16)
            a.op('jr', 'ra'); a.op('addu', 'v0', 'zero', 'zero')

            # 案内: キャラセレクト中だけ緑（左 = ↑、右 = ↓）も使うボタンとして純正の絵で描かせる
            L('csel_guide')
            a.op('lui', 't0', _hi(st + S_CSEL)); a.op('lw', 't0', _lo(st + S_CSEL), 't0')
            a.op('lw', 't1', GP_FRAME, 'gp'); a.op('subu', 't1', 't1', 't0'); a.op('sltiu', 't1', 't1', 3)
            a.op('addiu', 't0', 'zero', -1); a.op('addiu', 't2', 'zero', -1)
            a.op('beq', 't1', 'zero', 'cgd_set'); a.op('addiu', 'v1', 'zero', 0x1bb)
            a.op('addiu', 't0', 'zero', GUIDE_UP); a.op('addiu', 't2', 'zero', GUIDE_DOWN)
            a.op('addiu', 'v1', 'zero', 0x1bb | B_GL | B_GR)
            L('cgd_set')
            a.op('lui', 'v0', _hi(GUIDE_TAB))
            a.op('sw', 't0', _lo(GUIDE_TAB + 0xc), 'v0'); a.op('sw', 't2', _lo(GUIDE_TAB + 0x1c), 'v0')
            a.op('j', GUIDE_HOOK + 8); a.nop()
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
    _put(elf, fo, SEL_INPUT_SITE, jal_word(A('sel_input')), jal_word(SEL_INPUT))
    for v in JUMP_LEVEL_SITES:
        _put(elf, fo, v, jal_word(A('jump_level')), jal_word(JUMP_LEVEL))
    for v in JUMP_NAME_SITES:
        _put(elf, fo, v, jal_word(A('jump_name')), jal_word(JUMP_NAME))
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
    srl_rt = {'s0': 16, 's1': 17}
    for k, (va, reg, dst) in enumerate(CLK_SITES):
        assert _ins(elf, fo, va + 4) == 0x00002082 | (srl_rt[reg] << 16), hex(va)   # srl a0, 時計, 2
        _put(elf, fo, va, jal_word(A('cool_clk%d' % k)), jal_word(dst))
    for va, dst in ADJ_GET_SITES:
        _put(elf, fo, va, jal_word(A('adj_units')), jal_word(dst))
    for va in COOL_REC_SITES:
        _put(elf, fo, va, jal_word(A('cool_rec')), 0x00641821)     # addu v1, v1, a0
        _put(elf, fo, va + 4, 0x00641821, 0xa4700000)              # sh s0, 0(v1)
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
    struct.pack_into('<6I', ext.b, as_par, 0, A('as_thread'), as_stk, AS_STACK, 0, 10)
    _put(elf, fo, OPT_ENTER, jal_word(A('rr_enter')), jal_word(OPT_ENTER_ORIG))
    _put(elf, fo, RR_TICK_HOOK, jal_word(A('rr_tick')), jal_word(SCENE_GRAB))
    _put(elf, fo, RR_LOOP, jal_word(A('rr_loop')), jal_word(RR_STEP))
    for k_, (site, _, _) in enumerate(RR_SITES):
        _put(elf, fo, site, jal_word(A('rr_call%d' % k_)), jal_word(RESULT_RUN))
    _put(elf, fo, AS_RESULT_SITE, jal_word(A('as_result')), jal_word(RESULT_INIT))
    for va in AS_JOIN_SITES:
        _put(elf, fo, va, jal_word(A('as_join')), jal_word(RESULT_END))
    _put(elf, fo, FREE_COOL_INIT, jal_word(A('free_cool_load')), 0xaf808cb0)
    _put(elf, fo, FREE_COOL_SAVE, jal_word(A('free_cool_save')), 0x3c03001a)
    if csel_gver and cver_tab:
        _put(elf, fo, CSEL_GRID_HOOK, j_word(A('csel_grid_filter')), 0x0260902d)
        _put(elf, fo, CSEL_GRID_HOOK + 4, 0, 0x02c0882d)
        _put(elf, fo, GUIDE_HOOK, j_word(A('csel_guide')), 0x240301bb)
        _put(elf, fo, CSEL_TICK_HOOK, j_word(A('csel_tick')), 0x3c0201ad)
        _put(elf, fo, CSEL_IN_HOOK, jal_word(A('csel_input')), jal_word(CSEL_IN_ORIG))
        _put(elf, fo, CSEL_COLOR, j_word(A('csel_color')), 0x00043880)
        _put(elf, fo, CSEL_COLOR + 4, 0, 0x27838a78)
        _put(elf, fo, CSEL_FIND_SET, jal_word(A('csel_locate')), jal_word(CSEL_RESET_CUR))
        for va in CSEL_FIND_SITES:
            _put(elf, fo, va, jal_word(A('csel_find')), jal_word(CSEL_RESET_CUR))
    _put(elf, fo, LANE_HOOK, j_word(A('lane')), 0xae4000fc)
    # R-RANDOM（REPORT 4.69）
    for k_, (site, (orig, _)) in enumerate(sorted(RAND_CYCLE_SITES.items())):
        _put(elf, fo, site, jal_word(A('rr_cyc%d' % k_)), jal_word(orig))
    _put(elf, fo, RAND_LANE9, jal_word(A('rr_lane9')), jal_word(RAND_LANE9_ORIG))
    _put(elf, fo, RAND_LANE5, jal_word(A('rr_lane5')), jal_word(RAND_LANE5_ORIG))
    if rr_sprites:
        _put(elf, fo, RAND_DISP, j_word(A('rr_disp')), 0x1000000b)        # b 0x148dd8（遅延スロットの ld はそのまま）
        for sheet, (site, _, orig, _, _) in RAND_HUD.items():
            if sheet in rr_sprites:
                _put(elf, fo, site, j_word(A('rr_hud%d' % sheet)), orig)    # 遅延スロットの ld はそのまま
    for va, new_w, old_w in PROG_PATCHES:
        _put(elf, fo, va, new_w, old_w)
    print('mod: code %#x (%d bytes), settings %#x, packet %#x (%d qwords, %d text rects)' %
          (base, size, cfg, pkt, pkt_q, nrect))
