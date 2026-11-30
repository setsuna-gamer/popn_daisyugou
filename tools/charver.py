"""キャラクターの初出バージョン（衣装ごと）・同名キャラのまとまり・各作品のキャラセレクトの並び順。

- debut(): 衣装の初出。ディスクの記録（語 1 の作品ビット）のうち、その作品番号までのビットだけを使う。
  作品番号より上のビットは分類の印（9・10 の 0x400 = CS、11 の 0x1000 = 版権、13 の 0x2000 = 旧 CS など）で、
  作品ではない（そのまま使うと pop'n 11 のジャイアンニャミが「13」になる）。
  ビットがなければ内部名の末尾の数字（CHR_MOE_7A = 7）、曲の初出の順に使う。VER が最優先。
- family(): 同じキャラ（別衣装）をまとめる名前。黄ボタンで行き来する単位。
- order(): その作品のキャラセレクトの並び（ディスクの表。9〜13 は 16 バイト行、8 は 8 バイト行、6 は曲名順ではなく
  GAME_PRG の表 0x1c1f0）。
"""
import re
import struct

# 手で決めた初出: (元の作品, キャラ番号) -> 作品。1P / 2P の両方を書く。
VER = {}


def _v(src, ver, *ids):
    for i in ids:
        VER[src, i] = ver


TV = 22                                                # 緑ボタンの「TV / ANIME」（版権曲の衣装。ユーザー指定で作品番号には入れない）
CS = 21                                                # 緑ボタンの「CS」（CS 曲が初出の衣装。ユーザー指定で作品番号には入れない）
# BEST HITS!（リミックス曲は元の衣装の色違い。プリティ・リデル・ニコは BEST HITS! が初出）。版権曲は AC6 のもの
_v(70, 7, 130, 131, 136, 137, 138, 139); _v(70, 6, 143, 144, 145, 146, 147); _v(5, 6, 1537, 1538); _v(70, 1, 10, 11); _v(70, 5, 28, 29, 96, 97); _v(70, 2, 132, 133); _v(70, 3, 134, 135); _v(70, 6, 118, 119)
# 7・8 の CS 曲: 絵は PS1 版の衣装のまま
_v(7, 5, 100, 101, 102, 103, 130, 131); _v(7, 6, 112, 113, 144, 145); _v(8, 6, 98)
# 9〜11 の、ビットも番号もない CS の衣装（元の CS 作品の衣装）
_v(9, 3, 46, 47, 26, 27); _v(9, 1, 60, 61); _v(9, 7, 120, 121, 148, 149); _v(9, 8, 126, 127, 130, 131, 118, 119)
_v(9, 5, 18, 19, 235, 236)
_v(10, 2, 101, 102, 46, 47); _v(10, 4, 44, 45, 10, 11, 28, 29); _v(10, 5, 73, 74, 40, 41, 83, 84)
_v(10, 7, 148, 149, 189, 190, 191, 192); _v(10, 8, 154, 155); _v(10, 10, 176); _v(11, 8, 70, 71, 157); _v(11, 10, 122, 123)
# 12・13 の旧 CS 曲
_v(12, 11, 102, 103, 104, 105, 106, 107); _v(12, 10, 179, 180); _v(12, 5, 135, 136)
_v(13, 11, 193, 194); _v(13, 5, 197, 198); _v(13, 10, 199, 200); _v(13, 8, 201, 202); _v(13, 7, 203, 204)
# PS1 pop'n 5 のディスクから作るキャラのうち、衣装が別の作品のもの（AC6 の曲、pop'n 4 の曲）
_v(5, 6, 1529, 11529, 1530, 11530, 1531, 11531, 1536, 11536); _v(5, 4, 1496); _v(71, 2, 33022)

# pop'n 8 の旧曲のキャラ: 曲は以前の CS のものでも、キャラは AC8 で新しく付いた
_v(8, 8, 108, 110, 111, 112, 113, 114, 116, 117, 119, 123, 106); _v(8, 6, 104, 105, 129, 130); _v(7, 6, 158, 159)
_v(11, 5, 155); _v(11, 7, 156); _v(11, 6, 158); _v(11, 9, 159)

