"""Dump the song table of pop'n music 14 FEVER! (PS2, SLPM-66742).

usage: python p14_songs.py <Image.iso | SLPM_667.42> [--json out.json]

Table: ELF file offset 0x13eb50 (VA 0x23ead0), 0x58 bytes x 127 records.
Records 0-112 are songs (the game loops over 0x71 = 113 entries); 113-126 are
placeholders (random select etc.). Field names ending in '?' are guesses.
"""
import sys, os, struct, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

TABLE_OFF, REC, COUNT, SONGS = 0x13eb50, 0x58, 127, 0x71
LOAD_VA, LOAD_OFF = 0x100000, 0x80          # ELF PT_LOAD: VA 0x100000 <- file offset 0x80


def cstr(elf, va):
    o = va - LOAD_VA + LOAD_OFF
    if not 0 < o < len(elf):
        return None
    return elf[o:elf.index(b'\0', o)].decode('cp932', 'replace')


def parse(elf):
    out = []
    for k in range(COUNT):
        r = TABLE_OFF + k * REC
        w = struct.unpack_from('<22I', elf, r)
        h = lambda o: struct.unpack_from('<H', elf, r + o)[0]
        lv = list(elf[r + 0x51:r + 0x57])
        out.append({
            'index': k,
            'genre': cstr(elf, w[0]),                 # +0x00 char* (SJIS)
            'comment': cstr(elf, w[1]),               # +0x04 char* (SJIS)
            # Sprite refs are 64-bit (u32 sprite index, u32 IMAGE.DAT entry << 16), drawn by 0x13ac60.
            'title_sprite': w[4], 'title_sheet': h(0x16),    # +0x10: IMAGE #68 = song title text (180x18)
            'artist_sprite': w[6], 'artist_sheet': h(0x1e),  # +0x18: IMAGE #71 = artist name (200x30)
            'chara_1p': elf[r + 0x20],                # +0x20 u8 (read by character lookup)
            'chara_2p': elf[r + 0x21],                # +0x21 u8
            'u22?': h(0x22),
            'bg_image': h(0x2e),                      # +0x2e u16: IMAGE.DAT entry 509-622 = play background
            'flags_30': h(0x30),                      # 0x08 revival, 0x02/0x04 groups (unlock?), 0x100-0x800 specials
            'flags_32': h(0x32),                      # 0x02 new, 0x10 EX chart, 0x40 5-button, 0x80 battle, 0x8000 special
            'origin_version?': h(0x34),               # 0 = new in 14, else series number of the original
            'genre_sprite': h(0x38), 'genre_sheet': h(0x3e),    # +0x38: IMAGE #5 = genre name (104x26)
            'banner_sprite': h(0x40), 'banner_sheet': h(0x46),  # +0x40: IMAGE #3 = select banner (244x58)
            'sdp_file': w[18],                        # +0x48: SDP.DAT file (= sd_song + 1)
            'sd_chart_file': w[19],                   # +0x4c: SD.DAT chart container (= 2 + 3*sd_song)
            'sd_song': elf[r + 0x50],                 # +0x50: SD.DAT song number (bank 1+3n, chart 2+3n, bgm 3+3n)
            'level': {                                # +0x51..+0x56, chart slot order 0..3 then battle?
                'slot0_normal?': lv[0], 'slot1_hyper?': lv[1], 'slot2_5button?': lv[2],
                'slot3_ex?': lv[3], 'battle_a?': lv[4], 'battle_b?': lv[5]},
            'song': k < SONGS and elf[r + 0x50] != 0xff,
        })
    return out


def load_elf(path):
    if path.lower().endswith('.iso'):
        from iso import Iso
        iso = Iso(path)
        r = iso.find('/SLPM_667.42')
        return iso.read(r['lba'], r['size'])
    return open(path, 'rb').read()


if __name__ == '__main__':
    recs = parse(load_elf(sys.argv[1]))
    songs = [r for r in recs if r['song']]
    print('records %d, songs %d, distinct SD songs %d' % (len(recs), len(songs), len({r['sd_song'] for r in songs})))
    for r in songs[:5]:
        print('  #%d sd=%d chart=%d bg=%d chara=%d/%d origin=%d lv=%s %s' % (
            r['index'], r['sd_song'], r['sd_chart_file'], r['bg_image'], r['chara_1p'], r['chara_2p'],
            r['origin_version?'], list(r['level'].values()), r['genre']))
    if '--json' in sys.argv:
        json.dump(recs, open(sys.argv[sys.argv.index('--json') + 1], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
