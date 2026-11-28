"""pop'n music 13 カーニバル (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0x1339a0, 0x58-byte records like pop'n 14; 114 songs (#114 is the test dummy,
the random records follow).  Groups follow RemyWiki "CS_pnm_13" (2026-11-22) and the record flags:

  #0-44   pop'n music 13 (arcade new songs)                       -> category 13
  #45-62  pop'n music 12 いろは revivals (KIDS MARCH #77 too)      -> 12
  #63-66  pop'n music 12 いろは CS                                 -> CS
  #67-72  TV & anime (+0x30 0x0004)                                -> TV ANIME (existing kind)
  #73-78  old pop'n songs                                          -> their first version (character tag)
  #79-86  ee'MALL songs                                            -> ee'MALL (existing kind)
  #87-101 new console songs; #97/#98 are TV & anime (+0x30 0x0004) -> CS / TV ANIME
  #102-113 pop'n Request songs                                     -> their first version (character tag)

Origins of the old / request songs are taken from the character's game on RemyWiki (a proxy: the page names
no source game for them).  #73 AKIBA (E.C.M.) is the least certain.
Four ee'MALL songs are already in pop'n 14 with the same comment and charts and are skipped.
"""

# kind of a song in the merged game: version 1..13 / 'cs' (new categories), or 'tv' / 'eemall' (existing kinds)
ORIGIN = {}
for i in range(0, 45):
    ORIGIN[i] = 13
for i in range(45, 63):
    ORIGIN[i] = 12
for i in range(63, 67):
    ORIGIN[i] = 'cs'
for i in range(67, 73):
    ORIGIN[i] = 'tv'
ORIGIN.update({73: 'cs',          # AKIBA E.C.M. (character SHOLLKEE [1-2P]; source game unknown)
               74: 4,             # HORROR 妖怪Zの唄
               75: 5,             # MUSICAL
               76: 5,             # ROCK OPERA
               77: 12,            # KIDS MARCH (pop'n 12 group)
               78: 7})            # CIRCUS フリーパス
for i in range(79, 87):
    ORIGIN[i] = 'eemall'
for i in range(87, 102):
    ORIGIN[i] = 'cs'
ORIGIN.update({97: 'tv', 98: 'tv'})   # 姫トランス, 任侠ロック (TV & anime flag)
ORIGIN.update({102: 8,            # MELO PUNK pure
               103: 7,            # MISTY platonic love
               104: 2,            # VISUAL WHITE BIRDS
               105: 10,           # GRUNGE-DES
               106: 9,            # OI punk 0: first in pop'n 9 (arcade) (user, 2026-11-23)
               107: 6,            # MELO CORE
               108: 'cs',         # Beat Rock 3 (CS11)
               109: 9,            # DARKNESS 2
               110: 'cs',         # IDOL POP (CS5)
               111: 'cs',         # SEISYUN PUNK (CS10)
               112: 'cs',         # INNOCENT 2 (CS8)
               113: 'cs'})        # THERAPIE (CS7)

SKIP = {81: "メロディクコア = pop'n 14 #71", 82: "ボサノバ = pop'n 14 #69",
        83: "スウィングワルツ = pop'n 14 #85", 86: "メロパンク２ = pop'n 14 #55"}

SONGS = [i for i in range(114) if i not in SKIP]
assert set(ORIGIN) == set(range(114))


def flags30(origin):
    """pop'n 14 record +0x30 for a song of this kind: 0x08 ee'MALL band / folder, 0x04 TV & anime folder."""
    return {'eemall': 0x08, 'tv': 0x04}.get(origin, 0)