# ---- CS 曲が初出の衣装（is_cs）
# 使う曲が全部 CS 曲でも、衣装は AC のもの
NOT_CS = {(v, i) for v, ids in (
    (7, (89, 90, 130, 131, 144, 145, 158, 159)), (70, (96, 97)),
    (8, (98, 99, 100, 101, 102, 107, 115, 118, 122, 108, 110, 111, 112, 113, 114, 116, 117, 119, 123)),
    (9, (16, 17, 26, 27, 40, 41, 64, 65, 106, 107, 116, 117, 148, 149, 182, 183, 186, 187)),
    (10, (30, 31)), (11, (0, 1, 128, 129)), (12, (108, 109, 181, 182)),
    (13, (131, 132, 157, 158, 159, 160)), (15, (546, 547, 549, 550))) for i in ids}
# 使う曲に AC 曲やウラ譜面があっても、衣装は CS のもの（14 は純正の記録: CS14 の曲と、ポール・プティ）
FORCE_CS = {(v, i) for v, ids in (
    (8, (133, 134)), (11, (155, 156, 157, 158, 159)), (13, (189, 190)),
    (9, (190, 191)), (10, (196,)),
    (14, (175, 176) + tuple(range(181, 203))), (60, (6021,))) for i in ids}


def is_cs(ver, cid, origins):
    if (ver, cid) in NOT_CS:
        return False
    return (ver, cid) in FORCE_CS or bool(origins) and all(o == 'cs' for o in origins)


# 同じ衣装だがアイコンの絵柄が違い、自動では重複と判定できないもの: 古い方 -> 新しい方
SAME_COSTUME = {(12, 123): (16, 145), (12, 124): (16, 146), 
                (70, 62): (9, 106), (70, 63): (9, 107),                     # ポエット（4）
                (12, 120): (13, 145),                                       # オール？スターズ（6）
                (9, 26): (12, 127), (9, 27): (12, 128),                     # キャンディ（3）
                (8, 145): (9, 148), (8, 146): (9, 149),                     # マリィ（7）
                (8, 133): (7, 158), (8, 134): (7, 159),                     # ヒグラシ（6）
                (71, 34027): (14, 169),                                     # ダイア（3。純正 14 のキャラ）
                (71, 34035): (71, 33023),                                   # ジェニファー（CS。pop'n 4 と 3 で同じ絵）
                # 1〜6（PS1）の絵 -> PS2 の同じ衣装（BEST HITS! など）
                (71, 34002): (70, 56), (71, 34003): (70, 58), (71, 40040): (60, 6011), (5, 1527): (70, 78),
                (8, 163): (9, 188), (8, 164): (9, 189),                     # アゲハ
                (71, 34006): (9, 14), (71, 32032): (9, 210), (71, 33022): (9, 210),
                (72, 32017): (70, 18), (72, 32018): (70, 16), (72, 33028): (70, 42), (72, 33029): (70, 40),
                (72, 34000): (70, 54), (72, 34001): (70, 52), (50, 5001): (70, 78),
                (60, 6001): (70, 106), (60, 6002): (70, 107)}

# 担当曲（取り込んだ曲）がなくても、キャラセレクトに入れる衣装（REPORT 4.55）。ミミ・ニャミの一部は proto_stage3 に別にある。
# BEST HITS! は名前を持たない: (キャラ番号の組, 名前, 初出)
EXTRA_BH = (((18, 19), 'ミミ', 2), ((16, 17), 'ニャミ', 2), ((42, 43), 'ミミ', 3), ((40, 41), 'ニャミ', 3),
            ((54, 55), 'ミミ', 4), ((52, 53), 'ニャミ', 4), ((78, 79), 'ニャミ', 5), ((106, 107), 'ミミ', 6),
            ((4, 5), 'マリィ', 1), ((44, 45), 'マリィ', 3), ((56, 57), 'マリィ', 4), ((58, 59), 'キング', 4), ((82, 83), 'マリィ', 5),
            ((108, 109), 'マリィ', 6), ((6, 7), 'キング', 1), ((22, 23), 'キング', 2), ((46, 47), 'キング', 3),
            ((84, 85), 'キング', 5), ((112, 113), 'BAMBOO', 6), ((94, 95), 'BELL', 5))
