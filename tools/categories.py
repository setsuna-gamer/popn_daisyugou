"""Music select categories by series version (as in the arcade pop'n 14): definitions and icon pages.

pop'n 14 (CS) has 8 category kinds in the music select carousel:
  0 TV ANIME, 1 14 NEW, 2 Secret, 3 My Best, 4 Level, 5 Name, 6 RANDOM, 7 ee'MALL.
The merged game adds one kind per entry of CATEGORIES (kinds 8, 9, ...).  A song belongs to a new kind
when its category byte (a per-song table built by proto_stage3.py) equals the kind - 8.

Which category a song gets is decided by the version it first appeared in (`origin`): 1..13 or 'cs'.
pop'n 14's own songs stay in the existing kinds (14 NEW / ee'MALL / TV ANIME / ...), so their origin is
None.  Note: song record +0x34 is NOT the pop'n version; it selects the BEMANI crossover band
(1 DDR, 2 beatmania, 3 pop'n stage, 4 Mambo a GoGo, 5 GF/dm, 6 KEYBOARDMANIA, 7 IIDX, 8 DanceManiax,
9 beatmania III; sprite table 0x21f630, sheet 62).
"""
import io, math, os, struct, urllib.request
from PIL import Image, ImageDraw, ImageFont
from tex import csm

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ICON_DIR = os.path.join(ROOT, 'categoryimage', 'cropped', 'native')
CACHE_DIR = os.path.join(ROOT, 'build', 'cache')

# Fallback web logo URLs for pop'n 8..13, 15..20, and BEMANI when local categoryimage assets are absent.
# Each entry is a list of candidate URLs tried in order (RemyWiki primary, Fandom mirror).
FALLBACK_LOGO_URLS = {
    '8': [
        "https://remywiki.com/images/f/f5/Pop%27n_music_8_logo.png",
    ],
    '9': [
        "https://remywiki.com/images/9/96/Pop%27n_music_9_logo.png",
    ],
    '10': [
        "https://remywiki.com/images/e/ee/Pop%27n_music_10_logo.png",
    ],
    '11': [
        "https://remywiki.com/images/2/25/Pop%27n_music_11_logo.png",
    ],
    '12': [
        "https://remywiki.com/images/2/2d/Pop%27n_music_12_Iroha_logo.png",
    ],
    '13': [
        "https://remywiki.com/images/1/1b/Pop%27n_music_13_Carnival_logo.png",
    ],
    '15': [
        "https://remywiki.com/images/4/46/Pop%27n_15_logo.png",
    ],
    '16': [
        "https://remywiki.com/images/8/8e/Pop%27n_music_16_PARTY_logo.png",
    ],
    '17': [
        "https://remywiki.com/images/e/e8/Popn17logo.png",
    ],
    '18': [
        "https://remywiki.com/images/4/46/Pop%27n_music_18_Sengoku_Retsuden.png",
        "https://static.wikia.nocookie.net/popnmusic/images/b/b7/Pop%27n_music_18_Sengoku_Retsuden_logo.png/revision/latest",
    ],
    '19': [
        "https://remywiki.com/images/b/bd/Pop%27n_music_19_TUNE_STREET.png",
        "https://static.wikia.nocookie.net/popnmusic/images/b/ba/Pop%27n_music_19_TUNE_STREET_logo.png/revision/latest",
    ],
    '20': [
        "https://remywiki.com/images/b/bd/20_Fantasia_logo.png",
        "https://static.wikia.nocookie.net/popnmusic/images/c/c7/Pop%27n_Music_20_fantasia_logo.png/revision/latest",
    ],
    'bemani': [
        "https://remywiki.com/images/7/7a/BEMANI.png",
        "https://remywiki.com/images/e/e3/BEMANI_alt_logo.png",
    ],
}

