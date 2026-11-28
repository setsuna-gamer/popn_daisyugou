"""Prototype stage 1: import one pop'n 13 song into pop'n 14 (replacing the data of one 14 song).

What it proves: SD.DAT can be extended past its original end, the SD sector table can be grown,
and pop'n 13 keysound / chart / BGM files load unchanged in pop'n 14.

usage: python proto_stage1.py <popn14.iso> <popn13.iso> <out.iso> [--chart13 32] [--song14 0]

  --chart13  pop'n 13 SD.DAT file number of the chart container; keysound bank = chart-1, BGM = chart+1
  --song14   pop'n 14 song table record whose data is redirected to the imported files

Changes made to the copy of the pop'n 14 image:
  * the 3 files are written right after the end of SD.DAT (free sectors before the UDF anchor),
    and the SD.DAT size in the ISO9660 directory is enlarged;
  * ELF: the SD sector table (349 u32 at 0x119f00) is moved 8 bytes earlier (onto the zero padding
    after the SDP table) and grown by 3 entries; its two references are repointed
    (data pointer at 0x11a494, `addiu -0x6180` at VA 0x12c36c);
  * ELF: per-SD-song row (VA 0x241680 + n*0xa0, 8 slots x 20 bytes) of the chosen song gets the new
    bank / BGM file numbers and the imported chart's note counts, length and BPM;
  * ELF: song record +0x4c (chart container file) points to the imported chart.
"""
import sys, os, struct, shutil, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from iso import Iso

ELF_LBA_NAME = '/SLPM_667.42'
SD_TAB_OFF, SD_TAB_N = 0x119f00, 349              # file offsets in the pop'n 14 ELF
SD_TAB_NEW = SD_TAB_OFF - 8
SD_DESC_PTR = 0x11a494
CODE_SD_ADDIU_VA = 0x12c36c
SONG_TAB, SONG_REC = 0x13eb50, 0x58
ROW_TAB_VA, ROW_SIZE, SLOT_SIZE = 0x241680, 0xa0, 20
P13_SD_TAB = 0x10c420


def fo(va):
    return va - 0x100000 + 0x80


def va(off):
    return off - 0x80 + 0x100000


