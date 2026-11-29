"""pop'n music 6 (PS1, CD image) songs in the shape proto_stage3 takes (see popn5.py for the shared parts).

Read from the BIN: SLPM_870.89 (tables), POPDATA.PAK (charts, key sounds), POP6XA.PAK (BGMs, CD-XA).
  song table  SLPM_870.89 0x36b38, 20 bytes: u16 record no., ?, ?, ?, level (1-10), ?, flags, ?, song id,
              chart file.  One record per chart: record no. 0-68 NORMAL, 69-117 HYPER, 118-134 EX, the
              5-button charts use lanes 2-6 only.
  XA table    0x39108, 20 bytes by song id (as pop'n 5).
  key sounds  the key-sound map and bank are the two files after the song's last chart (as pop'n 5's
              formats; the sound-set table is not indexed by song id for every song).
Charts (PS1 6): 6-byte events u16 time (1/60 s), u8 type, u8 0x45 / 0, u8 v1, u8 v2: 1 note (lane v2),
3 sound assignment (sound v1, lane v2), 7 auto sound (sound v1), 4 BPM (v1 + v2 * 256), 6 end, 8 judge
(v1 + v2 * 256), 12 measure line, 16 beat line (v1 = 26 / 27), 14 (v1, as pop'n 14's type 3).  Sound
numbers 32.. are map entries 0.. as in pop'n 5.
"""
import os, struct
import numpy as np
from iso import Iso
from pak import files, pack
from previewmix import mix_preview
from popn8 import P8
import popn5 as P5M
import ps1snd
import genrefont as GF
import songs6 as S6

EXE, POPDATA, XAFILE = '/SLPM_870.89', '/POPDATA.PAK', '/POP6XA.PAK'
SONG_TAB, SONG_REC, XA_TAB, PITCH_OFF = 0x36b38, 20, 0x39108, 0x39be8
BANNER_FILE = 1564                                  # POPDATA: in-game banners (songs6.BANNER)


