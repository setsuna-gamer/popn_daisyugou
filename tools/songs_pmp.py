"""pop'n music portable (PSP, ULJM-05605.ISO): which songs to import and their asset/category mappings.

pop'n music portable is based on pop'n music 15 ADVENTURE and contains 81 playable songs (DAT.BIN[12] 0..80):
  - 23 songs already exist in PS2 pop'n music 2..14 (indices 0..16, 62..66, 76) -> skipped.
  - 58 new songs:
      * 19..61 (43 songs): AC pop'n music 15 ADVENTURE new songs             -> category '15'
      * 17, 67..69, 80 (5 songs): pop'n music portable original songs        -> category 'cs'
      * 18, 78 (2 songs): AC pop'n music 17 THE MOVIE bonus tracks           -> category 'cs'
      * 70..75, 77, 79 (8 songs): TV / Anime / licensed tracks               -> category 'tv' (TV ANIME)

9-button charts (N / H / EX) modified for PSP are reconstructed back to AC charts using the cached
pop-toriaezu.com data in assets/ac_charts_pmp/ (53 of 58 songs; the remaining 5 TV/licensed songs
#71, #72, #74, #77, #79 have no pop-toriaezu.com entries and use their PSP charts directly).
5-button charts use PSP's 5N charts directly (identical lanes 2..6 to pop'n 14).
"""

# 23 duplicates already present in PS2 pop'n 1..14
SKIP = {
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16,
    62, 63, 64, 65, 66,
    76,  # 残酷な天使のテーゼ (already in pop'n 12/14)
}

SONGS = [k for k in range(81) if k not in SKIP]
assert len(SONGS) == 58

# Category origin: 15 (new '15' category), 'cs', or 'tv' (existing TV ANIME category)
ORIGIN = {}
for k in range(19, 62):
    ORIGIN[k] = 15
for k in (17, 67, 68, 69, 80):
    ORIGIN[k] = 'cs'
for k in (18, 78):
    ORIGIN[k] = 17
for k in (70, 71, 72, 73, 74, 75, 77, 79):
    ORIGIN[k] = 'tv'
assert set(ORIGIN) == set(SONGS)

# BEMANI crossover bands (1..9): all 58 imported tracks debuted in pop'n music
BAND = {}

# Stand-in character / background from pop'n 9 (same as pop'n 2..8)
STAND_IN = 29

