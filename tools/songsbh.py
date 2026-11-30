"""pop'n music BEST HITS! (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0x82be0, 0x1c-byte records x 54 (genre string, ..., +0x14 group: 0-5 = pop'n 1-6,
6 = new in BEST HITS!, 7 = TV / anime, 8 = REMIX / LONG versions).  No title text: TITLE was transcribed
from the banners (IMAGE.DAT entry 3, which with the artist sheet 2 is in English genre order: IMG).
Songs already in pop'n 7-14 are left out by proto_stage3.
"""
STAND_IN = 29

TITLE = {0: 'I REALLY WANT TO HURT YOU', 1: 'I REALLY WANT TO HURT YOU ～僕らは完璧さ～', 2: 'YOUNG DREAM',
         3: "FUNKY TOWN '75", 4: 'LOVE FIRE', 5: '(fly higher than) the stars',
         6: 'fly higher (than the stars) 2 STEP mix', 7: 'ROSE ～恋人よ、薔薇色に染まれ～', 8: 'WHITE BIRDS',
         9: 'GIVE ME YOUR PAIN', 10: 'Miracle Moon（お月さまが中継局）',
         11: 'Miracle Moon ～L.E.D.LIGHT STYLE MIX～', 12: '激しくてLoneliness', 13: '和你一起走',
         14: 'penguin', 15: '透明なマニキュア', 16: '透明なマニキュア moonlit mix', 17: 'Over The Rainbow',
         18: 'Cry Out', 19: 'Cry Out (Superior Mix)', 20: 'birds', 21: '君を壊したい', 22: 'ostin-art',
         23: '妖怪Ｚの唄', 24: 'ヤバイオンナ', 25: 'Concertare', 26: '西新宿清掃曲', 27: 'power plant',
         28: 'Pink Rose', 29: 'Shock of Love', 30: 'une fille dans la pluie',
         31: 'une fille dans la pluie（日本語版）', 32: 'それから', 33: 'Homesick Pt.2&3',
         34: 'Homesick Pt.2&3', 35: '魔法の扉（スペース☆マコのテーマ）', 36: 'SLOW DOWN', 37: '大見解',
         38: 'Foundation of our love', 39: 'Usual Days', 40: 'H@ppy Choice', 41: '走り出せ君へ、Hurry up!',
         42: 'lasting', 43: '悲しいね', 44: '笑点テーマ', 45: "ルパン三世のテーマ'78", 46: 'キャンディ・キャンディ',
         47: 'ヤッターマンの歌', 48: 'よあけのみち', 49: 'Life', 50: '取り返してやる！～Again,My Lovely Day～',
         51: 'Water Melon Woman', 52: 'GALAXY FOREST 11.6&12', 53: 'Invisible Lover'}

IMG = [35, 36, 39, 8, 19, 28, 29, 7, 50, 3, 20, 21, 41, 24, 9, 31, 32, 14, 51, 52, 0, 37, 15, 18, 25, 4, 34, 23,
       16, 30, 12, 13, 43, 44, 45, 1, 38, 17, 49, 47, 27, 6, 46, 33, 42, 26, 2, 53, 11, 22, 5, 48, 40, 10]

GROUP_ORIGIN = {0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 'cs', 7: 'tv', 8: 'cs'}
ORIGIN_OVERRIDE = {39: 'cs'}          # SYMPATHY Usual Days: a pop'n 6 CS song (user, 2026-11-23)
BAND = {10: 2, 11: 2,                  # Miracle Moon (beatmania)
        28: 6}                         # Pink Rose (KEYBOARDMANIA)
SONGS = list(range(54))
assert len(IMG) == 54 and sorted(IMG) == SONGS

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {30}                                         # フレンチポップ / une fille dans la pluie