class Disc6(P5M.Disc5):
    def __init__(self, path):
        iso = Iso(path)
        r = {p: x for p, x in iso.walk()}
        self.path, self.iso = path, iso
        self.exe = iso.read(r[EXE]['lba'], r[EXE]['size'])
        self.files = files(iso.read(r[POPDATA]['lba'], r[POPDATA]['size']))
        self.xa = r[XAFILE]
        self.pitch = struct.unpack_from('<128I', self.exe, PITCH_OFF)
        self.recs = []
        o = SONG_TAB
        while True:
            w = struct.unpack_from('<10H', self.exe, o)
            if not 0 < w[9] < len(self.files) or w[0] != len(self.recs):
                break
            self.recs.append(w); o += SONG_REC
        self._xa_ch = {}
        self.xa_tab = XA_TAB

    def chart6(self, k):
        x = self.files[k]
        pid, ents = pack(x)
        t, o, z = ents[0]
        c = x[o:o + z]
        return [struct.unpack_from('<HBBBB', c, j) for j in range(0, len(c) - 5, 6)]

    def xa_song(self, song):
        import xa
        ch, start, length = struct.unpack_from('<3I', self.exe, XA_TAB + 20 * song)
        if ch not in self._xa_ch:
            self._xa_ch[ch] = xa.channel_sectors(self.path, self.xa['lba'], self.xa['size'] // 2048, ch)
        return xa.decode_sectors(self._xa_ch[ch][start:start + length])


def convert_chart6(ev):
    """PS1 pop'n 6 chart events -> pop'n 14 events."""
    out = []
    n = 0
    for t, ty, f, v1, v2 in ev:
        ms = round(t * 1000 / P5M.FPS)
        if ty == 1:
            out.append((ms, v2, 1, 0))
        elif ty == 3:
            if v1 >= 32:
                out.append((ms, v2, 2, v1 - 31))
            elif v1 == 0:
                out.append((ms, v2, 2, 0))
            # 1 <= v1 < 32 (e.g. 20..31): character motion cues, not silence — keep current lane sound
        elif ty == 7 and v1 >= 32:
            out.append((ms, 8, 7, v1 - 31))
        elif ty == 4:
            out.append((ms, 15, 4, v1 + 256 * v2))
        elif ty == 5:
            out.append((ms, 15, 5, 1028))
        elif ty == 8:
            out.append((ms, 15, 8, v1 + 256 * v2))
        elif ty == 6:
            out.append((ms, 15, 6, 0))
        elif ty == 12:
            out.append((ms, 15, 10, n)); n += 1
        elif ty == 16:
            out.append((ms, 15, 11, v1))
        elif ty == 14:
            out.append((0, 15, 3, v1))
    out.sort(key=lambda e: (e[0], {2: 0, 4: 0, 10: 1, 11: 1}.get(e[2], 2)))
    return out


# Alt-arrangement HYPER / EX charts stored under separate song IDs (separate BGM & key-sound bank):
#   base_sid -> {kind ('H'/'EX'): (alt_sid, rec_seq)}
ALT_ARR = {
    2:  {'H':  (35, 71)},                   # スカ / Ska Ska No.3 (H)
    15: {'EX': (36, 122)},                  # カントリー / Over the hill (EX)
    22: {'H':  (37, 91), 'EX': (37, 125)},  # サザエサン / サザエさん一家 (H, EX)
    23: {'H':  (38, 92)},                   # 暴れん坊将軍 (H)
}


VOL_TAB = 0x3a2a8       # 8 バイト表（キーマップ, バンクのファイル番号, キー音の音量, BGM の音量。VA 0x80049aa8）


def _vols(disc, sid):
    return struct.unpack_from('<2H', disc.exe, VOL_TAB + 8 * sid + 4)


class P6(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 6, index
        disc = self.disc = Disc6.get(path)
        recs = [w for w in disc.recs if w[8] == index]
        sec = {}
        for w in recs:
            ev = disc.chart6(w[9])
            lanes = {e[4] for e in ev if e[1] == 1}
            kind = '5B' if lanes <= {2, 3, 4, 5, 6} else 'N' if w[0] < 69 else 'H' if w[0] < 118 else 'EX'
            sec.setdefault(kind, convert_chart6(ev))
        last = max(w[9] for w in recs)
        keymap, bank = disc.files[last + 1], disc.files[last + 2]
        assert keymap[:1] == b'\x10' and bank[:2] == b'\0\0', (index, keymap[:4].hex(), bank[:4].hex())
        self.sd_files = [P5M.key_volume(P5M.bank14_from(disc, keymap, bank), *_vols(disc, index)), None,
                         P5M.bgm14_ps1(disc, index)]
        self.slot_sd = {}
        alt_loaded = {}
        for kind, (alt_sid, seq) in ALT_ARR.get(index, {}).items():
            aw = next((w for w in disc.recs if w[0] == seq), None)
            if aw is None:
                continue
            sec[kind] = convert_chart6(disc.chart6(aw[9]))
            if alt_sid not in alt_loaded:
                alt_recs = [w for w in disc.recs if w[8] == alt_sid]
                alast = max(w[9] for w in alt_recs)
                akm, abk = disc.files[alast + 1], disc.files[alast + 2]
                assert akm[:1] == b'\x10' and abk[:2] == b'\0\0', (alt_sid, akm[:4].hex(), abk[:4].hex())
                bk_off = len(self.sd_files)
                self.sd_files.extend([P5M.key_volume(P5M.bank14_from(disc, akm, abk), *_vols(disc, alt_sid)),
                                      P5M.bgm14_ps1(disc, alt_sid)])
                alt_loaded[alt_sid] = (bk_off, bk_off + 1)
            self.slot_sd[1 if kind == 'H' else 3] = alt_loaded[alt_sid]
        chart = P5M.container([sec.get('N'), sec.get('H'), sec.get('5B'), sec.get('EX'), sec.get('N'),
                               sec.get('N')])
        self.sd_files[1] = chart
        self.preview = mix_preview(*self.sd_files[:3])
        b5, n, h, ex = S6.LEVELS[index]
        lv = [n if 'N' in sec else 0, h if 'H' in sec else 0, b5 if '5B' in sec else 0, ex if 'EX' in sec else 0, n, n]
        self.levels = bytes(lv)
        self.genre = S6.GENRE[index].encode('cp932')
        self.title = S6.TITLE[index].encode('cp932')
        self.artist = S6.ARTIST[index]
        self.comment = S6.COMMENT[index].encode('cp932')
        self.band = 0
        self.char_src = stand_in
        self.char_ids, self.chars, self.bg_src, self.bg = stand_in.char_ids, stand_in.chars, stand_in, stand_in.bg

    def image(self, off):
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist or ' ')
        if off == 0x40:                                  # the in-game banner (248x120)
            import tim
            from ps1lz import unpack
            x = self.disc.files[BANNER_FILE + S6.BANNER[self.index]]
            pid, ents = pack(x)
            t, o, z = ents[0]
            return banner_244x58(tim.decode(unpack(x[o:o + z])[1]))
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)


def banner_244x58(src):
    """A banner (file name or image) in pop'n 14's 244x58: 244x58 / 246x60 (1-pixel border) as they are; the
    older tall ones (248x120) scaled to the height, centred on a blurred, darkened full-width stretch of
    themselves."""
    from PIL import Image, ImageEnhance
    im = (Image.open(src) if isinstance(src, str) else src).convert('RGBA')
    if abs(im.width / im.height - 244 / 58) < 0.3:
        if im.size == (244, 58):
            return im
        l, t = (im.width - 244) // 2, (im.height - 58) // 2
        return im.crop((l, t, l + 244, t + 58)) if l >= 0 and t >= 0 else im.resize((244, 58), Image.LANCZOS)
    inner = im.crop((2, 2, im.width - 2, im.height - 2))
    from PIL import ImageFilter                      # background: the picture stretched, blurred and darkened
    bg = ImageEnhance.Brightness(inner.resize((244, 58), Image.LANCZOS).filter(ImageFilter.GaussianBlur(10))).enhance(0.5)
    fg = inner.resize((inner.width * 58 // inner.height, 58), Image.LANCZOS)
    bg.paste(fg, ((244 - fg.width) // 2, 0), fg)
    return bg
