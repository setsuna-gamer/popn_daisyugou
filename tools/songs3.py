"""pop'n music 3 APPEND DISC (PS1): the songs, their names and where they go in the merged game.

Song ids are the record index (0..49) of the song table (APPENDXA.HED 0x81bd0, 36 bytes x 55).
Records 42 (song 22), 46 (song 27), 49 (song 20) are same-BGM HYPER charts of SEXY GIRLS, AVANTGARDE,
PRELUDE.  Records 45 (J-GARAGE POP H), 47 (CUTE H), 48 (CLASSIC 3 H) have separate BGM arrangements
and are not imported (one BGM per song in pop'n 14).  Records 50..54 are tutorial / dummy entries.
Genre tiles are from POPDATA #436 entries 10..13 (blue, pink, orange, red; 64x16 tiles in 4 columns).
"""
import genrefont as GF

STAND_IN = 29

# rec_id: (list name, title, artist, origin, comment, (sheet_ent, col, row))
# sheet_ent: 10=blue, 11=pink, 12=orange, 13=red
_SONGS = {
    0:  ('ラブリー', '８月のサヨナラ', 'apresmidi', 3,
         '夏の終わりの切ない恋心を歌ったラブリーなポップス。', (12, 0, 3)),
    1:  ('Ｇポップ', 'Take me to...', 'Sana', 3,
         '爽やかなギターとSanaの歌声が心地よいギターポップ！', (10, 1, 0)),
    2:  ('サウンドトラック', '宇宙船Q-Mex', 'Q-Mex', 3,
         '壮大な宇宙の旅を描いたドラマチックなサウンドトラック！', (12, 1, 0)),
    3:  ('モンド', "Little Robin's Drawer", 'Uncle Motchee', 3,
         '不思議でお洒落な音色が楽しいモンドミュージック！', (11, 3, 0)),
    4:  ('マジカルガール', '恋のシャレード', 'パーキッツ', 3,
         '魔法少女みたいにキュートで元気なパーキッツの代表曲！', (10, 3, 0)),
    5:  ('ニューカマー', 'un-Balance', '佐藤千晶', 3,
         '切なくも力強い歌声が胸に響くポップロックナンバー！', (12, 3, 0)),
    6:  ('ハートフル', 'peppermint', 'ASAI PROJECT', 3,
         'ペパーミントのように爽やかで心温まるハートフルポップス！', (11, 1, 0)),
    7:  ('パワーフォーク', 'なんか変だ！', '新堂敦士', 3,
         '熱い魂が炸裂するパワーフォークシリーズの原点！', (12, 0, 0)),
    8:  ('Ｊ－Ｒ＆Ｂ２', '愛を探そう', 'Ma-You', 3,
         'しっとりとした大人のグルーヴが心地よいJ-R&B第2弾！', (12, 0, 1)),
    9:  ('ケルト', '水中家族のテーマ', 'パーキッツ', 3,
         'アイルランドの風を感じる優しいケルトサウンド！', (11, 0, 0)),
    10: ('カントン', '和称一起走', 'Cathy Lau', 3,
         '広東語の明るい歌声が楽しいアジアンポップス！', (10, 0, 0)),
    11: ('ジャングル', 'LA LA LA', 'Edison', 3,
         '高速ブレイクビーツが駆け抜ける本格派ジャングル！', (12, 1, 3)),
    12: ('ダンスポップ', 'Till the end of time', 'Jullianne & Edison', 3,
         '90年代ダンスフロアを思わせるキャッチーなダンスポップ！', (12, 2, 0)),
    13: ('ジャジー', 'Get on that train', 'Q-Mex', 'cs',
         '軽快なスウィングビートに乗って列車で出かけよう！', (11, 2, 0)),
    14: ('グルーヴロック', '赤いリンゴ', 'Lollipop Tonic featuring K', 3,
         'うねるベースとグルーヴィーなギターがかっこいいロックナンバー！', (11, 1, 2)),
    15: ('ドリーミー', 'penguin', 'NAKATEK', 'cs',
         '夢の中を漂うような可愛らしいエレクトロポップ。', (12, 0, 2)),
    16: ('スーパーポップ', '僕たちの計画', 'スーパースランプ', 'cs',
         '元気いっぱい！突き抜ける明るさのスーパーポップナンバー！', (12, 1, 2)),
    17: ('ロカビリー', 'シャバダ！ de ジルバ！', 'Chako', 'cs',
         'ご機嫌なウッドベースに合わせて踊りたくなるロカビリー！', (10, 2, 1)),
    18: ('ボーイズ', '君を抱きしめたい！', '微熱☆kids', 'cs',
         '爽やかで元気いっぱいな青春ボーイズポップス！', (12, 2, 2)),
    19: ('クラシック３', 'Dynamics', 'Waldeus von Dovjak', 'cs',
         'クラシックシリーズ第3弾！緩急自在の名曲メドレー。', (11, 2, 2)),
    20: ('プレリュード', 'Streams', 'Waldeus von Dovjak', 'cs',
         '荘厳なクラシックメドレーが織りなす珠玉のプレリュード。', (12, 3, 2)),
    21: ('ポジティブ', 'Candy Blue', '浅井裕子', 'cs',
         '前向きな気持ちになれる優しいボーカルの家庭用オリジナル人気曲！', (11, 3, 2)),
    22: ('セクシーガールズ', '淋しくてLoneliness', 'ワンダーズ', 2,
         'ちょっと背伸びした大人っぽさが魅力のセクシーポップス！', (12, 1, 1)),
    23: ('ニューフォーク', '走れブン！ブン！', 'わがまま7', 'cs',
         'フォークギターの音色が響くやんちゃなボーイズポップ！', (11, 3, 1)),
    24: ('Ｊ－ガラージポップ', 'Miracle Moon', 'Togo Project featuring Sana', 2,
         'お月様が中継局！ポップンを代表する名曲ガラージポップ！', (12, 2, 1)),
    25: ('キュート', '取り返してやる！ ～Again, My Lovely Day～', "Akko's", 2,
         'とびきりキュートでパワフルな女の子ポップ！', (10, 0, 1)),
    26: ('アキバ', 'E.C.M.', 'PAPEHINA meets Haya-P', 3,
         '電脳シティ風のコミカルで楽しいテクノポップ！', (10, 1, 1)),
    27: ('アバンギャルド', "Bee's Eye", 'Waldeus von Dovjak', 3,
         '変拍子が炸裂する前衛的でスリリングなクラシックアレンジ！', (12, 3, 1)),
    28: ('ライブ', 'Theme of staff roll ～special mix～', 'きまぐれポッパーズ', 'cs',
         '家庭用ポップン2のエンディングを飾ったスペシャルメドレー！', (11, 0, 2)),
    29: ('ラウンジ', 'Cherry & Raquel', 'The Ebisu Singers', 'cs',
         'ジャズ風味のスペシャルなモンド＆ラウンジサウンド！', (11, 1, 1)),
    30: ('Ｊ－Ｒ＆Ｂ', 'SAYONARA', 'ANNA', 2,
         '切ない別れを歌い上げるしっとりとしたJ-R&Bナンバー！', (11, 2, 1)),
    31: ('アフリカ', 'Con te sabi 2119', 'Haya-P & Maru', 1,
         '大地の鼓動を感じるリズミカルなアフリカンビート！', (13, 0, 0)),
    32: ('クラシック', 'Chaos Age', 'J-KANE', 1,
         'クラシックの名曲を高速アレンジした初代ボス曲！', (13, 1, 0)),
    33: ('Ｊ－ポップ', 'YOUNG DREAM', 'LITTLE FINGERS', 1,
         '初代ポップンを彩る爽やかな王道J-POP！', (13, 2, 0)),
    34: ('ポップス', 'I REALLY WANT TO HURT YOU', 'SUGI & REO', 1,
         'すべての始まり！ポップンミュージック初代看板曲！', (13, 3, 0)),
    35: ('Ｊ－テクノ', 'Quick Master', 'act deft', 1,
         '初代から愛されるスピード感あふれる名作J-テクノ！', (13, 0, 1)),
    36: ('ダンス', 'Hi-Tekno', 'Hi-Tekno', 1,
         'クールなビートが響く初代ダンスナンバー！', (13, 1, 1)),
    37: ('アニメヒーロー', 'The theme of GAMBLER Z', 'narration: 佐藤正治', 1,
         '熱血ロボットアニメ風の王道ヒーローソング！', (13, 2, 1)),
    38: ('スパイ', 'SPICY PIECE', 'ORIGINAL SOUND TRACKS', 1,
         'スリリングでクールなスパイ映画風インストゥルメンタル！', (13, 3, 1)),
    39: ('エンカ', 'お江戸花吹雪', '高田香里', 2,
         'こぶしが唸る！ポップン初の本格派演歌ナンバー！', (13, 0, 2)),
    40: ('ネオアコ', 'fly higher(than the stars)', 'sugi&reo', 2,
         '星よりも高く！爽やかなアコースティックポップの名曲！', (13, 1, 2)),
    41: ('テクノ’８０', 'Water Melon Woman', 'NAKATEK', 2,
         '80年代シンセポップの魅力が詰まったテクノナンバー！', (13, 2, 2)),
    43: ('アーバンポップ', 'Prism Heart', 'Sana', 'cs',
         '都会のきらめきを感じる爽やかなアーバンポップス！', (13, 0, 3)),
    44: ('クラシック２', 'R.C.', 'Waldeus von Dovjak', 2,
         'クラシックシリーズ第2弾！華麗な名曲メドレー。', (13, 1, 3)),
}

# Same-BGM HYPER records: main_rec -> hyper_rec
HYPER_REC = {22: 42, 27: 46, 20: 49}

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
COMMENT = {i: v[4] for i, v in _SONGS.items()}
TILE = {i: v[5] for i, v in _SONGS.items()}
BAND = {}
SAME_AS_NEWER = set()
SONGS = sorted(set(_SONGS) - SAME_AS_NEWER)
