"""pop'n music 10 (PS2): which songs to import and where they go in the merged game.

Song table: ELF file offset 0xccae0, 0x38-byte records (see popn10.py); 106 records, #103-105 are the STUDY
mode songs (left out).  pop'n 10 has no genre text: the list shows an image (+0x24), so the genre names
below were read from those images.  Groups follow RemyWiki "CS_pnm_10" (2026-11-22); first appearances of
the old / unlock songs from their RemyWiki song pages:

  #0-32, #45        pop'n music 10 (arcade)                  -> 10
  #33-39, #41       pop'n music GB songs                     -> CS
  #46               pop'n music 4                            -> 4
  #40, #47-49, #53  pop'n music 4 APPEND DISC (console)      -> CS
  #42-44, #50-52    old CS songs (5 CS, 2 CS, Best Hits!)    -> CS
  #54-57            pop'n music 9                            -> 9
  #58-64            pop'n music 9 CS                         -> CS
  #65-68            ee'MALL                                  -> ee'MALL
  #69-82            TV & anime                               -> TV ANIME
  #83-96            new console songs                        -> CS
  #97-102           course unlocks: first version (GAMBLER Z pop'n 1, SWEDISH / KYOUGEKI 7,
                    NINJA HERO / PYRAMID 8, TABLA'N BASS 9)

Songs already in pop'n 14 / 13 / 12 / 11 are left out by proto_stage3 (newer version wins).
"""

GENRE = [
    'プラスチックポップ', 'ダークメルヒェン', 'コスミック', 'J-アシッド', 'L.A.メタル', 'トレンディポップ',
    'オルタナティブ', 'テクノガール', 'モンドボッサ', 'ハマスカ', '禅ジャズ', 'スキップ', 'ガバ', 'コアグルーヴ',
    'ヒーリングフュージョン', 'ストレイガール', 'シャンソン', 'カリビアンビーツ', 'カラフルポップ', '島唄',
    'ラブフォーチュン', 'ウィンボ', 'テレフォンショッピング', 'シンフォニックメタル', 'フェアリーテイル',
    'プレシャスアンコール', 'エレジィ', 'サイバーアラビアン', 'DDR', 'ポップン体操', 'ミクスチャー',
    'アンセムトランス', 'カドルコア',
    'ロマネスク', 'ウエスタン', 'ロシア', 'ギャング', 'フォークソング', 'サーフィー', 'ラクガキッズ', 'ヌーディ',
    'ウインターポップ', 'AOR', 'エレクトロ', 'スクリーン', 'グランヂデス', 'ナイトアウト', 'グループサウンズ',
    'リバプール', 'ラテンロック', 'サーキット', 'ファンクロック', 'キャンディポップ', 'モーター5',
    'ハイテン・Kミックス', 'ショウワカヨウREMIX', 'ロックギター', 'ポップスアンコール',
    'シティポップ2', 'ティアーズ', 'エナジーロック', 'ノスタルジック', 'クラシック9', 'ダンディ', 'ナーサリー',
    'ジャパメタ', 'K-クラシックス', 'チカラ', 'ボーイズポップ',
    'むかしばなし', 'ガッチャマン', 'パーマン', 'ハイジ', '仮面ライダー', 'パタパタママ', 'セイントセイヤ',
    'デビルマン', 'キン肉マン', 'マジンガー', 'すきすきソング', 'キューティー', '魔女っ子メグ', 'グーニーズ',
    'トゥインクルダンス', 'セツナガール', 'R&B', 'シンパシー3', 'クリアトーン', 'J-ソウル',
    'コンテンポラリーネイション', 'クラシック10', 'クリスマスプレゼント', 'J-ヒップホップ', 'ネオフォークロック',
    'ビートロック2', 'レトロポップスカ', '青春パンク',
    'アニメヒーロー', 'スウェディッシュ', 'キョウゲキ', 'ニンジャ卍ヒーロー', 'ピラミッド', 'タブランベース',
]

ORIGIN = {}
for i in list(range(0, 33)) + [45]:
    ORIGIN[i] = 10
for i in [33, 34, 35, 36, 37, 38, 39, 41]:
    ORIGIN[i] = 'cs'                   # pop'n music GB
ORIGIN[46] = 4                         # NIGHT OUT (pop'n 4)
for i in [40, 47, 48, 49, 53]:
    ORIGIN[i] = 'cs'                   # pop'n 4 APPEND DISC (a console release)
for i in [42, 43, 44, 50, 51, 52]:
    ORIGIN[i] = 'cs'                   # 5 CS, 2 CS, Best Hits!
for i in range(54, 58):
    ORIGIN[i] = 9
for i in range(58, 65):
    ORIGIN[i] = 'cs'                   # pop'n 9 CS
for i in range(65, 69):
    ORIGIN[i] = 'eemall'
for i in range(69, 83):
    ORIGIN[i] = 'tv'
for i in range(83, 97):
    ORIGIN[i] = 'cs'
ORIGIN.update({97: 1,                  # ANIME HERO The theme of GAMBLER Z
               98: 7,                  # SWEDISH カモミール・バスルーム
               99: 7,                  # KYOUGEKI 加油！元気猿！
               100: 8,                 # NINJA HERO ニンジャヒーロー シノビアン
               101: 8,                 # PYRAMID 永遠という名の媚薬
               102: 9})                # TABLA'N BASS ナタラディーン

BAND = {28: 1}                         # DDR MEGAMIX (DDR)

# Songs already present in pop'n 11+ whose N/H note count differs slightly so automatic key dedup misses them:
#   #86 シンパシー3 -> pop'n 11 #78 (N=265, H=485 vs pop'n 10 H=484)
SAME_AS_NEWER = {86}
SONGS = [i for i in range(103) if i not in SAME_AS_NEWER]
assert set(ORIGIN) >= set(SONGS) and len(GENRE) == 103

# list text in full-width forms like pop'n 11-14 (Ｊ－ソウル, クラシック１０)
GENRE = [''.join(chr(ord(c) + 0xfee0) if '!' <= c <= '~' else c for c in g) for g in GENRE]
