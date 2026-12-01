"""配布用の Windows exe（PyInstaller、フォルダ形式）と zip を build/release/ に作る。

usage: python tools/build_release.py <版 (例: 261201.1)>        (needs `pip install pyinstaller`)

exe の隣の build/・assets/・categoryimage/ を使う（モジュールの __file__ が _internal/ の中になるので、スクリプトと同じ
「..」の指定がそのまま exe のフォルダを指す）。ゲームのデータ・バナー・復号鍵は入れない（assets は Git にあるものだけ）。
"""
import importlib.metadata as md
import os, shutil, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
NAME = 'popn_daisyugou'
DOCS = ['LICENSE', 'README.md', 'README.ja.md', 'README.ko.md']
LIBS = ['numpy', 'pillow', 'scipy', 'av', 'pyinstaller']
NOTICE = """Third-party components in this package
======================================

%s itself is GPL-3.0-or-later (LICENSE). Source: https://github.com/setsuna-gamer/%s (tag %s)

The executable bundles the following. Their license texts are in this folder.
%s
PyAV bundles FFmpeg (LGPL-3.0-or-later build) with libx264 and libx265 (GPL-2.0-or-later) and other codec
libraries. Sources: https://github.com/PyAV-Org/PyAV, https://github.com/PyAV-Org/pyav-ffmpeg,
https://ffmpeg.org/, https://www.videolan.org/developers/x264.html, https://bitbucket.org/multicoreware/x265_git
NumPy and SciPy bundle OpenBLAS (BSD-3-Clause) and the GCC runtime (GPL-3.0 with the GCC Runtime Library Exception).
"""


def licenses(dst, ver):
    os.makedirs(dst, exist_ok=True)
    rows = ['- Python %s (PSF License)' % sys.version.split()[0]]
    for lib in LIBS:
        d = md.distribution(lib)
        rows.append('- %s %s' % (d.metadata['Name'], d.version))
        for f in d.files or []:
            n = f.name.lower()
            if '.dist-info' in str(f) and n.split('.')[0].startswith(('license', 'copying', 'notice')) and not n.endswith('.pyc'):
                rel = str(f).replace('\\', '/').split('.dist-info/')[1].replace('licenses/', '').replace('/', '_')
                shutil.copyfile(d.locate_file(f), os.path.join(dst, '%s_%s' % (lib, rel)))
    py = os.path.join(sys.base_prefix, 'LICENSE.txt')
    if os.path.exists(py):
        shutil.copyfile(py, os.path.join(dst, 'python_LICENSE.txt'))
    open(os.path.join(dst, 'NOTICE.txt'), 'w', encoding='utf-8').write(NOTICE % (NAME, NAME, ver, '\n'.join(rows)))


def main():
    ver = sys.argv[1]
    work, rel = os.path.join(ROOT, 'build', 'pyinstaller'), os.path.join(ROOT, 'build', 'release')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(rel, exist_ok=True)
    subprocess.check_call([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--console', '--onedir', '--name', NAME,
                           '--paths', os.path.join(ROOT, 'tools'), '--distpath', os.path.join(work, 'dist'), '--workpath', os.path.join(work, 'work'),
                           '--specpath', work, '--exclude-module', 'tkinter', '--exclude-module', 'matplotlib',
                           os.path.join(ROOT, 'tools', 'proto_stage3.py')])
    base = '%s-%s-windows-amd64' % (NAME, ver)
    stage = os.path.join(work, 'stage', base)
    shutil.copytree(os.path.join(work, 'dist', NAME), stage)
    for d in DOCS:
        shutil.copy2(os.path.join(ROOT, d), stage)
    files = subprocess.check_output(['git', 'ls-files', 'assets'], cwd=ROOT, text=True).split('\n')
    for f in filter(None, files):
        p = os.path.join(stage, f)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, f), p)
    licenses(os.path.join(stage, 'licenses'), ver)
    print('OK:', shutil.make_archive(os.path.join(rel, base), 'zip', os.path.dirname(stage), base))


if __name__ == '__main__':
    main()
