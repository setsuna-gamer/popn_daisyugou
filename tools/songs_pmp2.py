"""pop'n music portable 2 (PSP, ULJM-05959.ISO + DLC POPDL000..019): song selection and category mappings.

Base ISO (System.pak[8], sid 1..86; #62 is a dummy '削除' entry):
  - 23 songs already exist in PS2 pop'n music 2..14 -> skipped as standalone songs.
    * Among these 23, 4 songs carry newly added charts (EX or H/EX) merged into the existing songs
      via EXTRA_CHARTS (using per-slot SD bank+BGM so existing PS2 N/H audio stays untouched):
        # 1 ポップス         (I REALLY WANT TO HURT YOU)  -> +EX
        #29 ワールドツアー   (Miracle 4)                  -> +EX
        #74 アニメヒロイン   (魔法の扉)                   -> +EX (native pop'n 14 #93)
        #86 デジロック       (ROSE)                       -> +H / +EX (new vocal audio)
  - 62 new base songs:
      * 54 AC pop'n music 16 PARTY♪ songs               -> category '16'
      *  2 AC pop'n music 17 THE MOVIE preview songs     -> category '17' (#17, #49)
      *  1 AC pop'n music 18 せんごく列伝 preview song    -> category '18' (#50)
      *  1 AC pop'n music 19 TUNE STREET preview song    -> category '19' (#60)
      *  4 pop'n music portable 2 original songs         -> category 'cs' (#39, #51, #79, #83)

DLC (path/to/psp/GAME/ULJM05959/POPDL000..019, sid 87..106):
  - 14 songs already exist in PS2 pop'n music 6..14 (POPDL001..014, sid 88..101) -> skipped.
  - 6 new DLC songs (POPDL000, POPDL015..019 -> sid 87, 102..106):
      * #102, #103 (POPDL015, 016): AC 16 PARTY♪         -> category '16'
      * #104       (POPDL017):      AC 18 せんごく列伝    -> category '18'
      * # 87, #105 (POPDL000, 018): AC 19 TUNE STREET    -> category '19'
      * #106       (POPDL019):      AC 20 fantasia       -> category '20'
"""

# Only #62 is a dummy '削除' entry; all other 85 base ISO songs are eligible and deduplicated
# dynamically against higher-priority (PS2) games loaded earlier in proto_stage3.py.
DUMMY_BASE = {62}

BASE_SONGS = [k for k in range(1, 87) if k not in DUMMY_BASE]
assert len(BASE_SONGS) == 85

# DLC package indices (POPDLxxx) that are new (not already in PS2 pop'n 2..14)
# sid = 87 + dlc_idx
DLC_NEW = {
    87:  0,   # POPDL000: メタリックサーガ / OVER THE LIMIT! (AC19)
    102: 15,  # POPDL015: ビート4ディービー / 無限軌道ゲームミックス (AC16)
    103: 16,  # POPDL016: ヒップロックREMIX / 大見解の新見解 (AC16)
    104: 17,  # POPDL017: トランスユーロREMIX / Foundation of You (DJ Command mix) (AC18)
    105: 18,  # POPDL018: ハイパードラマティック / 薔薇は永遠に美しく (AC19)
    106: 19,  # POPDL019: Ａ．Ｉ．ダークネス / DOES NOT COMPUTE (AC20)
    115: 28,  # POPDL028: ＮＵスタイルロカビリー / Electronic or Treat! (AC18)
    119: 32,  # POPDL032: おしゃまスウィング / なまいきプリンセス (AC19)
    120: 33,  # POPDL033: フォークロック / 面影橋 (AC19)
    121: 34,  # POPDL034: エモクトロ / 少年リップルズ (AC19)
    126: 39,  # POPDL039: フォークトロニカ / リンゴロジック (AC17)
    136: 49,  # POPDL049: 胸キュン☆マレット / キセキはじまり☆ (AC19)
    145: 58,  # POPDL058: メタルフロウ / CURUS-M(ditty) (AC17)
    146: 59,  # POPDL059: ネバーデッド / Pharaoh★Love (PMP2 CS)
}

