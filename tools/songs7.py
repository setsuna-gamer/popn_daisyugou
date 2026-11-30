"""pop'n music 7 (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0xaf2c8, 0x24-byte records (see popn7.py); 100 entries (97-99 are no songs).
pop'n 7 has no genre / title text: GENRE (list names, katakana) and TITLE were transcribed from the song
banners and checked against RemyWiki "CS_pnm_7" and the songs' own pages (2026-11-23; first appearances).
Only the songs whose charts are not in pop'n 8-14 are listed (the others come from the newer games).
Characters / backgrounds are borrowed from a pop'n 9 song (STAND_IN) until pop'n 7's format is decoded.
"""
import genrefont as GF

STAND_IN = 29

_LIST = {   # index: (list name, title, origin)
    0: ('マーチング', 'マシュマロ・マーチ', 6),
    1: ('ブルース', '悪の野望はブルース', 6),
    2: ('ガールズポップ', 'Picnic', 6),
    3: ('キテレツ', 'すいみん不足', 'tv'),
    4: ('ＫＧ', 'Sweaty Guys', 'cs'),                 # pop'n 5 CS
    5: ('ハードロック', 'SA-DA-ME', 7),
    7: ('クラブジャズ', 'Betty Boo', 7),
    8: ('チアガール', 'GET THE CHANCE！', 7),
    12: ('プレシャス', 'スウィーツ', 7),
    13: ('ダークネス', '電気人形', 7),
    14: ('クレイジーテクノ', 'CHICKEN CHASER', 7),
    15: ('レトロフューチャー', 'Passacaglia', 7),
    16: ('ポップフュージョン', 'Tropical Pallete', 7),
    17: ('ラウンジポップ', 'Dimanche', 7),
    22: ('ディスコハウス', 'ディスコξタイフーン', 7),
    23: ('Ｊ－オルタナ', '簡単な事だけど大切なもの', 7),
    24: ('サーフロック', '純愛サレンダー', 7),
    27: ('サニー', 'HAPPY MUSIC', 7),
    34: ('アンセム', 'GLORIA', 7),
    35: ('バロック', 'EXCALIBUR', 7),
    36: ('ラジオ', 'BITTER SWEET SAMBA', 'tv'),     # licensed (All Night Nippon theme)
    37: ('ヤマト', '宇宙戦艦ヤマト', 'tv'),
    38: ('バラ', '薔薇は美しく散る', 'tv'),
    39: ('ウルセイ', 'ラムのラブソング', 'tv'),
    40: ('キテレツ２', 'はじめてのチュウ', 'tv'),
    41: ('カントン', '和你一起走', 3),             # 「你」は Shift-JIS にない: 文字列は「和称一起走」、画像は正しい表記
    43: ('リバプール', 'Love me Love me Love me', 'cs'),  # pop'n 4 APPEND DISC
    45: ('キューバングルーヴ', 'サナ・モレッテ・ネ・エンテ', 'cs'),  # beatmania GOTTAMIX2
    47: ('グループサウンズ', '太陽がみつめてる', 'cs'),
    48: ('クラシック', 'Chaos Age', 'cs'),
    49: ('クラシック２', 'R.C.', 'cs'),
    50: ('クラシック３', 'Dynamics', 'cs'),
    51: ('クラシック４', 'Concertare', 'cs'),
    52: ('クラシック５', 'Step in Space', 'cs'),
    53: ('テクノ’８０', 'Water Melon Woman', 'cs'),
    54: ('ファニー', 'PULSE', 'cs'),
    55: ('ドリーミー', 'penguin', 'cs'),
    56: ('ニュース', 'Landmark', 'cs'),
    57: ('ピンクローズ', 'Pink Rose', 'cs'),          # KEYBOARDMANIA 3rdMIX
    60: ('アンビエント', 'birds', 4),
    61: ('フューチャー', 'ostin-art', 4),
    62: ('スピリチュアル', 'lasting', 'cs'),
    67: ('オイパンク', '悲しいね', 'cs'),
    69: ('８０’ｓポップ', 'Girl from the Portrait', 'cs'),   # 69-76: pop'n stage
    70: ('Ｊ－ダンス', "Let's me Let's go", 'cs'),
    71: ('フォーキー', 'White day dream', 'cs'),
    72: ('ファンク', "Let's go dancing", 'cs'),
    73: ('カンフー', 'The Claw & The Dragon', 'cs'),
    75: ('スパニッシュ', 'Que vas a hacer?', 'cs'),
    76: ('スカコア', 'Go no stopping', 'cs'),
    79: ('イノセント', 'きまぐれな風向き', 'cs'),       # 79-96: pop'n 7 CS
    80: ('オータム', '赤い蝶', 'cs'),
    83: ('ハモロック', '愛が有効', 'cs'),
    86: ('シンパシー２', 'Distance', 'cs'),
    88: ('メランコリー', 'Twilight Gloom', 'cs'),
    89: ('ロンド', '纏舞曲～Hysteric Rondo～', 'cs'),
    91: ('シャッフル', 'エピキュリアンへの少数意見', 'cs'),
    94: ('モダン’８０', '翔べない天使', 'cs'),
    95: ('インダストリアル', 'Inflation!', 'cs'),
    96: ('スムース', 'ATTITUDE', 'cs'),
}

GENRE = {i: GF.full(v[0]) for i, v in _LIST.items()}
TITLE = {i: v[1] for i, v in _LIST.items()}
ORIGIN = {i: v[2] for i, v in _LIST.items()}
BAND = {45: 2,                         # beatmania
        57: 6,                         # KEYBOARDMANIA
        69: 3, 70: 3, 71: 3, 72: 3, 73: 3, 75: 3, 76: 3}   # pop'n stage
SONGS = sorted(_LIST)

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {17, 89}                                     # ラウンジポップ / Dimanche、ロンド / 纏舞曲
