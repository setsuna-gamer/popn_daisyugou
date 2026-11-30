"""pop'n music 2 (PS1): the songs, their names and where they go in the merged game.

Includes all 19 songs from pop'n music 1 plus all pop'n music 2 AC/CS songs (46 unique songs).
Song ids are the record index (0..54) of the song table (SLPM_862.94 0x83b30, 36 bytes x 60).
Records 43 (TECHNO'80 H), 44 (CLASSIC H), 45 (AFRICA H), 46 (SEXY GIRLS H), 47 (CLASSIC 2 H),
54 (AVANTGARDE H) are same-BGM HYPER charts.  Records 48..50 are separate-BGM HYPER arrangements
and are not imported.  Records 55..59 are tutorial / dummy entries.
Genre tiles are from POPDATA #606 (blue), #607 (pink), #608 (orange), #609 (red); 64x16 in 4 cols.
"""
import genrefont as GF

STAND_IN = 29

# rec_id: (list name, title, artist, origin, comment, (tim_file, col, row))
_SONGS = {
    0:  ('デジロック', 'ROSE ～恋人よ、薔薇色に染まれ', 'BROKE', 2,
         'デジタルビートとロックギターが激しく交差するデジロック！', (607, 0, 0)),
    1:  ('アイドルガール', 'LOVE FIRE', '長沢ゆりか', 2,
         'キュートで元気いっぱいな王道アイドルポップス！', (606, 0, 0)),
    2:  ('ヘヴィメタル', "I'm on fire", 'AD/DA', 2,
         '唸るギターリフとシャウトが炸裂する本格派ヘヴィメタル！', (608, 0, 0)),
    3:  ('ヴィジュアル', 'White Birds', 'violent age', 2,
         '切ないメロディと疾走感あふれるヴィジュアルロック！', (607, 1, 0)),
    4:  ('ガーリィ', 'Love Is Strong To The Sky', 'SAORI', 2,
         '空へ広がるような透明感あふれるキュートなガーリィポップ！', (608, 1, 0)),
    5:  ('エンカ', 'お江戸花吹雪', '高田香里', 2,
         'こぶしが唸る！ポップン初の本格派演歌ナンバー！', (607, 2, 0)),
    6:  ('アニメヒーローＲ', 'はばたけ、ザ・グレートギャンブラー', 'うた：水木一郎　さくし：RYO', 2,
         '熱血アニキの魂が燃え上がるヒーローソング第2弾！', (608, 2, 0)),
    7:  ('マサラ', 'すてきなタブーラ', 'TABAN KING', 2,
         'スパイシーで陽気なインド風マサラビートで踊ろう！', (606, 1, 0)),
    8:  ('ポップラップ', 'Smile The Night Away', 'Scotty D.', 2,
         '軽快なフロウとポップなトラックが楽しいポップラップ！', (608, 3, 0)),
    9:  ('ユーロクイーン', 'what i want (EURO MIX)', 'T・R・S', 2,
         '初代ディスコクイーンを華麗にユーロビートアレンジ！', (607, 3, 0)),
    10: ('ネオアコ', 'fly higher(than the stars)', 'sugi&reo', 2,
         '星よりも高く！爽やかなアコースティックポップの名曲！', (606, 2, 0)),
    11: ('メロウ', '光の季節', 'ANNA', 2,
         '優しく心に染み渡るしっとりとしたメロウバラード。', (606, 3, 0)),
    12: ('ラウンジ', 'Cherry & Raquel', 'The Ebisu Singers', 'cs',
         'ジャズ風味のスペシャルなモンド＆ラウンジサウンド！', (608, 2, 2)),
    13: ('Ｊ－Ｒ＆Ｂ', 'SAYONARA', 'ANNA', 2,
         '切ない別れを歌い上げるしっとりとしたJ-R&Bナンバー！', (608, 3, 2)),
    14: ('Ｊ－ポップ', 'YOUNG DREAM', 'LITTLE FINGERS', 1,
         '初代ポップンを彩る爽やかな王道J-POP！', (607, 0, 1)),
    15: ('テクノ’８０', 'Water Melon Woman', 'NAKATEK', 2,
         '80年代シンセポップの魅力が詰まったテクノナンバー！', (608, 0, 1)),
    16: ('フュージョン', 'CROSSOVER 12', '319', 'cs',
         '初代家庭用から登場した洗練されたギターフュージョン！', (607, 1, 1)),
    17: ('アフリカ', 'Con te sabi 2119', 'Haya-P & Maru', 1,
         '大地の鼓動を感じるリズミカルなアフリカンビート！', (607, 2, 1)),
    18: ('クラシック', 'Chaos Age', 'J-KANE', 1,
         'クラシックの名曲を高速アレンジした初代ボス曲！', (608, 1, 1)),
    19: ('ポップス', 'I REALLY WANT TO HURT YOU', 'SUGI & REO', 1,
         'すべての始まり！ポップンミュージック初代看板曲！', (606, 0, 1)),
    20: ('ラップ', 'YOUNG DREAM (RAP)', 'LITTLE FINGERS', 1,
         '初代ポップンを彩るファンキーなラップナンバー！', (606, 1, 1)),
    21: ('ラテン', 'El Pais del sol', 'Senorita Rica', 1,
         '太陽の国から届いた情熱のラテンリズム！', (607, 3, 1)),
    22: ('Ｊ－テクノ', 'Quick Master', 'act deft', 1,
         '初代から愛されるスピード感あふれる名作J-テクノ！', (606, 2, 1)),
    23: ('ファンタジー', 'monde des songe', 'Bikke', 1,
         '夢の世界へ誘う幻想的なファンタジーポップス！', (606, 3, 1)),
    24: ('テクノポップ', 'Electronic Fill', 'Windslope', 1,
         'ピコピコ可愛いシンセが弾ける初代テクノポップ！', (608, 2, 1)),
    25: ('ダンス', 'Hi-Tekno', 'Hi-Tekno', 1,
         'クールなビートが響く初代ダンスナンバー！', (607, 0, 2)),
    26: ('レゲエ', "Baby, I'm yours", 'LISA-T', 1,
         'ゆったりとした裏打ちリズムが心地よい本格派レゲエ！', (607, 1, 2)),
    27: ('アニメヒーロー', 'The theme of GAMBLER Z', 'narration: 佐藤正治', 1,
         '熱血ロボットアニメ風の王道ヒーローソング！', (608, 3, 1)),
    28: ('ディスコクイーン', 'what i want', 'THE RICHIE SISTERS', 1,
         '華やかなミラーボールが似合うソウルフルなディスコ！', (607, 2, 2)),
    29: ('スパイ', 'SPICY PIECE', 'ORIGINAL SOUND TRACKS', 1,
         'スリリングでクールなスパイ映画風インストゥルメンタル！', (608, 0, 2)),
    30: ('ディスコキング', "FUNKY TOWN '75", 'JV & THE SEXY MACHINE GUN', 1,
         '70年代の熱気が蘇るファンキーなディスコナンバー！', (608, 1, 2)),
    31: ('ボーナストラック', 'すれちがう二人', 'apresmidi', 1,
         '初代から愛される切なく美しいボーナストラック！', (607, 3, 2)),
    32: ('レイヴ', 'e-motion', 'e.o.s', 1,
         'beatmaniaからやってきたアゲアゲの高速レイヴナンバー！', (607, 0, 3)),
    33: ('セクシーガールズ', '淋しくてLoneliness', 'ワンダーズ', 2,
         'ちょっと背伸びした大人っぽさが魅力のセクシーポップス！', (608, 2, 3)),
    34: ('キャンディポップ', 'Give me your pain', 'Haya-P & Maru', 'cs',
         '甘くてちょっぴり切ないキャンディポップ！', (607, 1, 3)),
    35: ('アーバンポップ', 'Prism Heart', 'Sana', 'cs',
         '都会のきらめきを感じる爽やかなアーバンポップス！', (606, 0, 2)),
    36: ('ニューフォーク', '走れブン！ブン！', 'わがまま7', 'cs',
         'フォークギターの音色が響くやんちゃなボーイズポップ！', (607, 3, 3)),
    37: ('カリブ', '麗しのカーディガン', "Akko's", 'cs',
         '南国の風が吹く陽気なカリビアンサウンド！', (608, 0, 3)),
    38: ('クラシック２', 'R.C.', 'Waldeus von Dovjak', 2,
         'クラシックシリーズ第2弾！華麗な名曲メドレー。', (607, 2, 3)),
    39: ('ニューウェーブ', "Don't Disturb", 'Color Essence', 'cs',
         'クールでスタイリッシュな80年代風ニューウェーブ！', (606, 1, 2)),
    40: ('ファニー', 'PULSE', '319', 'cs',
         'コミカルで跳ねるリズムが楽しいファニーインスト！', (608, 1, 3)),
    41: ('Ｊ－ガラージポップ', 'Miracle Moon', 'Togo Project featuring Sana', 2,
         'お月様が中継局！ポップンを代表する名曲ガラージポップ！', (608, 3, 3)),
    42: ('キュート', '取り返してやる！ ～Again, My Lovely Day～', "Akko's", 2,
         'とびきりキュートでパワフルな女の子ポップ！', (606, 2, 2)),
    51: ('アキバ', 'E.C.M.', 'PAPEHINA meets Haya-P', 3,
         '電脳シティ風のコミカルで楽しいテクノポップ！', (606, 3, 2)),
    52: ('アバンギャルド', "Bee's Eye", 'Waldeus von Dovjak', 3,
         '変拍子が炸裂する前衛的でスリリングなクラシックアレンジ！', (608, 0, 4)),
    53: ('ライブ', 'Theme of staff roll ～special mix～', 'きまぐれポッパーズ', 'cs',
         '家庭用ポップン2のエンディングを飾ったスペシャルメドレー！', (607, 0, 4)),
}

# Same-BGM HYPER records: main_rec -> hyper_rec
HYPER_REC = {15: 43, 18: 44, 17: 45, 33: 46, 38: 47, 52: 54}

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
COMMENT = {i: v[4] for i, v in _SONGS.items()}
TILE = {i: v[5] for i, v in _SONGS.items()}
BAND = {32: 2}                         # RAVE / e-motion (beatmania)
SAME_AS_NEWER = set()
SONGS = sorted(set(_SONGS) - SAME_AS_NEWER)

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {26}                                         # レゲエ / Baby, I'm yours