# Fallback procedural badge themes: key -> (shape, bg_rgb, accent_rgb, text_rgb, main_label, sub_label)
_BADGE_THEMES = {
    '1-3':    ('round',  (255, 214,  51), (255, 110, 150), ( 30,  30,  40), '1~3',    "pop'n"),
    '4-5':    ('circle', (236,  48, 128), ( 76, 200,  70), (255, 255, 255), '4&5',    "pop'n"),
    '6-7':    ('pill',   ( 45, 165, 240), (255, 195,  40), (255, 255, 255), '6&7',    "pop'n"),
    '8':      ('circle', (245, 140,  40), (120, 205,  60), (255, 255, 255), '8',      'Sweet'),
    '9':      ('round',  (150,  80,  45), (240, 215, 175), (255, 255, 255), '9',      'cafe'),
    '10':     ('star',   (135,  45, 195), ( 95, 235,  65), (255, 255, 255), '10',     "pop'n"),
    '11':     ('circle', ( 35, 165, 195), (245, 125,  45), (255, 255, 255), '11',     'TRAVEL'),
    '12':     ('round',  (240, 125,  95), (255, 235, 215), ( 35,  70, 150), '12',     'IROHA'),
    '13':     ('shield', (195,  25,  55), (250, 215,  45), (255, 255, 255), '13',     'Carnival'),
    '15':     ('round',  (245, 185,  30), ( 60, 175,  75), ( 30,  30,  40), '15',     'ADVENTURE'),
    '16':     ('circle', (255, 105, 165), ( 70, 185, 255), (255, 255, 255), '16',     'PARTY'),
    '17':     ('round',  ( 80,  60, 160), (245, 200,  55), (255, 255, 255), '17',     'MOVIE'),
    '18':     ('shield', (175,  35,  35), (235, 195,  60), (255, 255, 255), '18',     'SENGOKU'),
    '19':     ('round',  ( 75, 175, 240), (255, 145,  55), (255, 255, 255), '19',     'TUNE ST.'),
    '20':     ('shield', ( 55, 165, 105), (245, 205,  70), (255, 255, 255), '20',     'fantasia'),
    'cs':     ('round',  (245, 175,  25), ( 70, 185,  55), (255, 255, 255), 'CS',     'HOME'),
    'bemani': ('pill',   ( 40, 110, 225), (250, 210,  45), (255, 255, 255), 'BEMANI', 'MUSIC'),
}

_FALLBACK_CACHE = {}


