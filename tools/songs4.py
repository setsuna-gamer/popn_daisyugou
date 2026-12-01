"""pop'n music 4 APPEND DISC (PS1): the songs, their names and where they go in the merged game.

Song ids are the song field (w[6]) of the song table (APPENDXA.HED 0x83ff8, 20 bytes x 51 records)
and the XA index (0x7dd78).  Ids 34 / 35 are separate-BGM HYPER arrangements of NUDY / BOOGIE:
not imported (one BGM per song in pop'n 14).  Records 41 / 42 (bpm == 1) are dummy entries.
Genre names are read from the in-game genre strip (POPDATA #475 entry 6, 64x816 = 51 rows of 16px).
"""
import genrefont as GF

STAND_IN = 29

# id: (list name (katakana), title, artist, origin, comment)
_SONGS = {
    0:  ('ナイトアウト', '透明なマニキュア', 'Kiyommy+Seiya', 4,
         'ちょっぴり大人な夜のムード漂う、お洒落でクールなポップス。'),
    1:  ('コケティッシュ', '恋は天然', 'ナチュラルベア', 4,
         'かわいくてちょっぴり小悪魔的な女の子ポップ！'),
    2:  ('スーパーユーロ', 'WE TWO ARE ONE', 'Lala Moore', 4,
         '疾走感あふれる王道スーパーユーロビートで踊りまくろう！'),
    3:  ('ティーンフォーク', '時代を変えてくTeenage', '馬場一嘉', 4,
         'アコースティックギターが爽やかに響く青春フォークソング！'),
    4:  ('ドゥーアップ', 'Joy!', 'Reddy Yoko', 4,
         '陽気でハッピーなコーラスワークが楽しいドゥーアップナンバー！'),
    5:  ('フレンドリー', 'Over The Rainbow', 'パーキッツ', 4,
         '虹の向こうへ出かけたくなる、明るく優しいパーキッツのポップス！'),
    6:  ('オキナワ', '夢添うてぃ', 'Y.Morio & MINEHAHA', 4,
         '三線の音色と伸びやかな歌声が心を癒す沖縄サウンド。'),
    7:  ('アナログテクノ', 'ELECTRONISM', 'V.C.O.', 4,
         'アナログシンセの太い音色がうねる本格派テクノトラック！'),
    8:  ('カートゥーン', 'TOON MANIAC', 'Theme from "TOON MANIA"', 4,
         'ドタバタ愉快な海外アニメの世界へ飛び出そう！'),
    9:  ('ヴィジュアル２', 'Cry Out', 'good-cool feat. KoHey from Medical Trance Peach', 4,
         '激しいギターと切ないメロディが交錯するヴィジュアルロック第2弾！'),
    10: ('ディスコガールズ', 'HONEまでトゥナイト', "good-cool feat. Mickin' Tackin'", 4,
         'ノリノリのディスコビートで今夜は骨まで踊り明かせ！'),
    11: ('パワーフォーク２', '君を壊したい', '新堂敦士', 4,
         '魂を揺さぶる熱いボーカルが炸裂するパワーフォーク第2弾！'),
    12: ('アンビエント', 'birds', 'Sana', 4,
         '透明感のある歌声と浮遊感あふれるサウンドに包まれるアンビエント。'),
    13: ('パッション', "今宵Lover's Day", 'ミッキー・マサシ', 4,
         '情熱的な歌声とラテンテイストが光る大人のラブソング！'),
    14: ('カラオケ', '愛言葉～アイコトバ', '課長とマミちゃん', 4,
         '今夜はみんなでデュエット！昭和ムード満点のカラオケソング！'),
    15: ('ブリットポップ', 'Girls Riot', 'Political Trees', 4,
         'テクノ風味のチープ＆キッチュなパンクポップ。女の子の反逆はコワイぞ！'),
    16: ('カヨウハウス', 'Nanja-Nai', 'NAO with K', 4,
         'キャッチーな歌謡メロディとハウスビートの絶妙な融合！'),
    17: ('フューチャー', 'ostin-art', 'ostin-art', 4,
         '近未来を感じさせるスタイリッシュなエレクトロサウンド。'),
    18: ('ホラー', '妖怪Ｚの唄', 'ナヤ～ン・ブラザーズ・バンド', 4,
         '暗闇に響くゲタの音…ソイツはカラコロやってくる。'),
    19: ('ポップスリミックス', 'I REALLY WANT TO HURT YOU ～僕らは完璧さ Single edit', 'sugi & reo', 4,
         '定番ポップスのニューボーカルver。'),
    20: ('Ｊ－テクノリミックス', 'Quick Master Millennium mix', 'act deft / Millennium Project', 4,
         '速いテンポのテクノビート！クールにユニゾンを決めろ！'),
    21: ('ダンスリミックス', 'Hi-Tekno Millennium mix', 'Hi-Tekno / Millennium Project', 4,
         'みんなが好きなダンスナンバー！ハーモニーの響きがとってもキレイ。'),
    22: ('ボーナストラックリミックス', 'すれちがう二人 Millennium mix', 'apresmidi / Millennium Project', 4,
         'かわいいだけじゃないんだよ。スイートでクールなJUNGLE MIX！'),
    23: ('スペシャルエンディング', "Tap'n! Slap'n! Pop'n Music!", 'Popper Head', 4,
         "Congratulations! You are Pop'n master!"),
    24: ('モーター５', 'くちうるさいママ', 'プチさな', 'cs',
         'ゲームボーイ版からやってきた元気いっぱいなアレンジナンバー！'),
    25: ('リバプール', 'love me love me love me', 'the LOΦSE BEAT', 'cs',
         '60年代ブリティッシュロックの香り漂う爽やかナンバー。'),
    26: ('ブギー', 'VIVA La HOT LOVE!!', "Akko's", 'cs',
         'ハネるリズムが最高に楽しい、踊りたくなるブギーナンバー！'),
    27: ('メレンゲ', 'ENAMORADA', '中野エナミ', 'cs',
         '高速ラテンビートに乗せて切なく歌い上げる情熱のメレンゲ！'),
    28: ('グループサウンズ', '太陽がみつめてる', 'ツグ＆ザ・ラジカルズ', 'cs',
         '懐かしのエレキサウンドが炸裂する本格派グループサウンズ！'),
    29: ('ボッサ', 'coastline', 'カルロス・ユーイチ ＆ Muddy Brown', 'cs',
         '潮風を感じる南国リゾート気分の大人なボサノバ。'),
    30: ('プログレ', 'penta-mode', 'asparagus', 'cs',
         '変拍子がクセになるテクニカルなプログレッシブフュージョン！'),
    31: ('ヌーディ', 'No more I love you', 'WAX', 'cs',
         '切なくセクシーな歌声が響く大人のR&Bナンバー。'),
    32: ('ラテンロック', 'ヤバイオンナ', 'ラジカル・ツグ＆ミッキー・マサシ', 'cs',
         '熱いパーカッションとロック魂がぶつかり合うラテンロック！'),
    33: ('クラシック４', 'Concertare', 'Waldeus von Dovjak', 'cs',
         '家庭用でお馴染みクラシックシリーズ第4弾。ピアノで攻めまくれ！'),
    36: ('ユーロダンス', 'Bit of Love', 'Super Wink "fut" Ryo Arshe', 3,
         'キラキラしたシンセが輝く王道ユーロダンスナンバー！'),
    37: ('パンク', 'LET ME FEEL SO HIGH', 'Little Bitch.K²', 3,
         '魂をぶつけるストレートなパンクロック！'),
    38: ('ラブリー', '８月のサヨナラ', 'apresmidi', 3,
         '夏の終わりの切ない恋心を歌ったラブリーなポップス。'),
    39: ('ジャングル', 'LA LA LA', 'Edison', 3,
         '高速ブレイクビーツが駆け抜ける本格派ジャングル！'),
    40: ('ボーイズ', '君を抱きしめたい！', '微熱☆kids', 'cs',
         '爽やかで元気いっぱいな青春ボーイズポップス！'),
    41: ('ポジティブ', 'Candy Blue', '浅井裕子', 'cs',
         '前向きな気持ちになれる優しいボーカルの家庭用オリジナル人気曲！'),
    42: ('プレリュード', 'Streams', 'Waldeus von Dovjak', 'cs',
         '荘厳なクラシックメドレーが織りなす珠玉のプレリュード。'),
}

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
COMMENT = {i: v[4] for i, v in _SONGS.items()}
BAND = {}
# Map song id -> row index in the in-game genre strip (POPDATA #475 entry 6, 51 rows of 16px)
STRIP_ROW = {i: r for r, i in enumerate(list(range(24)) + [None]*4 + list(range(24, 34)) + [None]*5 + list(range(36, 43))) if i is not None}
SAME_AS_NEWER = set()
SONGS = sorted(set(_SONGS) - SAME_AS_NEWER)

# 同じジャンル名（またはノーツ数）の別の曲があるが、重複ではない曲（REPORT 4.56）
NOT_DUP = {37}                                         # パンク / ダイナマイト
