"""Song banner resolver: local assets -> RemyWiki auto-fetch (cached) -> official in-game fallback.

Modes (controlled via set_mode() or proto_stage3.py CLI flags):
  - 'auto' (default): use local assets/banners* if present; otherwise fetch from RemyWiki
                      (cached in build/cache/remy_banners/) and fall back to in-game data.
  - 'remy'          : always prefer RemyWiki (cached in build/cache/remy_banners/), ignoring
                      local assets/banners*, and fall back to in-game data if not found.
  - 'official'      : skip local assets/banners* and RemyWiki; always use the official
                      in-game banner / genre logo from the source ISO.
"""
import io
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CACHE_DIR = os.path.join(ROOT, 'build', 'cache', 'remy_banners')

# 'auto' | 'remy' | 'official'
MODE = 'auto'

_MISS_SENTINEL = '.miss'
_MEM_CACHE = {}


def set_mode(mode):
    global MODE
    assert mode in ('auto', 'remy', 'official'), f'invalid banner mode: {mode}'
    MODE = mode


def _fit_244x58(im):
    """Normalize a 246x60 (1px bordered) or arbitrary banner image to 244x58 RGBA."""
    im = im.convert('RGBA')
    if im.size != (244, 58):
        l, t = (im.width - 244) // 2, (im.height - 58) // 2
        if l >= 0 and t >= 0 and im.width <= 260 and im.height <= 70:
            im = im.crop((l, t, l + 244, t + 58))
        else:
            im = im.resize((244, 58), Image.LANCZOS)
    return im


def _api(params):
    url = 'https://remywiki.com/api.php?' + urllib.parse.urlencode({**params, 'format': 'json'})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode('utf-8'))


def _norm_text(s):
    if isinstance(s, bytes):
        s = s.decode('cp932', 'replace')
    s = unicodedata.normalize('NFKC', s or '').strip()
    s = s.replace('～', '~').replace('－', '-').replace('’', "'")
    return s


def _find_remy_banner_url(ver, title, genre):
    """Resolve a song's pop'n music banner URL on RemyWiki via MediaWiki API."""
    t = _norm_text(title)
    g = _norm_text(genre)
    queries = []
    if t:
        queries.append(f'"{t}" "pop\'n"')
        queries.append(t)
    if g and g != t:
        queries.append(f'"{g}" "pop\'n"')

    candidates = []
    for q in queries:
        try:
            d = _api({'action': 'query', 'list': 'search', 'srsearch': q, 'srlimit': 5})
        except Exception as e:
            print(f'  remybanners search failed ({t}): {e}')
            return None
        for hit in d.get('query', {}).get('search', []):
            pt = hit['title']
            if pt not in candidates and not pt.startswith(('AC ', 'CS ', "Pop'n music ", 'Category:', 'File:')):
                candidates.append(pt)
        if len(candidates) >= 3:
            break
    if not candidates:
        return None

    try:
        d = _api({
            'action': 'query',
            'titles': '|'.join(candidates[:3]),
            'prop': 'images',
            'imlimit': 50,
        })
    except Exception:
        return None

    img_titles = []
    for p in d.get('query', {}).get('pages', {}).values():
        for im in p.get('images', []):
            nm = im['title']
            low = nm.lower()
            if low.endswith(('.png', '.jpg', '.gif')) and nm not in img_titles:
                if not any(bad in low for bad in ('logo', 'jacket', 'ost', 'soundtrack', 'icon', 'character', 'sprite')):
                    img_titles.append(nm)
    if not img_titles:
        return None

    try:
        d2 = _api({
            'action': 'query',
            'titles': '|'.join(img_titles[:30]),
            'prop': 'imageinfo',
            'iiprop': 'url|size',
        })
    except Exception:
        return None

    want_remix = any(k in t.lower() or k in g.lower() for k in ('remix', 'リミックス', 'live', 'ライブ', 'long', 'ロング'))
    best = None
    for p in d2.get('query', {}).get('pages', {}).values():
        iis = p.get('imageinfo')
        if not iis:
            continue
        ii = iis[0]
        w, h = ii['width'], ii['height']
        if not (200 <= w <= 300 and 45 <= h <= 75):
            continue
        nm = p['title']
        low = nm.lower()
        score = abs(w - 244) + abs(h - 58)
        # Prefer exact version prefix when known (e.g. "File:5 ..." or "File:CS5 ...")
        if re.match(rf'^file:(cs)?{ver}\b', low):
            score -= 20
        if 'upper' in low or ' old' in low:
            score += 25
        if not want_remix and any(k in low for k in ('remix', ' live', ' long')):
            score += 15
        if best is None or score < best[0]:
            best = (score, ii['url'], nm)
    return best[1] if best else None


def get_banner(ver, index, title, genre, local_path=None):
    """Return a 244x58 RGBA banner PIL Image, or None to fall back to the source ISO's official banner/logo."""
    if MODE == 'official':
        return None

    # 1) Local asset file (in 'auto' mode, preserves existing workflow verbatim)
    if MODE == 'auto' and local_path and os.path.exists(local_path):
        return _fit_244x58(Image.open(local_path))

    # 2) In-memory / disk cache of RemyWiki fetch
    key = (ver, index)
    if key in _MEM_CACHE:
        return _MEM_CACHE[key].copy() if _MEM_CACHE[key] is not None else None

    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_png = os.path.join(CACHE_DIR, f'v{ver}_{index}.png')
    cache_miss = os.path.join(CACHE_DIR, f'v{ver}_{index}{_MISS_SENTINEL}')
    if os.path.exists(cache_png):
        im = _fit_244x58(Image.open(cache_png))
        _MEM_CACHE[key] = im
        return im.copy()
    if os.path.exists(cache_miss):
        _MEM_CACHE[key] = None
        return None

    # 3) Fetch from RemyWiki API
    url = _find_remy_banner_url(ver, title, genre)
    if not url:
        try:
            open(cache_miss, 'wb').close()
        except Exception:
            pass
        _MEM_CACHE[key] = None
        return None
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=15) as r:
            im = _fit_244x58(Image.open(io.BytesIO(r.read())))
        im.save(cache_png)
        _MEM_CACHE[key] = im
        print(f'  remybanners [v{ver} #{index}]: fetched -> {os.path.basename(cache_png)}')
        return im.copy()
    except Exception as e:
        print(f'  remybanners download failed [v{ver} #{index}] ({url}): {e}')
        _MEM_CACHE[key] = None
        return None