# 7〜11: 作品 -> キャラ番号の組（初出は debut() で決まる）
EXTRA_PS2 = {7: ((21, 22), (85,)),
             8: ((25, 26), (27, 28)),
             9: ((14, 15), (210, 211), (134, 135), (190, 191), (214,)),
             10: ((2, 3), (193,), (196,)),
             11: ((146,), (202, 203, 204))}
# 上の衣装は既にあるものと見比べて選んだので、アイコンの似かたによる自動の重複判定をしない
CURATED = ({(70, c) for p, _, _ in EXTRA_BH for c in p} | {(v, c) for v, gs in EXTRA_PS2.items() for g in gs for c in g}
           | {(72, 32015), (72, 32016), (72, 33001), (50, 5002), (50, 5003), (50, 5004), (60, 6011), (60, 6012), (60, 6021), (15, 515), (15, 519), (15, 523), (15, 362)})
# 立ち絵（ハリアイ絵）だけが違うもの: 同じ衣装でもまとめず、その絵の作品の枠に入れる（ユーザー指定。REPORT 4.56）
LIVE8 = {(8, c) for c in range(98, 103)}               # pop'n 8 の LIVE の曲
LONG9 = {(9, c) for c in range(217, 239)}              # pop'n 9 の LONG の曲
HARIAI_NEW = LIVE8 | LONG9 | {(8, 106), (8, 118)}      # 絵を描き直した方（ほかの絵の重複の相手にもしない）
HARIAI = HARIAI_NEW | {(v, c) for v, ids in (
    (7, (25, 26, 85, 99)), (9, (18, 19, 70, 71, 164, 165, 188, 189)), (10, (170, 171)), (13, (158,))) for c in ids}
for _k in LIVE8 | {(8, 107), (8, 115), (8, 118), (8, 122)}:
    VER[_k] = 8
for _k in LONG9:
    VER[_k] = 9
_v(7, 3, 98, 99); _v(7, 7, 85); _v(12, 12, 135, 136, 152, 153); _v(13, 13, 158); _v(15, 15, 515, 519, 523, 362)
# ほかの行（1P / 2P）と混ぜずに 1 行にする衣装
SPLIT = {(8, 107), (8, 113), (13, 159)}
EXTRA_TV = {(11, 146), (10, 193)}                      # そのうち版権曲の衣装

# 曲中の映像のキャラ（ミラクル★４）: 枠 0 FEVER・1 GOOD・2 GREAT・6 BAD も通常（枠 7）の映像にする
MOVIE_ACTS = {(8, c): {0: 5, 1: 5, 2: 5, 6: 5} for c in (69, 70)}

FAMILY_EXTRA = {(15, 515): 'YULI', (15, 519): 'KAGOME', (15, 523): 'TV', (15, 362): 'MZD'}

