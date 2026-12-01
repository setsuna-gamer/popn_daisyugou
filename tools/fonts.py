"""フォントの選択: 候補のうち最初に見つかったものを使う（Windows の版や Office の有無で、ないフォントがあるため）。"""
import os

DIR = 'C:/Windows/Fonts/'


def pick(*names):
    """names（ファイル名か絶対パス）のうち、存在する最初のパス。1 つもなければ先頭のパス（読み込みで失敗する）。"""
    paths = [n if os.path.isabs(n) else DIR + n for n in names]
    return next((p for p in paths if os.path.exists(p)), paths[0])
