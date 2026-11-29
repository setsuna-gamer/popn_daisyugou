"""pop'n music 4 APPEND DISC (PS1, CD image) songs in the shape proto_stage3 takes from P13.

Everything is read from the BIN image: APPENDXA.HED (tables + pitch table), POPDATA.PAK (charts,
key sounds, genre strip) and POP2XA.PAK (BGMs, CD-XA).
  song table  APPENDXA.HED 0x83ff8, 20 bytes x 51: w[2] level, w[3] bpm, w[6] song id, w[8] chart file.
  sound sets  0x7dbb8, 8 bytes (matches chart_last + 1 = keymap, chart_last + 2 = bank).
  XA table    0x7dd78, 20 bytes by song id.
  pitch table 0x7d7a0, 128 u32 (entries 0..107 identical to pop'n 5).
Charts (PS1 1-4): 4-byte events (u16 time in 1/60 s, u8 type | lane << 4, u8 value).
  type 0 (ln < 9): note (t==0, ln==0, v!=0 is note count header); ln == 12: measure line.
  type 1 (ln < 9): sound assignment (v == 0 -> 0, v >= 32 -> v - 31; 1 <= v < 32 are char cues, ignored).
  type 2: BPM (v).  type 4: end.  type 5 (ln != 0, v >= 32): auto sound (v - 31).
"""
import os, struct
from iso import Iso
from pak import files, pack
from ps1lz import unpack
from previewmix import mix_preview
from popn8 import P8
from popn5 import HEADER14, container, bank14_from, bgm14_ps1, key_volume
import xa, tim
import genrefont as GF
import songs4 as S4

EXE, POPDATA, XAFILE = '/APPENDXA.HED', '/POPDATA.PAK', '/POP2XA.PAK'
SONG_TAB, SONG_REC, SOUND_TAB, XA_TAB, PITCH_OFF = 0x83ff8, 20, 0x7dbb8, 0x7dd78, 0x7d7a0
FPS = 60
BANNER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'banners4')