# 同じキャラの内部名・表記（2 つ以上の書き方があるものだけ）
_FAMILY = {
    'AFRO': 'AFRO|アフロ',
    'ANZU': 'ANZU|Anzu|あんず',
    'ASH': 'ASH|Ash|アッシュ',
    'AYA': 'AYA|アヤ',
    'BAMBOO': 'BAMB|Bamboo?|バンブー',
    'BELL': 'BELL|BELLE|ベル',
    'BIS': 'BIS|Ｂｉｓ子',
    'BONE': 'Ｂボーン|Ｂ．ＢＯＮＥ',
    'BOY': 'BOY|ボーイ',
    'CANDY': 'CANDY|Candy|キャンディ',
    'CECIL': 'CECIL|セシル',
    'CHARLY': 'CHARLY|チャーリー',
    'CYBER': 'CYBE|CYBER|Cyber|サイバー',
    'CYLVIE': 'CYLVIE|SYLVIE',
    'DINO': 'DINO|ディーノ',
    'DTO': 'DTO|ＤＴＯ',
    'EDWARD': 'EDWARD|Edward',
    'ELLE': 'ELLE|Elle',
    'FATBOY': 'FAT|FATBOY|ファットボーイ',
    'FUKI': 'FUKI|フキ',
    'GRUPPA': 'GRUPPA|GURUPPA',
    'HAMANOV': 'HAMA|HAMAPRE|ハマノフ',
    'HENRY': 'HENRY|ヘンリー',
    'HONEY': 'HONEY|WALT|ハニー',
    'HOSE': 'HOSE|ホセ',
    'HUGH': 'HUGH|ヒュー',
    'IVAN': 'IVAN|イワン',
    'JACK': 'JACK|ジャック',
    'JAM': 'JAM|ジャムおじさん',
    'JUDY': 'JUDY|ジュディ',
    'KAGOME': 'KAGOME|かごめ|カゴメ',
    'KAREN': 'KAREN|カレン',
    'KARLI': 'KARLI|カーリー',
    'KELLY': 'KELLY|Kelly|ケリー',
    'KING': 'KIN|KING|the KING|キング',
    'KOYAMA': 'KOYAMA|小山明美',
    'KRAFT': 'KRAFT|KRAFT?',
    'LISA': 'LISA|RISA|リサ',
    'MAKOTO': 'MAKOTO|マコト',
    'MARY': 'MARRY|MARY|Mary|マリィ|マリー',
    'MAYFA': 'MAYFA|メイファ',
    'MEBAE': 'めばえ|メバエ',
    'MIMI': 'COOK|MIMI|ミミ',
    'MOE': 'MOE|モエ',
    'MOMOKO': 'MOMOKO|モモコ★さん',
    'MRKK': 'MRKK|Mr.KK',
    'MURASAKI': 'MURASAKI|ムラサキ',
    'MUTSUKI': 'MUTSUKI|睦月',
    'MZD': 'KARE|MZD|MZD0|MZD_HITEN|MZD_MELOW|MZD_OKINAWA|MZD_SHOWA|MZD・A|MZD・P|MZD・V|ＭＺＤ',
    'MAY': 'MAY|メイ',
    'NICKEY': 'NICKEY|ニッキー',
    'NICO': 'NICO|ニコ',
    'NINA': 'ATTI|NINA|ニナ',
    'NYAMI': 'HK_NYAMI|NYAM|NYAMI|ニャミ',
    'OLIVIA': 'OLIVE|OLIVIA|オリビア',
    'OTOKO': 'OTOK|おとこマン',
    'P1P2': 'P1P|P1P2',
    'PAL': 'PAL|パル',
    'PATTY': 'PATTY|パティ',
    'PEPPER': 'PEPPER|ペッパー',
    'PIERRE&JILL': 'TENP|ピエール＆ジル',
    'POET': 'POE|POET|ポエット',
    'PRETTY': 'PRET|PRETTY|プリティ',
    'PAUL': 'PAUL|ポール',
    'PEPE': 'PEPE|ぺぺ',
    'PRINCEM': 'GRAM|プリンスＭ',
    'RATTE': 'RATTE|ラッテ',
    'RAVE': 'RAVE|Rave Girl|Rave girl|レイヴガール',
    'REO': 'REO|レオくん',
    'RIDDELL': 'RIDDELL|リデル',
    'RIE': 'RIE|RIE?chan|リエ ちゃん|リエちゃん',
    'RISETTE': 'RIS|RISETTE|リゼット',
    'ROKI': 'ROKI|ロキ',
    'ROKU': 'ROKU|六',
    'ROMIO': 'ROMIO|ロミ夫',
    'ROSE': 'ROSE|ローズ',
    'SANAE': 'SAN|SANA|SANAE|SANAE?chan|さなえ ちゃん|さなえちゃん|サナエちゃん',
    'SHISHAMO': 'SHISHAMO|ししゃも',
    'SHOLLKEE': 'SHOLLKEE|ショルキー',
    'SUGI': 'SUGI|スギくん',
    'SUIT': 'SUIT|スーツ',
    'SUMIKO': 'SUMIKO|スミ子',
    'SUMIRE': 'SUMIRE|スミレ',
    'SANDAY': 'DISC|SANDAY',
    'TERUO': 'TERU|TERUO',
    'TOME': 'TOME|ＭＣ.トメ',
    'TOURMALINE': 'TOUR|tourmaline|トルマリン',
    'TRAN': 'TRAN|トラン',
    'TSUYOSHI': 'DJ つよし|OJ つよし|つよし',
    'UOWO': 'UOWO|ウオヲ',
    'UPA': 'UPA|ウパ',
    'WARUDOC': 'WARU|ワルドック',
    'YOSHIO': 'ROCK|YOSHIO|ヨシオ',
    'YUKI': 'YUKI|ユキ',
    'YULI': 'YUL|Yuli|ユーリ',
    'YURI': 'YURI|ユリ',
    'YUNTA': 'UMI|ユンタ',
    'ZIZZ': 'ZIZZ|ジズ',
    'DIA': 'Dia|ダイア',
    'HIGU': 'HIGU|EVER',
}
FAMILY = {n: f for f, names in _FAMILY.items() for n in names.split('|')}
# 名前は同じでも別のキャラ
FAMILY_KEY = {(8, 105): 'テクノスターズ', (8, 110): 'KELLY', (7, 128): 'ROMA7', (7, 129): 'ROMA7', (14, 189): 'BOBSP', (14, 190): 'BOBSP', (8, 107): 'MIMI'}
# キャラセレクトの先頭に置かない（通常衣装ではない）ミミ・ニャミ
NOT_NORMAL = {(8, 107), (8, 35), (8, 36), (9, 36), (9, 37), (11, 56), (11, 57),
              (14, 177), (14, 178), (14, 179), (14, 180), (14, 203), (14, 204), (14, 205)}


