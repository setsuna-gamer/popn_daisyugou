"""PS1 (pop'n music 2..6) character resolver and converter.

For the 87 imported PS1 songs (pop'n 6=11, 5=26, 4=16, 3=21, 2=13):
  1. First matches each song's canonical character to the exact native 60fps PS2 character
     already loaded from pop'n 7..13 (preferred for full native PS2 10-action animation).
  2. For PS1-exclusive characters not present in PS2, converts the character's PS1 portrait
     TIM (pop'n 5 224x256 transparent portraits, pop'n 6 128x128 portraits + 48x48 icons)
     into a native pop'n 14 character entry via charbuild.py (cached in build/cache/).
"""
import struct
from PIL import Image
from pak import pack
from ps1lz import unpack
import tim
import charbuild as CB


# Canonical character mapping for imported PS1 songs:
#   (ver, song_index) -> (list of PS2 char name prefixes to match in priority order, display_name, ps1_portrait_hint)
#   ps1_portrait_hint: None or ('p5', file_idx) or ('p6', port_idx, icon_idx)
PS1_SONG_CHAR = {
    # ---- pop'n 6 (11 songs) ----
    (6,   2): (['HONE'],                           'ホーン',      ('p6', (697, 698), (1455, 1456))),  # スカ / Ska Ska No.3
    (6,   6): (['PEPPER'],                         'ペッパー',    ('p6', (705, 706), (1463, 1464))),  # ロックンロール / I am Rock'n'roll King
    (6,   8): (['BOY'],                            'ボーイ',      ('p6', (709, 710), (1467, 1468))),  # ポップビーツ / Sunlight
    (6,  12): (['GREEN1P', 'GREEN'],               'グリーン',    ('p6', (717, 718), (1475, 1476))),  # ジャズボーカル / Lucifer
    (6,  15): (['ROLLY'],                          'ローリィ',    ('p6', (723, 724), (1481, 1482))),  # カントリー / Over the hill
    (6,  18): (['YARD'],                           'ヤード６世',  ('p6', (729, 730), (1487, 1488))),  # スコティッシュ / Bubble Bagpipe Hour
    (6,  22): (['MIMI_6'],                         'ミミ',        ('p6', (689, 690), (1447, 1448))),  # サザエサン
    (6,  23): (['NYAMI_6A', 'NYAMI_6', 'NYAMI'],   'ニャミ',      ('p6', (737, 738), (1495, 1496))),  # 暴れん坊将軍
    (6,  99): (['CHR_SHARK_CSA', 'SHARK_C9A', 'SHARK'], 'シャーク', None),                             # ＵＳハードロック / BONANZA
    (6, 108): (['JYUN'],                           'ジュン＆シンゴ', ('p6', (841, 842), (1599, 1600))), # ストリート / Flapper
    (6, 109): (['ASH71', 'ASH5', 'ASH4', 'アッシュ'], 'アッシュ',   None),                             # パワーフォーク７ / Shake!

    # ---- pop'n 5 (26 songs) ----
    (5,   0): (['KAREN_5'],                        'カレン',      ('p5', 518, 26)),   # ニューエイジ / 龍舞～DRAGON DANCE
    (5,   7): (['ASH5', 'ASH4', 'ASH71', 'アッシュ'], 'アッシュ',   None),             # パワアコ / 君が好きだよ～Folky Version
    (5,   8): (['NYAMI_5'],                        'ニャミ',      ('p5', 527, 35)),   # Ｊ－ラップ / 昇りつめるの
    (5,   9): (['TENP1', 'TENP'],                  'ピエール＆ジル', ('p5', 539, 47)), # コミックソング / 天麩羅兄弟 (TENP1 = native PS2 Pierre&Jill)
    (5,  10): (['NAWOMI'],                         'ナオミ',      ('p5', 526, 34)),   # サンバ / Viva!2000
    (5,  17): (['AKAGI'],                          '赤木タカユキ', ('p5', 541, 49)),   # センタイ / ビーマニ戦隊ポップンファイブ
    (5,  18): (['CLARA'],                          'クララ',      ('p5', 503, 9)),    # ヨーデル / LA LA LA LA YO-DEL
    (5,  21): (['LISA'],                           'リサ',        None),              # ハイテンション / どうなっちゃったって
    (5,  24): (['MZD1', 'MZD_9A', 'MZD'],          'MZD',         None),              # ポジティブリミックス
    (5,  26): (['MZD1', 'MZD_9A', 'MZD'],          'MZD',         None),              # ガーリィリミックス
    (5,  29): (['MEBAE'],                          'めばえ',      ('p5', 531, 39)),   # モダニズム / 電波の暮らし
    (5,  30): (['PINO'],                           'ピーノ',      ('p5', 529, 37)),   # テクノカヨウ / うるとら★ボーイ
    (5,  31): (['JESSICA'],                        'ジェシカ',    ('p5', 530, 38)),   # ソウル / Gotta Get My Groove On
    (5,  32): (['HIGU1P', 'HIGU'],                 'ヒグラシ',    ('p5', 533, 41)),   # エヴァーポップ / 2nd ADVENTURE
    (5,  35): (['KIKA'],                           'キカ',        ('p5', 536, 44)),   # ライトフュージョン / micro dream
    (5,  36): (['NYAMI_GUNDAM'],                   'ニャミ',      ('p5', 537, 45)),   # ガンダム / 翔べ！ガンダム
    (5,  37): (['NYAMI_TAIYO'],                    'ニャミ',      ('p5', 538, 46)),   # タイヨウ / 太陽にほえろのテーマ
    (5,  44): (['TOBYS_C9A', 'TOBY'],              'トビーS',     None),              # ディーアイワイ / 日曜大工
    (5,  46): (['RACHEL'],                         'レイチェル',  ('p5', 507, 15)),   # バラード / Shooting Star
    (5,  48): (['CHR_AGEHA_7A', 'AGEHA_7A', 'AGEHA1P', 'AGEHA'], 'アゲハ', None),    # クリスタル / Escapes from your love
    (5,  53): (['MZD1', 'MZD_9A', 'MZD'],          'MZD',         None),              # ボーナストラックリミックス
    (5,  54): (['MZD1', 'MZD_9A', 'MZD'],          'MZD',         None),              # ポップスリミックス
    (5,  55): (['MZD1', 'MZD_9A', 'MZD'],          'MZD',         None),              # ダンスリミックス
    (5,  56): (['MZD1', 'MZD_9A', 'MZD'],          'MZD',         None),              # Ｊ－テクノリミックス
    (5,  57): (['DONNA'],                          'ドナ',        ('p5', 496, 2)),    # ブリットポップ / Girls Riot
    (5,  69): (['ASH5', 'ASH4', 'ASH71', 'アッシュ'], 'アッシュ',   None),             # パワーフォーク３ / 君が好きだよ

    # ---- pop'n 4 (16 songs) ----
    (4,   1): (['RIE5', 'RIE7', 'RIE_9'],          'リエちゃん',  None),              # コケティッシュ / 恋は天然
    (4,   2): (['ELLE_4A', 'ELLE_8A', 'ELLE'],     'エル',        None),              # スーパーユーロ / WE TWO ARE ONE
    (4,   3): (['JYUN'],                           'ジュン＆シンゴ', ('p6', (841, 842), (1599, 1600))), # ティーンフォーク / 時代を変えてくTeenage
    (4,   4): (['CHR_MARY_2A', 'MARY_7A', 'MARY1'], 'マリィ',     None),              # ドゥーアップ / Joy!
    (4,   6): (['MIMI_5', 'MIMI'],                 'マユミ',      None),              # オキナワ / 夢添うてぃ (PS1 pop'n 4専用: マユミ)
    (4,   7): (['PAL'],                            'パル',        None),              # アナログテクノ / ELECTRONISM
    (4,  13): (['CHR_KING_6A', 'KING1', 'KING'],   'キング',      None),              # パッション / 今宵Lover's Day
    (4,  14): (['SANAE_5', 'SAN4', 'SANA'],        'タロウ＆おコン', None),           # カラオケ / 愛言葉 (PS1 pop'n 4専用: タロウ＆おコン)
    (4,  16): (['NK2000'],                         'NK2000',      ('p6', (835, 836), (1593, 1594))),  # カヨウハウス / Nanja-Nai
    (4,  26): (['JUDY_5', 'JUDY1', 'JUDY'],        'ジェニファー', None),             # ブギー / VIVA La HOT LOVE!! (PS1 pop'n 3/4専用: ジェニファー)
    (4,  27): (['HOSE_5', 'PEPE1', 'SALS'],        'ファニータ',  None),              # メレンゲ / ENAMORADA (PS1 pop'n 4専用: ファニータ)
    (4,  36): (['JUDY_5', 'JUDY1', 'JUDY'],        'ダイヤ',      None),              # ユーロダンス / Bit of Love (PS1 pop'n 3専用: ダイヤ)
    (4,  38): (['SANAE_5', 'SAN4', 'SANA'],        'さなえちゃん', None),             # ラブリー / ８月のサヨナラ
    (4,  39): (['BAMB1', 'BAMB'],                  'バンブー',    None),              # ジャングル / LA LA LA
    (4,  40): (['BOY3', 'TORU_1', 'HIRO_2'],       '三浦ヒカル',  None),              # ボーイズ / 君を抱きしめたい！ (PS1 pop'n 3専用: 三浦ヒカル)
    (4,  42): (['EDWARD_2A', 'EDWARD'],            'エドワード',  None),              # プレリュード / Streams

    # ---- pop'n 3 (21 songs) ----
    (3,   1): (['RIE5', 'RIE7', 'RIE_9'],          'リエちゃん',  None),              # Ｇポップ / Take me to...
    (3,   3): (['CYBE1', 'CYBE'],                  'サイバー',    None),              # モンド / Little Robin's Drawer
    (3,   4): (['POET_3', 'POET_4', 'POET'],       'メグミ',      None),              # マジカルガール / 恋のシャレード (PS1 pop'n 3専用: メグミ)
    (3,   5): (['CANDY_3', 'MIMI_5'],              'ケイト',      None),              # ニューカマー / un-Balance (PS1 pop'n 3専用: ケイト)
    (3,   6): (['CANDY_3A', 'CANDY'],              'キャンディ',  None),              # ハートフル / peppermint
    (3,   7): (['ASH4', 'ASH5', 'ASH71', 'アッシュ'], 'アッシュ',   None),             # パワーフォーク / なんか変だ！
    (3,   8): (['TOUR1', 'TOUR'],                  'トルマリン',  None),              # Ｊ－Ｒ＆Ｂ２ / 愛を探そう
    (3,   9): (['POET_3A', 'POET_4A', 'POET'],     'ポエット',    None),              # ケルト / 水中家族のテーマ
    (3,  12): (['RAVE_4A', 'RAVE1', 'RAVE'],       'レイヴガール', None),             # ダンスポップ / Till the end of time
    (3,  14): (['PEPPER'],                         'ペッパー',    ('p6', (705, 706), (1463, 1464))),  # グルーヴロック / 赤いリンゴ
    (3,  16): (['MIMI_5', 'MIMI'],                 'キャプテン・スーパーポップ', None), # スーパーポップ / 僕たちの計画 (PS1 pop'n 3専用)
    (3,  17): (['JUDY_5', 'JUDY1', 'JUDY'],        'ジェニファー', None),             # ロカビリー / シャバダ！deジルバ！ (PS1 pop'n 3専用: ジェニファー)
    (3,  23): (['SANAE_5', 'RIE5'],                'フラワー',    None),              # ニューフォーク / 走れブン！ブン！ (PS1 pop'n 2/3専用: フラワー)
    (3,  25): (['ANZU1', 'ANZU'],                  'アンズ',      None),              # キュート / 取り返してやる！
    (3,  27): (['EDWARD_2A', 'EDWARD'],            'エドワード',  None),              # アバンギャルド / Bee's Eye
    (3,  28): (['POPPERS_9A', 'CHR_POPPERS'],      'ポッパーズ',  None),              # ライブ / Theme of staff roll
    (3,  30): (['TOUR1', 'TOUR'],                  'トルマリン',  None),              # Ｊ－Ｒ＆Ｂ / SAYONARA
    (3,  31): (['CHARLY_1', 'DINO', 'FAT'],        'ウンバボ',    None),              # アフリカ / Con te sabi 2119 (PS1 pop'n 1専用: ウンバボ)
    (3,  36): (['JUDY_5', 'JUDY1', 'JUDY'],        'ジュディ',    None),              # ダンス / Hi-Tekno
    (3,  38): (['CHARLY_1', 'JOHN', 'TORU_1'],     'チャーリィ',  None),              # スパイ / SPICY PIECE
    (3,  43): (['OLIVE_1', 'OLIVE_5', 'MARY_7'],   'ミセス・ウィルソン', None),       # アーバンポップ / Prism Heart (PS1 pop'n 2/3専用: ミセス・ウィルソン)

    # ---- pop'n 2 (13 songs) ----
    (2,   2): (['DAMI'],                           'ダミやん',    ('p6', (821, 822), (1579, 1580))),  # ヘヴィメタル / I'm on fire
    (2,   4): (['RIE5', 'RIE7', 'RIE_9'],          'リエちゃん',  None),              # ガーリィ / Love Is Strong To The Sky
    (2,   7): (['KARLI'],                          'カーリー',    ('p6', (813, 814), (1571, 1572))),  # マサラ / すてきなタブーラ
    (2,   8): (['KRAFT_1A', 'KRAFT_1'],            'クラフト？',  None),              # ポップラップ / Smile The Night Away
    (2,   9): (['CHAMEL'],                         'シャメル',    ('p6', (825, 826), (1583, 1584))),  # ユーロクイーン / what i want (EURO MIX)
    (2,  11): (['SANAE_5A', 'SANAE_5', 'SANA'],    'さなえちゃん', None),             # メロウ / 光の季節
    (2,  16): (['SYLVESTER_CSA', 'SYLVESTER'],     'シルベスター', None),             # フュージョン / CROSSOVER 12
    (2,  21): (['DON_MOMMY'],                      'ドン・モミー', ('p6', (817, 818), (1575, 1576))), # ラテン / El Pais del sol
    (2,  28): (['CHAMEL'],                         'シャメル',    ('p6', (825, 826), (1583, 1584))),  # ディスコクイーン / what i want
    (2,  31): (['SANAE_5', 'SAN4', 'SANA'],        'さなえちゃん', None),             # ボーナストラック / すれちがう二人
    (2,  32): (['RAVE_4A', 'RAVE1', 'RAVE'],       'レイヴガール', None),             # レイヴ / e-motion
    (2,  37): (['OLIVE_1A', 'OLIVE_1', 'OLIVE_5'], 'オリビア',    None),              # カリブ / 麗しのカーディガン
    (2,  39): (['AYA'],                            'アヤ',        None),              # ニューウェーブ / Don't Disturb

    # ---- pop'n 1 (19 songs, standalone fallback) ----
    (1,   0): (['RIE5', 'RIE7', 'RIE_9'],          'リエちゃん',  None),              # ポップス / I REALLY WANT TO HURT YOU
    (1,   1): (['CHR_JAM_1A', 'CHR_JAM_10A', 'FAT'], 'アンクル・ジャム', None),       # ラップ / YOUNG DREAM
    (1,   2): (['DON_MOMMY'],                      'ドン・モミー', ('p6', (817, 818), (1575, 1576))), # ラテン / El Pais del sol
    (1,   3): (['CHR_SHOLLKEE_5A', 'SHOLLKEE1'],   'ショルキー',  None),              # Ｊ－テクノ / Quick Master
    (1,   4): (['CHR_DINO_1A', 'DINO1'],           'ディーノ',    None),              # ファンタジー / monde des songe
    (1,   5): (['KRAFT_1A', 'KRAFT_1'],            'クラフト？',  None),              # テクノポップ / Electronic Fill
    (1,   6): (['JUDY_5', 'JUDY1', 'JUDY'],        'ジュディ',    None),              # ダンス / Hi-Tekno
    (1,   7): (['OLIVE_1A', 'OLIVE_1', 'OLIVE_5'], 'オリビア',    None),              # レゲエ / BABY, I'M YOURS
    (1,   8): (['TORU_1A', 'CHR_TORU_1A', 'TORU_1'], '神風トオル', None),             # アニメヒーロー / The theme of GAMBLER Z
    (1,   9): (['CHAMEL'],                         'シャメル',    ('p6', (825, 826), (1583, 1584))),  # ディスコクイーン / what i want
    (1,  10): (['CHARLY_1', 'JOHN', 'TORU_1'],     'チャーリィ',  None),              # スパイ / SPICY PIECE
    (1,  11): (['BAMB1', 'BAMB'],                  'バンブー',    None),              # ディスコキング / FUNKY TOWN '75
    (1,  12): (['SANAE_5', 'SAN4', 'SANA'],        'さなえちゃん', None),             # ボーナストラック / すれちがう二人
    (1,  13): (['RAVE_4A', 'RAVE1', 'RAVE'],       'レイヴガール', None),             # レイヴ / e-motion
    (1,  16): (['RIE5', 'RIE7', 'RIE_9'],          'リエちゃん',  None),              # Ｊ－ポップ / Life
    (1,  17): (['KRAFT_1A', 'KRAFT_1'],            'クラフト？',  None),              # テクノ’８０ / WATER MELON WOMAN
    (1,  18): (['SYLVESTER_CSA', 'SYLVESTER'],     'シルベスター', None),             # フュージョン / CROSSOVER 12
    (1,  19): (['HAMA3', 'HAMA1', 'HAMA'],         'ハマノフ',    None),              # クラシック / Chaos Age
    (1,  20): (['CHARLY_1', 'DINO', 'FAT'],        'ウンバボ',    None),              # アフリカ / Con te sabi 2119
}


