"""pop'n music 9 (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0xd3210, 0xe0-byte records (see popn9.py); 111 records, #110 LESSON (tutorial) is
left out.  Genre text, title and comment are strings in the records.  Groups follow RemyWiki "CS_pnm_9" and the
songs' own pages (2026-11-22).  LONG / REMIX / pop'n versions first made for pop'n 9 count as pop'n 9 songs
(as pop'n 11's URA charts count as 11); APPEND DISC and other console releases are CS.

  #0-41     pop'n music 9 (arcade; incl. its LONG / REMIX versions and the IIDX songs)  -> 9
  #42-51    old CS songs (3 / 4 APPEND DISC, 5-7 CS)                                    -> CS
  #52-58    older arcade songs                                                          -> first version
  #59-60    pop'n music 8                                                               -> 8
  #61-66    pop'n music 8 CS                                                            -> CS
  #67-69    pop'n music 10 preview songs                                                -> 10
  #70-73    ee'MALL                                                                     -> ee'MALL
  #74-98    new console songs (LONG versions incl.)                                     -> CS
  #99-105   TV & anime / TV covers                                                      -> TV ANIME
  #106-109  revivals: first version
"""

ORIGIN = {}
for i in range(0, 42):
    ORIGIN[i] = 9
for i in range(42, 52):
    ORIGIN[i] = 'cs'
ORIGIN.update({52: 3, 53: 4, 54: 4, 55: 5, 56: 5, 57: 5, 58: 5, 59: 8, 60: 8})
for i in range(61, 67):
    ORIGIN[i] = 'cs'
for i in range(67, 70):
    ORIGIN[i] = 10
for i in range(70, 74):
    ORIGIN[i] = 'eemall'
for i in range(74, 99):
    ORIGIN[i] = 'cs'
for i in range(99, 106):
    ORIGIN[i] = 'tv'
ORIGIN.update({106: 2,               # ANIME HERO R はばたけ!
               107: 1,               # ANIME HERO The theme of GAMBLER Z
               108: 1,               # TECHNO POP Electronic or Treat!
               109: 4})              # DISCO GIRLS
ORIGIN[47] = 8                    # HARD COUNTRY JET WORLD (GuitarFreaks 2ndMIX)

BAND = {39: 7, 40: 7, 70: 7,         # SOFT ROCK from IIDX, ROCK GUITAR ABSOLUTE, TRANCE Colors (IIDX)
        47: 5, 72: 5, 73: 5}         # JET WORLD, PUNK そっと。, JET COASTER (GuitarFreaks / drummania)

TITLE = {81: '25時ノ悪戯'}            # the record says ダミー

ORIGIN[110] = 5                        # LESSON (POP-STEP-UP): pop'n 9 added a HYPER chart; the newest version wins
SONGS = list(range(111))
assert set(ORIGIN) == set(SONGS)

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {1}                                          # 俺ポップ / 垂直OK!（11 のパーカッシヴとノーツ数が同じ）