# Base ISO revivals already present in PS2 pop'n 2..14 whose PMP2 N/H note counts differ slightly
# (so automatic note-count dedup misses them). #1 and #86 still merge their extra H/EX via EXTRA_CHARTS.
SAME_AS_PS2 = {
    1,   # ポップス (I REALLY WANT TO HURT YOU) -> BEST HITS! (EX merged via EXTRA_CHARTS)
    75,  # ハイパーロッケンローレ (エイプリルフールの唄) -> pop'n 13
    86,  # デジロック (ROSE) -> BEST HITS! (H/EX merged via EXTRA_CHARTS)
}

SONGS = [k for k in BASE_SONGS if k not in SAME_AS_PS2] + sorted(DLC_NEW)
assert len(SONGS) == 96

# Category origin per sid: 16..20 or 'cs' (fallback 'cs' for older revivals if PMP2 is built standalone)
ORIGIN = {k: 16 for k in BASE_SONGS}
for k in (1, 2, 3, 22, 27, 28, 29, 36, 37, 38, 41, 42, 45, 55, 63, 65, 70, 74, 75, 76, 77, 82, 86):
    ORIGIN[k] = 'cs'
ORIGIN[37] = 3    # ケルト / 水中家族のテーマ（pop'n 3 の曲。ポエットも 3 の衣装）
ORIGIN[17] = 17   # カプセルプリンセス / ふしぎなくすり
ORIGIN[49] = 17   # 忍者メタル / 背水之陣
ORIGIN[50] = 18   # フォレストスノウ２ / 白夜幻燈
ORIGIN[60] = 19   # ハイスピード幻想チューン / SHION
for k in (39, 51, 79, 83):
    ORIGIN[k] = 'cs'
ORIGIN[87] = 19
ORIGIN[102] = 16
ORIGIN[103] = 16
ORIGIN[104] = 18
ORIGIN[105] = 19
ORIGIN[106] = 20
ORIGIN[115] = 18  # ＮＵスタイルロカビリー / Electronic or Treat!
ORIGIN[119] = 19  # おしゃまスウィング / なまいきプリンセス
ORIGIN[120] = 19  # フォークロック / 面影橋
ORIGIN[121] = 19  # エモクトロ / 少年リップルズ
ORIGIN[126] = 17  # フォークトロニカ / リンゴロジック
ORIGIN[136] = 19  # 胸キュン☆マレット / キセキはじまり☆
ORIGIN[145] = 17  # メタルフロウ / CURUS-M(ditty)
ORIGIN[146] = 'cs'  # ネバーデッド / Pharaoh★Love (PMP2 original)
assert set(ORIGIN) >= set(SONGS)

# BEMANI crossover bands (1=DDR, 5=GF/dm, 7=IIDX): appear in both BEMANI and origin category
BAND = {
    44: 7,  # マキナ / SigSig (IIDX)
    47: 1,  # ハイパージャパネスク２ / 華爛漫 -Flowers- (DDR)
    48: 5,  # 和風プログレッシブ / たまゆら (GF/dm)
    54: 7,  # エピックポエトリー / Blind Justice (IIDX)
    61: 7,  # プログレッシブ / V (IIDX)
}

# Stand-in character / background from pop'n 9 (same as pop'n 2..8 / portable)
STAND_IN = 29

# Existing songs that receive extra charts (and per-slot PMP2 bank+BGM) from PMP2 base ISO:
#   sid -> (target_genre_fullwidth_str, list_of_(slot_idx, diff_name))
#   slot_idx: 1 = 9H, 3 = 9EX
EXTRA_CHARTS = {
    1:  ('ポップス',       [(3, 'EX')]),
    29: ('ワールドツアー', [(3, 'EX')]),
    74: ('アニメヒロイン', [(3, 'EX')]),
    86: ('デジロック',     [(1, 'H'), (3, 'EX')]),
}

# Charts where PSP is the original source (PMP2 debut) or has 0 note-count change and AC JSON has a
# minor timestamp discrepancy: keep the exact PSP chart untouched if note count already matches.
KEEP_PSP_CHARTS = {
    (83, 'EX'),  # リナシタ / uƏn (PMP2 original, 1500 == 1500)
    (9,  'N'),   # ボールヅアウトロック / プリンシプル (790 == 790)
    (66, 'N'),   # スパイREMIX / SPICY PIECE (Ryu☆Remix) (446 == 446)
}
