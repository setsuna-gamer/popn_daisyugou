"""配布用の実行ファイル（PyInstaller、フォルダ形式）と書庫を build/release/ に作る。今の OS 用（Windows は zip、macOS / Linux は tar.gz）。
GitHub Actions（.github/workflows/release.yml）が 3 つの OS で動かす。

usage: python tools/build_release.py <版 (例: 261201.1)>        (needs `pip install pyinstaller`; macOS / Linux は cryptography も)

exe の隣の build/・assets/・categoryimage/ を使う（モジュールの __file__ が _internal/ の中になるので、スクリプトと同じ
「..」の指定がそのまま exe のフォルダを指す）。ゲームのデータ・バナー・復号鍵は入れない（assets は Git にあるものだけ）。
"""
import importlib.metadata as md
import hashlib, os, platform, shutil, subprocess, sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
NAME = 'popn_daisyugou'
DOCS = ['LICENSE', 'README.md', 'README.ja.md', 'README.ko.md']
LIBS = ['numpy', 'pillow', 'scipy', 'av', 'pyinstaller'] + ([] if sys.platform == 'win32' else ['cryptography'])
NOTICE = """Third-party components in this package
======================================

%s itself is GPL-3.0-or-later (LICENSE). Source: https://github.com/setsuna-gamer/%s (tag %s)

The executable bundles the following. Their license texts are in this folder.
%s
PyAV bundles FFmpeg (LGPL-3.0-or-later build) with libx264 and libx265 (GPL-2.0-or-later) and other codec
libraries. Sources: https://github.com/PyAV-Org/PyAV, https://github.com/PyAV-Org/pyav-ffmpeg,
https://ffmpeg.org/, https://www.videolan.org/developers/x264.html, https://bitbucket.org/multicoreware/x265_git
NumPy and SciPy bundle OpenBLAS (BSD-3-Clause) and the GCC runtime (GPL-3.0 with the GCC Runtime Library Exception).
On macOS and Linux, cryptography bundles OpenSSL (Apache-2.0).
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
    v = 'python%d.%d' % sys.version_info[:2]
    for py in (os.path.join(sys.base_prefix, 'LICENSE.txt'), os.path.join(sys.base_prefix, 'lib', v, 'LICENSE.txt'),
               os.path.join(sys.base_prefix, 'share', 'doc', v, 'LICENSE')):
        if os.path.exists(py):
            shutil.copyfile(py, os.path.join(dst, 'python_LICENSE.txt'))
            break
    open(os.path.join(dst, 'NOTICE.txt'), 'w', encoding='utf-8').write(NOTICE % (NAME, NAME, ver, '\n'.join(rows)))


def target():
    """書庫の名前に付ける OS と CPU（例: windows-amd64, macos-arm64, linux-amd64）、と書庫の形式"""
    osn = {'win32': 'windows', 'darwin': 'macos'}.get(sys.platform, sys.platform.rstrip('0123456789'))
    cpu = platform.machine().lower()
    cpu = {'x86_64': 'amd64', 'aarch64': 'arm64'}.get(cpu, cpu)
    return '%s-%s' % (osn, cpu), 'zip' if osn == 'windows' else 'gztar'


def main():
    ver = sys.argv[1]
    plat, fmt = target()
    work, rel = os.path.join(ROOT, 'build', 'pyinstaller'), os.path.join(ROOT, 'build', 'release')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(rel, exist_ok=True)
    subprocess.check_call([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--console', '--onedir', '--name', NAME,
                           '--paths', os.path.join(ROOT, 'tools'), '--distpath', os.path.join(work, 'dist'), '--workpath', os.path.join(work, 'work'),
                           '--specpath', work, '--exclude-module', 'tkinter', '--exclude-module', 'matplotlib',
                           os.path.join(ROOT, 'tools', 'proto_stage3.py')])
    base = '%s-%s-%s' % (NAME, ver, plat)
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
    out = shutil.make_archive(os.path.join(rel, base), fmt, os.path.dirname(stage), base)
    digest = hashlib.sha256(open(out, 'rb').read()).hexdigest()
    open(out + '.sha256', 'w', encoding='utf-8', newline='\n').write('%s  %s\n' % (digest, os.path.basename(out)))
    print('OK:', out, digest)


if __name__ == '__main__':
    main()
