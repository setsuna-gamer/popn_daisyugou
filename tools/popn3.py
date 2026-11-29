"""pop'n music 3 APPEND DISC (PS1, CD image) songs in the shape proto_stage3 takes from P13.

  song table  APPENDXA.HED 0x81bd0, 36 bytes x 55: w[6] song id (= XA index), w[7] chart file,
              w[10] keymap file, w[11] bank file.
  XA table    0x82620, 20 bytes by song id (w[6]).
  pitch table 0x82efc, 128 u32 (entries 0..107 identical to pop'n 5).
Key-sound map (PS1 1-3): 128 entries (script base 0x800), sample base 0x80, chart sound numbers 128..
"""
import os, struct
from iso import Iso
from pak import files, pack
from ps1lz import unpack
from previewmix import mix_preview
from popn8 import P8
from popn5 import container, bank14_from, bgm14_ps1, key_volume
from popn4 import convert_chart4
import xa, tim
import genrefont as GF
import songs3 as S3

EXE, POPDATA, XAFILE = '/APPENDXA.HED', '/POPDATA.PAK', '/POP2XA.PAK'
SONG_TAB, SONG_REC, XA_TAB, PITCH_OFF = 0x81b1c, 36, 0x82620, 0x82efc
BANNER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'banners3')


def _est_level(evs):
    notes = sum(1 for e in evs if e[2] == 1)
    return max(8, min(35, round(notes / 14)))


class Disc3:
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
        self.recs = [struct.unpack_from('<18H', self.exe, SONG_TAB + i * SONG_REC) for i in range(55)]
        self._xa_ch = {}
        self._sheets = {}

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

    def genre_sheet(self, ent_idx):
        if ent_idx not in self._sheets:
            x = self.files[436]
            pid, ents = pack(x)
            t, o, z = ents[ent_idx]
            self._sheets[ent_idx] = tim.decode(unpack(x[o:o + z])[1])
        return self._sheets[ent_idx]


class P3(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 3, index
        disc = self.disc = Disc3.get(path)
        main = disc.recs[index]
        song_id = main[6]
        n_ev = disc.chart(main[7])
        # Check if chart - 1 is a valid 5-button chart (must not be a giant file like #224)
        b5_id = main[7] - 1
        b5 = None
        if index != 0 and disc.is_chart(b5_id):
            ev5 = disc.chart(b5_id)
            if len(ev5) < len(n_ev) * 2:
                b5 = ev5
        h_rec = disc.recs[S3.HYPER_REC[index]] if index in S3.HYPER_REC else None
        hy = disc.chart(h_rec[7]) if h_rec else None
        n14 = convert_chart4(n_ev, first_snd=128)
        h14 = convert_chart4(hy, first_snd=128) if hy else None
        b514 = convert_chart4(b5, first_snd=128, five_btn=True) if b5 else None
        secs = [n14, h14, b514, None, n14, n14]
        chart = container(secs)
        km, bk = main[10], main[11]
        # 曲表（ゲームのレコードは 8 バイト前から）+0x20 / +0x22 = キー音 / BGM の音量（REPORT 4.39）
        self.sd_files = [key_volume(bank14_from(disc, disc.files[km], disc.files[bk], n_entries=128, sample_base=0x80),
                                    main[12], main[13]),
                         chart, bgm14_ps1(disc, song_id)]
        self.preview = mix_preview(*self.sd_files)
        nlv = _est_level(n14)
        hlv = _est_level(h14) if h14 else 0
        b5lv = max(1, nlv - 4) if b514 else 0
        self.levels = bytes(max(0, min(x, 0x7f)) for x in (nlv, hlv, b5lv, 0, nlv, nlv))
        self.genre = S3.GENRE[index].encode('cp932')
        self.title = S3.TITLE[index].encode('cp932')
        self.artist = S3.ARTIST[index]
        self.comment = S3.COMMENT[index].encode('cp932')
        self.band = S3.BAND.get(index, 0)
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
            ent, col, row = S3.TILE[self.index]
            sheet = self.disc.genre_sheet(ent)
            tile = sheet.crop((col * 64, row * 16, (col + 1) * 64, (row + 1) * 16)).convert('RGBA')
            return tile.resize((244, 58), Image.LANCZOS)
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
