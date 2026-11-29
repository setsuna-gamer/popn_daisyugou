"""pop'n music 5 (PS1, CD image) songs in the shape proto_stage3 takes from P13 (see popn8.py).

Everything is read from the BIN image: SLPM_869.37 (tables), POPDATA.PAK (charts, key sounds, images) and
POP5XA.PAK (BGMs, CD-XA).  Formats: REPORT.md 6.9; names and comments: songs5.py.
  song table  SLPM_869.37 0x369d8, 32 bytes: u16 song id, chart B (NORMAL / HYPER / EX), chart A (5-button,
              0 = none); +0x0e level of chart B, +0x10 level of chart A.  The first record of an id is NORMAL (+ 5-button), the second HYPER, the
              third EX (chart B each).
  sound sets  0x39390, 8 bytes by song id: u16 key-sound map file, bank file, volumes.
  XA table    0x38d78, 20 bytes by song id: channel, start sector, length (sectors of that channel).
Charts (PS1): 8-byte events u32 time (1/60 s), u8 type | lane << 4, u8 value, u16.  Converted to pop'n 14
events (ms, lane, type, value): notes 0 -> 1, sound assignments 1 -> 2 and auto sounds 5 (lane != 0) -> 7 with
the sound number - 31 (14 numbers count from 1; PS1 32.. are map entries 0..), BPM 2 -> 4, end 4 -> 6,
measure lines (type 0, lane 12) -> 10 with beat lines 11 between them; the time-0 header of pop'n 14 charts
(types 5 / 8) is copied.  Key sounds: each map entry is rendered (ps1snd) and stored as one 44.1 kHz sample.
"""
import os, struct, hashlib
import numpy as np
from scipy.signal import resample_poly
from iso import Iso
from pak import files, pack
from previewmix import mix_preview
from popn8 import P8
from popn7 import fill_missing
from popn10 import bgm14
import adpcm, ps1snd, xa
import genrefont as GF
import songs5 as S5

EXE, POPDATA, XAFILE = '/SLPM_869.37', '/POPDATA.PAK', '/POP5XA.PAK'
SONG_TAB, SONG_REC, SOUND_TAB, XA_TAB = 0x369d8, 32, 0x39390, 0x38d78
FPS = 60
BANNER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'banners5')
SOUND_MAX_S = 4.0                      # key sounds are cut after this (rendered sounds share no samples)
MAX_BANK_DATA = 1500 * 1024            # PS2 SPU2 RAM is 2 MB total; keep sample data <= 1.5 MB safely
PS1_RATES = (
    (44100, 0x3e44),
    (32000, 0x447d),
    (24000, 0x4800),
    (22050, 0x4a44),
    (16000, 0x507d),
    (12000, 0x5400),
    (11025, 0x5644),
)
BANK14 = bytes.fromhex('77700200')
# time-0 header events of pop'n 14 charts (judge / setup values), copied into every converted chart
HEADER14 = [(0, 15, 5, 1028)] + [(0, 15, 8, v) for v in (118, 4218, 8318, 12420, 16520, 20620)]


