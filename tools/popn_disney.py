"""pop'n music ディズニーチューンズ (PS1, SLPM-86670) loader for proto_stage3.

Data layout in POPN_DISNEY_TUNES.BIN:
  /SLPM_866.70   pitch table @ 0x7b40c (128 u32), soundset table @ 0x7b824 (14 x 12B),
                 XA table @ 0x7b98c (14 x 20B).
  /POPDATA.PAK   #4 sub[16..29]: official 256x128 song banners.
                 #43..#56: stage BGs (sub[1] + sub[2], 512x143 each).
                 #74+6*i .. #77+6*i: DP01 charts (5N, 9N, 5H, 9H).
                 #78+6*i: keymap (10 01 00 00), #79+6*i: SPU bank (sample_base=0x20).
  /PDIS_XA.PAK   4-channel CD-XA BGM streams (37.8 kHz stereo).

Keep Pop-kun (DP01 op == 16) are converted to standard start-notes only (per user request),
as pop'n music 14's engine has no native hold-note mechanic.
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
import songs_disney as SD

EXE, POPDATA, XAFILE = '/SLPM_866.70', '/POPDATA.PAK', '/PDIS_XA.PAK'
XA_TAB, PITCH_OFF = 0x7b98c, 0x7b40c
VOL_TAB = 0x7b824       # 曲ごとの 12 バイト表、+8 / +10 = キー音 / BGM の音量（VA 0x8008b024、REPORT 4.39）
FPS = 60


class DiscDisney:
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
        self._banners = None

    @classmethod
    def get(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def chart_raw(self, fi):
        b = self.files[fi]
        _, sub = pack(b)
        return b[sub[0][1]:sub[0][1] + sub[0][2]]

    def xa_song(self, song):
        ch, start, length = struct.unpack_from('<3I', self.exe, self.xa_tab + 20 * song)
        if ch not in self._xa_ch:
            self._xa_ch[ch] = xa.channel_sectors(self.path, self.xa['lba'], self.xa['size'] // 2048, ch)
        return xa.decode_sectors(self._xa_ch[ch][start:start + length])

    def banner(self, idx):
        """Extract official 256x128 banner from POPDATA #4 sub[16+idx] and fit to 244x58."""
        if self._banners is None:
            b = self.files[4]
            _, sub = pack(b)
            self._banners = []
            for si in range(16, 30):
                _, off, sz = sub[si]
                ch = b[off:off + sz]
                if ch[:4] != b'\x10\0\0\0':
                    _, ch = unpack(ch)
                self._banners.append(tim.decode(ch).convert('RGBA'))
        im = self._banners[idx]
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        return im.resize((244, 58), Image.LANCZOS)

    def stage_bg_panels(self, idx):
        b = self.files[43 + idx]
        _, sub = pack(b)
        top_r = b[sub[1][1]:sub[1][1] + sub[1][2]]
        if top_r[:4] != b'\x10\0\0\0':
            _, top_r = unpack(top_r)
        top = tim.decode(top_r).convert('RGBA')
        bot_r = b[sub[2][1]:sub[2][1] + sub[2][2]]
        if bot_r[:4] != b'\x10\0\0\0':
            _, bot_r = unpack(bot_r)
        bot = tim.decode(bot_r).convert('RGBA')
        full = Image.new('RGBA', (512, top.height + bot.height), (0, 0, 0, 255))
        full.paste(top, (0, 0))
        full.paste(bot, (0, top.height))
        full = full.resize((512, 256), Image.LANCZOS)
        return [full.crop((x, 0, x + 128, 256)) for x in (0, 128, 256, 384)]


