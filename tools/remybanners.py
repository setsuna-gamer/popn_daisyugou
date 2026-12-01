"""Song banner resolver: local assets -> RemyWiki auto-fetch (cached) -> official in-game fallback.

Modes (controlled via set_mode() or proto_stage3.py CLI flags):
  - 'auto' (default): use local assets/banners* if present; otherwise fetch from RemyWiki
                      (cached in build/cache/remy_banners_v2/) and fall back to in-game data.
  - 'remy'          : always prefer RemyWiki (cached in build/cache/remy_banners_v2/), ignoring
                      local assets/banners*, and fall back to in-game data if not found.
  - 'official'      : skip local assets/banners* and RemyWiki; always use the official
                      in-game banner / genre logo from the source ISO.
"""
import difflib
import io
import json
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CACHE_DIR = os.path.join(ROOT, 'build', 'cache', 'remy_banners_v2')   # v2: only the song's own page (older caches had other songs' banners)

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


def _key(s):
    """Comparison key: letters and digits only (width, case, accents, punctuation and symbols are ignored)."""
    s = re.sub(r"''+|<[^>]*>", '', _norm_text(s))
    s = unicodedata.normalize('NFD', s.casefold())
    # dakuten / handakuten are kept (they tell kana apart), other accents are dropped
    s = ''.join(c for c in s if not unicodedata.combining(c) or c in '゙゚')
    return ''.join(c for c in unicodedata.normalize('NFC', s) if c.isalnum())


_IMG_RE = re.compile(r'\[\[(?:Image|File):([^|\]]+)\|?([^\n]*)', re.I)
_GENRE_RE = re.compile(r'^[^:\n]*\bGenres?\b[^:\n]*:\s*(.+)$', re.I | re.M)
_HEAD_RE = re.compile(r'^(=+)\s*(.+?)\s*\1\s*$', re.M)


# list names written differently from RemyWiki's genre (both sides are folded by _genre_key)
_GENRE_ALIAS = {'チテイタンケン': '地底探検', 'タイヨウ': '太陽にほえろ'}
_GENRE_FOLD = (('ヴァ', 'バ'), ('ヴィ', 'ビ'), ('ヴェ', 'ベ'), ('ヴォ', 'ボ'), ('ヴ', 'ブ'), ('ー', ''),
               ('リミックス', 'remix'), ('ポップ', 'pop'))
_SMALL_KANA = str.maketrans('ァィゥェォッャュョ', 'アイウエオツヤユヨ')


def _genre_key(s):
    """_key of a genre, with the usual spelling differences of katakana folded (ヴィ / ビ, クィーン / クイーン)."""
    s = _key(s)
    s = _key(_GENRE_ALIAS.get(s, s))
    for a, b in _GENRE_FOLD:
        s = s.replace(a, b)
    return s.translate(_SMALL_KANA)


def _genre_like(want, have):
    """One genre name inside the other (ガンダム / 機動戦士ガンダム); remixes and live versions are other songs."""
    return any(min(len(want), len(h)) >= 3 and (want in h or h in want)
               and all((k in want) == (k in h) for k in ('remix', 'live', 'ライブ', 'long', 'ロング')) for h in have)


def _genre_keys(text):
    """Keys of every genre name in a page part: 'SUPER POP (スーパーポップ)' -> {superpop, スーパーポップ}."""
    keys = set()
    for m in _GENRE_RE.finditer(text):
        line = _norm_text(re.sub(r'<br.*', '', m.group(1)))
        line = re.sub(r'\[[A-Z0-9]+\]', '', line)
        keys.update(_genre_key(p) for p in [line] + re.split(r'[()/,;]', line))
    return keys - {''}


def _page_titles(name, text):
    """Keys of a song page's title: the page name and its top heading."""
    keys = {_key(name), _key(re.sub(r'\s*\([^)]*\)$', '', name))}
    keys.update(_key(m.group(2)) for m in _HEAD_RE.finditer(text) if len(m.group(1)) == 1)
    return keys - {''}


