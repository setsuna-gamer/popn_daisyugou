"""フォントの選択: 候補のうち最初に見つかったものを使う（Windows の版や Office の有無、OS によって、ないフォントがあるため）。

探す場所（先にあるものを優先）: リポジトリ（配布物では実行ファイル）の隣の fonts/、Windows のフォント（システム・ユーザー）、
macOS（~/Library/Fonts・/Library/Fonts・/System/Library/Fonts）、Linux（~/.local/share/fonts・~/.fonts・/usr/local/share/fonts・
/usr/share/fonts）。サブフォルダも探す。ファイル名は大文字小文字・Unicode の正規化を区別しない。
"""
import os
import unicodedata

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
_HOME = os.path.expanduser('~')
DIRS = [
    os.path.join(ROOT, 'fonts'),
    os.path.join(os.environ.get('WINDIR', 'C:/Windows'), 'Fonts'),
    os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'Windows', 'Fonts'),
    os.path.join(_HOME, 'Library', 'Fonts'), '/Library/Fonts', '/System/Library/Fonts',
    os.path.join(_HOME, '.local', 'share', 'fonts'), os.path.join(_HOME, '.fonts'), '/usr/local/share/fonts', '/usr/share/fonts',
]

# OS ごとの代わりのフォント（Windows の候補のあとに付ける）
JP_BOLD = ('ヒラギノ角ゴシック W6.ttc', 'NotoSansCJK-Bold.ttc', 'NotoSansCJKjp-Bold.otf', 'NotoSansJP-Bold.otf',
           'NotoSansJP-Bold.ttf', 'NotoSansJP-VF.ttf', 'NotoSansJP[wght].ttf')
SANS_BOLD = ('Arial Bold.ttf', 'LiberationSans-Bold.ttf', 'DejaVuSans-Bold.ttf')
SANS_BLACK = ('Arial Black.ttf',) + SANS_BOLD
SERIF_BOLD = ('Georgia Bold.ttf', 'Times New Roman Bold.ttf', 'LiberationSerif-Bold.ttf', 'DejaVuSerif-Bold.ttf')

_index = None


def _key(name):
    return unicodedata.normalize('NFC', name).casefold()


def _build_index():
    idx = {}
    for d in DIRS:
        if not os.path.isdir(d):
            continue
        for top, _, files in os.walk(d):
            for f in files:
                idx.setdefault(_key(f), os.path.join(top, f))
    return idx


def find(name):
    """name（ファイル名か絶対パス）のパス。見つからなければ None。"""
    global _index
    if os.path.isabs(name):
        return name if os.path.exists(name) else None
    if _index is None:
        _index = _build_index()
    return _index.get(_key(name))


def find_all(*names):
    """names のうち見つかったもののパス（順番どおり、重複なし）。"""
    out = []
    for n in names:
        p = find(n)
        if p and p not in out:
            out.append(p)
    return out


MISSING = []                        # 候補が 1 つも見つからなかった pick（require で知らせる）


def pick(*names):
    """names のうち、見つかった最初のパス。1 つもなければ先頭の名前（読み込みで失敗する。require で先に知らせる）。"""
    found = find_all(*names)
    if not found:
        MISSING.append(names)
    return found[0] if found else names[0]


def require():
    """必要なフォントが見つからなければ、何を入れればよいかを書いて止める（ビルドの最初に呼ぶ）。"""
    if MISSING:
        raise SystemExit('Font not found. Install one of the fonts below, or copy one into %s\n%s' % (
            os.path.join(ROOT, 'fonts'), '\n'.join('  - ' + ', '.join(n) for n in MISSING)))