class Disc4:
    _cache = {}

    def __init__(self, path):
        iso = Iso(path)
        r = {p: x for p, x in iso.walk()}
        self.path, self.iso = path, iso
        self.exe = iso.read(r[EXE]['lba'], r[EXE]['size'])
        self.files = files(iso.read(r[POPDATA]['lba'], r[POPDATA]['size']))
        self.xa = r[XAFILE]
        self.xa_tab = XA_TAB
        self.pitch = struct.unpack_from('<128I', self.exe, PITCH_OFF)
        self.recs = [struct.unpack_from('<10H', self.exe, SONG_TAB + i * SONG_REC) for i in range(51)]
        self._xa_ch = {}
        self._strip = None

    @classmethod
    def get(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def is_chart(self, k):
        if not (0 <= k < len(self.files)):
            return False
        x = self.files[k]
        if x[:4] != b'\x01\0\0\0':
            return False
        pid, ents = pack(x)
        return bool(ents) and ents[0][0] == 2

    def chart(self, k):
        x = self.files[k]
        pid, ents = pack(x)
        t, o, z = ents[0]
        c = x[o:o + z]
        return [struct.unpack_from('<HBB', c, j) for j in range(0, len(c) - 3, 4)]

    def xa_song(self, song):
        ch, start, length = struct.unpack_from('<3I', self.exe, self.xa_tab + 20 * song)
        if ch not in self._xa_ch:
            self._xa_ch[ch] = xa.channel_sectors(self.path, self.xa['lba'], self.xa['size'] // 2048, ch)
        return xa.decode_sectors(self._xa_ch[ch][start:start + length])

    def genre_strip(self):
        if self._strip is None:
            x = self.files[475]
            pid, ents = pack(x)
            t, o, z = ents[6]
            self._strip = tim.decode(unpack(x[o:o + z])[1])
        return self._strip


def convert_chart4(ev, first_snd=32, five_btn=False):
    """PS1 pop'n 1-4 4-byte chart events -> pop'n 14 events."""
    out = list(HEADER14)
    measures = sorted(t for t, c, v in ev if t < 0x7fff and c == 0xc0)
    lane_snd = [0] * 9
    for t, c, v in ev:
        if t >= 0x7fff:
            continue
        ty, ln = c & 15, c >> 4
        ms = round(t * 1000 / FPS)
        if ty == 0 and ln < 9 and not (t == 0 and ln == 0 and v):
            if five_btn and ln not in (2, 3, 4, 5, 6):
                if lane_snd[ln]:
                    out.append((ms, 8, 7, lane_snd[ln]))
            else:
                out.append((ms, ln, 1, 0))
        elif ty == 1 and ln < 9:
            if v == 0:
                lane_snd[ln] = 0
                if not five_btn or ln in (2, 3, 4, 5, 6):
                    out.append((ms, ln, 2, 0))
            elif v >= first_snd:
                s = v - (first_snd - 1)
                lane_snd[ln] = s
                if not five_btn or ln in (2, 3, 4, 5, 6):
                    out.append((ms, ln, 2, s))
            # 1 <= v < first_snd on lane 0 are character motion cues: ignore
        elif ty == 5 and ln != 0 and v >= first_snd:
            out.append((ms, 8, 7, v - (first_snd - 1)))
        elif ty == 2 and v:
            out.append((ms, 15, 4, v))
        elif ty == 4:
            out.append((ms, 15, 6, 0))
    for n, t in enumerate(measures):
        out.append((round(t * 1000 / FPS), 15, 10, n))
        nxt = measures[n + 1] if n + 1 < len(measures) else t + (t - measures[n - 1] if n else 0)
        for b in range(4):
            out.append((round((t + (nxt - t) * b / 4) * 1000 / FPS), 15, 11, 26 if b == 0 else 27))
    out.sort(key=lambda e: (e[0], {2: 0, 4: 0, 10: 1, 11: 1}.get(e[2], 2)))
    return out


class P4(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 4, index
        disc = self.disc = Disc4.get(path)
        recs = [w for w in disc.recs if w[6] == index and w[3] != 1]
        main = recs[0]
        n_ev = disc.chart(main[8])
        b5_id = main[8] - 1
        b5 = disc.chart(b5_id) if disc.is_chart(b5_id) else None
        hy = disc.chart(recs[1][8]) if len(recs) > 1 else None
        secs = [convert_chart4(n_ev), convert_chart4(hy) if hy else None,
                convert_chart4(b5, five_btn=True) if b5 else None,
                None, convert_chart4(n_ev), convert_chart4(n_ev)]
        chart = container(secs)
        last_c = max(w[8] for w in recs)
        km, bk = last_c + 1, last_c + 2
        se_vol, bgm_vol = struct.unpack_from('<2H', disc.exe, SOUND_TAB + 8 * index + 4)   # サウンド表 +4 / +6
        self.sd_files = [key_volume(bank14_from(disc, disc.files[km], disc.files[bk]), se_vol, bgm_vol),
                         chart, bgm14_ps1(disc, index)]
        self.preview = mix_preview(*self.sd_files)
        nlv = main[2]
        hlv = recs[1][2] if hy else 0
        b5lv = max(1, nlv - 4) if b5 else 0
        self.levels = bytes(max(0, min(x, 0x7f)) for x in (nlv, hlv, b5lv, 0, nlv, nlv))
        self.genre = S4.GENRE[index].encode('cp932')
        self.title = S4.TITLE[index].encode('cp932')
        self.artist = S4.ARTIST[index]
        self.comment = S4.COMMENT[index].encode('cp932')
        self.band = S4.BAND.get(index, 0)
        self.char_src = stand_in
        self.char_ids, self.chars, self.bg_src, self.bg = stand_in.char_ids, stand_in.chars, stand_in, stand_in.bg

    def image(self, off):
        from PIL import Image
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist or ' ')
        if off == 0x40:
            import remybanners as RB
            fn = os.path.join(BANNER_DIR, '%d.png' % self.index)
            im = RB.get_banner(self.ver, self.index, self.title, self.genre, local_path=fn)
            if im is not None:
                return im
            row = S4.STRIP_ROW[self.index]
            strip = self.disc.genre_strip()
            tile = strip.crop((0, row * 16, 64, (row + 1) * 16)).convert('RGBA')
            return tile.resize((244, 58), Image.LANCZOS)
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
