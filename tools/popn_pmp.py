"""pop'n music portable (PSP, ULJM-05605.ISO) songs in the shape proto_stage3 takes from P13 / P8 / P5.

Data formats inside ULJM-05605.ISO (/PSP_GAME/USRDIR/):
  DAT.BIN        Shade-LZ compressed tables; entry 12 holds the 81 song records (genre, title, artist,
                 comment, 7 difficulty levels [5N,5H,7N,7H,9N,9H,9EX], 7 note counts).
  PLAYDATA.BIN   682 uncompressed charts in exact pop'n 14 8-byte event format (<IBBH: t_ms, lane, type, val).
                 9-button charts (N / H / EX) modified for PSP are reconstructed back to AC charts using
                 cached pop-toriaezu.com data in assets/ac_charts_pmp/, recovering keysounds from PSP notes
                 and auto-play (type 7) events.  5-button charts (lanes 2..6) are used directly from PSP 5N.
  TRACKPTS.BIN   93 (raw VAG body, Sony PPHD header) pairs -> pop'n 14 'wp02' keysound banks (44.1 kHz
                 samples copied losslessly; non-44.1 kHz samples resampled to 44.1 kHz and cached).
  snd/g1/        ATRAC3plus backing tracks (zz_<stem>_bt.at3) -> 44.1 kHz stereo PS-ADPCM (01006408),
                 trimming fact_delay + 340 samples (2388 for fact_delay=2048) so BGM matches chart type 3.
  snd/p1/        ATRAC3plus previews (<stem>_pre.at3) -> pop'n 14 SDP preview stream (same converter).
  MSC_CARD_R.BIN Shade-LZ compressed SHTXPS 242x58 8bpp RGBA banners -> padded 1 px left/right to 244x58.

Characters and backgrounds borrow a stand-in from pop'n 9 (same as pop'n 2..8).
"""
import os, io, re, json, struct, bisect, hashlib
from collections import defaultdict
import numpy as np
from scipy.signal import resample_poly
from PIL import Image
import av

from iso import Iso
from proto_stage2 import BANK14
import adpcm
import charbuild as CB
import psplayer as PL
import genrefont as GF
import songs_pmp as SP

AC_CHART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'ac_charts_pmp')
HEADER14 = [(0, 15, 5, 1028)] + [(0, 15, 8, v) for v in (118, 4218, 8318, 12420, 16520, 20620)]
BANK_TONES, BANK_DIR = 0x10, 0x8000
AT3_EXTRA_TRIM = 340                           # empirical lead-in beyond RIFF fact_delay (total 2388 samples)
KEY_LEAD = 300                                 # レーンの最初のキー音の切り替えをノーツの何 ms 前に置くか（reconstruct_ac_chart）


def dec_shade(src):
    """Shade Engine LZ decompressor (used by DAT.BIN and MSC_CARD_R.BIN)."""
    out = bytearray()
    i, n, last_dist = 0, len(src), 1
    while i < n:
        c = src[i]; i += 1
        if c == 0:
            break
        if c < 0x20:
            out += src[i:i + c]; i += c
        elif c < 0x40:
            cnt = ((c & 0x1f) << 8) | src[i]; i += 1
            out += src[i:i + cnt]; i += cnt
        elif c < 0x50:
            cnt = (c & 0x0f) + 4; val = src[i]; i += 1
            out += bytes([val]) * cnt
        elif c < 0x60:
            cnt = (((c & 0x0f) << 8) | src[i]) + 4; i += 1; val = src[i]; i += 1
            out += bytes([val]) * cnt
        elif c < 0x80:
            for _ in range(c & 0x1f):
                out.append(out[-last_dist])
        else:
            ln = ((c >> 5) & 3) + 4
            last_dist = ((c & 0x1f) << 8) | src[i]; i += 1
            for _ in range(ln):
                out.append(out[-last_dist])
    return bytes(out)


def clean_text(s):
    """Strip Shade Engine display tags (#u080, #c01, #B01, #X...) and unescape ## -> #."""
    s = re.sub(r'##|#[ucBX]\d{2,3}', lambda m: '#' if m.group() == '##' else '', s)
    return s.strip()


def _cstr(buf, off):
    return buf[off:buf.index(0, off)].decode('cp932', 'replace')


