"""pop'n music 1 (PS1, SLPM_861.83) song table metadata.

Song table at SLPM_861.83 0x67bd4 (40 bytes x 35 records):
  - 0..13 : AC pop'n music 1 (14 songs, 9-button NORMAL)
  - 16..20: CS pop'n music 1 exclusive / bonus songs (5 songs, 9-button NORMAL)
  - 21..30: 5-button charts for songs 0..9
  - 31..33: HYPER charts for CS songs 17 (TECHNO80), 19 (CLASSIC), 20 (AFRICA)
  (14 = DEMO STAGE, 15 = PRACTICE, 34 = TITLE are non-song entries.)
"""
import genrefont as GF

STAND_IN = 29

# index (into 0x67bd4 table): (genre, title, artist, origin, comment)
_SONGS = {
    0:  ('ポップス',       'I REALLY WANT TO HURT YOU', 'SUGI & REO',         1,    'pop\'n musicの顔とも言える記念すべき1曲目！'),
    1:  ('ラップ',         'YOUNG DREAM',               'LITTLE FINGERS',     1,    'ノリのいいヒップホップ・ラップナンバー！'),
    2:  ('ラテン',         'El Pais del sol',           'Senorita Rica',      1,    '太陽の国から届いた情熱のラテンサウンド！'),
    3:  ('Ｊ－テクノ',     'Quick Master',              'act deft',           1,    'スピード感あふれるスタイリッシュなJ-テクノ！'),
    4:  ('ファンタジー',   'monde des songe',           'Bikke',              1,    '幻想的な世界に誘うファンタジーサウンド。'),
    5:  ('テクノポップ',   'Electronic Fill',           'Windslope',          1,    'キュートでポップなピコピコ系テクノポップ！'),
    6:  ('ダンス',         'Hi-Tekno',                  'Hi-Tekno',           1,    'フロアを揺らす王道ダンスミュージック！'),
    7:  ('レゲエ',         "BABY, I'M YOURS",           'LISA-T',             1,    '心地よい裏打ちリズムの本格レゲエナンバー。'),
    8:  ('アニメヒーロー', 'The theme of GAMBLER Z',    'naruyan',            1,    '熱い魂が燃え上がるロボットアニメ風テーマ曲！'),
    9:  ('ディスコクイーン', 'What I want',             'THE RICHIE SISTERS', 1,    'ゴージャス＆ソウルフルなディスコナンバー！'),
    10: ('スパイ',         'SPICY PIECE',               'ORIGINAL SOUND TRACKS', 1, 'スリリングなスパイ映画風インストゥルメンタル。'),
    11: ('ディスコキング', "FUNKY TOWN '75",            'JV & THE SEXY MACHINE GUN', 1, 'ファンキーに決めろ！70年代風ディスコキング！'),
    12: ('ボーナストラック', 'すれちがう二人',          'apresmidi',          1,    '切なくも温かいメロディのボーナストラック。'),
    13: ('レイヴ',         'e-motion',                  'e.o.s',              1,    'ハイテンションに駆け抜けるレイヴサウンド！'),
    16: ('Ｊ－ポップ',     'Life',                      'Haya-P & Maru',      'cs', '家庭用pop\'n musicオリジナルJ-ポップ！'),
    17: ('テクノ’８０',   'WATER MELON WOMAN',         'NAKATEK',            'cs', '80年代テイストあふれるレトロなテクノポップ！'),
    18: ('フュージョン',   'CROSSOVER 12',              '319',                'cs', 'テクニカルで爽快なフュージョンナンバー！'),
    19: ('クラシック',     'Chaos Age',                 'J-KANE',             'cs', 'クラシック名曲を大胆メドレーアレンジ！'),
    20: ('アフリカ',       'Con te sabi 2119',          'Hamba un Aa',        'cs', '大地を感じるトライバルなアフリカンビート！'),
}

# 5-button record indices in the 0x67bd4 table
FIVE_REC = {
    0: 21, 1: 22, 2: 23, 3: 24, 4: 25, 5: 26, 6: 27, 7: 28, 9: 30,
}

# HYPER record indices in the 0x67bd4 table (CS 1 bonus songs with dedicated H charts)
HYPER_REC = {
    17: 31, 19: 32, 20: 33,
}

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
COMMENT = {i: v[4] for i, v in _SONGS.items()}
BAND = {13: 2}  # e-motion (beatmania)
SONGS = sorted(_SONGS)
