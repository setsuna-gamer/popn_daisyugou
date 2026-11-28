"""pop'n music 12 いろは (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0xf6d30, 0x58-byte records like pop'n 14; 102 songs (#102-104 STUDY, #105 test
dummy).  Groups follow RemyWiki "CS_pnm_12" (2026-11-22); first appearances of the EXPERT / request / unlock
songs from their RemyWiki song pages ("First Music Game Appearance"):

  #0-44   pop'n music 12 いろは (arcade; incl. the 秘伝忍法帖 season songs) -> 12
  #45-54  pop'n music 11                                              -> 11
  #55-58  pop'n music 11 CS                                           -> CS
  #59-64  TV & anime                                                  -> TV ANIME
  #65-68  EXPERT course songs                                         -> first version
  #69-72  ee'MALL 2nd avenue songs                                    -> ee'MALL (+ crossover band)
  #73-87  new console songs                                           -> CS
  #88-101 unlock / pop'n Request songs                                -> first version (CS for consoles)

Songs that pop'n 14 or the imported pop'n 13 already has (same genre name and the same NORMAL / HYPER note
counts) are left out by proto_stage3 (newer version wins).
pop'n 12 records keep +0x34 = 0, so the crossover band (BEMANI category) of the BEMANI songs is set here:
1 DDR, 5 GF/dm, 7 IIDX.
"""

ORIGIN = {}
for i in range(0, 45):
    ORIGIN[i] = 12
for i in range(45, 55):
    ORIGIN[i] = 11
for i in range(55, 59):
    ORIGIN[i] = 'cs'
for i in range(59, 65):
    ORIGIN[i] = 'tv'
ORIGIN.update({65: 5,             # PARAPARA ウルトラハイヒール
               66: 'cs',          # J-POP Life (pop'n music CS)
               67: 6,             # ONDO ポップン音頭
               68: 2})            # ENKA お江戸花吹雪
for i in range(69, 73):
    ORIGIN[i] = 'eemall'
for i in range(73, 88):
    ORIGIN[i] = 'cs'
ORIGIN.update({88: 6,             # HIP ROCK 大見解
               89: 1,             # J-TEKNO Quick Master
               90: 6,             # TRANCE Foundation of our love
               91: 9,             # HIPUNK cobalt
               92: 8,             # EURO BEAT ♥Love²シュガ→♥
               93: 7,             # SOFT ROCK LONG Homesick Pt.2&3
               94: 10,            # ZEN-JAZZ 明鏡止水
               95: 7,             # SHOWA KAYOU 林檎と蜂蜜
               96: 5,             # ENKA REMIX お江戸花吹雪 TEYAN-day MIX
               97: 8,             # FRESH チェイス!チェイス!チェイス!
               98: 'cs',          # CONTEMPORARY NATION BEYOND THE EARTH (pop'n 10 CS)
               99: 'cs',          # PUNKISH GIRL Knock Out Regrets (DDR STR!KE)
               100: 'cs',         # HARD COUNTRY JET WORLD (GuitarFreaks 2ndMIX)
               101: 'cs'})        # SKA Cassandra (GuitarFreaks 5thMIX)

BAND = {69: 7,                    # INSTRUMENTAL airflow (beatmania IIDX 8th style)
        70: 5,                    # Sweet pop Sweet Illusion (GuitarFreaks 8thMIX)
        71: 5,                    # ションボリ 純勉夏 (GuitarFreaks 10thMIX)
        99: 1,                    # Knock Out Regrets (DDR)
        100: 5,                   # JET WORLD (GuitarFreaks)
        101: 5}                   # Cassandra (GuitarFreaks / drummania)

SONGS = list(range(102))
assert set(ORIGIN) == set(SONGS)
