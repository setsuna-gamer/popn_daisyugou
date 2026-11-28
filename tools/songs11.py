"""pop'n music 11 (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0xd4220, 0x58-byte records (chart number at +0x48, levels at +0x50, see
proto_stage2.SOURCES); 113 songs (#113-115 STUDY mode, #116 test dummy).  No SDP.DAT: previews are cut from
the BGM.  Character records are 0x98 bytes (no text words 38..43).  Groups follow RemyWiki "CS_pnm_11"
(2026-11-22); first appearances of the old songs from their RemyWiki song pages:

  #0-33   pop'n music 11 (arcade)                          -> 11
  #34-63  old songs                                        -> first version (CS for console songs)
          (#47-59: their URA charts, new in 11)                    -> 11
  #64-77  pop'n music 10 (arcade)                          -> 10
  #78-81  pop'n music 10 CS                                -> CS
  #82-93  TV & anime                                       -> TV ANIME
  #94-97  ee'MALL 2nd avenue                               -> ee'MALL
  #98-112 new console songs                                -> CS

Songs already in pop'n 14 / 13 / 12 are left out by proto_stage3 (newer version wins).
"""

ORIGIN = {}
for i in range(0, 34):
    ORIGIN[i] = 11
OLD = {34: 5,          # J-TEKNO 2 power plant
       35: 5,          # PERCUSSIVE 西新宿清掃曲
       36: 3,          # SOUND TRACK 宇宙船Q-Mex
       37: 9,          # HIP ROCK 2 男々道
       38: 6,          # K-EURO 작은행복
       39: 7,          # BALI TRANCE Denpasar
       40: 'cs',       # SCAT cat's Scat (pop'n stage ex; pop'n 6 CS)
       41: 8,          # TWEE POP 777★★★
       42: 'cs',       # PURE セイシュンing (pop'n 5 CS)
       43: 'cs',       # STUDY Love Parade (pop'n 7 CS)
       44: 'cs',       # NEAT Happy Birthday!! (pop'n 8 CS)
       45: 'cs',       # DRAMATIC 物語達 (pop'n 6 CS)
       46: 'cs'}       # INFINITY kaleidoscope (pop'n 9 CS)
ORIGIN.update(OLD)
URA = {47: 34, 48: 35, 49: 36, 50: 37, 51: 38, 52: 39, 53: 40, 54: 41, 55: 42, 56: 43, 57: 44, 58: 45, 59: 46}
for u in URA:                  # URA charts (new in pop'n 11) go to the 11 category
    ORIGIN[u] = 11
ORIGIN.update({60: 1,      # FANTASY monde des songe
               61: 5,      # HEAVY ROCK INNOVATION
               62: 1,      # RAP YOUNG DREAM
               63: 8})     # HYPER J-POP STARS★★★
for i in range(64, 78):
    ORIGIN[i] = 10
for i in range(78, 82):
    ORIGIN[i] = 'cs'
for i in range(82, 94):
    ORIGIN[i] = 'tv'
for i in range(94, 98):
    ORIGIN[i] = 'eemall'
for i in range(98, 113):
    ORIGIN[i] = 'cs'

BAND = {40: 3, 53: 3,      # cat's Scat (pop'n stage)
        96: 9,             # HOUSE feeling of love (beatmania III)
        97: 4}             # BOSSA LOUNGE LA BRISE D'ETE (MAMBO A GO GO)

# Visual list text when pop'n 11's ELF string is a katakana reading / typo (kept in ELF for Name sort)
GENRE_DISPLAY = {
    0: '未来派',
    6: '大江戸カヨウ',
    9: 'ホンコンユーロ',
    13: "80'sヴェルク",
    26: 'ねぶた',
    31: '大河 REMIX',
    37: 'ヒップロック2',
    82: 'バビル2世',
    83: 'セーラームーン',
    84: '一休さん',
    88: 'めぞん',
    92: '高校サッカー',
    95: 'ボッサGOGO',
    111: 'アメリカ民謡アレンジ',
}

SONGS = list(range(113))
assert set(ORIGIN) == set(SONGS)