def short_name(ver, name):
    """内部名から衣装の番号などを除いた名前。"""
    if ver in (9, 10, 11):
        n = re.sub(r'^(CHR|CHA)_', '', name)
        n = re.sub(r'^URA_', '', n)
        n = re.sub(r'_LNG$', '', n)
        return re.sub(r'_C?(\d+|CS|BA|B|A)?[AB]?,?$', '', n)
    if ver in (7, 8):
        n = re.sub(r'(1P|2P)$', '', name)
        return n if n in ('P1P2', '321') else re.sub(r'\d+$', '', n)
    return name


def family(ver, cid, name):
    if (ver, cid) in FAMILY_KEY:
        return FAMILY_KEY[ver, cid]
    if (ver, cid) in FAMILY_EXTRA:
        return FAMILY_EXTRA[ver, cid]
    n = short_name(ver, name)
    return FAMILY.get(n, n) or '%d.%d' % (ver, cid)


def suffix_ver(ver, name):
    if ver in (9, 10, 11):
        m = re.search(r'_C?(\d+)[AB],?$', re.sub(r'_LNG$', '', name))
        if m and 1 <= int(m.group(1)) <= ver:
            return int(m.group(1))
    return None


def debut(ver, cid, name, w1, w37, origins, char_ver=None):
    """衣装の初出の作品（1〜20）。origins: このキャラを使う曲の初出（int / 'cs' / 'tv' など）。"""
    if (ver, cid) in VER:
        return VER[ver, cid]
    if 15 <= w37 <= 20:
        return w37
    for b in range(1, (ver if 9 <= ver <= 13 else 14) + 1):
        if w1 >> (b - 1) & 1:
            return b
    s = suffix_ver(ver, name)
    if s:
        return s
    o = [x for x in origins if isinstance(x, int) and 1 <= x <= 20]
    if o:
        return min(o)
    return ver if 1 <= ver <= 20 else char_ver if char_ver and 1 <= char_ver <= 20 else 14


