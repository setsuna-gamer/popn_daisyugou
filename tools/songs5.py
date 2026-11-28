"""pop'n music 5 (PS1): the songs, their names and where they go in the merged game.

Song ids are the record order of the song table (SLPM_869.37 0x369d8) and the XA / sound-set index.  Ids 0-60
are the songs (their first record: NORMAL + 5-button charts; a second record of the same id: HYPER, a third:
EX), 68 / 69 the EXtra STAGE songs.  Ids 61-67 / 70 are HYPER / EX charts of other songs with their own BGM
arrangement: not imported (one BGM per song in pop'n 14).
Genre / title: the in-game title strips (POPDATA #554 + record +0x08); list names: the in-game genre logos
(#268); comments: the in-game comment images (#195 + n), transcribed 2026-11-23 (rule: in-game information
first).  Artists: RemyWiki "CS_pnm_5" (the game shows them as images only).  Groups (first appearance) from
RemyWiki CS_pnm_5 / CS_pnm_6.
"""
import genrefont as GF

STAND_IN = 29

# id: (list name (katakana), title, artist, origin, comment)
_SONGS = {
    0: ('ニューエイジ', '龍舞～DRAGON DANCE', 'WORLD SEQUENCE', 5,
        '日本のようでもあり、大陸のようでもある、無国籍アジアの踊りに酔いしれよ！'),
    1: ('アレグリア', 'クチビル', '中山マミ', 5,
        'スパニッシュギターの調べに乗せて、ほとばしる情熱が歌姫を包む…'),
    2: ('キネマ', '映画「SICILLIANA」のテーマ', 'Q-Mex', 5,
        'イタリアの全てがここにある!?ロマン溢れる世界にうっとり。'),
    3: ('ＵＳダンスポップ', 'WITHOUT YOU AROUND', 'GEILA.Z', 5,
        '恋を重ねて強くなる。それが私のポジティブリアクション。'),
    4: ('パーカッシヴ', '西新宿清掃曲', 'サイモンマン', 5,
        'もはやメロディーなんて必要ない。街じゅうを楽器にしてしまえ！'),
    5: ('ラテンポップ', 'In a Grow', 'Noriko Fukushima', 5,
        'クールなラテンビートが心地良い、大人の魅力あふれるボーカル曲。'),
    6: ('Ｊ－テクノ２', 'power plant', 'youhei', 5,
        '冴えたビートがかっこいい、シンセのフレーズが印象的なJテクノナンバー。'),
    7: ('パワアコ', '君が好きだよ～守って守ってあげるから・・・Folky Version', '新堂敦士', 5,
        '熱いラブソングはアコースティックギターにのせて。'),
    8: ('Ｊ－ラップ', '昇りつめるの', 'ASAKO', 5,
        '元気一杯な女の子ラップ！ジャジーなビートで昇りつめよう！'),
    9: ('コミックソング', '天麩羅兄弟', 'TEMPULA-BROS.', 5,
        '謎の兄弟が送る天ぷらソング！冷めないうちに召し上がれ。'),
    10: ('サンバ', 'Viva!2000', 'Marilia&Kaorin', 5,
         'ビバ！サンバの熱いリズムでいつでもどこでも陽気にカーニバル！'),
    11: ('ロックオペラ', 'Ti voglio bene ancora', 'Baleni Stella', 5,
         '骨太なロックサウンドにのせて、魅惑のテノールボイスが響き渡る！'),
    12: ('モンドポップ', 'BICYCLE', 'sugi & reo', 5,
         'チープでゴージャスでレトロでフューチャーなエレクトリックポップ。'),
    13: ('ネオＧＳ', 'Shock of Love', 'Kiddy & Sunshine Lovers', 5,
         'カモーン、ベイビィ～。新しいグループサウンズの登場だ！'),
    14: ('フレンチポップ', 'une fille dans la pluie', 'Fabienne Haber', 5,
         'それはまるで、懐かしいフランス映画から切り取られた、思い出のワンシーン。'),
    15: ('パラパラ', 'ウルトラハイヒール～I JUST WANNA TELL YOU', 'dj TAKA feat. ANGEL', 5,
         'ね～、コレなんかスゴくなぁ～い？ソッコ～着メロにして入れよ～よ!!'),
    16: ('ソフトロック', 'Homesick Pt.2&3', 'ORANGENOISE SHORTCUT', 5,
         '大人のための良質ポップス。ソフトロックは硬派に攻めろ！'),
    17: ('センタイ', 'ビーマニ戦隊ポップンファイブ', 'うた：石原慎一　さくし：RYO', 5,
         '騒ぐ血潮に情熱こめて、明日にはばたけポップンファイブ!!'),
    18: ('ヨーデル', 'LA LA LA LA YO-DEL', 'DJ Simon', 5,
         'のどかで激しい？ヨーデルテクノ！あなたも私もヨロレイヒ～。'),
    19: ('アニメヒロイン', '魔法の扉（スペース☆マコのテーマ）', 'a.s.a', 5,
         'わたしは魔女っ子。扉を叩いて恋が始まるの。だって女の子だもん。'),
    20: ('ミュージカル', 'ミュージカル“５丁目物語”より オーヴァチュア', 'ナヤ～ン & His Orchestra', 5,
         'ミュージカルスター気取りで、あなたもヒロイン。'),
    21: ('ハイテンション', 'どうなっちゃったって', 'チャーミングス', 5,
         'ウルトラキュートでスーパーチャーミングなノリノリアイドルポップス！'),
    22: ('ヘヴィロック', 'INNOVATION', 'Des-ROW', 5,
         'ここまでやってしまっていいのだろうか…あまりにキケンすぎる問題作!?'),
    23: ('レッスン', 'POP-STEP-UP', 'SOUNDROID', 5,
         '練習曲とバカにするべからず！日々の鍛錬こそ、ポップンマスターへの道だ!!'),
    24: ('ポジティブリミックス', 'Candy Blue～Vocal Best Version', '浅井裕子', 5,
         '優しいボーカルが心地良い！家庭用オリジナルの人気曲がニューバージョンで登場。'),
    25: ('ネオアコリミックス', 'fly higher(than the stars) 2 STEP mix', 'DJ Simon', 5,
         'クラブミュージックの最先端を意識した、過激なアレンジで大変身！'),
    26: ('ガーリィリミックス', 'Love Is Strong To The Sky～V.B.-Remaster', 'SAORI', 5,
         'キュートなガーリィポップがニューバージョンで再登場！ひと味ちがう叩き心地！'),
    27: ('エンカリミックス', 'お江戸花吹雪 TEYAN-day MIX', '高田香里 ReMIXed by SEIYA', 5,
         'こぶしぐりぐり。江戸っ子演歌の最新テクノバージョン!!'),
    28: ('オンド', 'ポップン音頭', '高田香里', 6,
         '今年の盆踊りはポップン音頭で決まりだね！'),
    29: ('モダニズム', '電波の暮らし', 'Q-Mex feat. フレディー波多江', 6,
         '来たるべき時代のパノラマ。ごらん、この世界は交差する。'),
    30: ('テクノカヨウ', 'うるとら★ボーイ', 'V.C.O. featuring Yuko Asai', 6,
         'ちょっと懐かしいテクノと歌謡曲の融合、21世紀の今だから新鮮かも？'),
    31: ('ソウル', 'Gotta Get My Groove On', 'good-cool feat. Aundrea L.Hopkins', 6,
         '洗練されたグルーヴが心地よいフリーソウルミュージック。'),
    32: ('エヴァーポップ', '2nd ADVENTURE', 'Jimmy Weckl', 6,
         'いつまでも心に残る正統派ポップソングを。'),
    33: ('ヒップロック', '大見解', 'Des-ROW feat. TSUBOI for ALPHA', 6,
         'ヒップホップの問題意識にハードコアの強度を加えた必然的融合音楽。'),
    34: ('トランス', 'Foundation of our love', 'dj TAKA feat. ASAKO', 6,
         '浮遊感あふれる美しいダンストラック！'),
    35: ('ライトフュージョン', 'micro dream', 'Mr.T', 6,
         'さわやかなフレーズと爽快なリズムが心地いいぞ。'),
    36: ('ガンダム', '翔べ！ガンダム', 'ミッキー・マサシ', 'tv',
         'TVでお馴染みのあの曲が登場だよ！'),
    37: ('タイヨウ', '太陽にほえろのテーマ', '', 'tv',
         'TVでお馴染みのあの曲が登場だよ！'),
    38: ('エーオーアール', 'Harvest Moon', '植松和俊', 'cs',
         'ステキな男性ボーカルのオトナなポップスだよ！'),
    39: ('ニュース', 'Landmark', 'NAKATEK', 'cs',
         '華いっぱいの’80年代風テクノだ。ニュースのテーマみたい!?'),
    40: ('サーキット', "Drivin' High", 'Force083', 'cs',
         '爽快感あふれるギターフュージョンだよ。アクセル全開で叩きまくれ！'),
    41: ('アイドルポップ', 'ファーストステップ', 'KAORI', 'cs',
         '人気の歌手KAORIさんがポップンに初登場！キュートな声にメロメロ！'),
    42: ('ケージー', 'Sweaty Guys', 'ナメカワ・キミヲとザ・ハイターズ', 'cs',
         'ジャーン！これぞポップン魂？刑事ドラマ風テイストで召し上がれ！'),
    43: ('クラシック５', 'Step in Space', 'Waldeus von Dovjak', 'cs',
         '家庭用ではお馴染みのクラシックシリーズ最新作だ。あの名曲を叩け！'),
    44: ('ディーアイワイ', '日曜大工', 'Waldeus von dovjak', 'cs',
         'まるで古い洋画アニメの世界。ノコギリやトンカチで音遊びだ！'),
    45: ('ピュア', 'セイシュンing', 'くまのきよみ', 'cs',
         '明るく元気な’80年代風ポップスだよ。ピュアな気持ちになっていく!?'),
    46: ('バラード', 'Shooting Star', '岡 めぐみ', 'cs',
         '女性ボーカルの癒し系バラード。すご～く優しい気分になれるよ！'),
    47: ('ファンクロック', '熟れた花', 'ミッキー・マサシ', 'cs',
         'ミッキー・マサシの新曲はロックだ！今回も熱いぞ！'),
    48: ('クリスタル', 'Escapes from your love', '長沢ゆりか', 'cs',
         'あの長沢ゆりかさんの新曲。今回はクールなR&Bだよ！'),
    49: ('キューバングルーヴ', 'サナ・モレッテ・ネ・エンテ', 'Togo Project feat. Sana', 'cs',
         'ビートマニアから今回はこの曲だ！SANAさんの声はいつ聴いてもス・テ・キ！'),
    50: ('ハート', 'Pink Rose', 'Kiyommy+Seiya', 'cs',
         'なんとキーボードマニアのあの名曲がポップンに!?クールで格好良い！'),
    51: ('スカイ', 'それから', 'パーキッツ', 'cs',
         'パーキッツさんの新曲だよ！ミディアムテンポが心に染みる～！'),
    52: ('パワーフォーク４', 'SLOW DOWN', '新堂敦士', 'cs',
         'お馴染みパワーフォークもついに4作目！今回もちょっとムズいぞ！'),
    53: ('ボーナストラックリミックス', 'すれちがう二人 Millennium mix', 'apresmidi / Millennium Project', 4,
         'かわいいだけじゃないんだよ。スイートでクールなJUNGLE MIX！'),
    54: ('ポップスリミックス', 'I REALLY WANT TO HURT YOU ～僕らは完璧さ Single edit', 'sugi & reo', 4,
         '定番ポップスのニューボーカルver。これを弾きこなせば君も完璧さ？'),
    55: ('ダンスリミックス', 'Hi-Tekno Millennium mix', 'Hi-Tekno / Millennium Project', 4,
         'みんなが好きなダンスナンバー！ハーモニーの響きがとってもキレイ。'),
    56: ('Ｊ－テクノリミックス', 'Quick Master Millennium mix', 'act deft / Millennium Project', 4,
         '速いテンポのテクノビート！クールにユニゾンを決めろ！'),
    57: ('ブリットポップ', 'Girls Riot', 'Political Trees', 4,
         'テクノ風味のチープ＆キッチュなパンクポップ。女の子の反逆はコワイぞ！'),
    58: ('ホラー', '妖怪Ｚの唄', 'ナヤ～ン・ブラザーズ・バンド', 4,
         '暗闇に響くゲタの音…ソイツはカラコロやってくる。ほうら、今キミの後ろに!!'),
    59: ('スペシャルエンディング', "Tap'n! Slap'n! Pop'n Music!", 'Popper Head', 4,
         "Congratulations! You are Pop'n master! ごほうびにLet's Tap'n! Slap'n! Pop'n Music!"),
    60: ('クラシック４', 'Concertare', 'Waldeus von Dovjak', 4,
         'みんなが待ってたクラシックシリーズ第4弾。今度はピアノで攻めまくれ！'),
    68: ('フレンチポップＪ', 'une fille dans la pluie（日本語版）', '新谷さなえ', 5,
         'それはまるで、懐かしいフランス映画の日本語吹き替えバージョン？'),
    69: ('パワーフォーク３', '君が好きだよ～守って守ってあげるから', '新堂敦士', 5,
         'もはや定番のパワーフォーク！パワアコの別アレンジヴァージョンで登場！'),
}

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
COMMENT = {i: v[4] for i, v in _SONGS.items()}
BAND = {49: 2,                         # CUBAN GROOVE (beatmania APPEND GOTTAMIX2)
        50: 6}                         # HEART (KEYBOARDMANIA 3rdMIX)
