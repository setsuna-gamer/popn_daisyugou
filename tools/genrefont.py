"""Music select list names (genre) in unified pop'n 12-14 style lettering.

pop'n 12-14 draw each list name as a 104x26 image in a clean heavy gothic font (upright, slightly
condensed horizontally to ~83%, glyphs on rows ~5-19, centred, squeezed to <=96 px when longer than
the slot).  pop'n 11 used a heavier slanted font, pop'n 10 used different lettering, and older games
have no list images at all, so pop'n 11 and older are redrawn here with a single unified font
(Noto Sans JP Heavy, 4x supersampled and condensed horizontally to match pop'n 14's native sprites)
so every character — katakana, small kana, hiragana, kanji, digits, Latin letters and symbols — shares
the same stroke weight, baseline and kerning.
"""
import os
import unicodedata
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fonts import pick, find_all, JP_BOLD, SANS_BOLD

W, H = 104, 26                                     # list name sprite size
MAXW = 96                                          # native pop'n 14 max ink width before squeezing
NOTO = (find_all('NotoSansJP-VF.ttf', 'NotoSansJP[wght].ttf') or ['NotoSansJP-VF.ttf'])[0]   # 太さを変えられる版。なければ FONT
FONT = pick('HGSoeiKakugothicUB_X0213(04).ttc', 'YuGothB.ttc', 'meiryob.ttc', 'BIZ-UDGothicB.ttc', 'msgothic.ttc', *JP_BOLD)
SUPERSAMPLE = 4
GENRE_WEIGHT = 880
GENRE_SIZE = 14.5
GENRE_XSCALE = 0.83
GENRE_GAMMA = 0.90
GENRE_YBASE = 18.8                                 # baseline row of katakana (matches native 14 rows 6..19)


# Shift-JIS（ゲームの文字列）にない字の代用。表示用の画像は元の字で描く（pop'n 3 も「和你一起走」を「和称一起走」と表記）
CP932_LOOKALIKE = {'你': '称'}


def to_cp932(text):
    """ゲームの文字列用に cp932 へ。表せない字は見た目の近い字（CP932_LOOKALIKE）、それもなければ「・」。"""
    out = []
    for c in text:
        try:
            c.encode('cp932')
            out.append(c)
        except UnicodeEncodeError:
            out.append(CP932_LOOKALIKE.get(c, '・'))
    return ''.join(out).encode('cp932')


# 漢字・ひらがなを含むジャンル名の読み（名前順の並べ替え用）。pop'n 14 は曲のレコードのジャンル名の文字列（+0）で
# 名前順に並べるので、漢字のままだと漢字の文字コード順の位置に固まる（ユーザー指摘: 聖闘士星矢は「セ」に来るべき）。
# 一覧に出る画像は元の表記のまま描き、レコードの文字列だけ読みにする
GENRE_READING = {
    '島唄': 'シマウタ', 'ポップン体操': 'ポップンタイソウ', 'むかしばなし': 'ムカシバナシ', '仮面ライダー': 'カメンライダー',
    'キン肉マン': 'キンニクマン', 'すきすきソング': 'スキスキソング', '魔女っ子メグ': 'マジョッコメグ',
    'ニンジャ卍ヒーロー': 'ニンジャマンジヒーロー', '昭和ブギウギ': 'ショウワブギウギ', '大河ドラマ': 'タイガドラマ',
    'Ａ．Ｉ．おばあちゃん': 'Ａ．Ｉ．オバアチャン', '昭和ワルツ': 'ショウワワルツ', '浪速っ子ブギ': 'ナニワッコブギ',
    '和風プログレッシブ': 'ワフウプログレッシブ', '忍者メタル': 'ニンジャメタル', 'ハイスピード幻想チューン': 'ハイスピードゲンソウチューン',
    '亜空間ジャズ': 'アクウカンジャズ', '彗星ＲＡＶＥ': 'スイセイＲＡＶＥ', 'おしゃまスウィング': 'オシャマスウィング',
    '胸キュン☆マレット': 'ムネキュン☆マレット', '交響的物語': 'コウキョウテキモノガタリ', '撫子ロック': 'ナデシコロック',
    'エレキ族': 'エレキゾク', '夏休み': 'ナツヤスミ', '青春ロック': 'セイシュンロック', '超中華流行歌曲': 'チョウチュウカリュウコウカキョク',
    '近代絶頂音楽': 'キンダイゼッチョウオンガク', '悪魔城ドラキュラ': 'アクマジョウドラキュラ', '暗黒サイケデリック': 'アンコクサイケデリック',
    '愛をとりもどせ！！': 'アイヲトリモドセ！！', '創聖のアクエリオン': 'ソウセイノアクエリオン', '風吹けば恋': 'カゼフケバコイ',
    '嘘': 'ウソ', '暴れん坊将軍': 'アバレンボウショウグン', '魔法使いサリー': 'マホウツカイサリー',
    'ひみつのアッコちゃん': 'ヒミツノアッコチャン', 'ゲゲゲの鬼太郎': 'ゲゲゲノキタロウ', 'カランコロンの歌': 'カランコロンノウタ',
    '銀河鉄道９９９': 'ギンガテツドウ９９９', '花の子ルンルン': 'ハナノコルンルン', 'アラレちゃん': 'アラレチャン',
    'キン肉マンＧｏＦｉｇｈｔ！': 'キンニクマンＧｏＦｉｇｈｔ！', '聖闘士星矢': 'セイントセイヤ',
    'わらの中の七面鳥': 'ワラノナカノシチメンチョウ',
}


