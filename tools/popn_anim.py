"""pop'n music アニメーションメロディ (PS1, SLPM-86592) loader for proto_stage3.

Data layout in POPNMUSIC_ANIM.BIN:
  /SLPM_865.92   pitch table @ 0x8f57c (128 u32), XA table @ 0x91c14 (20 x 20B),
                 song table @ 0x936e2 (20 x 0x94B).
  /POPDATA.PAK   #16 sub[0..19]: official anime title logo TIMs (~456x136).
                 #38..#57: per-song pack (sub[0] = 6-byte chart, sub[1] = keymap, sub[2] = 512x256 stage BG).
                 #59..#78: per-song SPU keysound banks (sample_base in BE header, 0x25/0x26).
  /POPANIXA.PAK  4-channel CD-XA BGM streams (37.8 kHz stereo).
"""
import struct
from PIL import Image
from iso import Iso
from pak import files, pack
from ps1lz import unpack
from previewmix import mix_preview
from popn8 import P8
from popn5 import HEADER14, container, bank14_from, bgm14_ps1, key_volume
import xa, tim
import genrefont as GF
import songs_anim as SA

EXE, POPDATA, XAFILE = '/SLPM_865.92', '/POPDATA.PAK', '/POPANIXA.PAK'
XA_TAB, PITCH_OFF = 0x91c14, 0x8f57c
VOL_TAB = 0x91b04       # 曲ごとの音量 4 バイト（キー音, BGM。VA 0x800a1304、REPORT 4.39）
FPS = 60


class DiscAnim:
    _cache = {}

    def __init__(self, path):
        iso = Iso(path)
        r = {p.upper(): x for p, x in iso.walk() if not x['dir']}
        self.path, self.iso = path, iso
        self.exe = iso.read(r[EXE]['lba'], r[EXE]['size'])
        self.files = files(iso.read(r[POPDATA]['lba'], r[POPDATA]['size']))
        self.xa = r[XAFILE]
        self.xa_tab = XA_TAB
        self.pitch = struct.unpack_from('<128I', self.exe, PITCH_OFF)
        self._xa_ch = {}
        self._logos = None

    @classmethod
    def get(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def song_pack(self, idx):
        b = self.files[38 + idx]
        _, sub = pack(b)
        ch = b[sub[0][1]:sub[0][1] + sub[0][2]]
        km = b[sub[1][1]:sub[1][1] + sub[1][2]]
        bg_raw = b[sub[2][1]:sub[2][1] + sub[2][2]]
        return ch, km, bg_raw

    def xa_song(self, song):
        ch, start, length = struct.unpack_from('<3I', self.exe, self.xa_tab + 20 * song)
        if ch not in self._xa_ch:
            self._xa_ch[ch] = xa.channel_sectors(self.path, self.xa['lba'], self.xa['size'] // 2048, ch)
        return xa.decode_sectors(self._xa_ch[ch][start:start + length])

    def logo_banner(self, idx):
        """Extract official anime title logo from POPDATA #16 sub[idx] and fit onto a 244x58 banner."""
        if self._logos is None:
            b = self.files[16]
            _, sub = pack(b)
            self._logos = []
            for t, off, sz in sub:
                if t == 3:
                    ch = b[off:off + sz]
                    if ch[:4] != b'\x10\0\0\0':
                        _, ch = unpack(ch)
                    self._logos.append(tim.decode(ch).convert('RGBA'))
        im = self._logos[idx]
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        sc = min(232.0 / max(1, im.width), 50.0 / max(1, im.height))
        nw, nh = max(4, int(round(im.width * sc))), max(4, int(round(im.height * sc)))
        im = im.resize((nw, nh), Image.LANCZOS)
        out = Image.new('RGBA', (244, 58), (18, 22, 46, 255))
        out.paste(im, ((244 - nw) // 2, (58 - nh) // 2), im)
        return out

    def stage_bg_panels(self, idx):
        _, _, bg_raw = self.song_pack(idx)
        if bg_raw[:4] != b'\x10\0\0\0':
            _, bg_raw = unpack(bg_raw)
        im = tim.decode(bg_raw).convert('RGBA')
        if im.size != (512, 256):
            im = im.resize((512, 256), Image.LANCZOS)
        return [im.crop((x, 0, x + 128, 256)) for x in (0, 128, 256, 384)]


def convert_chart_anim(raw, five_btn=False):
    """Animelo 6-byte chart (<HBBBB: t_60fps, ty, pad, v1, v2) -> pop'n 14 events."""
    ev = [struct.unpack_from('<HBBBB', raw, j) for j in range(0, len(raw) - 5, 6)]
    out = list(HEADER14)
    lane_snd = [0] * 9
    meas_n = 0
    for t, ty, _, v1, v2 in ev:
        if t >= 0x7fff:
            continue
        ms = round(t * 1000 / FPS)
        if ty == 0 and v1 < 9:
            ln = v1
            if five_btn and ln not in (2, 3, 4, 5, 6):
                if lane_snd[ln]:
                    out.append((ms, 8, 7, lane_snd[ln]))
            else:
                out.append((ms, ln, 1, 0))
        elif ty == 1 and v2 < 9:
            ln = v2
            if v1 == 0:
                lane_snd[ln] = 0
                if not five_btn or ln in (2, 3, 4, 5, 6):
                    out.append((ms, ln, 2, 0))
            elif v1 >= 32:
                s = v1 - 31
                lane_snd[ln] = s
                if not five_btn or ln in (2, 3, 4, 5, 6):
                    out.append((ms, ln, 2, s))
        elif ty == 5 and v1 >= 32:
            out.append((ms, 8, 7, v1 - 31))
        elif ty == 2:
            bpm = v1 + 256 * v2
            if bpm:
                out.append((ms, 15, 4, bpm))
        elif ty == 4:
            out.append((ms, 15, 6, 0))
        elif ty == 240:
            out.append((ms, 15, 10, meas_n)); meas_n += 1
            out.append((ms, 15, 11, 26))
        elif ty == 224:
            out.append((ms, 15, 11, 27))
    out.sort(key=lambda e: (e[0], {2: 0, 4: 0, 10: 1, 11: 1}.get(e[2], 2)))
    return out


class PAnim(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 41, index
        disc = self.disc = DiscAnim.get(path)
        ch_raw, km, _ = disc.song_pack(index)
        bk = disc.files[59 + index]
        c9 = convert_chart_anim(ch_raw, five_btn=False)
        c5 = convert_chart_anim(ch_raw, five_btn=True)
        chart = container([c9, None, c5, None, c9, c9])
        se_vol, bgm_vol = struct.unpack_from('<2H', disc.exe, VOL_TAB + 4 * index)
        self.sd_files = [key_volume(bank14_from(disc, km, bk), se_vol, bgm_vol), chart, bgm14_ps1(disc, index)]
        self.preview = mix_preview(*self.sd_files)
        nlv = SA.LV_N[index]
        b5lv = max(1, nlv - 4)
        self.levels = bytes(max(0, min(x, 0x7f)) for x in (nlv, 0, b5lv, 0, nlv, nlv))
        self.genre = SA.GENRE[index].encode('cp932')
        self.title = SA.TITLE[index].encode('cp932')
        self.artist = SA.ARTIST[index]
        self.comment = SA.COMMENT[index].encode('cp932')
        self.band = SA.BAND.get(index, 0)
        self.char_src = stand_in
        self.char_ids, self.chars, self.bg_src, self.bg = stand_in.char_ids, stand_in.chars, stand_in, stand_in.bg

    def image(self, off):
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist or ' ')
        if off == 0x40:
            return self.disc.logo_banner(self.index)
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