# in-game genre logo / comment image (POPDATA #268 entry / #195 + n) of each song, matched by list name
LOGO = {0: 36, 1: 21, 2: 22, 3: 47, 4: 5, 5: 43, 6: 31, 7: 41, 8: 30, 9: 23, 10: 44, 11: 42, 12: 33, 13: 37,
        14: 25, 15: 4, 16: 46, 17: 45, 18: 3, 19: 20, 20: 34, 21: 27, 22: 28, 23: 32, 24: 40, 25: 35, 26: 26,
        27: 1, 28: 53, 29: 52, 30: 55, 31: 54, 32: 48, 33: 50, 34: 56, 35: 7, 36: 49, 37: 8, 38: 58, 39: 69,
        40: 61, 41: 59, 42: 10, 43: 9, 44: 64, 45: 71, 46: 60, 47: 65, 48: 72, 49: 11, 50: 66, 51: 68, 52: 67,
        53: 13, 54: 18, 55: 15, 56: 17, 57: 12, 58: 16, 59: 19, 60: 14, 68: 2, 69: 6}
# Genre-name aliases in newer games for dynamic deduplication (if the newer game is also imported,
# the newer high-quality version wins; if pop'n 5 is built alone, these songs are still imported):
# 25 = BEST HITS! ネオアコＲＥＭＩＸ (same 2 STEP mix), 50 = pop'n 7 ピンクローズ (Pink Rose)
GENRE_ALIASES = {
    25: ('ネオアコＲＥＭＩＸ',),
    50: ('ピンクローズ',),
}
SONGS = sorted(_SONGS)