def convert_chart_dp01(ch, lane_shift=0):
    """Disney Tunes DP01 variable-length chart -> pop'n 14 events.
    Keep Pop-kun (op == 16) are converted to normal start-notes only.
    For 5-button charts (lanes 0..4), pass lane_shift=2 to map to pop'n 14 5B lanes (2..6).
    """
    magic, body_sz, unp_sz, n_ev = struct.unpack_from('<4I', ch, 0)
    assert ch[:4] == b'DP\x00\x01'
    out = list(HEADER14)
    pos = 0x10
    fp = 0
    measures = []
    for _ in range(n_ev):
        a1 = struct.unpack_from('<I', ch, pos)[0]
        fp += a1 & 0x3ffff
        op = (a1 >> 18) & 0x1f
        s3 = a1 >> 23
        ms = round(fp * 1000 / FPS)
        if op < 9:
            ln = op + lane_shift
            if 0 <= ln < 9:
                out.append((ms, ln, 1, 0))
        elif op == 9:
            pos += 4
            w = struct.unpack_from('<I', ch, pos)[0]
            t1, a3, mask = 4, 0, s3
            for ln0 in range(9):
                if t1 <= 0 and mask != 0:
                    t1 = 4
                    pos += 4
                    w = struct.unpack_from('<I', ch, pos)[0]
                if (mask << ln0) & 0x100:
                    mask = (mask ^ (1 << (8 - ln0))) & 0xffff
                    v = (w >> ((3 - (a3 & 3)) * 8)) & 0xff
                    ln = ln0 + lane_shift
                    if 0 <= ln < 9:
                        if v == 0:
                            out.append((ms, ln, 2, 0))
                        elif v >= 32:
                            out.append((ms, ln, 2, v - 31))
                    a3 += 1
                    t1 -= 1
        elif op == 10:
            pos += 4
            w = struct.unpack_from('<I', ch, pos)[0]
            num, den = w & 0xffff, w >> 16
            bpm = round(num / max(1, den))
            if bpm:
                out.append((ms, 15, 4, bpm))
        elif op == 11:
            pos += 4
        elif op == 12:
            out.append((ms, 15, 6, 0))
        elif op == 13:
            pos += 4
            w = struct.unpack_from('<I', ch, pos)[0]
            v = w & 0xff
            if v >= 32:
                out.append((ms, 8, 7, v - 31))
        elif op == 14:
            pos += 8
        elif op == 15:
            measures.append(fp)
        elif op == 16:
            # Keep Pop-kun: emit start-note only
            pos += 4
            w = struct.unpack_from('<I', ch, pos)[0]
            ln = (w & 0xf) + lane_shift
            if 0 <= ln < 9:
                out.append((ms, ln, 1, 0))
        elif op == 18:
            pos += 4
        pos += 4
    for n, t in enumerate(measures):
        out.append((round(t * 1000 / FPS), 15, 10, n))
        nxt = measures[n + 1] if n + 1 < len(measures) else t + (t - measures[n - 1] if n else 0)
        for b in range(4):
            out.append((round((t + (nxt - t) * b / 4) * 1000 / FPS), 15, 11, 26 if b == 0 else 27))
    out.sort(key=lambda e: (e[0], {2: 0, 4: 0, 10: 1, 11: 1}.get(e[2], 2)))
    return out


class PDisney(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 42, index
        disc = self.disc = DiscDisney.get(path)
        base = 74 + index * 6
        c5n = convert_chart_dp01(disc.chart_raw(base + 0), lane_shift=2)
        c9n = convert_chart_dp01(disc.chart_raw(base + 1), lane_shift=0)
        c9h = convert_chart_dp01(disc.chart_raw(base + 3), lane_shift=0)
        chart = container([c9n, c9h, c5n, None, c9n, c9h])
        km, bk = disc.files[base + 4], disc.files[base + 5]
        se_vol, bgm_vol = struct.unpack_from('<2H', disc.exe, VOL_TAB + 12 * index + 8)
        self.sd_files = [key_volume(bank14_from(disc, km, bk), se_vol, bgm_vol), chart, bgm14_ps1(disc, index)]
        self.preview = mix_preview(*self.sd_files)
        nlv, hlv = SD.LV_N[index], SD.LV_H[index]
        b5lv = max(1, nlv - 4)
        self.levels = bytes(max(0, min(x, 0x7f)) for x in (nlv, hlv, b5lv, 0, nlv, hlv))
        self.genre = SD.GENRE[index].encode('cp932')
        self.title = SD.TITLE[index].encode('cp932')
        self.artist = SD.ARTIST[index]
        self.comment = SD.COMMENT[index].encode('cp932')
        self.band = SD.BAND.get(index, 0)
        self.char_src = stand_in
        self.char_ids, self.chars, self.bg_src, self.bg = stand_in.char_ids, stand_in.chars, stand_in, stand_in.bg

    def image(self, off):
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist or ' ')
        if off == 0x40:
            return self.disc.banner(self.index)
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
