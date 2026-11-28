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

W, H = 104, 26                                     # list name sprite size
MAXW = 96                                          # native pop'n 14 max ink width before squeezing
NOTO = r'C:\Windows\Fonts\NotoSansJP-VF.ttf'
FONT = r'C:\Windows\Fonts\HGSoeiKakugothicUB_X0213(04).ttc'
SUPERSAMPLE = 4
GENRE_WEIGHT = 880
GENRE_SIZE = 14.5
GENRE_XSCALE = 0.83
GENRE_GAMMA = 0.90
GENRE_YBASE = 18.8                                 # baseline row of katakana (matches native 14 rows 6..19)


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


def render_title(text, w=180, h=18, size=15):
    """A play-screen title for a game without title images: white text on black, squeezed to w."""
    font = ImageFont.truetype(FONT, size)
    t = unicodedata.normalize('NFKC', text)
    l, t0, r, b = font.getbbox(t)
    im = Image.new('L', (max(1, r - l + 2), h))
    ImageDraw.Draw(im).text((1 - l, (h - (b - t0)) // 2 - t0), t, fill=255, font=font)
    if im.width > w - 4:
        im = im.resize((w - 4, h), Image.LANCZOS)
    canvas = Image.new('L', (w, h))
    canvas.paste(im, ((w - im.width) // 2, 0))
    return canvas.convert('RGBA')
