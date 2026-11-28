"""pop'n music ディズニーチューンズ (PS1, SLPM-86670): song table & metadata.

All 14 songs (indices 0..13) match POPDATA.PAK #4 sub[16..29] (official song banners),
#43..#56 (stage BGs), #74+6*i..#77+6*i (DP01 charts: 5N, 9N, 5H, 9H), #78+6*i (keymap),
#79+6*i (bank), and SLPM_866.70 XA table @ 0x7b98c (14 entries in /PDIS_XA.PAK).
"""
import genrefont as GF

STAND_IN = 29

# id: (genre (list name), title, artist, origin, comment, lv_n, lv_h)
_SONGS = {
    0:  ('Ｄ．Ｄ．Ｄ！', 'D.D.D!', 'THE ALFEE feat. Donald Duck', 'tv',
         'ドナルドダック生誕65周年記念！THE ALFEEが贈るロックナンバー！', 11, 20),
    1:  ('エレクトリカルパレード', 'ELECTRICAL PARADE', '小川文明', 'tv',
         '夜のパレードが蘇る！キラキラ輝くおなじみの名曲アレンジ！', 14, 24),
    2:  ('わらの中の七面鳥', 'TURKEY IN THE STRAW', 'James Grager', 'tv',
         '陽気なカントリーリズムで楽しく踊れるクラシックナンバー！', 11, 18),
    3:  ('ミッキーマウスマーチ', 'MICKEY MOUSE CLUB MARCH', '中川幸太郎', 'tv',
         'みんな大好きミッキーマウス・マーチをポップにアレンジ！', 13, 20),
    4:  ('トータリーミニー', 'Totally Minnie', 'SAKI', 'tv',
         'チャーミングなミニーのテーマをキュートなポップスで！', 13, 22),
    5:  ('ウェルカムトゥリオ', 'Welcome to RIO', 'Lala Moore', 'tv',
         '情熱的なサンバのリズムでリオのカーニバルへ飛び出そう！', 12, 20),
    6:  ('ジッパディードゥーダー', 'Zip-A-Dee-Doo-Dah', '田村直美', 'tv',
         '今日も素敵な一日！爽快なボーカルが弾けるハッピーソング！', 12, 21),
    7:  ('マウストラップ', 'MOUSETRAP', 'Lala Moore', 'tv',
         '軽快なビートでネズミ捕りを華麗にかわして踊りまくろう！', 12, 22),
    8:  ('スモールワールド', "It's a Small World", 'Tapir', 'tv',
         '世界中のみんながつながる、優しくて楽しい定番ナンバー！', 14, 19),
    9:  ('ミッキーマニア', 'MICKEY MANIA', 'Lala Moore & SAKI', 'tv',
         'パレード気分全開！ノリノリのダンスビートで盛り上がろう！', 11, 21),
    10: ('クレイジーバウトザマウス', "CRAZY 'BOUT THE MOUSE", 'REDDY yoko & SAKI', 'tv',
         'ハイテンションなボーカルとビートが弾けるパーティーチューン！', 13, 24),
    11: ('ダンスウィズミッキー', 'DANCE WITH MICKEY', '福島紀子 & SAKI', 'tv',
         'ミッキーと一緒にステップを踏もう！おしゃれなダンスナンバー！', 11, 16),
    12: ('アイスアイスミッキー', 'ICE ICE MICKEY', 'CHELSEA & WORNELL', 'tv',
         'クールなヒップホップビートに乗せてミッキー＆ミニーが登場！', 13, 22),
    13: ('ザグレイテストバンド', 'the Greatest Band', 'CHELSEA', 'tv',
         '最高のバンドが奏でる華やかなフィナーレナンバー！', 14, 22),
}

SAME_AS_NEWER = set()

GENRE = {i: GF.full(v[0]) for i, v in _SONGS.items()}
TITLE = {i: v[1] for i, v in _SONGS.items()}
ARTIST = {i: v[2] for i, v in _SONGS.items()}
ORIGIN = {i: v[3] for i, v in _SONGS.items()}
COMMENT = {i: v[4] for i, v in _SONGS.items()}
LV_N = {i: v[5] for i, v in _SONGS.items()}
LV_H = {i: v[6] for i, v in _SONGS.items()}
BAND = {}
SONGS = sorted(set(_SONGS) - SAME_AS_NEWER)
