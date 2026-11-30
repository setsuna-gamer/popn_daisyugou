"""pop'n music 8 (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0xc6d30, 0x38-byte records (see popn8.py); 104 songs.  Groups follow RemyWiki
"CS_pnm_8" and the songs' own pages (2026-11-23).  REMIX / LONG versions made for a version count as that
version; console songs go to CS, other BEMANI games' songs to their first pop'n version (+ BEMANI category).
Characters / backgrounds are borrowed from pop'n 9 song STAND_IN until pop'n 8's own format is decoded.
Songs already in pop'n 9-14 are left out by proto_stage3 (newer version wins; for 8, the same genre name too).

  #1-11   pop'n music 7 (arcade; incl. its REMIX / LONG versions)  -> 7
  #12-40  pop'n music 8 (arcade)                                    -> 8
  #41-45  LIVE versions (AC8)                                       -> 8
  #46-60  Sugoroku unlocks: AC8 (other BEMANI games' songs)         -> 8
  #61-67  Sugoroku unlocks: pop'n 6 CS                                   -> CS
  #68-73  TV & anime                                                -> TV ANIME
  #74-78  title / expert unlocks: first version
  #79-84  pop'n music 7 CS, #85-103 new console songs              -> CS
"""

STAND_IN = 29                          # pop'n 9: HI-TEN K-MIX (MZD) -> its characters and background

ORIGIN = {}
for i in range(1, 12):
    ORIGIN[i] = 7
for i in range(12, 41):
    ORIGIN[i] = 8
for i in range(41, 61):                # LIVE・すごろく（他機種の曲など）: AC8 が pop'n での初出
    ORIGIN[i] = 8
for i in range(61, 68):                # pop'n 6 CS の曲（ポップンステージの 64〜67 は CS6 と AC8 の両方にあるが CS だけ: ユーザー指定。REPORT 4.57）
    ORIGIN[i] = 'cs'
for i in range(68, 74):
    ORIGIN[i] = 'tv'
for i in range(74, 104):
    ORIGIN[i] = 'cs'
ORIGIN.update({0: 6,                   # MOODY Midnight Yoghurt (pop'n 6)
               18: 5,                  # HEAVY ROCK INNOVATION (pop'n 5)
               19: 'cs',               # POWER FOLK 4 SLOW DOWN (pop'n 5 CS)
               22: 6,                  # HIP ROCK 大見解 (pop'n 6)
               74: 'tv',               # TRAUMA PUNK (TV ANIME)
               75: 5,                  # NEO GS Shock of Love
               76: 6,                  # NEW ROMANTIC Spell on me
               77: 5,                  # MONDO POP BICYCLE
               78: 2})                 # LOUNGE Cherry&Raquel

BAND = {10: 2,                         # Miracle Moon (beatmania APPEND 5thMIX)
        46: 4, 48: 4, 49: 4, 50: 4, 51: 4,   # MAMBO A GO GO (the banners' comments name the source game)
        52: 1,                         # Candy (DanceDanceRevolution)
        59: 2,                         # 321 STARS (beatmania)
        53: 6, 54: 6, 55: 6,           # KEYBOARDMANIA
        56: 8,                         # MOBO MOGA (Dance Maniax)
        60: 7,                         # Linus (beatmania IIDX 6th style)
        64: 3, 66: 3, 67: 3,           # pop'n stage
        57: 5, 58: 5}                  # Cassandra, JET WORLD (GuitarFreaks)

SONGS = list(range(104))
assert set(ORIGIN) == set(SONGS)

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {50, 52, 59, 65}                             # Wall Street down-sizer, Candy, 321 STARS, A LOVE WE NEVER KNEW
