"""Extract the non-XA files of a PS1 pop'n music disc image (BIN, 2352-byte sectors).

usage: python extract_ps1.py <image.bin> <out_dir>
Writes POPDATA.PAK, the executable(s), *.PRG and APPENDXA.HED (3/4) into out_dir.
XA streams (*XA.PAK) and the dummy padding file are skipped; read those directly
from the image since their XA sectors are 2336 bytes, not 2048.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iso import Iso

if __name__ == '__main__':
    img, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    iso = Iso(img)
    for path, r in iso.walk():
        name = path.strip('/')
        if r['dir'] or name.endswith('XA.PAK') or name.startswith(('Z_DUMMY', 'Z_DAMMY')):
            continue
        with open(os.path.join(out, name), 'wb') as fp:
            fp.write(iso.read(r['lba'], r['size']))
        print(name, r['size'])