def chart_info(container):
    """Per-slot (notes, length_s, bpm_min, bpm_kinds, bpm_max, bpm_first) of a chart container."""
    offs = struct.unpack_from('<8I', container, 0)
    out = []
    for s in range(7):
        a, b = offs[s], offs[s + 1]
        if not a or b <= a:
            out.append(None)
            continue
        ev = [struct.unpack_from('<IBBH', container, j) for j in range(a, b - 7, 8)]
        notes = sum(1 for t, lane, typ, v in ev if typ == 1)
        if not notes:
            out.append(None)
            continue
        last = max(t for t, lane, typ, v in ev if t < 0x7fff0000)
        bpms = [v for t, lane, typ, v in ev if typ == 4]
        out.append((notes, (last + 500) // 1000, min(bpms), 1 if len(set(bpms)) == 1 else 2, max(bpms), bpms[0]))
    return out


def find_dirrec(f, iso, name):
    """Return the absolute byte offset of the ISO9660 directory record for /name."""
    root = iso.root
    data = iso.read(root['lba'], root['size'])
    i = 0
    while i < len(data):
        ln = data[i]
        if ln == 0:
            i = (i // 2048 + 1) * 2048
            continue
        nl = data[i + 32]
        if data[i + 33:i + 33 + nl].split(b';')[0].decode() == name:
            return root['lba'] * 2048 + i
        i += ln
    raise KeyError(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('iso14'); ap.add_argument('iso13'); ap.add_argument('out')
    ap.add_argument('--chart13', type=int, default=32)
    ap.add_argument('--song14', type=int, default=0)
    a = ap.parse_args()

    # --- source files from pop'n 13
    i13 = Iso(a.iso13)
    sd13 = i13.find('/SD.DAT')
    e13r = [r for p, r in i13.walk() if p.startswith('/SLPM')][0]
    e13 = i13.read(e13r['lba'], e13r['size'])
    t13 = struct.unpack_from('<372I', e13, P13_SD_TAB)
    files = [i13.read(sd13['lba'] + t13[i], (t13[i + 1] - t13[i]) * 2048) for i in (a.chart13 - 1, a.chart13, a.chart13 + 1)]
    sig = [f[:4].hex() for f in files]
    assert sig == ['77700200', '20000000', '01006408'], 'not a keysound/chart/BGM triplet: %s' % sig
    secs = [len(f) // 2048 for f in files]
    info = chart_info(files[1])
    print('pop\'n 13 files %d-%d, sectors %s, slots %s' % (a.chart13 - 1, a.chart13 + 1, secs, info))

    # --- copy the pop'n 14 image
    if not os.path.exists(a.out):
        print('copying image ...')
        shutil.copyfile(a.iso14, a.out)
    i14 = Iso(a.iso14)
    sd = i14.find('/SD.DAT')
    elf_r = i14.find(ELF_LBA_NAME)
    elf = bytearray(i14.read(elf_r['lba'], elf_r['size']))
    sd_secs = sd['size'] // 2048
    disc_secs = os.path.getsize(a.iso14) // 2048
    free_end = disc_secs - 1                                   # keep the last sector (UDF anchor)

    # --- ELF: grow + move the SD sector table
    tab = list(struct.unpack_from('<%dI' % SD_TAB_N, elf, SD_TAB_OFF))
    assert tab[-1] == sd_secs, (tab[-1], sd_secs)
    assert elf[SD_TAB_NEW:SD_TAB_OFF] == bytes(8) and elf[SD_TAB_OFF + SD_TAB_N * 4:SD_TAB_OFF + SD_TAB_N * 4 + 8] == bytes(8)
    first_new = len(tab) - 1                                   # file number of the imported bank
    for s in secs:
        tab.append(tab[-1] + s)
    elf[SD_TAB_NEW:SD_TAB_NEW + len(tab) * 4] = struct.pack('<%dI' % len(tab), *tab)
    assert struct.unpack_from('<I', elf, SD_DESC_PTR)[0] == va(SD_TAB_OFF)
    struct.pack_into('<I', elf, SD_DESC_PTR, va(SD_TAB_NEW))
    ins_off = fo(CODE_SD_ADDIU_VA)
    ins = struct.unpack_from('<I', elf, ins_off)[0]
    assert ins & 0xffff == 0x9e80, hex(ins)                   # addiu $v0, $v0, -0x6180
    struct.pack_into('<I', elf, ins_off, (ins & 0xffff0000) | ((0x9e80 - 8) & 0xffff))
    bank, chart, bgm = first_new, first_new + 1, first_new + 2

    # --- ELF: song record + per-SD-song row
    rec = SONG_TAB + a.song14 * SONG_REC
    sd_song = elf[rec + 0x50]
    struct.pack_into('<I', elf, rec + 0x4c, chart)
    row = fo(ROW_TAB_VA) + sd_song * ROW_SIZE
    slots = info[:5] + [info[4], None, None]                   # 14 layout: slot5 repeats slot4, 6/7 unused
    for s, v in enumerate(slots):
        o = row + s * SLOT_SIZE
        if v is None:
            elf[o:o + SLOT_SIZE] = bytes(SLOT_SIZE)
        else:
            struct.pack_into('<HHHHHHIHH', elf, o, v[0], v[1], v[2], v[3], v[4], v[5], bank, bgm, 0)
    print('song record #%d (SD song %d) -> chart %d, bank %d, BGM %d' % (a.song14, sd_song, chart, bank, bgm))

    # --- write everything into the copy
    with open(a.out, 'r+b') as f:
        f.seek(elf_r['lba'] * 2048); f.write(elf)
        lba = sd['lba'] + sd_secs
        assert lba + sum(secs) <= free_end, 'not enough free sectors after SD.DAT'
        for data in files:
            f.seek(lba * 2048); f.write(data); lba += len(data) // 2048
        rec_off = find_dirrec(f, i14, 'SD.DAT')
        new_size = (sd_secs + sum(secs)) * 2048
        f.seek(rec_off + 10); f.write(struct.pack('<I', new_size) + struct.pack('>I', new_size))
    print('written', a.out)


if __name__ == '__main__':
    main()