class Disc5:
    _cache = {}

    def __init__(self, path):
        iso = Iso(path)
        r = {p: x for p, x in iso.walk()}
        self.path, self.iso = path, iso
        self.exe = iso.read(r[EXE]['lba'], r[EXE]['size'])
        self.files = files(iso.read(r[POPDATA]['lba'], r[POPDATA]['size']))
        self.xa = r[XAFILE]
        self.pitch = ps1snd.pitch_table(self.exe)
        self.recs = []
        o = SONG_TAB
        while True:
            w = struct.unpack_from('<16H', self.exe, o)
            if w[1] == 0 or w[1] >= len(self.files):
                break
            self.recs.append(w); o += SONG_REC
        # ゲームの曲表は SONG_TAB の 0x18 バイト前から 32 バイトずつ（SLPM_869.37 0x80018228、102 件）:
        # ゲームのレコード k = 上で読んだ recs[k-1] の w4〜w15（属性）+ recs[k] の w0〜w3（曲番号・譜面）。
        # 属性を正しいレコードに付け直し、w4 = キー音セット番号、w5 = 背景／キャラ、w6 = フラグ、w7 / w8 = レベル、
        # w9 = 表示 BPM とする（以前は 1 件ずれた属性を使い、レベルが隣の曲の値になっていた。REPORT 4.39）
        attrs = [struct.unpack_from('<12H', self.exe, SONG_TAB - 0x18)] + [w[4:16] for w in self.recs[:-1]]
        self.recs = [tuple(w[:4]) + tuple(a) for w, a in zip(self.recs, attrs)]
        self._xa_ch = {}

    @classmethod
    def get(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def chart(self, k):
        x = self.files[k]
        pid, ents = pack(x)
        t, o, z = ents[0]
        c = x[o:o + z]
        return [struct.unpack_from('<IBBH', c, j) for j in range(0, len(c) - 7, 8)]

    def xa_song(self, song):
        ch, start, length = struct.unpack_from('<3I', self.exe, XA_TAB + 20 * song)
        if ch not in self._xa_ch:
            self._xa_ch[ch] = xa.channel_sectors(self.path, self.xa['lba'], self.xa['size'] // 2048, ch)
        return xa.decode_sectors(self._xa_ch[ch][start:start + length])


def convert_chart(ev):
    """PS1 pop'n 5 chart events -> pop'n 14 events."""
    out = list(HEADER14)
    measures = sorted(t for t, c, v, w in ev if c == 0xc0)
    bpm = None
    for t, c, v, w in ev:
        if t >= 0x7fff:                                # end of the event list
            continue
        ty, ln = c & 15, c >> 4
        ms = round(t * 1000 / FPS)
        if ty == 0 and ln < 9 and not (t == 0 and ln == 0 and v):
            out.append((ms, ln, 1, 0))
        elif ty == 1 and ln < 9:
            if v >= 32:
                out.append((ms, ln, 2, v - 31))
            elif v == 0:
                out.append((ms, ln, 2, 0))
            # v in 1..31 (e.g. 20..22): character motion cues, not silence — keep current lane sound
        elif ty == 5 and ln != 0 and v >= 32:
            out.append((ms, 8, 7, v - 31))
        elif ty == 2:
            bpm = bpm or w
            out.append((ms, 15, 4, w))
        elif ty == 4:
            out.append((ms, 15, 6, 0))
    for n, t in enumerate(measures):                  # measure lines and the beat lines between them
        out.append((round(t * 1000 / FPS), 15, 10, n))
        nxt = measures[n + 1] if n + 1 < len(measures) else t + (t - measures[n - 1] if n else 0)
        for b in range(4):
            out.append((round((t + (nxt - t) * b / 4) * 1000 / FPS), 15, 11, 26 if b == 0 else 27))
    out.sort(key=lambda e: (e[0], {2: 0, 4: 0, 10: 1, 11: 1}.get(e[2], 2)))
    return out


def container(sections):
    """[N, H, 5B, EX, battle N, battle H] event lists -> pop'n 14 chart container.  A missing chart (None) is
    a section without notes (header and end only): pop'n 14 containers have every section, and readers take
    a section's end from the next offset."""
    body, offs = bytearray(), []
    end = max(e[0] for evs in sections if evs for e in evs)
    for evs in sections:
        if evs is None:
            evs = HEADER14 + [(end, 15, 6, 0)]
        offs.append(32 + len(body))
        for e in evs:
            body += struct.pack('<IBBH', *e)
    out = struct.pack('<8I', *(offs + [0] * (8 - len(offs)))) + bytes(body)
    return out + bytes(-len(out) % 2048)


def _vols(disc, sound_set):
    """サウンド表 +4 / +6 = キー音 / BGM の音量（SetSongSeVol / SetSongBgmVol の DefVol）。"""
    return struct.unpack_from('<2H', disc.exe, SOUND_TAB + 8 * sound_set + 4)


def bank14_ps1(disc, sound_set):
    """The key sounds of sound set `sound_set` rendered to a pop'n 14 bank (one mono sample per sound).

    The sound table is indexed by the chart record's sound-set number (record word 4, minus 1), NOT by the
    song id: for songs 0..60 both agree, but the alternate arrangements (ids 61..71) and the extra songs
    68 / 69 have their own sets (e.g. id 68 -> set 91, while table entry 68 is ヨーデル's set)."""
    km, bk = struct.unpack_from('<2H', disc.exe, SOUND_TAB + 8 * sound_set)
    return bank14_from(disc, disc.files[km], disc.files[bk])


def _pick_rate(max_ratio, cap_rate):
    """Choose the lowest native wp02 rate >= 44100 * max_ratio / 1.05 (at least 16000 Hz, capped at cap_rate)."""
    need = 44100.0 * max_ratio / 1.05
    best = PS1_RATES[-1]
    for r, sf in reversed(PS1_RATES):
        if r > cap_rate:
            continue
        best = (r, sf)
        if r >= max(16000, need):
            return best
    return best


def _pan14(pn):
    """PS1 のパン（dd 命令の 2 バイト目、符号付き -20..+20 = 左いっぱい..右いっぱい。ドライバは +20 して
    0..40 の 41 段の表で左右の音量を決める）-> pop'n 14 のトーンの位置（1..127、0x40 = 中央。モノラルは
    左右 2 バイトとも同じ値: 純正のバンクと同じ）。以前は ±20 を ±10/64 にしか振らず、2 バイトも別の値だった"""
    return max(1, min(127, int(round(64 + pn * 63 / 20.0))))


def key_volume(bank, se_vol, bgm_vol):
    """曲ごとの音量（ゲームの SetSongSeVol / SetSongBgmVol の DefVol: キー音 0..0x3fff、BGM（CD 音声）0..0x7fff）
    からキー音と BGM の比を出し、pop'n 14 バンクのキー音量（ヘッダ +8、既定 100）に反映する。BGM は変換で
    元の大きさのままなので、比が PS1 全作品の中央値（REL_REF）なら 100（REPORT 4.39）"""
    if not se_vol or not bgm_vol or bank[:4] != BANK14:
        return bank
    rel = (se_vol / 16383.0) / (bgm_vol / 32767.0)
    kv = max(50, min(127, int(round(100 * rel / REL_REF))))
    return bank[:8] + bytes((kv,)) + bank[9:]


REL_REF = 1.14            # PS1 全作品の (キー音量 / 0x3fff) / (BGM 音量 / 0x7fff) のおおよその中央値


def bank14_from(disc, keymap, bank, n_entries=256, sample_base=0x20):
    # PS1 bank header bytes 0..3 store (sample_base << 4) in big-endian (e.g. 0x0200->0x20, 0x0260->0x26, 0x0800->0x80)
    if len(bank) >= 8:
        hdr_base = struct.unpack_from('>I', bank, 0)[0] >> 4
        if 0 < hdr_base < 0x100:
            sample_base = hdr_base
    tag = b'b5v7' if (n_entries, sample_base) == (256, 0x20) else b'b5v7' + struct.pack('<HH', n_entries, sample_base)
    key = hashlib.sha1(tag + keymap + bank).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bank')
    if os.path.exists(path):
        return open(path, 'rb').read()
    smp = ps1snd.bank_samples(bank)
    tracks = ps1snd.parse_tracks(keymap, n_entries=n_entries, sample_base=sample_base)

    def build_at(cap_rate, max_s):
        resamp_cache = {}
        idx, data, tab = {}, bytearray(), bytearray()
        out_smp = []

        def get_resampled(si, note, detune, target_rate):
            x, off, fine = smp[si]
            pf, ratio = ps1snd.pitch_ratio(disc.pitch, note, off, fine, detune)
            k = (si, pf, target_rate)
            if k not in resamp_cache:
                # Playback speed relative to target_rate (sample played at 44100*ratio Hz -> resample to target_rate)
                up, down = ps1snd._frac(ratio * 44100.0 / target_rate)
                y = resample_poly(x, down, up) if (up, down) != (1, 1) else x
                y = y[:int(max_s * target_rate)]
                nz = np.nonzero(np.abs(y) > 64)[0]
                y = y[:nz[-1] + 1] if len(nz) else y[:28]
                if len(y) < 28:
                    y = np.zeros(28, dtype=np.float32)
                resamp_cache[k] = y
            return k, resamp_cache[k]

        for j in range(max(tracks) + 1 if tracks else 0):
            evs = [e for e in tracks.get(j, ()) if 0 <= e[1] < len(smp)]
            if not evs:
                tab += bytes(16); continue
            # Pick optimal native wp02 rate for this tone based on its highest-pitched note
            max_ratio = max(ps1snd.pitch_ratio(disc.pitch, e[2], smp[e[1]][1], smp[e[1]][2], e[6])[1] for e in evs)
            r_eff, sf = _pick_rate(max_ratio, cap_rate)
            max_len = int(max_s * r_eff)
            if len(evs) == 1:
                _t, si, note, vel, volume, pan, detune = evs[0]
                k, y = get_resampled(si, note, detune, r_eff)
                if k not in idx:
                    enc = adpcm.encode_vag(np.clip(np.round(y), -32768, 32767).astype(np.int32))
                    idx[k] = len(out_smp); out_smp.append((len(data), len(enc), sf, r_eff)); data += enc
                smp_i = idx[k]
                pn = max(-20, min(20, pan))
                vol = max(1, min(0x7f, volume * min(vel, 127) // 127))
            else:
                parts = []
                end_len = 0
                w_pan = w_sum = 0.0
                for t_sec, si, note, vel, volume, pan, detune in evs:
                    start = int(round(t_sec * r_eff))
                    if start >= max_len:
                        continue
                    _, y = get_resampled(si, note, detune, r_eff)
                    g = (volume / 127.0) * (min(vel, 127) / 127.0)
                    if g <= 0:
                        continue
                    seg = y[:max_len - start]
                    parts.append((start, seg, g))
                    end_len = max(end_len, start + len(seg))
                    w_pan += max(-20, min(20, pan)) * g
                    w_sum += g
                if not parts or end_len == 0:
                    tab += bytes(16); continue
                mix = np.zeros(end_len, dtype=np.float64)
                for start, seg, g in parts:
                    mix[start:start + len(seg)] += seg * g
                pk = float(np.max(np.abs(mix)))
                if pk > 32767.0:
                    mix *= 32767.0 / pk
                nz = np.nonzero(np.abs(mix) > 64)[0]
                mix = mix[:nz[-1] + 1] if len(nz) else mix[:28]
                if len(mix) < 28:
                    mix = np.zeros(28, dtype=np.float64)
                enc = adpcm.encode_vag(np.clip(np.round(mix), -32768, 32767).astype(np.int32))
                smp_i = len(out_smp); out_smp.append((len(data), len(enc), sf, r_eff)); data += enc
                pn = max(-20, min(20, w_pan / w_sum)) if w_sum > 0 else 0
                vol = 0x7f
            _, sz_b, _, sr = out_smp[smp_i]
            ms = sz_b // 16 * 28 * 1000 // sr
            tab += bytes((0, 0xff, 0, 1)) + struct.pack('<I', ms) + bytes((_pan14(pn),) * 2) + \
                struct.pack('<HI', smp_i, vol)
        return tab, out_smp, data

    # Fit comfortably inside PS2 SPU2 RAM (2 MB total -> cap sample data at 1.5 MB)
    for cap_rate, max_s in ((44100, SOUND_MAX_S), (22050, SOUND_MAX_S), (16000, SOUND_MAX_S),
                            (12000, 3.0), (11025, 2.5), (11025, 1.8)):
        tab, out_smp, data = build_at(cap_rate, max_s)
        if len(data) <= MAX_BANK_DATA:
            break
    out = bytearray(BANK14 + struct.pack('<III', 0x10, 0x6464, 0))
    out += tab + bytes(0x8000 - len(out) - len(tab))
    out += struct.pack('<4I', len(out_smp), len(data), 0, 0)
    for off, size, sf, _sr in out_smp:
        out += struct.pack('<IIHHI', off, size, 1, sf, 0)
    out += data
    out = bytes(out) + bytes(-len(out) % 2048)
    os.makedirs(adpcm.CACHE, exist_ok=True)
    open(path, 'wb').write(out)
    return out


def bgm14_ps1(disc, song):
    """The song's XA BGM -> pop'n 14 BGM (37.8 -> 44.1 kHz, PS-ADPCM)."""
    ch, start, length, _one, fix = struct.unpack_from('<5I', disc.exe, getattr(disc, 'xa_tab', XA_TAB) + 20 * song)
    key = hashlib.sha1(b'x5v2' + disc.path.encode() + struct.pack('<4I', ch, start, length, fix)).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bgm')
    if os.path.exists(path):
        return open(path, 'rb').read()
    # XA 表の 5 番目の値（ゲーム内のデバッグ表示名 "FIX"）は同期の補正: ゲームは再生開始セクタに FIX を足し、
    # XA の先頭 FIX セクタ分（1 倍速で 1/75 秒ずつ）を飛ばして鳴らす（pop'n 5 SLPM_869.37 0x8001ef1c:
    # START_SECTOR += FIX）。飛ばさないと BGM が遅れてキー音が走る（ハイテンション 38 = 0.51 秒、
    # ゲッターロボ 34 = 0.45 秒）。PS1 の pop'n 1〜6・アニメロ・ディズニーとも同じ 20 バイトの表
    skip = int(round(fix * 37800 / 75))
    chans = []
    for c in disc.xa_song(song):
        c = c[skip:]
        y = resample_poly(c.astype(np.float64), 7, 6)          # 37800 -> 44100
        chans.append(adpcm.encode(np.clip(np.round(y), -32768, 32767).astype(np.int32)))
    data = adpcm.join(*chans)
    gb = struct.pack('<4sIIIIIII', b'GbTs', 0x24, 0x800, len(data), 0x20, 0, 44100, 2) + bytes(0x800 - 32) + data
    out = bgm14(gb)
    open(path, 'wb').write(out)
    return out


# Alt-arrangement HYPER / EX charts stored under separate song IDs (separate BGM & key-sound bank):
#   base_sid -> {slot_idx (1=H, 3=EX): alt_sid}
#   どの曲の別アレンジかは、レコードの並び（HYPER 群・EX 群の中で元曲の位置に入っている）と
#   BGM（XA）の長さ・BPM・譜面の終わりの一致で決めた（REPORT 6.9）。以前の 48→66/70・59→67 は誤りで、
#   66 はバラード（BPM 120・XA 2211 セクタ）、67 はキューバングルーヴ（BPM 180・XA 2172）、
#   70 はクラシック５の EX（HYPER の 63 と同じ BPM 150・終わり 97.4 秒）。
#   71 はキューバングルーヴの EX（曲表を正しく区切るとレベル 27・BPM 180。以前は区切りのずれで 0 に見えていた）。
ALT_ARR = {
    36: {1: 61},            # ガンダム / 翔べ！ガンダム (H)
    41: {1: 62},            # アイドルポップ / ファーストステップ (H)
    43: {1: 63, 3: 70},     # クラシック５ / Step in Space (H, EX)
    44: {1: 64},            # ディーアイワイ / 日曜大工 (H)
    45: {1: 65},            # ピュア / セイシュンing (H)
    46: {1: 66},            # バラード (H)
    49: {1: 67, 3: 71},     # キューバングルーヴ (H, EX)
}


class P5(P8):
    def __init__(self, path, index, stand_in):
        self.ver, self.index = 5, index
        disc = self.disc = Disc5.get(path)
        recs = [w for w in disc.recs if w[0] == index]
        main = recs[0]
        n_ev = disc.chart(main[1])
        b5 = disc.chart(main[2]) if main[2] else None
        hy = disc.chart(recs[1][1]) if len(recs) > 1 else None
        ex = disc.chart(recs[2][1]) if len(recs) > 2 else None
        lv_h = recs[1][7] if hy else 0
        lv_ex = recs[2][7] if ex else 0
        # キー音のセットは曲番号ではなく譜面レコードの w[4]（属性を付け直した後。REPORT 6.9 / 4.39）。BGM（XA）は曲番号のまま
        self.sd_files = [key_volume(bank14_ps1(disc, main[4]), *_vols(disc, main[4])), None, bgm14_ps1(disc, index)]
        for r in recs[1:3]:
            if r[4] != main[4] and struct.unpack_from('<2H', disc.exe, SOUND_TAB + 8 * r[4]) != \
                    struct.unpack_from('<2H', disc.exe, SOUND_TAB + 8 * main[4]):
                print("pop'n 5 song %d: HYPER/EX record uses another key-sound set (%d vs %d)" % (index, r[4], main[4]))
        self.slot_sd = {}
        for sl, alt_id in ALT_ARR.get(index, {}).items():
            alt_recs = [w for w in disc.recs if w[0] == alt_id]
            if not alt_recs:
                continue
            aw = alt_recs[0]
            if sl == 1 and hy is None:
                hy, lv_h = disc.chart(aw[1]), aw[7]
            elif sl == 3 and ex is None:
                ex, lv_ex = disc.chart(aw[1]), aw[7]
            else:
                continue
            bk_off = len(self.sd_files)
            self.sd_files.extend([key_volume(bank14_ps1(disc, aw[4]), *_vols(disc, aw[4])), bgm14_ps1(disc, alt_id)])
            self.slot_sd[sl] = (bk_off, bk_off + 1)
        secs = [convert_chart(n_ev), convert_chart(hy) if hy else None, convert_chart(b5) if b5 else None,
                convert_chart(ex) if ex else None, convert_chart(n_ev), convert_chart(n_ev)]
        chart = container(secs)
        self.sd_files[1] = chart
        self.preview = mix_preview(*self.sd_files[:3])
        lv = [main[7], lv_h, (main[8] or main[7]) if b5 else 0, lv_ex, main[7], main[7]]
        self.levels = bytes(max(0, min(x, 0x7f)) for x in lv)
        self.genre = S5.GENRE[index].encode('cp932')
        self.title = S5.TITLE[index].encode('cp932')
        self.artist = S5.ARTIST[index]
        self.comment = S5.COMMENT[index].encode('cp932')
        self.band = 0
        self.char_src = stand_in
        self.char_ids, self.chars, self.bg_src, self.bg = stand_in.char_ids, stand_in.chars, stand_in, stand_in.bg

    def image(self, off):
        from PIL import Image
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist or ' ')
        if off == 0x40:
            # banner: pop'n 5 has none (banners came with pop'n 6).  Local assets/banners5 or RemyWiki fetch;
            # --official-banners or songs without one: the in-game genre logo on black, 244x58
            import remybanners as RB
            fn = os.path.join(BANNER_DIR, '%d.png' % self.index)
            im = RB.get_banner(self.ver, self.index, self.title, self.genre, local_path=fn)
            if im is not None:
                return im
            import tim
            x = self.disc.files[268]
            pid, ents = pack(x)
            n = _logo_index(self.disc, self.index)
            t, o, z = ents[n]
            from ps1lz import unpack
            logo = tim.decode(unpack(x[o:o + z])[1])
            logo = logo.resize((244, 51), Image.LANCZOS)
            im = Image.new('RGBA', (244, 58), (0, 0, 0, 255))
            im.paste(logo, (0, 3), logo)
            return im
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)


def _logo_index(disc, song):
    """Genre logo / comment image number (POPDATA #268 / #195 + n) of a song: matched by list name."""
    return S5.LOGO.get(song, 0)