class DiscPMP:
    _cache = {}

    def __init__(self, path):
        self.path = path
        self.iso = Iso(path)
        self.files = {p.upper(): r for p, r in self.iso.walk() if not r['dir']}
        self.r_dat, self.ents_dat = self._open_bin('/PSP_GAME/USRDIR/DAT.BIN')
        self.r_play, self.ents_play = self._open_bin('/PSP_GAME/USRDIR/PLAYDATA.BIN')
        self.r_trk, self.ents_trk = self._open_bin('/PSP_GAME/USRDIR/TRACKPTS.BIN')
        self.r_crd, self.ents_crd = self._open_bin('/PSP_GAME/USRDIR/MSC_CARD_R.BIN')
        self.r_g2, self.ents_g2 = self._open_bin('/PSP_GAME/USRDIR/GRP2.BIN')
        self.r_har, self.ents_har = self._open_bin('/PSP_GAME/USRDIR/HARIAI_CHR.BIN')
        self.r_ico, self.ents_ico = self._open_bin('/PSP_GAME/USRDIR/CHRICON_R.BIN')
        self.r_bg, self.ents_bg = self._open_bin('/PSP_GAME/USRDIR/CHR_BG.BIN')
        self.o12 = dec_shade(self._read_bin(self.r_dat, self.ents_dat[12]))
        self.o9 = dec_shade(self._read_bin(self.r_dat, self.ents_dat[9]))
        self.o11 = dec_shade(self._read_bin(self.r_dat, self.ents_dat[11]))
        n11 = struct.unpack_from('<I', self.o11, 0x10)[0]
        self.char11_by_c0 = {}
        for i in range(n11):
            rec = struct.unpack_from('<23H', self.o11, 0x14 + i * 46)
            self.char11_by_c0.setdefault(rec[0], rec)
        self.ver = 15
        self._vblobs, self._vnames, self._vicons, self._char_cache, self._bg_cache = {}, {}, {}, {}, {}
        self._vnameplates = {}                                # char_id -> 公式ネームプレート（88x32）
        self.r_np, self.ents_np = self._open_bin('/PSP_GAME/USRDIR/GG_CHARA.BIN')
        # キャラ名の表（0x5690 から 28 バイト × 84: 文字番号, 名前, u16 立ち絵番号 × 2, ...）。曲の表の番号とは並びが
        # 違う（MZD が 3 曲で 1 件など）ので、キャラの表（r11[16] / [17]）と共通の番号で引く
        self.name_by_id = {}
        for c in range(84):
            x = struct.unpack_from('<4I', self.o9, 0x5690 + c * 0x1c)
            if 0 < x[1] < len(self.o9):
                self.name_by_id.setdefault(x[2] >> 16, _cstr(self.o9, x[1]))
        # Pre-scan PLAYDATA note counts for slot lookup
        self.play_stats = []
        for idx in range(len(self.ents_play)):
            raw = self._read_bin(self.r_play, self.ents_play[idx])
            nn = 0
            for o in range(0, len(raw) - 7, 8):
                t, ln, ty, val = struct.unpack_from('<IBBH', raw, o)
                if t == 0 and ln == 0 and ty == 0 and val == 0:
                    break
                if ty == 1:
                    nn += 1
            self.play_stats.append(nn)
        # Load cached AC chart index (assets/ac_charts_pmp/index.json)
        idx_path = os.path.join(AC_CHART_DIR, 'index.json')
        self.ac_idx = json.load(open(idx_path, encoding='utf-8')) if os.path.exists(idx_path) else {}

    @classmethod
    def get(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def _open_bin(self, iso_path):
        r = self.files[iso_path.upper()]
        hdr = self.iso.read(r['lba'], 0x800)
        n, align, unit, shift, mask = struct.unpack_from('<5I', hdr, 0)
        tab_bytes = 20 + 4 * n
        hdr_full = self.iso.read(r['lba'], ((tab_bytes + align - 1) // align) * align)
        vals = struct.unpack_from(f'<{n}I', hdr_full, 20)
        return r, [((v >> shift) * align, (v & mask) * unit) for v in vals]

    def _read_bin(self, r, ent):
        off, sz = ent
        return self.iso.read(r['lba'] + off // 2048, sz)

    def read_file(self, iso_path):
        r = self.files[iso_path.upper()]
        return self.iso.read(r['lba'], r['size'])

    def song_meta(self, k):
        ptr = struct.unpack_from('<I', self.o12, 0x14 + k * 8)[0]
        g = clean_text(_cstr(self.o12, struct.unpack_from('<I', self.o12, ptr + 8)[0]))
        t = clean_text(_cstr(self.o12, struct.unpack_from('<I', self.o12, ptr + 12)[0]))
        a = clean_text(_cstr(self.o12, struct.unpack_from('<I', self.o12, ptr + 16)[0]))
        c = clean_text(_cstr(self.o12, struct.unpack_from('<I', self.o12, ptr + 20)[0]))
        lv = list(self.o12[ptr + 0x18:ptr + 0x1f])           # [5N, 5H, 7N, 7H, 9N, 9H, 9EX]
        u16s = struct.unpack_from('<10H', self.o12, ptr + 0x24)
        notes = tuple(u16s[2:9])                              # [5N, 5H, 7N, 7H, 9N, 9H, 9EX]
        return dict(genre=g, title=t, artist=a, comment=c, lv=lv, notes=notes)

    def find_play_slots(self, k, want):
        if k in SP.PLAY_SLOTS_OVERRIDE:
            return dict(SP.PLAY_SLOTS_OVERRIDE[k])
        ps = self.play_stats
        for base in range(5, len(ps) - 7):
            w = ps[base + 1:base + 8]
            if (w[0], w[1]) == (want[0], want[1]):
                i5 = base + 1
            elif (w[1], w[0]) == (want[0], want[1]):
                i5 = base + 2
            else:
                continue
            if not ((w[2], w[3]) == (want[2], want[3]) or (w[3], w[2]) == (want[2], want[3])):
                continue
            if (w[4], w[5]) == (want[4], want[5]):
                i9n, i9h = base + 5, base + 6
            elif (w[5], w[4]) == (want[4], want[5]):
                i9n, i9h = base + 6, base + 5
            else:
                continue
            i9ex = base + 7 if want[6] else None
            if i9ex is not None and w[6] != want[6]:
                continue
            return {'5N': i5, '9N': i9n, '9H': i9h, '9EX': i9ex}
        raise KeyError(f'PLAYDATA slots not found for k={k}, want={want}')

    def chart_events(self, pid):
        raw = self._read_bin(self.r_play, self.ents_play[pid])
        return parse_chart_events(raw)

    def trk_pair(self, pi):
        vb = self._read_bin(self.r_trk, self.ents_trk[2 * pi])
        hd = self._read_bin(self.r_trk, self.ents_trk[2 * pi + 1])
        return hd, vb

    def banner_image(self, ban_idx):
        raw = self._read_bin(self.r_crd, self.ents_crd[ban_idx])
        return decode_banner(raw)

    def raw(self, eid):
        return self._vblobs[eid]

    raw_entry = raw

    def cstr(self, ptr):
        return self._vnames.get(ptr, b'')

    def _decode_icon(self, ico_i):
        """Decode CHRICON_R.BIN 64x64 SHTXPS icon, crop transparent padding, and fit centered into 32x32."""
        im = decode_shtxps(dec_shade(self._read_bin(self.r_ico, self.ents_ico[ico_i])))
        bb = im.getbbox()
        if bb:
            im = im.crop(bb)
        sc = min(32.0 / max(1, im.width), 32.0 / max(1, im.height))
        nw, nh = max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))
        im = im.resize((nw, nh), Image.LANCZOS)
        out = Image.new('RGBA', (32, 32), (0, 0, 0, 0))
        out.paste(im, ((32 - nw) // 2, (32 - nh) // 2), im)
        return out

    def char_icon_im(self, cid):
        return self._vicons[cid]

    def char_nameplate_im(self, cid):
        return self._vnameplates.get(cid)

    def _load_nameplate(self, cid, r11, p):
        """公式ネームプレート（GG_CHARA.BIN、番号は r11[5] = 1P / r11[6] = 2P、1 始まり）。"""
        i = r11[5 + p] - 1
        if 0 < i < len(self.ents_np):
            d = dec_shade(self._read_bin(self.r_np, self.ents_np[i]))
            if d[:6] == b'SHTXPS':
                self._vnameplates[cid] = decode_shtxps(d)

    def _alloc_blob(self, blob):
        eid = len(self._vblobs) + 1
        self._vblobs[eid] = blob
        return eid

    def _alloc_name(self, s):
        nid = len(self._vnames) + 1
        self._vnames[nid] = (s or ' ').encode('cp932', 'replace')
        return nid

    def song_chars(self, index, char_ver):
        """Build 1P / 2P pop'n 14 character records for PMP1 song `index`."""
        ptr = struct.unpack_from('<I', self.o12, 0x14 + index * 8)[0]
        _, cidx, c0, _ = struct.unpack_from('<4H', self.o12, ptr)
        r11 = self.char11_by_c0[c0]
        cname = self.name_by_id.get(r11[16]) or self.name_by_id.get(r11[17]) or f'PMP_{index}'
        return self._row_chars(r11, cname, char_ver)

    def _row_chars(self, r11, cname, char_ver):
        """キャラの表の 1 行 -> (1P / 2P のキャラ番号, 記録)。"""
        vbits = (1 << (char_ver - 1)) if 1 <= char_ver <= 14 else 0

        cids, recs = [], []
        for p in range(2):
            grp_i = max(0, r11[1 + p] - 1)
            har_i = max(1, min(len(self.ents_har) - 1, r11[7 + p] - 1))
            ico_i = max(1, min(len(self.ents_ico) - 1, r11[14 + p] - 1))
            cid = (grp_i << 1) | p
            if cid in self._char_cache:
                cids.append(cid); recs.append(self._char_cache[cid]); continue
            raw_g = self._read_bin(self.r_g2, self.ents_g2[grp_i])
            main_e = self._alloc_blob(_pmp1_dance_to_anim_entry(raw_g, f'pmp1_{grp_i}'))
            pim = decode_shtxps(dec_shade(self._read_bin(self.r_har, self.ents_har[har_i])))
            port_e = self._alloc_blob(CB.build_portrait_entry(pim, cache_key=f'pmp1_p_{har_i}'))
            iim = self._decode_icon(ico_i)
            self._vicons[cid] = iim
            self._load_nameplate(cid, r11, p)
            nptr = self._alloc_name(cname)
            rec = bytearray(CB.build_char_record(nptr, vbits, 0, port_e, main_e))
            struct.pack_into('<I', rec, 37 * 4, char_ver)
            self._char_cache[cid] = bytes(rec)
            cids.append(cid); recs.append(bytes(rec))
        return tuple(cids), recs

    def extra_costumes(self):
        """曲を取り込まない（PS2 版と重複）・曲の担当ではないが、立ち絵が新しい 15 の衣装。[(キャラ番号, 記録, 作品), ...]。
        ユーリ・花、かごめ・空、アルト（それぞれ曲の 2P）と、15 のメドレーの MZD（キャラの表の 257）。"""
        out = []
        for k in (64, 65, 66):
            cids, recs = self.song_chars(k, 15)
            out.append(((cids[1],), [recs[1]], 15))
        r11 = self.char11_by_c0[257]
        cids, recs = self._row_chars(r11, 'MZD', 15)
        out.append(((cids[0],), [recs[0]], 15))
        return out

    def extra_mimi_nyami(self):
        """15 のミミ・ニャミ（帽子のつばが青／黄）と、ポータブルのミミ・ニャミ（白い帽子）。[(キャラ番号, 記録, 作品), ...]。

        曲の表・キャラの表から引けるのは 15 のミミだけで、ほかはディスクにデータだけがある（絵を見て番号を対応させた）。
        番号は (アニメ, 立ち絵, アイコン, ネームプレート) の添字で、1P / 2P の組。"""
        specs = (('ミミ', ((171, 79, 85, 92), (172, 80, 86, 93))), ('ミミ', ((285, 81, 87, 94), (286, 82, 88, 95))),
                 ('ニャミ', ((189, 104, 114, 116), (190, 105, 115, 117))), ('ニャミ', ((287, 106, 116, 118), (288, 107, 117, 119))))
        out = []
        for cname, pair in specs:
            cids, recs = [], []
            for p, (grp_i, har_i, ico_i, np_i) in enumerate(pair):
                cid = (grp_i << 1) | p
                if cid not in self._char_cache:
                    raw_g = self._read_bin(self.r_g2, self.ents_g2[grp_i])
                    main_e = self._alloc_blob(_pmp1_dance_to_anim_entry(raw_g, f'pmp1_{grp_i}'))
                    pim = decode_shtxps(dec_shade(self._read_bin(self.r_har, self.ents_har[har_i])))
                    port_e = self._alloc_blob(CB.build_portrait_entry(pim, cache_key=f'pmp1_p_{har_i}'))
                    self._vicons[cid] = self._decode_icon(ico_i)
                    self._vnameplates[cid] = decode_shtxps(dec_shade(self._read_bin(self.r_np, self.ents_np[np_i])))
                    rec = bytearray(CB.build_char_record(self._alloc_name(cname), 0, 0, port_e, main_e))
                    struct.pack_into('<I', rec, 37 * 4, 15)
                    self._char_cache[cid] = bytes(rec)
                cids.append(cid); recs.append(self._char_cache[cid])
            out.append((tuple(cids), recs, 15))
        return out

    def song_bg(self, index):
        """Build pop'n 14 512x276 stage BG IMAGE.DAT entry from PMP1 CHR_BG.BIN (cached)."""
        ptr = struct.unpack_from('<I', self.o12, 0x14 + index * 8)[0]
        _, _, c0, _ = struct.unpack_from('<4H', self.o12, ptr)
        r11 = self.char11_by_c0[c0]
        bg_ids = tuple(max(1, min(len(self.ents_bg) - 1, r11[9 + k] - 1)) for k in range(4))
        if bg_ids in self._bg_cache:
            return self._bg_cache[bg_ids]
        panels = [decode_shtxps(dec_shade(self._read_bin(self.r_bg, self.ents_bg[bi])), opaque=True) for bi in bg_ids]
        eid = self._alloc_blob(CB.build_bg_entry(panels, cache_key=f'pmp1_bg_{bg_ids[0]}_{bg_ids[1]}_{bg_ids[2]}_{bg_ids[3]}'))
        self._bg_cache[bg_ids] = eid
        return eid


def parse_chart_events(raw):
    """Unpack PSP PLAYDATA chart events and strip any stray events well past song end (type 6)."""
    evs = []
    for o in range(0, len(raw) - 7, 8):
        t, ln, ty, val = struct.unpack_from('<IBBH', raw, o)
        if t == 0 and ln == 0 and ty == 0 and val == 0:
            break
        evs.append((t, ln, ty, val))
    ends = [t for t, _, ty, _ in evs if ty == 6]
    if ends:
        t_lim = max(ends) + 1000
        evs = [e for e in evs if e[0] <= t_lim]
    return evs


def _build_measure_map(evs):
    ms_list, bpms = [], []
    for t, ln, ty, val in evs:
        if ty == 10:
            if not ms_list or ms_list[-1] != t:
                ms_list.append(t)
        elif ty == 4 and val > 0:
            bpms.append((t, val))
    return ms_list, bpms


def _measure_to_ms(ms_list, bpms, m_idx, frac):
    if m_idx < 0:
        dur = (ms_list[1] - ms_list[0]) if len(ms_list) >= 2 else 2000.0
        return ms_list[0] + (m_idx + frac) * dur
    if m_idx + 1 < len(ms_list):
        t0, t1 = ms_list[m_idx], ms_list[m_idx + 1]
        inner = [(t, b) for t, b in bpms if t0 < t < t1 and b > 0]
        if not inner:
            return t0 + frac * (t1 - t0)
        cur_bpm = next((b for t, b in reversed(bpms) if t <= t0 and b > 0), inner[0][1])
        segs, pt = [], t0
        for bt, nbpm in inner:
            segs.append((pt, bt, cur_bpm))
            pt, cur_bpm = bt, nbpm
        segs.append((pt, t1, cur_bpm))
        beats = [(tb - ta) * b for ta, tb, b in segs]
        tot_b = sum(beats)
        if tot_b <= 0:
            return t0 + frac * (t1 - t0)
        want_b, acc = frac * tot_b, 0.0
        for (ta, tb, b), db in zip(segs, beats):
            if acc + db >= want_b or tb == t1:
                return ta + (want_b - acc) / b if b > 0 else ta
            acc += db
        return t1
    dur = (ms_list[-1] - ms_list[-2]) if len(ms_list) >= 2 else 2000.0
    return ms_list[-1] + (m_idx - (len(ms_list) - 1) + frac) * dur


def reconstruct_ac_chart(psp_evs, ac_obj):
    """Restore a PSP-modified 9-button chart back to its AC chart using pop-toriaezu.com JSON.

    If the PSP chart is already identical to AC (0 shifted / added / removed notes), returns psp_evs
    byte-for-byte untouched.  Otherwise recovers keysounds from exact-lane PSP notes, lane-shifted PSP
    notes, and demoted PSP auto-play (type 7) events, keeping all control events (type 3/4/5/6/8/10/11).
    Returns (events, stats_dict).
    """
    ms_list, bpms = _build_measure_map(psp_evs)
    measures = ac_obj.get('measures', [])
    if not measures or len(ms_list) < 2:
        return psp_evs, None

    lane_snd, psp_notes, psp_autos = {}, [], []
    for t, ln, ty, val in psp_evs:
        if ty == 2:
            lane_snd[ln] = val
        elif ty == 1:
            psp_notes.append((t, ln, lane_snd.get(ln, 0)))
        elif ty == 7:
            psp_autos.append((t, val))

    psp_by_ln = defaultdict(list)
    for t, ln, _ in psp_notes:
        psp_by_ln[ln].append(t)
    for ln in psp_by_ln:
        psp_by_ln[ln].sort()

    def score_dm(dm):
        hits = 0
        for m in measures:
            mlen = m.get('length') or 384
            mnum = m['measure']
            for nt in m.get('notes', []):
                t_est = _measure_to_ms(ms_list, bpms, mnum + dm, nt['position'] / mlen)
                arr = psp_by_ln.get(nt['lane'])
                if not arr:
                    continue
                idx = bisect.bisect_left(arr, t_est)
                for j in (idx - 1, idx):
                    if 0 <= j < len(arr) and abs(arr[j] - t_est) <= 30:
                        hits += 1
                        break
        return hits

    best_dm = max(range(-5, 6), key=score_dm)

    # Detect single-boundary split skew across an internal BPM change (e.g. IDM m=65/66)
    custom_span = {}
    for idx_m, m in enumerate(measures):
        mnum = m['measure']
        mlen = m.get('length') or 384
        pm = mnum + best_dm
        if 0 <= pm and pm + 2 < len(ms_list):
            t0, t1, t2 = ms_list[pm], ms_list[pm + 1], ms_list[pm + 2]
            inner = [(t, b) for t, b in bpms if t0 < t < t1 and b > 0]
            if inner and idx_m + 1 < len(measures):
                nxt = measures[idx_m + 1]
                nbvals = {int(k): v for k, v in (nxt.get('bpm_values') or {}).items()}
                pb = [b for t, b in bpms if t <= t0 + 5 and b > 0]
                if pb and 0 in nbvals and nbvals[0] == inner[0][1]:
                    exp_dur = (mlen / 96.0) * (60000.0 / pb[-1])
                    if abs((inner[0][0] - t0) - exp_dur) <= 30:
                        custom_span[mnum] = (t0, inner[0][0])
                        custom_span[nxt['measure']] = (inner[0][0], t2)

    ac_notes = []
    for m in measures:
        mnum = m['measure']
        mlen = m.get('length') or 384
        pm = mnum + best_dm
        if mnum in custom_span:
            t0, t1 = custom_span[mnum]
            for nt in m.get('notes', []):
                ac_notes.append((t0 + (nt['position'] / mlen) * (t1 - t0), nt['lane'], mnum, nt['position']))
        else:
            for nt in m.get('notes', []):
                t_est = _measure_to_ms(ms_list, bpms, pm, nt['position'] / mlen)
                ac_notes.append((t_est, nt['lane'], mnum, nt['position']))

    used_n = [False] * len(psp_notes)
    used_a = [False] * len(psp_autos)
    matched = [None] * len(ac_notes)

    by_ln = defaultdict(list)
    for i, (t, ln, _) in enumerate(psp_notes):
        by_ln[ln].append((t, i))
    for ln in by_ln:
        by_ln[ln].sort()

    def exact_pass(tol):
        cand = []
        for ai, (t_est, ln, mnum, pos) in enumerate(ac_notes):
            if matched[ai] is not None:
                continue
            arr = by_ln.get(ln)
            if not arr:
                continue
            idx = bisect.bisect_left(arr, (t_est - tol, -1))
            while idx < len(arr) and arr[idx][0] <= t_est + tol:
                pt, pi = arr[idx]
                if not used_n[pi]:
                    cand.append((abs(pt - t_est), ai, pi))
                idx += 1
        cand.sort()
        for dt, ai, pi in cand:
            if matched[ai] is not None or used_n[pi]:
                continue
            used_n[pi] = True
            pt, _, psnd = psp_notes[pi]
            matched[ai] = ('exact', pt, psnd, dt)

    def get_anchors():
        ct = {}
        for ai, m in enumerate(matched):
            if m is not None:
                ct.setdefault((ac_notes[ai][2], ac_notes[ai][3]), []).append(m[1])
        return {ck: int(round(sum(v) / len(v))) for ck, v in ct.items()}

    def shift_pass(tol):
        ca = get_anchors()
        rem_n = sorted([(psp_notes[i][0], i) for i in range(len(psp_notes)) if not used_n[i]])
        cand = []
        for ai, (t_est, ln, mnum, pos) in enumerate(ac_notes):
            if matched[ai] is not None:
                continue
            t_ref = ca.get((mnum, pos), t_est)
            idx = bisect.bisect_left(rem_n, (t_ref - tol, -1))
            while idx < len(rem_n) and rem_n[idx][0] <= t_ref + tol:
                pt, pi = rem_n[idx]
                cand.append((abs(pt - t_ref), ai, pi))
                idx += 1
        cand.sort()
        for dt, ai, pi in cand:
            if matched[ai] is not None or used_n[pi]:
                continue
            used_n[pi] = True
            pt, _, psnd = psp_notes[pi]
            matched[ai] = ('shifted', pt, psnd, dt)

    def auto_pass(tol):
        ca = get_anchors()
        rem_a = sorted([(psp_autos[i][0], i) for i in range(len(psp_autos)) if not used_a[i]])
        cand = []
        for ai, (t_est, ln, mnum, pos) in enumerate(ac_notes):
            if matched[ai] is not None:
                continue
            t_ref = ca.get((mnum, pos), t_est)
            idx = bisect.bisect_left(rem_a, (t_ref - tol, -1))
            while idx < len(rem_a) and rem_a[idx][0] <= t_ref + tol:
                pt, pi = rem_a[idx]
                cand.append((abs(pt - t_ref), ai, pi))
                idx += 1
        cand.sort()
        for dt, ai, pi in cand:
            if matched[ai] is not None or used_a[pi]:
                continue
            used_a[pi] = True
            pt, psnd = psp_autos[pi]
            key = (ac_notes[ai][2], ac_notes[ai][3])
            out_t = ca[key] if (key in ca and abs(ca[key] - pt) <= 5) else pt
            matched[ai] = ('auto', out_t, psnd, dt)

    # Golden multi-pass order (159 / 159 AC charts = 100.0% keysound recovery):
    exact_pass(45)
    shift_pass(15)
    exact_pass(460)
    shift_pass(60)
    auto_pass(45)
    shift_pass(220)

    exact = sum(1 for m in matched if m and m[0] == 'exact')
    shifted = sum(1 for m in matched if m and m[0] == 'shifted')
    auto = sum(1 for m in matched if m and m[0] == 'auto')
    unmatched = sum(1 for m in matched if m is None)
    leftover = sum(1 for u in used_n if not u)
    identical = (unmatched == 0 and leftover == 0 and shifted == 0 and auto == 0)
    stats = dict(ac=len(ac_notes), psp=len(psp_notes), exact=exact, shifted=shifted,
                 auto=auto, unmatched=unmatched, leftover=leftover, identical=identical)
    if identical:
        return psp_evs, stats

    other_evs = [e for e in psp_evs if e[2] not in (1, 2, 7)]
    keep_autos = [(t, 8, 7, snd) for i, (t, snd) in enumerate(psp_autos) if not used_a[i]]
    for i, (t, _, snd) in enumerate(psp_notes):
        if not used_n[i] and snd > 0:
            keep_autos.append((t, 8, 7, snd))

    # Build final playable notes, avoiding any rare exact (t, lane) timestamp collision
    raw_notes = []
    for ai, (t_est, ln, _, _) in enumerate(ac_notes):
        m = matched[ai]
        if m is not None:
            raw_notes.append((int(m[1]), int(round(t_est)), ln, m[2]))
        else:
            raw_notes.append((int(round(t_est)), int(round(t_est)), ln, 0))
    raw_notes.sort(key=lambda x: (x[0], x[1], x[2]))

    seen_tl = set()
    final_notes = []
    for t_out, t_est, ln, snd in raw_notes:
        t = t_out
        if (t, ln) in seen_tl:
            t = t_est
        while (t, ln) in seen_tl:
            t += 1
        seen_tl.add((t, ln))
        final_notes.append((t, ln, snd))
    final_notes.sort()

    # キー音の切り替え（種別 2）はノーツより前に置く。ノーツと同じ時刻だと、早めに叩いたときに前の音が鳴る。
    # PSP の譜面と同じく、同じレーンの前のノーツとの中間に置く（前のノーツがなければ KEY_LEAD ms 前）。
    lane_cur, lane_prev, note_evs = {}, {}, []
    for t, ln, snd in final_notes:
        if snd != lane_cur.get(ln):
            p = lane_prev.get(ln)
            t2 = t - (t - p) // 2 if p is not None else max(0, t - KEY_LEAD)
            note_evs.append((t2, ln, 2, snd))
            lane_cur[ln] = snd
        note_evs.append((t, ln, 1, 0))
        lane_prev[ln] = t

    def ev_prio(e):
        ty = e[2]
        if ty == 2: return 10
        if ty == 1: return 20
        if ty == 7: return 30
        if ty == 6: return 40
        return 0

    out_evs = sorted(other_evs + note_evs + keep_autos, key=lambda e: (e[0], ev_prio(e)))
    return out_evs, stats


def container_pmp(sections):
    """[N, H, 5B, EX, battle N, battle H] event lists -> pop'n 14 7-slot chart container."""
    body, offs = bytearray(), []
    end = max(e[0] for evs in sections if evs for e in evs)
    for evs in sections:
        if evs is None:
            evs = HEADER14 + [(end, 15, 6, 0)]
        offs.append(32 + len(body))
        for e in evs:
            body += struct.pack('<IBBH', *e)
    offs.append(32 + len(body))                        # sentinel end offset for slot 5 (Battle H)
    out = struct.pack('<8I', *(offs + [0] * (8 - len(offs)))) + bytes(body)
    return out + bytes(-len(out) % 2048)


def pphd_to_wp02(hd, vb, hdr_vols=0x7878):
    """Convert PSP Sony PPHD header + raw VAG body to pop'n 14 'wp02' keysound bank (cached)."""
    key = hashlib.sha1(b'pmp_bk_v3' + hd + struct.pack('<II', len(vb), hdr_vols)).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bank')
    if os.path.exists(path):
        return open(path, 'rb').read()

    assert hd[:4] == b'PPHD', hd[:16].hex()
    pg_off, tn_off, va_off = struct.unpack_from('<3I', hd, 0x10)
    tn_max = struct.unpack_from('<I', hd, tn_off + 0x14)[0]
    va_max = struct.unpack_from('<I', hd, va_off + 0x14)[0]
    vas = [struct.unpack_from('<4I', hd, va_off + 0x20 + 16 * i) for i in range(va_max + 1)]
    tones = []
    for ti in range(tn_max + 1):
        to = tn_off + 0x20 + 0x60 * ti
        va_i = struct.unpack_from('<I', hd, to + 0x00)[0]
        kmin = struct.unpack_from('<I', hd, to + 0x10)[0]
        vol, pan = struct.unpack_from('<2I', hd, to + 0x20)
        tones.append((va_i, kmin, vol, pan))

    ptrs = struct.unpack_from('<128I', hd, pg_off + 0x20)
    snds = {}
    for p, poff in enumerate(ptrs):
        if poff == 0xffffffff:
            continue
        nt = struct.unpack_from('<I', hd, poff)[0]
        for ti in struct.unpack_from(f'<{nt}I', hd, poff + 0x10):
            va_i, kmin, vol, pan = tones[ti]
            sid = p * 50 + kmin
            snds.setdefault(sid, []).append((va_i, vol, pan))

    max_sid = max(snds) if snds else 0
    va_cache = {}

    def get_va_44k(va_i):
        if va_i in va_cache:
            return va_cache[va_i]
        off, rate, sz, _ = vas[va_i]
        raw = vb[off:off + sz]
        if rate == 44100 or rate == 0:
            res = raw
        else:
            x = adpcm.decode(raw).astype(np.float64)
            g = int(np.gcd(44100, rate))
            y = resample_poly(x, 44100 // g, rate // g)
            res = adpcm.encode_vag(np.clip(np.round(y), -32768, 32767).astype(np.int32))
        va_cache[va_i] = res
        return res

    out_smp, idx14, tab, out_data = [], {}, bytearray(), bytearray()
    for sid in range(1, max_sid + 1):
        items = snds.get(sid)
        if not items:
            tab += bytes(16)
            continue
        items = sorted(items, key=lambda x: x[2])       # sort by pan (L=0 before R=127)
        if len(items) >= 2:
            ch = 2
            va_key = (items[0][0], items[1][0])
            pans = (0x01, 0x7f)
            psp_vol = max(items[0][1], items[1][1])
        else:
            ch = 1
            va_key = (items[0][0],)
            p = max(0, min(127, items[0][2]))
            pans = (p, p)
            psp_vol = items[0][1]

        if va_key not in idx14:
            chans = [get_va_44k(v) for v in va_key]
            m = max(len(c) for c in chans)
            chans = [c + bytes(m - len(c)) for c in chans]
            idx14[va_key] = len(out_smp)
            out_smp.append((len(out_data), m, ch, 0x3e44))
            for c in chans:
                out_data += c

        smp_i = idx14[va_key]
        m = out_smp[smp_i][1]
        ms = m // 16 * 28 * 1000 // 44100
        vol14 = max(1, min(0x7f, round(127.0 * ((max(1, psp_vol) / 4096.0) ** 0.35))))
        tab += bytes((0, 0xff, 0, ch)) + struct.pack('<I', ms) + bytes(pans) + struct.pack('<HI', smp_i, vol14)

    assert len(tab) <= BANK_DIR - BANK_TONES, f'too many tones: {max_sid}'
    out = bytearray(BANK14 + struct.pack('<III', BANK_TONES, hdr_vols, 0))
    out += tab + bytes(BANK_DIR - len(out) - len(tab))
    out += struct.pack('<4I', len(out_smp), len(out_data), 0, 0)
    for off, sz, ch, sf in out_smp:
        out += struct.pack('<IIHHI', off, sz, ch, sf, 0)
    out += out_data
    out = bytes(out) + bytes(-len(out) % 2048)
    os.makedirs(adpcm.CACHE, exist_ok=True)
    open(path, 'wb').write(out)
    return out


def at3_to_bgm14(raw, vol=0x72):
    """Decode PSP ATRAC3plus (.at3) -> 44.1 kHz stereo PS-ADPCM in pop'n 14 '01006408' format (cached)."""
    key = hashlib.sha1(b'pmp_at3_v1' + raw + struct.pack('<I', vol)).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bgm')
    if os.path.exists(path):
        return open(path, 'rb').read()

    # Read RIFF fact_delay (usually 2048 samples) and trim fact_delay + 340 samples for exact sync
    fi = raw.find(b'fact', 0, min(len(raw), 512))
    fact_delay = struct.unpack_from('<I', raw, fi + 12)[0] if fi >= 0 and fi + 16 <= len(raw) else 2048
    trim = fact_delay + AT3_EXTRA_TRIM

    container = av.open(io.BytesIO(raw))
    resampler = av.AudioResampler(format='s16', layout='stereo', rate=44100)
    chunks = []
    for frame in container.decode(audio=0):
        for rf in resampler.resample(frame):
            chunks.append(rf.to_ndarray().reshape(-1, 2))
    pcm = np.concatenate(chunks, axis=0) if chunks else np.zeros((28, 2), dtype=np.int16)
    if len(pcm) > trim + 28:
        pcm = pcm[trim:]

    left = adpcm.encode(pcm[:, 0].astype(np.int32))
    right = adpcm.encode(pcm[:, 1].astype(np.int32))
    data = adpcm.join(left, right)
    head = struct.pack('<4sIIIIIIIIIII', bytes.fromhex('01006408'), 0, 0x800, len(data),
                       0, 0, 44100, 2, 0, 0x10, vol, 1)
    out = head + bytes(0x800 - len(head)) + data
    out = out + bytes(-len(out) % 2048)
    os.makedirs(adpcm.CACHE, exist_ok=True)
    open(path, 'wb').write(out)
    return out


def decode_shtxps(dec, opaque=False):
    """Decode Shade SHTXPS 4bpp (16-col) or 8bpp (256-col) sprite texture to PIL RGBA Image."""
    assert dec[:6] == b'SHTXPS', dec[:16].hex()
    n_col, _unk, w_tex, h_tex, w_vis, h_vis = struct.unpack_from('<6H', dec, 6)
    pal_sz = n_col * 4
    pal = np.frombuffer(dec[24:24 + pal_sz], dtype=np.uint8).reshape(n_col, 4).copy()
    if opaque:
        pal[:, 3] = 255
    px = np.frombuffer(dec[24 + pal_sz:24 + pal_sz + w_tex * h_tex], dtype=np.uint8).reshape(h_tex, w_tex)
    px = np.minimum(px, n_col - 1)
    return Image.fromarray(pal[px[:h_vis, :w_vis]], 'RGBA')


def _pmp1_dance_to_anim_entry(raw_bin, cache_tag):
    """Convert PMP1 GRP2.BIN character dance Shade BIN -> pop'n 14 main anim IMAGE.DAT entry (cached)."""
    cache_key = f'pmp1_anim_v20_{cache_tag}'
    h = hashlib.sha1(('cb_anim_v2:' + cache_key).encode('utf-8')).hexdigest()
    cp = os.path.join(adpcm.CACHE, h + '.img')
    if os.path.exists(cp):
        return open(cp, 'rb').read()

    ng, ag, ug, sg, mg = struct.unpack_from('<5I', raw_bin, 0)
    vals = struct.unpack_from(f'<{ng}I', raw_bin, 20)
    def read_sub(si):
        o, s = (vals[si] >> sg) * ag, (vals[si] & mg) * ug
        return dec_shade(raw_bin[o:o + s])

    dec0 = read_sub(0)
    u = struct.unpack_from('<16I', dec0, 0)
    n_act, p_act, p_lay, p_nam = u[4], u[3], u[5], u[9]
    act_ptrs = struct.unpack_from(f'<{n_act}I', dec0, p_act)
    nam_ptrs = struct.unpack_from(f'<{n_act}I', dec0, p_nam)

    # 層を重ねて描く（PMP2 と同じ charbuild.compose_aes_action: 入れ子・不透明度・回転・加算込み）。
    # 以前は各時刻で一番大きい画像 1 枚だけを使っており、待機が「BEMANI」のロゴの札、踊りや FEVER が背景の帯や
    # 場面の絵だけになるキャラがあった（REPORT 4.42）。キーフレームの参照は語の位置で、基準はヘッダー +8（= 60
    # バイト目。PMP2 の AES は 4 バイト目）: compose 側の (p + 2) * 2 に合わせて dec0[base - 4:] を渡す
    im_cache = {}
    def get_im(si):
        if si not in im_cache:
            im_cache[si] = None
            if 1 <= si < ng:
                d = read_sub(si)
                if d[:6] == b'SHTXPS':
                    im_cache[si] = decode_shtxps(d)
        return im_cache[si]

    def get_layer_im(gi):
        # 層の画像番号 rec[5] は 1 始まりで、サブファイル番号より 1 大きい（84 キャラすべてで、1 を引くと画像と層の縦横比が
        # 95〜100% 一致。PMP2 は引かない）。以前は引かず、胴と脚の画像が入れ替わって引き伸ばされていた（g177 等）
        return get_im(gi - 1)

    raw_acts, acts_by_idx = {}, []
    for ai in range(n_act):
        nm = _cstr(dec0, nam_ptrs[ai]).lower() if nam_ptrs[ai] else ''
        ap = act_ptrs[ai]
        layers = []
        pos = ap
        while ap and pos + 2 <= len(dec0):
            v = struct.unpack_from('<H', dec0, pos)[0]
            if v == 0xffff:
                break
            pos += 2
            lo = p_lay + (v - 1) * 2
            if lo + 34 <= len(dec0):
                layers.append(CB.aes_layer(dec0, lo))
        acts_by_idx.append(layers)
        if nm and layers:
            raw_acts[nm] = layers
    base = struct.unpack_from('<I', dec0, 8)[0]
    trk = dec0[base - 4:]
    trk_lim = p_lay - (base - 4)

    rendered = {}
    def get_rendered(nm):
        if nm not in rendered:
            rendered[nm] = CB.compose_aes_action(trk, trk_lim, raw_acts[nm], get_layer_im, max_frames=5, actions=acts_by_idx)
        return rendered[nm]

    wanted = PL.SLOTS
    # 純正と同じ層の形式へ（滑らか。REPORT 4.47）。入らないときだけ、下のコマを焼き込む方式
    names = PL.slot_actions(raw_acts, lambda nm: bool(get_rendered(nm)))
    if names:
        out = PL.build_entry_layers(trk, trk_lim, raw_acts, acts_by_idx, get_layer_im, names, label=cache_key)
        if out:
            os.makedirs(adpcm.CACHE, exist_ok=True)
            open(cp, 'wb').write(out)
            return out

    frames, actions14, fidx_cache = [], [], {}
    for slot, cands in enumerate(wanted):
        chosen = next((c for c in cands if c in raw_acts and get_rendered(c)), None)
        if chosen is None:
            chosen = next((nm for nm in raw_acts if get_rendered(nm)), None)
        if chosen is None:
            actions14.append([])
            continue
        if chosen not in fidx_cache:
            seq = []
            for im, ax, ay, dur in get_rendered(chosen):
                seq.append((len(frames), dur, 64, CB.PSP_FOOT_Y))
                frames.append((im, ax, ay))
            fidx_cache[chosen] = seq
        actions14.append(fidx_cache[chosen])
    if not frames:
        im = next((get_im(i) for i in range(1, ng) if get_im(i) is not None), None) or Image.new('RGBA', (64, 64))
        frames = [(im, im.width // 2, im.height)]
        actions14 = [[(0, 16, 64, CB.PSP_FOOT_Y)] for _ in range(10)]
    frames = CB.crop_psp_frames(frames)
    return CB.build_anim_entry(frames, actions14, max_pages=6, cache_key=cache_key)


def decode_banner(raw):
    """Decompress MSC_CARD_R.BIN entry (Shade-LZ + SHTXPS 242x58 8bpp) and pad to 244x58 RGBA."""
    im = decode_shtxps(dec_shade(raw), opaque=True)
    if im.size == (242, 58):
        out = Image.new('RGBA', (244, 58))
        out.paste(im, (1, 0))
        out.paste(im.crop((0, 0, 1, 58)), (0, 0))
        out.paste(im.crop((241, 0, 242, 58)), (243, 0))
        return out
    return im.resize((244, 58), Image.LANCZOS)


class PMP:
    """One song from pop'n music portable (ULJM-05605.ISO), compatible with proto_stage3."""

    def __init__(self, path, index, stand_in):
        self.ver, self.index = 15, index
        disc = self.disc = DiscPMP.get(path)
        meta = disc.song_meta(index)
        stem, trk_pi, ban_idx = SP.ASSETS[index]
        self._banner_idx = ban_idx
        slots = disc.find_play_slots(index, meta['notes'])

        # Load PSP charts and apply AC chart reconstruction on 9N / 9H / 9EX where cached
        ac_meta = disc.ac_idx.get(str(index), {}).get('charts', {})
        def build_9btn(diff):
            pid = slots.get('9' + diff)
            if pid is None:
                return None
            evs = disc.chart_events(pid)
            if diff in ac_meta:
                ac_obj = json.load(open(os.path.join(AC_CHART_DIR, ac_meta[diff]['file']), encoding='utf-8'))
                evs, _ = reconstruct_ac_chart(evs, ac_obj)
            return evs

        c9n = build_9btn('N')
        c9h = build_9btn('H')
        c5n = disc.chart_events(slots['5N']) if slots.get('5N') is not None else None
        c9ex = build_9btn('EX')
        chart = container_pmp([c9n, c9h, c5n, c9ex, c9n, c9n])

        if index == 59:                                # ニエンテ (neu): 3 distinct BGM+bank stages (N, H, EX)
            s_files = []
            for st_i, (st_stem, st_trk) in enumerate(SP.NEU_STAGES):
                hd, vb = disc.trk_pair(st_trk)
                bk = pphd_to_wp02(hd, vb)
                bgm = at3_to_bgm14(disc.read_file(f'/PSP_GAME/USRDIR/snd/g1/zz_{st_stem}_bt.at3'))
                if st_i == 0:
                    s_files.extend([bk, chart, bgm])   # offsets 0=bk1, 1=chart, 2=bgm1
                else:
                    s_files.extend([bk, bgm])          # offsets 3=bk2, 4=bgm2, 5=bk3, 6=bgm3
            self.sd_files = s_files
            # Slot -> (bank_offset, bgm_offset) inside self.sd_files: 0=N, 1=H, 2=5B, 3=EX, 4=BN, 5=BH
            self.slot_sd = {0: (0, 2), 1: (3, 4), 2: (0, 2), 3: (5, 6), 4: (0, 2), 5: (0, 2)}
        else:
            hd, vb = disc.trk_pair(trk_pi)
            bk = pphd_to_wp02(hd, vb)
            bgm = at3_to_bgm14(disc.read_file(f'/PSP_GAME/USRDIR/snd/g1/zz_{stem}_bt.at3'))
            self.sd_files = [bk, chart, bgm]

        self.preview = at3_to_bgm14(disc.read_file(f'/PSP_GAME/USRDIR/snd/p1/{stem}_pre.at3'))

        lv = meta['lv']                                # [5N, 5H, 7N, 7H, 9N, 9H, 9EX]
        lv9n = lv[4] if lv[4] < 0x80 else 0
        lv9h = lv[5] if lv[5] < 0x80 else 0
        lv5n = lv[0] if lv[0] < 0x80 else 0
        lv9ex = lv[6] if (lv[6] < 0x80 and c9ex is not None) else 0
        self.levels = bytes([lv9n, lv9h, lv5n, lv9ex, lv9n, lv9n])

        self.genre = GF.full(meta['genre']).encode('cp932')
        self.title = meta['title'].encode('cp932')
        self.artist = meta['artist']
        self.comment = meta['comment'].encode('cp932')
        self.band = 0
        orig = SP.ORIGIN.get(index, 15)
        self.char_ver = orig if isinstance(orig, int) else 15
        self.char_src = disc
        self.char_ids, self.chars = disc.song_chars(index, self.char_ver)
        self.bg_src, self.bg = disc, disc.song_bg(index)

    def image(self, off):
        if off == 0x10:
            return GF.render_title(self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist or ' ')
        if off == 0x40:
            import remybanners as RB
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'banners_pmp', f'{self.index}.png')
            im = RB.get_banner(self.ver, self.index, self.title, self.genre, local_path=p)
            if im is not None:
                return im
            return self.disc.banner_image(self._banner_idx)
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
