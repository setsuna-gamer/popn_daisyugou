"""Dump the song / sound / XA tables of the PS1 pop'n music 1-6 executables.

usage: python ps1_songs.py <extracted_dir> <game 1-6> [--json out.json]
  <extracted_dir>/p<game>/ must contain POPDATA.PAK and the main executable
  (SLPM_xxx.xx; for 3/4 the real executable is APPENDXA.HED).

Table offsets are file offsets inside the executable, found by analysis on the
author's discs (see REPORT.md section 6). Field names marked '?' are guesses.
"""
import sys, os, struct, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pak import files

SIG = bytes.fromhex('0000007f0000000f0019')   # keysound bank header pattern

# game -> (exe, song table offset, record size, field layout)
SONG = {
    '1': ('SLPM_861.83', 0x67bfc, 40,
          ['img_a?', 'img_b?', 'keymap', 'bank', 'vol_a', 'vol_b', 'entry', 'u7', 'flag', 'u9',
           'u10', 'u11', 'genre_ptr_lo', 'genre_ptr_hi', 'lv_a?', 'lv_b?', 'lv_c?', 'xa', 'order?', 'chart']),
    '2': ('SLPM_862.94', 0x83b30, 36,
          ['u0', 'u1', 'lv_a?', 'lv_b?', 'lv_c?', 'lv_d?', 'song', 'chart', 'img_a', 'img_b',
           'keymap', 'bank', 'vol_a', 'vol_b', 'xa', 'xa2?', 'u16', 'u17']),
    '3': ('APPENDXA.HED', 0x81bd0, 36,
          ['u0', 'u1', 'lv_a?', 'lv_b?', 'lv_c?', 'lv_d?', 'song', 'chart', 'img_a', 'img_b',
           'keymap', 'bank', 'vol_a', 'vol_b', 'xa', 'xa2?', 'u16', 'u17']),
    '4': ('APPENDXA.HED', 0x83ff8, 20,
          ['sound?', 'u1', 'u2', 'bpm?', 'u4', 'u5', 'song', 'img', 'chart', 'u9']),
    '5': ('SLPM_869.37', 0x369d8, 32,
          ['song', 'chart_b', 'chart_a', 'u3', 'u4', 'u5', 'u6', 'u7', 'lv?', 'bpm?',
           'u10', 'u11', 'u12', 'u13', 'u14', 'u15']),
    '6': ('SLPM_870.89', 0x36b38, 20,
          ['u0', 'u1', 'u2', 'u3', 'u4', 'u5', 'u6', 'u7', 'song', 'chart']),
}
# sound-set table: (keymap file, bank file, vol_a, vol_b) x N, u16 each
SOUND = {'1': None, '2': None, '3': None, '4': ('APPENDXA.HED', 0x7dbb8),
         '5': ('SLPM_869.37', 0x39390), '6': ('SLPM_870.89', 0x3a2a8)}
# XA table: (u32 channel 0-3, u32 start sector, u32 length, u32 1, u32 ?) x N
XA = {'1': ('SLPM_861.83', 0x6ab8c), '2': ('SLPM_862.94', 0x84814), '3': ('APPENDXA.HED', 0x82620),
      '4': ('APPENDXA.HED', 0x7dd78), '5': ('SLPM_869.37', 0x38d78), '6': ('SLPM_870.89', 0x39108)}


def is_chart_file(k, x):
    if k in '12':
        return 64 < len(x) < 0x10000 and x[:2] == b'\0\0' and x[4:6] == b'\0\0' and x[8:10] == b'\0\0'
    if x[:4] != b'\x01\0\0\0':
        return False
    n = struct.unpack_from('<I', x, 4)[0]
    return n >= 1 and all(struct.unpack_from('<I', x, 12 + i * 12)[0] == 2 for i in range(n))


def dump(root, k):
    d = open(os.path.join(root, 'p' + k, 'POPDATA.PAK'), 'rb').read()
    f = files(d)
    charts = {i for i, x in enumerate(f) if is_chart_file(k, x)}
    banks = {i for i, x in enumerate(f) if len(x) > 0x40 and x[0x14:0x1e] == SIG}
    exe, off, size, names = SONG[k]
    e = open(os.path.join(root, 'p' + k, exe), 'rb').read()
    songs = []
    chart_fields = [n for n in names if n.startswith('chart')]

    def is_keymap(i):            # keysound map table: '10 0n 00 ..' + 0xffffffff sentinels
        return 0 <= i < len(f) and f[i][:1] == b'\x10' and 1 <= f[i][1] <= 3 and len(f[i]) < 0x10000

    def rec(p):
        w = dict(zip(names, struct.unpack_from('<%dH' % (size // 2), e, p)))
        # first chart field must be a chart file; further ones may be 0 (= no chart for that slot)
        good = w[chart_fields[0]] in charts and all(w[c] in charts or w[c] == 0 for c in chart_fields[1:])
        if 'bank' in w:      # 1-3 embed the keysound pair: keymap table + bank
            good = good and w['bank'] in banks and is_keymap(w['keymap'])
        return w if good else None
    p = off
    while p - size >= 0 and rec(p - size):   # the offset is an anchor; walk back to the table start
        p -= size
    while p + size <= len(e):
        w = rec(p)
        if not w:
            break
        w['_off'] = p
        songs.append(w)
        p += size
    xa = []
    exe2, xo = XA[k]
    e2 = open(os.path.join(root, 'p' + k, exe2), 'rb').read()
    while xo + 20 <= len(e2):
        ch, st, ln, one, x = struct.unpack_from('<5I', e2, xo)
        if not (ch < 4 and one == 1 and 0 < ln < 20000):
            break
        xa.append(dict(channel=ch, start=st, length=ln, extra=x))
        xo += 20
    sound = []
    if SOUND[k]:
        exe3, so = SOUND[k]
        e3 = open(os.path.join(root, 'p' + k, exe3), 'rb').read()
        def ok(o):
            m, b = struct.unpack_from('<2H', e3, o)
            return b in banks and is_keymap(m)
        while ok(so - 8):          # the offset is an anchor inside the table; walk back to its start
            so -= 8
        while so + 8 <= len(e3):
            m, b, va, vb = struct.unpack_from('<4H', e3, so)
            if not ok(so):
                break
            sound.append(dict(keymap=m, bank=b, vol_a=va, vol_b=vb))
            so += 8
    return dict(game=k, files=len(f), charts=len(charts), banks=len(banks),
                songs=songs, xa=xa, sound=sound)


if __name__ == '__main__':
    root, k = sys.argv[1], sys.argv[2]
    r = dump(root, k)
    print('pop\'n %s: POPDATA files %d, chart files %d, keysound banks %d' % (k, r['files'], r['charts'], r['banks']))
    print('  song records %d, XA entries %d, sound sets %d' % (len(r['songs']), len(r['xa']), len(r['sound'])))
    for s in r['songs'][:3]:
        print('   ', {a: b for a, b in s.items() if not a.startswith('u')})
    if '--json' in sys.argv:
        json.dump(r, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