def _title_match(want, have):
    """Same key, or nearly the same (a few characters spelled differently)."""
    if not want:
        return False
    return want in have or any(
        min(len(want), len(h)) >= 4 and difflib.SequenceMatcher(None, want, h).ratio() >= 0.8 for h in have)


def _page_banners(text, genre):
    """Banner file names of a song page: of the part (=== version ===) that names the genre, else of the page."""
    cuts = [0] + [m.start() for m in _HEAD_RE.finditer(text)] + [len(text)]
    parts = [text[a:b] for a, b in zip(cuts, cuts[1:])]
    own = [p for p in parts if genre and genre in _genre_keys(p)]
    for group in (own, parts):
        names = []
        for m in _IMG_RE.finditer('\n'.join(group)):
            cap = _norm_text(m.group(2)).lower()
            if "pop'n" in cap and 'banner' in cap and m.group(1).strip() not in names:
                names.append(m.group(1).strip())
        if names:
            return names
    return []


def _find_remy_banner_url(ver, title, genre):
    """URL of a song's pop'n music banner on RemyWiki, or None if it has none there.

    The search also returns pages that only mention the song (its composer, another song by the same artist),
    so a page is used only if it is the song's own page: its title and its pop'n genre must both match (the genre
    is not checked for songs listed by their title).  Network errors are raised (the caller must not record them as a miss).
    """
    t, g = _norm_text(title), _norm_text(genre)
    kt, kg = _key(t), _genre_key(g)
    if _key(g) == kt:
        kg = ''
    queries = []
    if t:
        queries += [f'"{t}" "pop\'n"', t]
    if g and g != t:
        queries.append(f'"{g}" "pop\'n"')

    seen, matches, near = set(), [], []
    for q in queries:
        d = _api({'action': 'query', 'list': 'search', 'srsearch': q, 'srlimit': 10})
        names = [h['title'] for h in d.get('query', {}).get('search', [])
                 if h['title'] not in seen
                 and not h['title'].startswith(('AC ', 'CS ', "Pop'n music ", 'Category:', 'File:'))]
        seen.update(names)
        if not names:
            continue
        d = _api({'action': 'query', 'titles': '|'.join(names), 'prop': 'revisions', 'rvprop': 'content'})
        for p in d.get('query', {}).get('pages', {}).values():
            text = p['revisions'][0]['*'] if p.get('revisions') else ''
            genres = _genre_keys(text)
            if not _title_match(kt, _page_titles(p['title'], text)):
                continue
            if not kg or kg in genres:
                matches.append(text)
            elif _genre_like(kg, genres):
                near.append(text)
        if matches:
            break

    names = []
    for text in matches or near:
        names += [n for n in _page_banners(text, kg) if n not in names]
    if not names:
        return None
    d = _api({'action': 'query', 'titles': '|'.join('File:' + n for n in names[:30]),
              'prop': 'imageinfo', 'iiprop': 'url|size'})
    best = None
    for p in d.get('query', {}).get('pages', {}).values():
        iis = p.get('imageinfo')
        if not iis:
            continue
        ii = iis[0]
        w, h = ii['width'], ii['height']
        if not (200 <= w <= 300 and 45 <= h <= 75):
            continue
        low = p['title'].lower()
        score = abs(w - 244) + abs(h - 58)
        # Prefer exact version prefix when known (e.g. "File:5 ..." or "File:CS5 ...")
        if re.match(rf'^file:(cs)?{ver}\b', low):
            score -= 20
        if 'upper' in low or ' old' in low:
            score += 25
        if best is None or score < best[0]:
            best = (score, ii['url'])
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
    try:
        url = _find_remy_banner_url(ver, title, genre)
    except Exception as e:                             # network trouble: not a miss, try again in the next build
        print(f'  remybanners search failed [v{ver} #{index}]: {e}')
        _MEM_CACHE[key] = None
        return None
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