def _load_font(size):
    from fonts import find_all, SANS_BOLD, JP_BOLD
    for path in find_all('arialbd.ttf', 'impact.ttf', 'meiryob.ttc', *SANS_BOLD, *JP_BOLD):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _fetch_logo_icon(key, size=(130, 118)):
    """Download a version logo PNG (for 8..13, 15..20, bemani), center cutout on a transparent canvas, and cache."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f'cat_logo_v7_{key}.png')
    if os.path.exists(cache_path):
        try:
            return Image.open(cache_path).convert('RGBA')
        except Exception:
            pass
    raw_img = None
    for url in FALLBACK_LOGO_URLS.get(key, ()):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=15) as r:
                raw_img = Image.open(io.BytesIO(r.read())).convert('RGBA')
            break
        except Exception as e:
            print(f'  category fallback logo fetch failed ({key}, {url}): {e}')
    if raw_img is None:
        return None
    # If the logo has no transparency (opaque white corners), key out edge-connected white background
    alpha = raw_img.getchannel('A')
    if alpha.getextrema()[0] >= 250:
        import numpy as np
        from scipy import ndimage as ndi
        arr = np.array(raw_img)
        white = (arr[..., 0] >= 242) & (arr[..., 1] >= 242) & (arr[..., 2] >= 242)
        lab, _ = ndi.label(white)
        edge = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
        bg = np.isin(lab, edge[edge > 0])
        arr[bg, 3] = 0
        raw_img = Image.fromarray(arr, 'RGBA')
    bb = raw_img.getbbox()
    if bb:
        raw_img = raw_img.crop(bb)
    w, h = size
    sc = min(w / max(1, raw_img.width), h / max(1, raw_img.height))
    nw, nh = max(1, int(round(raw_img.width * sc))), max(1, int(round(raw_img.height * sc)))
    logo = raw_img.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(logo, ((w - nw) // 2, (h - nh) // 2))
    try:
        canvas.save(cache_path)
    except Exception:
        pass
    print(f'  category icon fallback [{key}]: fetched centered cutout logo {canvas.size} -> {cache_path}')
    return canvas


def cs_emblem(text='CS', color=(0, 150, 230, 255)):
    """キャラセレクトの作品表示の「CS」「TV」（純正の数字と同じ、太い書体・縁取り）。"""
    from PIL import ImageDraw, ImageFilter, ImageFont
    from fonts import pick, SERIF_BOLD, SANS_BOLD, JP_BOLD
    f = ImageFont.truetype(pick('georgiab.ttf', 'timesbd.ttf', 'arialbd.ttf', *SERIF_BOLD, *SANS_BOLD, *JP_BOLD), 168)
    m = Image.new('L', (420, 240), 0)
    d = ImageDraw.Draw(m)
    d.text((40, 10), text, font=f, fill=255, stroke_width=6, stroke_fill=255)
    black, edge = m.filter(ImageFilter.MaxFilter(41)), m.filter(ImageFilter.MaxFilter(17))
    im = Image.new('RGBA', m.size, (0, 0, 0, 0))
    for mask, col in ((black, (0, 0, 0, 255)), (edge, (255, 255, 255, 255)), (m, color)):
        im.paste(col, (0, 0), mask)
    return im.crop(im.getbbox())


def version_logo(ver_n):
    """キャラセレクトのバージョン表示に使う作品のタイトルロゴ（カテゴリ画像ではない）。
    ローカル categoryimage/logo/<n>.png を優先し、無ければ RemyWiki 等のロゴ（_fetch_logo_icon、build/cache に保存）。
    透明な余白は切り詰めて返す。取得できなければ None。"""
    p = os.path.join(ROOT, 'categoryimage', 'logo', '%d.png' % ver_n)
    im = None
    if os.path.exists(p):
        try:
            im = Image.open(p).convert('RGBA')
        except Exception:
            im = None
    if im is None:
        im = _fetch_logo_icon(str(ver_n))
    if im is None:
        return None
    bb = im.getbbox()
    return im.crop(bb) if bb else im


def _generate_badge_icon(key, size=(126, 118)):
    """Procedurally generate a clean pop'n-style category icon badge using Pillow."""
    w, h = size
    # Render at 2x and downsample with LANCZOS for crisp anti-aliased edges
    W, H = w * 2, h * 2
    if key == 'cs':
        # Asset-inspired CS home icon: green-bordered yellow-orange rounded square + orange house silhouette + "CS"
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((6, 6, W - 7, H - 7), radius=42, fill=(55, 175, 45, 255), outline=(18, 18, 22, 255), width=10)
        d.rounded_rectangle((18, 18, W - 19, H - 19), radius=32, fill=(250, 195, 25, 255), outline=(145, 225, 65, 255), width=6)
        # Subtle decorative dots in corners
        for dx, dy in ((44, 44), (W - 44, 44), (44, H - 44), (W - 44, H - 44)):
            d.ellipse((dx - 6, dy - 6, dx + 6, dy + 6), fill=(240, 145, 20, 200))
        # Cute house silhouette with chimney in warm orange-red
        hc = (232, 96, 24, 255)
        # Chimney
        d.rectangle((164, 44, 186, 86), fill=hc)
        # Roof triangle
        d.polygon([(W // 2, 34), (48, 110), (W - 48, 110)], fill=hc)
        # House body
        d.rounded_rectangle((68, 102, W - 68, 184), radius=10, fill=hc)
        # Small warm yellow window on the house
        d.rounded_rectangle((84, 116, 114, 144), radius=4, fill=(255, 220, 75, 255))
        # Bold white "CS" with thick dark outline along the lower half
        f_cs = _load_font(86)
        bb = d.textbbox((0, 0), 'CS', font=f_cs)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((W - tw) // 2 - bb[0], int(H * 0.68) - th // 2 - bb[1]), 'CS',
               font=f_cs, fill=(255, 255, 255, 255), stroke_width=10, stroke_fill=(24, 24, 28, 255))
        return im.resize((w, h), Image.LANCZOS)

    shape, bg, acc, fg, label, sub = _BADGE_THEMES.get(
        key, ('round', (90, 140, 220), (245, 210, 60), (255, 255, 255), key.upper(), '')
    )
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if shape == 'circle':
        d.ellipse((6, 6, W - 7, H - 7), fill=acc + (255,), outline=(18, 18, 22, 255), width=10)
        d.ellipse((22, 22, W - 23, H - 23), fill=bg + (255,), outline=(255, 255, 255, 255), width=6)
    elif shape == 'pill':
        r = H // 2 - 12
        d.rounded_rectangle((6, 14, W - 7, H - 15), radius=r, fill=acc + (255,), outline=(18, 18, 22, 255), width=10)
        d.rounded_rectangle((20, 28, W - 21, H - 29), radius=max(10, r - 14), fill=bg + (255,), outline=(255, 255, 255, 255), width=6)
    elif shape == 'star':
        cx, cy = W / 2, H / 2 + 4
        ro, ri = min(W, H) * 0.47, min(W, H) * 0.25
        pts = []
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            rad = ro if i % 2 == 0 else ri
            pts.append((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        d.polygon(pts, fill=bg + (255,), outline=(18, 18, 22, 255))
        # Thick black outer + accent inner border
        for off_w, col in ((10, (18, 18, 22, 255)), (5, acc + (255,))):
            d.line(pts + [pts[0]], fill=col, width=off_w, joint='curve')
    elif shape == 'shield':
        pts = [(24, 14), (W - 24, 14), (W - 20, int(H * 0.62)), (W // 2, H - 12), (20, int(H * 0.62))]
        d.polygon(pts, fill=bg + (255,), outline=(18, 18, 22, 255))
        d.line(pts + [pts[0]], fill=(18, 18, 22, 255), width=10, joint='curve')
        pts_in = [(36, 26), (W - 36, 26), (W - 32, int(H * 0.58)), (W // 2, H - 26), (32, int(H * 0.58))]
        d.line(pts_in + [pts_in[0]], fill=acc + (255,), width=6, joint='curve')
    else:  # 'round'
        d.rounded_rectangle((6, 6, W - 7, H - 7), radius=36, fill=acc + (255,), outline=(18, 18, 22, 255), width=10)
        d.rounded_rectangle((20, 20, W - 21, H - 21), radius=26, fill=bg + (255,), outline=(255, 255, 255, 255), width=6)

    # Fit main label
    main_sz = 96 if len(label) <= 2 else (72 if len(label) <= 3 else 46)
    f_main = _load_font(main_sz)
    bb = d.textbbox((0, 0), label, font=f_main)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    while tw > W - 56 and main_sz > 20:
        main_sz -= 4
        f_main = _load_font(main_sz)
        bb = d.textbbox((0, 0), label, font=f_main)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]

    cy_main = int(H * (0.43 if sub else 0.50))
    mx = (W - tw) // 2 - bb[0]
    my = cy_main - th // 2 - bb[1]
    stroke_col = (18, 18, 22, 255) if sum(fg) > 380 else (255, 255, 255, 255)
    d.text((mx, my), label, font=f_main, fill=fg + (255,), stroke_width=6, stroke_fill=stroke_col)

    if sub:
        f_sub = _load_font(28)
        sbb = d.textbbox((0, 0), sub, font=f_sub)
        stw, sth = sbb[2] - sbb[0], sbb[3] - sbb[1]
        sx = (W - stw) // 2 - sbb[0]
        sy = int(H * 0.74) - sth // 2 - sbb[1]
        d.text((sx, sy), sub, font=f_sub, fill=fg + (255,), stroke_width=4, stroke_fill=stroke_col)

    return im.resize((w, h), Image.LANCZOS)


# Raw logo URLs + digit crop boxes (x0, y0, x1, y1) for pop'n 1..7 composite category icons
_EARLY_LOGO_SPECS = {
    '1': ("https://remywiki.com/images/b/be/Pop%27n_music_logo.png",   (0, 0, 366, 144)),
    '2': ("https://remywiki.com/images/1/1e/Pop%27n_music_2_logo.png", (142, 74, 226, 162)),
    '3': ("https://remywiki.com/images/e/e3/Pop%27n_music_3_logo.png", (144, 72, 240, 182)),
    '4': ("https://remywiki.com/images/a/ac/Pop%27n_music_4_logo.png", (138, 72, 250, 196)),
    '5': ("https://remywiki.com/images/f/fe/Pop%27n_music_5_logo.png", (144, 80, 250, 200)),
    '6': ("https://remywiki.com/images/a/a8/Pop%27n_music_6_logo.png", (130, 72, 246, 196)),
    '7': ("https://remywiki.com/images/f/f2/Pop%27n_music_7_logo.png", (138, 74, 260, 198)),
}


def _clean_early_digit(ver_key, sub):
    """Precisely isolate the digit + its white/navy outline, removing adjacent pop'n music logo fragments."""
    import numpy as np
    from scipy import ndimage as ndi
    arr = np.array(sub)
    r, g, b, a = arr[..., 0].astype(int), arr[..., 1].astype(int), arr[..., 2].astype(int), arr[..., 3]
    vis = a > 20
    H, W = a.shape
    ys, xs = np.mgrid[0:H, 0:W]

    if ver_key == '2':
        # Duck-shaped '2': remove top-edge pop'n music yellow/outline & right-top katakana fragment
        keep = vis.copy()
        keep[(ys < 18) & (xs < 22)] = False
        keep[(ys < 24) & (xs > W - 18)] = False
        keep[(ys < 8)] = False
        # Keep only the largest connected component (the duck '2')
        lab, n = ndi.label(keep)
        if n > 1:
            sz = np.bincount(lab.ravel()); sz[0] = 0
            keep = lab == sz.argmax()
        arr[~keep, 3] = 0
        return Image.fromarray(arr, 'RGBA')

    # Color-guided core detection for 3..7 (each digit has a distinct saturated fill color)
    if ver_key == '3':
        # Orange fill of '3'
        core = vis & (r > 175) & (g < 155) & (b < 85) & (ys >= 10)
        dil = 8
    elif ver_key == '4':
        # Green/lime fill of '4'
        core = vis & (g > r + 10) & (g > b + 25) & (ys >= 10)
        dil = 9
    elif ver_key == '5':
        # Magenta/pink glittery fill of '5' (excludes green burst & top blue swoosh)
        core = vis & (r > 145) & (b > 70) & (g < 135) & (ys >= 12)
        dil = 9
    elif ver_key == '6':
        # Pink/coral/orange gradient fill of '6'
        core = vis & (r > 175) & (g < 155) & (ys >= 10)
        dil = 9
    elif ver_key == '7':
        # Red fill of '7' + yellow 'seven' badge on lower-right
        red7 = vis & (r > 165) & (g < 85) & (b < 85) & (ys >= 12)
        seven = vis & (ys >= 26) & (xs >= int(W * 0.52)) & (r > 180) & (g > 150) & (b < 90)
        core = red7 | seven
        dil = 9
    else:
        return sub

    if not core.any():
        return sub
    # Keep significant core blobs, fill internal holes (e.g. loop of 4/6/5), then dilate to keep white+navy outline
    lab, n = ndi.label(core)
    if n > 1:
        sz = np.bincount(lab.ravel()); sz[0] = 0
        core = np.isin(lab, np.nonzero(sz >= 25)[0])
    core = ndi.binary_fill_holes(core)
    disk = np.hypot(*np.mgrid[-dil:dil + 1, -dil:dil + 1]) <= dil + 0.2
    mask = ndi.binary_dilation(core, structure=disk) & vis
    # Keep largest connected component to drop any detached stray pixels
    lab2, n2 = ndi.label(mask)
    if n2 > 1:
        sz2 = np.bincount(lab2.ravel()); sz2[0] = 0
        mask = lab2 == sz2.argmax()
    arr[~mask, 3] = 0
    return Image.fromarray(arr, 'RGBA')


def _fetch_early_digit(ver_key):
    """Fetch a pop'n 1..7 logo from RemyWiki and cleanly isolate its digit (or full logo for '1')."""
    url, box = _EARLY_LOGO_SPECS[ver_key]
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as r:
            im = Image.open(io.BytesIO(r.read())).convert('RGBA')
    except Exception as e:
        print(f'  category fallback early logo fetch failed ({ver_key}): {e}')
        return None
    sub = im.crop(box)
    if ver_key != '1':
        sub = _clean_early_digit(ver_key, sub)
    bb = sub.getbbox()
    return sub.crop(bb) if bb else sub


def _fit_paste(canvas, im, cx, cy, max_w, max_h):
    sc = min(max_w / max(1, im.width), max_h / max(1, im.height))
    nw, nh = max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))
    r = im.resize((nw, nh), Image.LANCZOS)
    canvas.alpha_composite(r, (int(cx - nw // 2), int(cy - nh // 2)))


def _build_early_composite_icon(key):
    """Build 1-3, 4-5, or 6-7 category icon using asset-inspired backgrounds + official logo digits."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, f'cat_logo_v7_{key}.png')
    if os.path.exists(cache_path):
        try:
            return Image.open(cache_path).convert('RGBA')
        except Exception:
            pass

    if key == '1-3':
        logo1, d2, d3 = _fetch_early_digit('1'), _fetch_early_digit('2'), _fetch_early_digit('3')
        if not (d2 and d3):
            return None
        w, h = 130, 118
        W, H = w * 2, h * 2
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # White rounded card with pastel rainbow stripes (inspired by 1-3 asset)
        d.rounded_rectangle((8, 8, W - 9, H - 9), radius=24, fill=(255, 255, 255, 255), outline=(18, 18, 22, 255), width=10)
        stripes = [(255, 195, 220), (210, 190, 255), (170, 230, 255), (190, 245, 175), (255, 245, 160)]
        sy0, sh = 24, 34
        for i, col in enumerate(stripes):
            d.rectangle((22, sy0 + i * sh, W - 23, min(H - 23, sy0 + (i + 1) * sh)), fill=col + (255,))
        # Re-draw inner white frame border neatly
        d.rounded_rectangle((14, 14, W - 15, H - 15), radius=20, outline=(255, 255, 255, 255), width=8)
        d.rounded_rectangle((8, 8, W - 9, H - 9), radius=24, outline=(18, 18, 22, 255), width=10)
        if logo1:
            _fit_paste(im, logo1, W // 2, 74, W - 44, 78)
        # Draw "1" in matching yellow + navy outline on the left, then official logo "2" and "3"
        f1 = _load_font(82)
        bb = d.textbbox((0, 0), '1', font=f1)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text((58 - tw // 2 - bb[0], 164 - th // 2 - bb[1]), '1', font=f1,
               fill=(255, 235, 45, 255), stroke_width=8, stroke_fill=(20, 45, 140, 255))
        _fit_paste(im, d2, 130, 166, 70, 84)
        _fit_paste(im, d3, 198, 166, 70, 84)
        out = im.resize((w, h), Image.LANCZOS)

    elif key == '4-5':
        d4, d5 = _fetch_early_digit('4'), _fetch_early_digit('5')
        if not (d4 and d5):
            return None
        w, h = 126, 118
        W, H = w * 2, h * 2
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        # Diagonal green/pink split circle (inspired by 4-5 asset)
        base = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        bd = ImageDraw.Draw(base)
        bd.polygon([(0, 0), (W, 0), (0, H)], fill=(55, 195, 60, 255))
        bd.polygon([(W, 0), (W, H), (0, H)], fill=(240, 40, 125, 255))
        mask = Image.new('L', (W, H), 0)
        ImageDraw.Draw(mask).ellipse((20, 14, W - 21, H - 15), fill=255)
        d = ImageDraw.Draw(im)
        d.ellipse((8, 4, W - 9, H - 5), fill=(250, 225, 40, 255), outline=(18, 18, 22, 255), width=10)
        im.paste(base, (0, 0), mask)
        d.ellipse((20, 14, W - 21, H - 15), outline=(250, 225, 40, 255), width=8)
        d.ellipse((8, 4, W - 9, H - 5), outline=(18, 18, 22, 255), width=10)
        # Official "4" top-left, official "5" bottom-right, subtle "pop'n" diagonally in middle
        _fit_paste(im, d4, 84, 78, 92, 92)
        _fit_paste(im, d5, 168, 158, 94, 94)
        out = im.resize((w, h), Image.LANCZOS)

    elif key == '6-7':
        d6, d7 = _fetch_early_digit('6'), _fetch_early_digit('7')
        if not (d6 and d7):
            return None
        w, h = 130, 118
        W, H = w * 2, h * 2
        im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # Rainbow arch + fluffy white cloud at bottom (inspired by 6-7 asset)
        cx, cy = W // 2, int(H * 0.72)
        d.pieslice((cx - 122, cy - 156, cx + 122, cy + 156), 180, 360, fill=(18, 18, 22, 255))
        rainbow = [(235, 35, 45), (250, 145, 25), (255, 225, 35), (55, 195, 70), (35, 140, 240)]
        for i, col in enumerate(rainbow):
            rx, ry = 112 - i * 16, 146 - i * 18
            if rx > 10 and ry > 10:
                d.pieslice((cx - rx, cy - ry, cx + rx, cy + ry), 180, 360, fill=col + (255,))
        # Inner sky cutout under rainbow
        d.pieslice((cx - 34, cy - 58, cx + 34, cy + 58), 180, 360, fill=(255, 255, 255, 255))
        # White cloud silhouette at the bottom with black outline
        puffs = [(66, 178, 52), (118, 164, 56), (168, 168, 54), (210, 180, 48)]
        for px, py, pr in puffs:
            d.ellipse((px - pr - 8, py - pr - 8, px + pr + 8, py + pr + 8), fill=(18, 18, 22, 255))
        d.rounded_rectangle((18, 166, W - 19, H - 10), radius=34, fill=(18, 18, 22, 255))
        for px, py, pr in puffs:
            d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=(255, 255, 255, 255))
        d.rounded_rectangle((26, 172, W - 27, H - 18), radius=28, fill=(255, 255, 255, 255))
        # Official "6" + "&" + official "7" across the cloud/rainbow
        _fit_paste(im, d6, 74, 152, 92, 108)
        f_amp = _load_font(54)
        abb = d.textbbox((0, 0), '&', font=f_amp)
        atw, ath = abb[2] - abb[0], abb[3] - abb[1]
        d.text((136 - atw // 2 - abb[0], 162 - ath // 2 - abb[1]), '&', font=f_amp,
               fill=(35, 115, 235, 255), stroke_width=6, stroke_fill=(255, 255, 255, 255))
        _fit_paste(im, d7, 198, 152, 96, 108)
        out = im.resize((w, h), Image.LANCZOS)
    else:
        return None

    try:
        out.save(cache_path)
    except Exception:
        pass
    print(f'  category icon fallback [{key}]: built composite with official logo digits {out.size} -> {cache_path}')
    return out


def _load_icon(key, fn):
    """Load local native category icon if present; otherwise fall back to web logo / composite / generated badge."""
    p = os.path.join(ICON_DIR, fn)
    if os.path.exists(p):
        return Image.open(p).convert('RGBA')
    if key in _FALLBACK_CACHE:
        return _FALLBACK_CACHE[key].copy()
    im = None
    if key in ('1-3', '4-5', '6-7'):
        im = _build_early_composite_icon(key)
    elif key in FALLBACK_LOGO_URLS:
        im = _fetch_logo_icon(key)
    if im is None:
        im = _generate_badge_icon(key)
        print(f'  category icon fallback [{key}]: generated badge {im.size}')
    _FALLBACK_CACHE[key] = im
    return im.copy()

# (key, versions, icon file)
CATEGORIES = [
    ('1-3', (1, 2, 3), '1-3.png'),
    ('4-5', (4, 5), '4-5.png'),
    ('6-7', (6, 7), '6-7.png'),
    ('8', (8,), '8.png'),
    ('9', (9,), '9.png'),
    ('10', (10,), '10.png'),
    ('11', (11,), '11.png'),
    ('12', (12,), '12.png'),
    ('13', (13,), '13.png'),
    ('15', (15,), '15.png'),
    ('16', (16,), '16.png'),
    ('17', (17,), '17.png'),
    ('18', (18,), '18.png'),
    ('19', (19,), '19.png'),
    ('20', (20,), '20.png'),
    ('cs', ('cs',), 'cs.png'),
    ('bemani', (), 'bemani.png'),        # crossover songs (record +0x34 = 1..9), see proto_stage3
]
NONE = 0xff                                    # category byte of songs in no version category


def category_of(origin):
    """origin: 1..13, 15, 'cs' or None -> category index or NONE."""
    for k, (_, vers, _) in enumerate(CATEGORIES):
        if origin in vers:
            return k
    return NONE


def icons(height):
    """The category icons scaled to the given height (RGBA)."""
    out = []
    for key, _, fn in CATEGORIES:
        im = _load_icon(key, fn)
        w = max(1, round(im.width * height / im.height))
        out.append(im.resize((w, height), Image.LANCZOS))
    return out


def _layout(ims, x0, y0, x1, y1):
    rects, x, y, row_h = [], x0, y0, 0
    for im in ims:
        if x + im.width > x1:
            x, y, row_h = x0, y + row_h + 2, 0
        assert y + im.height <= y1, 'icons do not fit'
        rects.append((x, y, im.width, im.height))
        x += im.width + 2; row_h = max(row_h, im.height)
    return rects


def _free_slots(page, n):
    """Free n palette slots of a page by merging its closest colours (pixels are remapped)."""
    used = sorted(set(page.px))
    clear = [i for i in range(256) if page.pal[i][3] == 0 and i in used] or             [i for i in range(256) if page.pal[i][3] == 0]
    act = [i for i in used if page.pal[i][3] != 0]
    unused = [i for i in range(256) if i not in used and i not in clear[:1]]
    remap = {}
    free = list(unused)
    d = lambda a, b: sum((page.pal[a][k] - page.pal[b][k]) ** 2 for k in range(4))
    worst = 0
    while len(free) < n:
        best = None
        for ai in range(len(act)):
            for bi in range(ai + 1, len(act)):
                v = d(act[ai], act[bi])
                if best is None or v < best[0]:
                    best = (v, ai, bi)
        v, ai, bi = best
        keep, drop = act[ai], act[bi]
        remap[drop] = keep; act.pop(bi); free.append(drop); worst = max(worst, v)
    for k, v in list(remap.items()):            # follow chains
        while v in remap:
            v = remap[v]
        remap[k] = v
    page.px = bytearray(remap.get(i, i) for i in page.px)
    return free[:n], (clear[0] if clear else None), worst


def add_icons(subs, sdef, page_no, area, height, ncolors=80):
    """Put the category icons into a free area (x0, y0, x1, y1, page coordinates) of an existing texture
    page (subs[page_no]); returns the new sprite numbers.  The page palette gets ncolors slots for the icons
    by merging its closest colours; icon pixels are opaque (alpha 0x80) or clear like the game's icons."""
    from tex import Page
    page = Page(subs[page_no])
    x0, y0, x1, y1 = area
    bg = page.px[y0 * page.w + x0]
    assert all(page.px[y * page.w + x] == bg for y in range(y0, y1) for x in range(x0, x1)), 'area not free'
    base = (page_no - 1) * 512
    # (the sprite table also holds non-rect records, so only the pixels are checked: the area is one colour)
    ims = icons(height)
    rects = _layout(ims, x0, y0, x1, y1)
    slots, clear, worst = _free_slots(page, ncolors + (0 if any(p[3] == 0 for p in page.pal) else 1))
    raw = bytearray(page.raw_pal)
    if clear is None:
        clear = slots.pop(); page.pal[clear] = (0, 0, 0, 0)
        raw[csm(clear) * 4:csm(clear) * 4 + 4] = bytes(4)
    # one palette for all icons: opaque pixels only
    strip = Image.new('RGB', (sum(im.width for im in ims), height))
    xx = 0
    for im in ims:
        strip.paste(im.convert('RGB'), (xx, 0)); xx += im.width
    q = strip.quantize(ncolors, method=Image.Quantize.MEDIANCUT)
    qpal = (q.getpalette() + [0] * (3 * ncolors))[:3 * ncolors]      # 色が少ない絵ではパレットが短い
    for k, slot in enumerate(slots[:ncolors]):
        c = tuple(qpal[3 * k:3 * k + 3]) + (0x80,)
        page.pal[slot] = c
        raw[csm(slot) * 4:csm(slot) * 4 + 4] = bytes(c)
    page.raw_pal = bytes(raw)
    qpx = q.tobytes(); xx = 0
    for im, (rx, ry, rw, rh) in zip(ims, rects):
        a = im.getchannel('A').tobytes()
        for y in range(rh):
            for x in range(rw):
                page.px[(ry + y) * page.w + rx + x] = slots[qpx[y * strip.width + xx + x]] if a[y * rw + x] >= 0x80 else clear
        xx += im.width
    subs[page_no] = page.bytes()
    ids = [sdef.append((rx, base + ry, rw, rh)) for rx, ry, rw, rh in rects]
    subs[0] = bytes(sdef.d)
    print('  icons on page %d at y %d..%d, palette merge distance <= %d' % (page_no, y0, y1, worst ** 0.5))
    return ids


def icons_native(scale=1.0):
    """The category icons at the size of the game's own carousel icons (as cropped, RGBA), times scale."""
    out = []
    for key, _, fn in CATEGORIES:
        im = _load_icon(key, fn)
        if scale != 1.0:
            im = im.resize((int(im.width * scale + .5), int(im.height * scale + .5)), Image.LANCZOS)
        out.append(im)
    return out


def _shelf(items, area):
    """Shelf-pack (k, image) items into area (x0, y0, x1, y1); returns {k: rect} (asserts that all fit)."""
    x0, y0, x1, y1 = area
    placed, x, y, row_h = {}, x0, y0, 0
    for k, im in items:
        if x + im.width > x1:
            x, y, row_h = x0, y + row_h + 2, 0
        assert x + im.width <= x1 and y + im.height <= y1, 'icon %s does not fit into %s' % (k, area)
        placed[k] = (x, y, im.width, im.height)
        x += im.width + 2; row_h = max(row_h, im.height)
    return placed


def place_icons(subs, sdef, page_no, spec, ncolors=80):
    """Put (k, image) items into free areas of page subs[page_no]; spec: [(area, items)].  One palette for
    all of them (ncolors slots freed by merging the page's closest colours).  Returns {k: sprite}."""
    from tex import Page
    page = Page(subs[page_no])
    for (x0, y0, x1, y1), _ in spec:
        bg = page.px[y0 * page.w + x0]
        assert all(page.px[y * page.w + x] == bg for y in range(y0, y1) for x in range(x0, x1)),             'page %d area %s not free' % (page_no, (x0, y0, x1, y1))
    placed, items = {}, [it for _, its in spec for it in its]
    for area, its in spec:
        placed.update(_shelf(its, area))
    base = (page_no - 1) * 512
    ims = [im for k, im in items if k in placed]
    keys = [k for k, im in items if k in placed]
    slots, clear, worst = _free_slots(page, ncolors + (0 if any(p[3] == 0 for p in page.pal) else 1))
    raw = bytearray(page.raw_pal)
    if clear is None:
        clear = slots.pop(); page.pal[clear] = (0, 0, 0, 0)
        raw[csm(clear) * 4:csm(clear) * 4 + 4] = bytes(4)
    strip = Image.new('RGB', (sum(im.width for im in ims), max(im.height for im in ims)))
    xx = 0
    for im in ims:
        strip.paste(im.convert('RGB'), (xx, 0)); xx += im.width
    q = strip.quantize(ncolors, method=Image.Quantize.MEDIANCUT)
    qpal = (q.getpalette() + [0] * (3 * ncolors))[:3 * ncolors]      # 色が少ない絵ではパレットが短い
    for k, slot in enumerate(slots[:ncolors]):
        c = tuple(qpal[3 * k:3 * k + 3]) + (0x80,)
        page.pal[slot] = c
        raw[csm(slot) * 4:csm(slot) * 4 + 4] = bytes(c)
    page.raw_pal = bytes(raw)
    qpx = q.tobytes(); xx = 0; ids = {}
    for k, im in zip(keys, ims):
        rx, ry, rw, rh = placed[k]
        a = im.getchannel('A').tobytes()
        for y in range(rh):
            for x in range(rw):
                page.px[(ry + y) * page.w + rx + x] = slots[qpx[y * strip.width + xx + x]] if a[y * rw + x] >= 0x80 else clear
        xx += im.width
        ids[k] = sdef.append((rx, base + ry, rw, rh))
    subs[page_no] = page.bytes()
    subs[0] = bytes(sdef.d)
    print('  %d icons on page %d, palette merge distance <= %d' % (len(ids), page_no, worst ** 0.5))
    return ids