# Verified 1-to-1 asset table: DAT[12] index k -> (audio_stem, TRACKPTS_pair_idx, MSC_CARD_R_banner_idx)
# Audio paths inside ULJM-05605.ISO:
#   BGM:     /PSP_GAME/USRDIR/snd/g1/zz_<stem>_bt.at3
#   Preview: /PSP_GAME/USRDIR/snd/p1/<stem>_pre.at3
# Special case: k=59 (ニエンテ / neu) uses 3 distinct BGM+bank stages across N / H / EX (see NEU_STAGES).
ASSETS = {
    17: ('litpray',        90, 21),  # ドリームゲイザー / Little Prayer
    18: ('fantasia',       74, 82),  # ハイパーファンタジア / Fantasia
    19: ('tsubomi',        65, 40),  # ピンキッシュ / つぼみ
    20: ('isekieuro',      42, 41),  # エンシャントユーロ / In The Ruins
    21: ('gtrkendo',       39, 46),  # ケンドーロック / ギターケンドー
    22: ('perc2',          52, 59),  # パーカッシヴ２ / 西麻布水道曲
    23: ('far_east',       36, 38),  # ウォーリアー / THE MAN FROM FAR EAST
    24: ('negaigoto',      47, 39),  # シャイポップ / ネガイゴト
    25: ('senax3',         56, 42),  # アーバンメロウポップ / Psychology
    26: ('nusoul',         51, 43),  # ニューソウル / My Own Swan
    27: ('spefu',          58, 44),  # フューチャーフュージョン / ∞space
    28: ('qmex_adv',       54, 45),  # ヴェネツィアーニ / Canal Grande
    29: ('kago',           43, 47),  # 交響的物語 / 駕篭の鳥
    30: ('nadeshiko',      45, 48),  # 撫子ロック / 凛として咲く花の如く
    31: ('rokubute',        4, 49),  # ガールフッド / ロクブテ (TRK[4] stereo; TRK[5] is mono downmix)
    32: ('syocyo',         59, 50),  # エレキ族 / 純愛ロマンス -- PART 2 --
    33: ('always',          6, 51),  # ボーイズＲ＆Ｂ / Always
    34: ('rururu2',        55, 52),  # オンラインラブポップ / 恋のミラクル☆
    35: ('hashiri',        40, 53),  # コンティネンタル / 走り続けて
    36: ('natsuyasumi',    46, 54),  # 夏休み / なつやすみのぼうけん
    37: ('yoshitakarock',  69, 55),  # 青春ロック / 儚きは我が決意
    38: ('asaki15',        32, 56),  # ウェルフェア / つばめ
    39: ('hiprock4',       41, 57),  # ヒップロック４ / 路男
    40: ('together4ever',  63, 58),  # ガラージハウス / together 4ever
    41: ('tanabe',         61, 60),  # マリンクルーズ / The Seven Ocean
    42: ('touka',          64, 61),  # 超中華流行歌曲 / 桃花恋情
    43: ('x_propose',      66, 64),  # プロポーズ　ＲＥＭＩＸ / ふたりのマニフェスト
    44: ('apormx',         30, 80),  # オラトリオ / Apocalypse～memento mori～
    45: ('x_visual',       67, 65),  # ヴィジュアル　ＲＥＭＩＸ / WHITE BIRDS (Mirage Mix)
    46: ('x_votum',        68, 66),  # アンセムトランス　ＲＥＭＩＸ / Votum stellarum -forest #25 RMX-
    47: ('deck_mouse',     35, 67),  # グラウンドテクノ / QUICK RESULT
    48: ('moguu',          44, 68),  # チテイタンケン / スーパーモグー
    49: ('clione',         33, 69),  # クリオネテクノ / CLIO
    50: ('aqua',           31, 70),  # エレフラッドウェイヴ / Aqua
    51: ('fufa',           38, 71),  # ウインディダンス / FU-FA
    52: ('celtic',         73, 72),  # ケルティックウインド / Caring Dance
    53: ('folklore',       37, 73),  # フォルクローレ / アンデスの太陽
    54: ('souled',         57, 74),  # ラウドミクスチャー＆ラガ / Soul On Fire
    55: ('darkness3',      34, 75),  # ダークネス３ / Quiet
    56: ('tentei',         62, 76),  # 近代絶頂音楽 / 天庭
    57: ('polis',          53, 77),  # ミュートロニカ / Polis
    58: ('zeta',           70, 78),  # ＩＤＭ / ZETA～素数の世界と超越者～
    59: ('neu',            48, 79),  # ニエンテ / neu (stage 1: 5B/9N; stage 2: 9H; stage 3: 9EX)
    60: ('sys_adv',        60, 62),  # アドベンチャー / ポップン大冒険メドレー
    61: ('akuma',           3, 63),  # 悪魔城ドラキュラ / 悪魔城ドラキュラメドレー
    67: ('cat3_hosoe',     85, 18),  # ラブリーキャットポップ / Chat! Chat! Chat!
    68: ('portable',       91, 19),  # ポータブルポップ / Ensamble Forecast 3/28
    69: ('symp4',          79, 20),  # シンパシー４ / Cloudy Skies
    70: ('alipro2',        72, 83),  # 暗黒サイケデリック / 暗黒サイケデリック
    71: ('hokuto',         75, 36),  # 愛をとりもどせ!! / 愛をとりもどせ!!
    72: ('onepiece',       76, 37),  # ウィーアー！ / ウィーアー！
    73: ('aqueri',         80, 81),  # 創聖のアクエリオン / 創聖のアクエリオン
    74: ('karma',          86, 23),  # カルマ / カルマ
    75: ('bluebird',       77, 85),  # ブルーバード / ブルーバード
    77: ('kazefuke',       92, 24),  # 風吹けば恋 / 風吹けば恋
    78: ('twinhero',       87, 84),  # ツインヒーロー / 明日への誓い
    79: ('siduso',         88, 86),  # 嘘 / 嘘
    80: ('greening',       89, 22),  # グリーニング / Greening
}
assert set(ASSETS) == set(SONGS)

# k=59 (ニエンテ / neu): per-difficulty (stem, TRACKPTS pair) for N/5B, H, EX
NEU_STAGES = [
    ('neu',     48),   # 5B / 9N / Battle N
    ('neu_2nd', 49),   # 9H / Battle H
    ('neu_3rd', 50),   # 9EX
]

# Explicit PLAYDATA.BIN slots for songs with multi-stage layouts or stray note-count quirks
PLAY_SLOTS_OVERRIDE = {
    46: {'5N': 518, '9N': 522, '9H': 523, '9EX': 524},  # Votum H has 1 stray note past song end (800 vs 799)
    59: {'5N': 358, '9N': 362, '9H': 371, '9EX': 380},  # neu spans 3 consecutive blocks
    71: {'5N': 567, '9N': 571, '9H': 572, '9EX': 573},  # 愛をとりもどせ!!
}

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {55}                                         # ダークネス３ / Quiet（PMP2 の Runnin' Away とノーツ数が同じ）