class PS1CharSource:
    """Virtual character source for PS1-converted characters (compatible with proto_stage3)."""

    def __init__(self, ver):
        self.ver = ver
        self._vblobs = {}
        self._vnames = {}
        self._vicons = {}
        self._vnameplates = {}
        self._cache = {}

    def raw(self, eid):
        return self._vblobs[eid]

    def cstr(self, ptr):
        return self._vnames.get(ptr, b'')

    def char_icon_im(self, cid):
        return self._vicons[cid]

    def char_nameplate_im(self, cid):
        return self._vnameplates.get(cid)

    def build_from_portrait(self, cid, name, pim, ver, is_cs=False, np_im=None, ico_im=None):
        if cid in self._cache:
            return self._cache[cid]
        # Crop transparent margin from portrait for clean play-screen sprite
        bb = pim.getbbox()
        spr = pim.crop(bb) if bb else pim
        sc = min(145.0 / max(1, spr.width), 175.0 / max(1, spr.height))
        w0, h0 = max(4, int(round(spr.width * sc))), max(4, int(round(spr.height * sc)))
        f_norm = spr.resize((w0, h0), Image.LANCZOS)
        f_sq = spr.resize((max(4, int(w0 * 1.06)), max(4, int(h0 * 0.93))), Image.LANCZOS)
        f_st = spr.resize((max(4, int(w0 * 0.95)), max(4, int(h0 * 1.05))), Image.LANCZOS)
        frames = [
            (f_norm, f_norm.width // 2, f_norm.height),
            (f_sq, f_sq.width // 2, f_sq.height),
            (f_st, f_st.width // 2, f_st.height),
        ]
        # 10 actions: WAIT, GREAT, FEVER, GOOD, BAD, DANCE, WIN, LOSE, WIN2, LOSE2
        act_wait = [(0, 14, 64, 246), (1, 14, 64, 246)]
        act_hop = [(1, 6, 64, 246), (2, 8, 64, 236), (0, 8, 64, 246)]
        act_fev = [(1, 5, 64, 246), (2, 7, 64, 228), (0, 6, 64, 246)]
        act_bad = [(1, 12, 60, 248), (1, 12, 68, 248)]
        actions = [act_wait, act_hop, act_fev, act_wait, act_bad, act_fev, act_fev, act_bad, act_fev, act_bad]

        main_e = len(self._vblobs) + 1
        self._vblobs[main_e] = CB.build_anim_entry(frames, actions, max_pages=1, cache_key=f'ps1_a_{self.ver}_{cid}')
        port_e = len(self._vblobs) + 1
        self._vblobs[port_e] = CB.build_portrait_entry(pim, cache_key=f'ps1_p_{self.ver}_{cid}')
        # 32x32 icon (official if supplied, else face/upper-body crop)
        if ico_im is not None:
            ico = ico_im.convert('RGBA').resize((32, 32), Image.LANCZOS)
        else:
            iw, ih = spr.size
            crop_s = min(iw, ih)
            ico = spr.crop(((iw - crop_s) // 2, 0, (iw + crop_s) // 2, crop_s)).resize((32, 32), Image.LANCZOS)
        self._vicons[cid] = ico
        if np_im is not None:
            self._vnameplates[cid] = np_im
        nptr = len(self._vnames) + 1
        self._vnames[nptr] = name.encode('cp932', 'replace')
        vbits = (1 << (ver - 1)) | (0x4000 if is_cs else 0)
        rec = CB.build_char_record(nptr, vbits, 0, port_e, main_e)
        self._cache[cid] = rec
        return rec


    def build_bg(self, panels, cache_key):
        if cache_key in self._cache:
            return self._cache[cache_key]
        # Composite transparent PS1 color-0 pixels onto opaque black
        opaque = []
        for im in panels[:4]:
            bg = Image.new('RGBA', im.size, (0, 0, 0, 255))
            bg.alpha_composite(im.convert('RGBA'))
            opaque.append(bg)
        bg_e = len(self._vblobs) + 1
        self._vblobs[bg_e] = CB.build_bg_entry(opaque, cache_key=cache_key)
        self._cache[cache_key] = bg_e
        return bg_e


def _load_p5_nameplate(disc5, np_idx):
    """Load official 88x24 character nameplate TIM from pop'n 5 POPDATA.PAK #552 (transparent black BG)."""
    import numpy as np
    from scipy import ndimage as ndi
    b = disc5.files[552]
    _, es = pack(b)
    _, off, sz = es[np_idx]
    ch = b[off:off + sz]
    if ch[:4] != b'\x10\0\0\0':
        _, ch = unpack(ch)
    im = tim.decode(ch).convert('RGBA')
    arr = np.array(im)
    # Key out edge-connected near-black background (some PS1 TIMs set STP bit on black)
    blk = (arr[..., 0] <= 12) & (arr[..., 1] <= 12) & (arr[..., 2] <= 12)
    lab, _ = ndi.label(blk)
    edge = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = np.isin(lab, edge[edge > 0])
    arr[bg, 3] = 0
    return Image.fromarray(arr, 'RGBA')


def _load_p5_portrait(disc5, file_idx):
    b = disc5.files[file_idx]
    _, es = pack(b)
    sub_i = 1 if len(es) >= 2 else 0
    _, dc = unpack(b[es[sub_i][1]:es[sub_i][1] + es[sub_i][2]])
    return tim.decode(dc)


def _load_p6_keyed_tim(disc6, file_idx):
    """Load pop'n 6 portrait (#683..) or round icon (#1441..) TIM and key out edge-connected solid BG."""
    import numpy as np
    from scipy import ndimage as ndi
    b = disc6.files[file_idx]
    _, es = pack(b)
    ch = b[es[0][1]:es[0][1] + es[0][2]]
    if ch[:4] != b'\x10\0\0\0':
        _, ch = unpack(ch)
    im = tim.decode(ch).convert('RGBA')
    arr = np.array(im)
    bg_c = arr[0, 0, :3].astype(np.int32)
    diff = np.abs(arr[..., :3].astype(np.int32) - bg_c).max(axis=2) <= 18
    lab, _ = ndi.label(diff)
    edge = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    arr[np.isin(lab, edge[edge > 0]), 3] = 0
    return Image.fromarray(arr, 'RGBA')


def extra_ps1_mimi_nyami(iso5_path=None, iso6_path=None):
    """Build PS1 pop'n 5 Nyami (#527 + nameplate #552[35]) and pop'n 6 Mimi (#689/690 + icons #1447/1448).
    Returns [(src, cids, recs, debut_ver), ...]."""
    out = []
    if iso5_path:
        import popn5
        d5 = popn5.Disc5.get(iso5_path)
        vsrc5 = PS1CharSource(50)  # distinct ver key from song-matched PS1CharSource(5)
        pim = _load_p5_portrait(d5, 527)
        np_im = _load_p5_nameplate(d5, 35)
        rec = vsrc5.build_from_portrait(5001, 'ニャミ', pim, 5, is_cs=False, np_im=np_im)
        out.append((vsrc5, (5001,), [rec], 5))
    if iso6_path:
        import popn6
        d6 = popn6.Disc6.get(iso6_path)
        vsrc6 = PS1CharSource(60)
        cids, recs = [], []
        for idx_p, (p_fi, i_fi) in enumerate(((689, 1447), (690, 1448))):
            cid = 6001 + idx_p
            pim = _load_p6_keyed_tim(d6, p_fi)
            iim = _load_p6_keyed_tim(d6, i_fi)
            rec = vsrc6.build_from_portrait(cid, 'ミミ', pim, 6, is_cs=False, ico_im=iim)
            cids.append(cid); recs.append(rec)
        out.append((vsrc6, tuple(cids), recs, 6))
    return out


def _extract_ps1_bg_panels(blob):
    """Extract 4 vertical stage BG TIMs (128x256 in pop'n 6, 128x224 in pop'n 5) from a PAK entry."""
    _, es = pack(blob)
    imgs = []
    for _, off, sz in es:
        ch = blob[off:off + sz]
        if ch[:4] != b'\x10\0\0\0':
            try:
                _, ch = unpack(ch)
            except Exception:
                continue
        if ch[:4] == b'\x10\0\0\0':
            im = tim.decode(ch)
            if im.width == 128 and im.height >= 200:
                imgs.append(im)
    return imgs if len(imgs) >= 4 else None


def _index_ps2_all_chars(songs):
    """Build lookup of ALL characters from every loaded PS2 disc (pop'n 7..13), not only imported songs.
    Returns dict: UPPER_NAME -> (src, (cid1p, cid2p), [rec1p, rec2p], bg_src, bg_id).
    Song-matched entries (which carry native song stage BGs) take precedence; full ELF char tables fill the rest."""
    import proto_stage2 as P2
    import popn10, popn9, popn8, popn7

    ps2_by_name = {}
    src_by_ver = {}
    fallback_bg = None
    # 1) First pass: characters already referenced by imported PS2 songs (carry authentic song BGs)
    for s in songs:
        if not (7 <= s.ver <= 13):
            continue
        src = getattr(s, 'char_src', s)
        src_by_ver.setdefault(src.ver, src)
        if fallback_bg is None:
            fallback_bg = (getattr(s, 'bg_src', s), s.bg)
        if not hasattr(src, 'cstr') or not s.chars:
            continue
        p0 = struct.unpack_from('<I', s.chars[0], 0)[0]
        if not p0:
            continue
        nm = src.cstr(p0).decode('cp932', 'replace').upper()
        if nm and nm not in ps2_by_name:
            ps2_by_name[nm] = (src, s.char_ids, s.chars, getattr(s, 'bg_src', s), s.bg)

    # 2) Second pass: scan FULL ELF character tables of loaded PS2 discs (13..7) so characters not tied to
    #    any imported song (e.g. NYAMI_6A, TENP1, TOBYS_C9A, CHR_YUN_6A, HIGU1P, CHR_SHARK_CSA, CHR_AGEHA_7A,
    #    CHR_PAUL_CSA, ELLE_4A, SANAE_5A, ROKU_6A) are all found as native 60fps PS2 characters!
    def _pair_from_elf(src, ver, c, rec_fn, max_c):
        try:
            r0 = rec_fn(c)
        except Exception:
            return '', None
        c1 = c + 1 if c + 1 < max_c else c
        try:
            r1 = rec_fn(c1) if c1 != c else r0
        except Exception:
            c1, r1 = c, r0
        # Pair c with c+1 only if their names share the same base (e.g. *_A / *_B or *1 / *2)
        p0 = struct.unpack_from('<I', r0, 0)[0]
        p1 = struct.unpack_from('<I', r1, 0)[0]
        try:
            n0 = src.cstr(p0).decode('cp932', 'replace').upper() if p0 else ''
        except Exception:
            return '', None
        try:
            n1 = src.cstr(p1).decode('cp932', 'replace').upper() if p1 else ''
        except Exception:
            n1 = ''
        if not (n0 and n1 and len(n0) >= 3 and n0[:-1] == n1[:-1]):
            c1, r1 = c, r0
        bg_s, bg_i = fallback_bg if fallback_bg else (src, 0)
        return n0, (src, (c, c1), [r0, r1], bg_s, bg_i)

    for ver in (13, 12, 11):
        src = src_by_ver.get(ver)
        if src is None:
            continue
        cf = P2.SOURCES[ver]
        csz = cf.get('char_size', 0xb0)
        def _r13(c, _src=src, _cf=cf, _csz=csz):
            r = bytearray(_src.elf[_cf['char'] + c * _csz:_cf['char'] + (c + 1) * _csz])
            return bytes(r + bytes(max(0, 0xb0 - len(r))))
        for c in range(250):
            o = cf['char'] + c * csz
            if o + csz > len(src.elf):
                break
            w0 = struct.unpack_from('<I', src.elf, o)[0]
            if not w0:
                break
            try:
                nm = src.cstr(w0).decode('cp932', 'replace').upper()
            except Exception:
                break
            if not nm:
                break
            if nm not in ps2_by_name:
                n0, val = _pair_from_elf(src, ver, c, _r13, 250)
                if n0:
                    ps2_by_name[n0] = val

    for ver, mod, fn in ((10, popn10, lambda e, c: popn10.char11(e, c)),
                         (9,  popn9,  lambda e, c: popn9.char9(e, c)),
                         (8,  popn8,  lambda e, c: popn8.char8(e, c)),
                         (7,  popn7,  lambda e, c: popn7.char7(e, c))):
        src = src_by_ver.get(ver)
        if src is None:
            continue
        csz = getattr(mod, f'CHAR{ver}')
        noff = 4 if ver in (7, 8) else 0
        for c in range(250):
            o = mod.CHAR_TAB + c * csz
            if o + csz > len(src.elf):
                break
            w0 = struct.unpack_from('<I', src.elf, o + noff)[0]
            if not w0 and c > 10:
                break
            if not w0:
                continue
            try:
                nm = src.cstr(w0).decode('cp932', 'replace').upper()
            except Exception:
                break
            if not nm and c > 10:
                break
            if nm and nm not in ps2_by_name:
                n0, val = _pair_from_elf(src, ver, c, lambda ci, _e=src.elf, _fn=fn: _fn(_e, ci), 250)
                if n0:
                    ps2_by_name[n0] = val
    return ps2_by_name


def assign_ps1_chars(songs):
    """Replace stand-in MZD characters & BGs on PS1 songs (ver 1..6) with authentic PS2/PS1 assets."""
    ps2_by_name = _index_ps2_all_chars(songs)
    # Prefer non-LNG entries first when matching by prefix
    ps2_keys = sorted(ps2_by_name.keys(), key=lambda k: ('_LNG' in k, len(k), k))
    def find_ps2(prefixes):
        for pfx in prefixes:
            up = pfx.upper()
            if up in ps2_by_name:
                return ps2_by_name[up]
            for k in ps2_keys:
                if k.startswith(up):
                    return ps2_by_name[k]
        return None

    # Locate loaded Disc6 / Disc5 for cross-disc PS1-exclusive character extraction (e.g. Dami-Yan from pop'n 6)
    disc5_ref = next((s.disc for s in songs if s.ver == 5 and hasattr(s, 'disc')), None)
    disc6_ref = next((s.disc for s in songs if s.ver == 6 and hasattr(s, 'disc')), None)

    ps1_sources = {}
    matched_ps2, built_ps1, fallback = 0, 0, 0
    bg_native_ps1, bg_ps2_match, bg_fallback = 0, 0, 0
    for s in songs:
        if s.ver not in (1, 2, 3, 4, 5, 6, 41, 42):
            continue
        # 1) Assign native PS1 4-panel stage BG for pop'n 6, pop'n 5, Animelo (41), and Disney Tunes (42)
        has_native_bg = False
        if s.ver in (41, 42) and hasattr(s, 'disc') and hasattr(s.disc, 'stage_bg_panels'):
            panels = s.disc.stage_bg_panels(s.index)
            if panels:
                vsrc = ps1_sources.setdefault(s.ver, PS1CharSource(s.ver))
                s.bg_src = vsrc
                s.bg = vsrc.build_bg(panels, f'ps1_sp_{s.ver}_{s.index}')
                has_native_bg = True
                bg_native_ps1 += 1
            hit = find_ps2(['MIMI_5', 'MIMI'] if (s.index % 2 == 0) else ['NYAMI_6A', 'NYAMI'])
            if hit:
                s.char_src, s.char_ids, s.chars, _, _ = hit
                matched_ps2 += 1
            else:
                fallback += 1
            continue
        if s.ver == 6 and hasattr(s, 'disc'):
            fi = 139 + s.disc.recs[s.index][1]
            panels = _extract_ps1_bg_panels(s.disc.files[fi])
            if panels:
                vsrc = ps1_sources.setdefault(s.ver, PS1CharSource(s.ver))
                s.bg_src = vsrc
                s.bg = vsrc.build_bg(panels, f'p6_bg_{fi}')
                has_native_bg = True
                bg_native_ps1 += 1
        elif s.ver == 5 and hasattr(s, 'disc'):
            w5 = s.disc.recs[s.index][5]
            fi = 13 + 2 * (w5 - 1) if w5 >= 1 else -1
            if 0 <= fi < len(s.disc.files):
                panels = _extract_ps1_bg_panels(s.disc.files[fi])
                if panels:
                    vsrc = ps1_sources.setdefault(s.ver, PS1CharSource(s.ver))
                    s.bg_src = vsrc
                    s.bg = vsrc.build_bg(panels, f'p5_bg_{fi}')
                    has_native_bg = True
                    bg_native_ps1 += 1

        # 2) Assign character: prefer native 60fps PS2 match first, else authentic PS1 portrait/icon/nameplate
        spec = PS1_SONG_CHAR.get((s.ver, s.index))
        if not spec:
            fallback += 1
            if not has_native_bg:
                bg_fallback += 1
            continue
        prefixes, cname, hint = spec
        hit = find_ps2(prefixes)
        if hit:
            s.char_src, s.char_ids, s.chars, h_bg_src, h_bg = hit
            matched_ps2 += 1
            if not has_native_bg:
                s.bg_src, s.bg = h_bg_src, h_bg
                bg_ps2_match += 1
            continue
        if hint and hint[0] == 'p5' and (hasattr(s, 'disc') and s.ver == 5 or disc5_ref is not None):
            d5 = s.disc if (s.ver == 5 and hasattr(s, 'disc')) else disc5_ref
            vsrc = ps1_sources.setdefault(5, PS1CharSource(5))
            pim = _load_p5_portrait(d5, hint[1])
            np_im = _load_p5_nameplate(d5, hint[2]) if len(hint) >= 3 else None
            cid = 1000 + hint[1]
            rec = vsrc.build_from_portrait(cid, cname, pim, s.ver, is_cs=False, np_im=np_im)
            s.char_src = vsrc
            s.char_ids = (cid, cid)
            s.chars = [rec, rec]
            s.char_ver = s.ver
            built_ps1 += 1
            if not has_native_bg:
                bg_fallback += 1
            continue
        if hint and hint[0] == 'p6' and (hasattr(s, 'disc') and s.ver == 6 or disc6_ref is not None):
            d6 = s.disc if (s.ver == 6 and hasattr(s, 'disc')) else disc6_ref
            vsrc = ps1_sources.setdefault(6, PS1CharSource(6))
            p_fis, i_fis = hint[1], hint[2]
            cids, recs = [], []
            for p_fi, i_fi in zip(p_fis, i_fis):
                cid = 2000 + p_fi
                pim = _load_p6_keyed_tim(d6, p_fi)
                iim = _load_p6_keyed_tim(d6, i_fi)
                recs.append(vsrc.build_from_portrait(cid, cname, pim, s.ver, is_cs=False, ico_im=iim))
                cids.append(cid)
            s.char_src = vsrc
            s.char_ids = tuple(cids)
            s.chars = recs
            s.char_ver = s.ver
            built_ps1 += 1
            if not has_native_bg:
                bg_fallback += 1
            continue
        fallback += 1
        if not has_native_bg:
            bg_fallback += 1
    print(f'PS1 chars assigned: {matched_ps2} native PS2 matches, {built_ps1} PS1-converted, {fallback} stand-in')
    print(f'PS1 BGs assigned: {bg_native_ps1} native PS1 (p5/p6), {bg_ps2_match} matched PS2 (p2..p4), {bg_fallback} stand-in')