# ---- キャラセレクトの並び
GRID16 = {13: (0x148ce0, 110), 12: (0x105bd0, 94), 11: (0xe1710, 95), 10: (0xc3c40, 101), 9: (0xdf2e0, 95)}
GRID8 = {8: (0xbcab0, 77)}


def grid_rows(ver, elf):
    """作品 ver のキャラセレクトの行（キャラ番号の組）のリスト。表のない作品は番号順。"""
    if ver in GRID16:
        off, n = GRID16[ver]
        rows = [struct.unpack_from('<8h', elf, off + 16 * k) for k in range(n)]
    elif ver in GRID8:
        off, n = GRID8[ver]
        rows = [struct.unpack_from('<4h', elf, off + 8 * k) for k in range(n)]
    elif ver == 7:                                     # 表は見つかっていない: 番号順（1P / 2P の組）
        rows = [(c, c + 1) for c in (0, 2, 4)] + [(c, c + 1) for c in range(7, 67, 2)] + [(c,) for c in range(67, 87)]
    else:
        return []
    return [[c for c in r if c >= 0] for r in rows]


# pop'n 6（PS1）のキャラセレクトの並び（GAME_PRG 0x1c1f0 の表の順。数字はアイコン番号 - 1303）
P6_ORDER = (27, 25, 23, 26, 28, 46, 68, 47, 52, 82, 80, 70, 73, 24, 93, 91, 54, 45, 40, 59, 79, 98, 58, 96, 69, 97, 95,
            84, 85, 26, 83, 31, 64, 77, 14, 36, 38, 51, 89, 90, 44, 32, 78, 76, 62, 55, 57, 48, 56, 35, 20, 18, 21, 15,
            74, 17, 22, 16, 19, 29, 8, 12, 0, 10, 9, 11, 13, 49, 6, 7, 4, 5, 75, 92, 2, 3, 94, 39, 88, 86, 65, 60, 87,
            42, 71, 72, 81, 63, 41, 50, 43, 1, 33, 37, 66, 67, 30, 34, 53)
P6_NAMES = ('?', 'HAMANOV', 'RIE', 'SANAE', 'KoKo', 'KELLY', 'RIE', 'SUGI', 'ASH', 'BAMBOO', 'LING', 'Megumi', 'POET',
            'PEPPER', 'BOY', 'ASH', 'ドナ', 'JUDY', 'KING', 'Mayumi', 'RIE', 'RAVE', 'スマイル', 'BAMBOO', 'BOY', 'KING',
            'MIMI', 'MARY', 'NYAMI', 'ANTONIO', 'ANZU', 'ASH', 'BELLE', 'SUMIRE', 'UOWO', 'クララ', 'SHARK', 'AGEHA',
            'VANT', 'DICK', 'DINO', 'Dami~yan', 'DRAGON', 'ELLE', 'FATBOY', 'GREEN', 'HIGU', 'ホーン', 'ホタル', 'HIRO',
            'INUCHIYO', 'JUDY', 'ジェシカ', 'Jyun&Shingo', 'キカ', 'LISA', 'スペースマコ', 'MAKOTO', 'MAY', 'MEBAE',
            'MILLY', 'MIMI', 'MRKK', 'MOCKEY', 'MZD', 'ナオミ', 'JOLEVA', 'テクノスターズ', 'OTOKO', 'オールスターズ',
            'PEPPER', 'KHABUS', 'MIMI', 'ピーノ', 'POET', 'POPPERS', '赤木タカユキ', 'REO', 'RIE', 'ローリィ', 'ROKU',
            'ROMA', 'ROSE', 'SANAE', 'NYAMI', 'NYAMI', 'JUDY', 'SECRET', 'SHOLLKEE', 'SUGI', 'タマコ', 'TIMER', 'TORU',
            'TRAN', 'トロッピー', 'WARUDOC', 'ヤード６世', 'YURI', 'YUN')


def p6_rank(fam):
    """pop'n 6 の並びでの順番（なければ None）。"""
    for k, i in enumerate(P6_ORDER):
        if P6_NAMES[i] == fam:
            return k
    return None