def sort_genre(genre_bytes):
    """レコードに書くジャンル名（名前順の並べ替えに使われる）: 漢字は GENRE_READING の読み、ひらがなはカタカナに。
    表にない漢字はそのまま（ビルドのログに出す）。"""
    g = genre_bytes.decode('cp932')
    r = GENRE_READING.get(g)
    if r is None:
        r = ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in g)
    return full(r).encode('cp932')


def full(text):
    """Half-width forms -> full-width, as the list strings of pop'n 11-14."""
    return unicodedata.normalize('NFKC', text).translate(
        {c: c + 0xfee0 for c in range(0x21, 0x7f)}).replace(' ', '\u3000')


def shown(text):
    """The text as drawn: Latin letters, digits and signs half-width (pop'n 14: \uff2a\uff0d\u30e9\u30c3\u30d7\uff18\uff10\u2019\uff33 -> J-\u30e9\u30c3\u30d780'S)."""
    return unicodedata.normalize('NFKC', text).replace('\u2019', "'")


_genre_font = None
_genre_ref_bot = None


def _load_genre_font():
    global _genre_font, _genre_ref_bot
    if _genre_font is None:
        sz = int(round(GENRE_SIZE * SUPERSAMPLE))
        if os.path.exists(NOTO):
            fnt = ImageFont.truetype(NOTO, sz)
            try:
                fnt.set_variation_by_axes([GENRE_WEIGHT])
            except Exception:
                pass
        else:
            fnt = ImageFont.truetype(FONT, sz)
        _genre_font = fnt
        _genre_ref_bot = fnt.getbbox('アイウエオ')[3]
    return _genre_font, _genre_ref_bot


def cut(samples):
    """Kept for API compatibility; render() draws all characters with the unified gothic font."""
    return {}


def render(text, glyphs=None):
    """A list name image (RGBA, W x H, white on black) for text."""
    fnt, ref_bot = _load_genre_font()
    t = shown(text)
    bb = fnt.getbbox(t) if t else None
    if not bb:
        return Image.new('RGBA', (W, H), (0, 0, 0, 255))
    S = SUPERSAMPLE
    tw = max(1, bb[2] - bb[0])
    pad = 8 * S
    im = Image.new('L', (tw + 2 * pad, H * S), 0)
    y_draw = int(round(GENRE_YBASE * S)) - ref_bot
    ImageDraw.Draw(im).text((pad - bb[0], y_draw), t, fill=255, font=fnt)
    a = np.asarray(im)
    cols = np.nonzero(a.max(axis=0) > 10)[0]
    if not len(cols):
        return Image.new('RGBA', (W, H), (0, 0, 0, 255))
    crop = Image.fromarray(a[:, cols[0]:cols[-1] + 1])
    new_w = min(MAXW, max(1, int(round(crop.width * GENRE_XSCALE / S))))
    resized = crop.resize((new_w, H), Image.Resampling.LANCZOS)
    arr = np.asarray(resized, dtype=np.float32) / 255.0
    arr = np.clip(arr ** GENRE_GAMMA, 0.0, 1.0)
    out = np.zeros((H, W), np.uint8)
    x0 = (W - new_w) // 2
    out[:, x0:x0 + new_w] = np.round(arr * 255).astype(np.uint8)
    return Image.fromarray(out, 'L').convert('RGBA')


# 曲名の字形がないときに使うフォント（順に試す）。HG 創英角ゴシックには「Ə」等がない
TITLE_FALLBACK_FONTS = [NOTO] + find_all('arialbd.ttf', 'seguisb.ttf', *SANS_BOLD)


def _has_glyphs(font, text):
    """text の全文字に字形があるか（字形のない文字は .notdef の絵になるので、私用領域の文字の絵と比べる）。"""
    nd = font.getmask(chr(0xe000))
    nd_key = (nd.size, bytes(nd))
    for c in set(text):
        if c.isspace():
            continue
        m = font.getmask(c)
        if (m.size, bytes(m)) == nd_key or m.getbbox() is None:
            return False
    return True


def render_title(text, w=180, h=18, size=15):
    """A play-screen title for a game without title images: white text on black, squeezed to w.
    字形のない文字を含むときは TITLE_FALLBACK_FONTS の中で全部の字形を持つフォントで描く（PMP2 の「uƏn」等）。"""
    font = ImageFont.truetype(FONT, size)
    t = unicodedata.normalize('NFKC', text)
    if not _has_glyphs(font, t):
        for fp in TITLE_FALLBACK_FONTS:
            try:
                f2 = ImageFont.truetype(fp, size)
            except OSError:
                continue
            if _has_glyphs(f2, t):
                font = f2
                break
    l, t0, r, b = font.getbbox(t)
    im = Image.new('L', (max(1, r - l + 2), h))
    ImageDraw.Draw(im).text((1 - l, (h - (b - t0)) // 2 - t0), t, fill=255, font=font)
    if im.width > w - 4:
        im = im.resize((w - 4, h), Image.LANCZOS)
    canvas = Image.new('L', (w, h))
    canvas.paste(im, ((w - im.width) // 2, 0))
    return canvas.convert('RGBA')
