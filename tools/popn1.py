"""pop'n music 1 (PS1, CD image) songs in the shape proto_stage3 takes from P13.

  song table  SLPM_861.83 0x67bd4, 40 bytes x 35:
                w[18] = XA index, w[19] = chart file (raw 4-byte events),
                next record's w[2], w[3] = keymap file, bank file.
  XA table    0x6ab8c, 20 bytes by song id (w[18]).
  pitch table 0x6b234, 128 u32 (identical to pop'n 2..5).
Key-sound map (PS1 1-3): 128 entries (script base 0x800), sample base 0x80, chart sound numbers 128..
"""
import os, struct
from iso import Iso
from pak import files
from previewmix import mix_preview
from popn8 import P8
from popn5 import container, bank14_from, bgm14_ps1, key_volume
from popn4 import convert_chart4
from popn3 import _est_level
import xa
import genrefont as GF
import songs1 as S1

EXE, POPDATA, XAFILE = '/SLPM_861.83', '/POPDATA.PAK', '/POPXA.PAK'
SONG_TAB, SONG_REC, XA_TAB, PITCH_OFF = 0x67bd4, 40, 0x6ab8c, 0x6b234
BANNER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'banners1')


class Disc1:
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
        self.recs = [struct.unpack_from('<20H', self.exe, SONG_TAB + i * SONG_REC) for i in range(36)]
        self._xa_ch = {}

    @classmethod
    def get(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def chart(self, k):
        c = self.files[k]
        return [struct.unpack_from('<HBB', c, j) for j in range(0, len(c) - 3, 4)]

    def km_bk(self, index):
        # In SLPM_861.83's table layout, record `index`'s keymap and bank live at the next record's w[2], w[3]
        nw = self.recs[index + 1]
        return nw[2], nw[3]

    def xa_song(self, song):
        ch, start, length = struct.unpack_from('<3I', self.exe, self.xa_tab + 20 * song)
        if ch not in self._xa_ch:
            self._xa_ch[ch] = xa.channel_sectors(self.path, self.xa['lba'], self.xa['size'] // 2048, ch)
        return xa.decode_sectors(self._xa_ch[ch][start:start + length])


class P1(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 1, index
        disc = self.disc = Disc1.get(path)
        main = disc.recs[index]
        song_id = main[18]
        n_ev = disc.chart(main[19])
        b5_rec = disc.recs[S1.FIVE_REC[index]] if index in S1.FIVE_REC else None
        b5 = disc.chart(b5_rec[19]) if b5_rec else None
        h_rec = disc.recs[S1.HYPER_REC[index]] if index in S1.HYPER_REC else None
        hy = disc.chart(h_rec[19]) if h_rec else None
        n14 = convert_chart4(n_ev, first_snd=128)
        h14 = convert_chart4(hy, first_snd=128) if hy else None
        b514 = convert_chart4(b5, first_snd=128, five_btn=True) if b5 else None
        secs = [n14, h14, b514, None, n14, n14]
        chart = container(secs)
        km, bk = disc.km_bk(index)
        nw = disc.recs[index + 1]                     # km_bk と同じレコードの +0x24 / +0x26 = キー音 / BGM の音量
        self.sd_files = [key_volume(bank14_from(disc, disc.files[km], disc.files[bk], n_entries=128, sample_base=0x80),
                                    nw[4], nw[5]),
                         chart, bgm14_ps1(disc, song_id)]
        self.preview = mix_preview(*self.sd_files)
        nlv = _est_level(n14)
        hlv = _est_level(h14) if h14 else 0
        b5lv = max(1, nlv - 4) if b514 else 0
        self.levels = bytes(max(0, min(x, 0x7f)) for x in (nlv, hlv, b5lv, 0, nlv, nlv))
        self.genre = S1.GENRE[index].encode('cp932')
        self.title = S1.TITLE[index].encode('cp932')
        self.artist = S1.ARTIST[index]
        self.comment = S1.COMMENT[index].encode('cp932')
        self.band = S1.BAND.get(index, 0)
        self.char_src = stand_in
        if stand_in is not None:
            self.char_ids, self.chars, self.bg_src, self.bg = stand_in.char_ids, stand_in.chars, stand_in, stand_in.bg
        else:
            self.char_ids, self.chars, self.bg_src, self.bg = (), [], None, 0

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
            # Fallback: genre + title text rendered cleanly onto a 244x58 banner
            im = Image.new('RGBA', (244, 58), (24, 32, 64, 255))
            g_im = GF.render_title(self.genre.decode('cp932'))
            t_im = GF.render_title(self.title.decode('cp932'))
            im.alpha_composite(g_im.resize((min(236, g_im.width), 24), Image.LANCZOS), (4, 4))
            im.alpha_composite(t_im.resize((min(236, t_im.width), 22), Image.LANCZOS), (4, 30))
            return im
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
