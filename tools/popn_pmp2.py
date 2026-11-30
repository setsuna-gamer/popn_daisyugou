"""pop'n music portable 2 (PSP, ULJM-05959.ISO + DLC POPDL000..019) songs for proto_stage3.

Data formats inside ULJM-05959.ISO (/PSP_GAME/USRDIR/) and decrypted DLC EDATs:
  System.pak     ZC(zlib) + AC archive:
                   [1] 50-byte song stem records (sid, <stem>.at3)
                   [2] 40-byte hash table (sid, bank_h, bank2_h, 7 chart hashes [5N,5H,7N,7H,9N,9H,9EX])
                   [5] 88-byte asset map (u32[1]=sid, u32[16]=banner_h in Party.arc[271])
                   [8] 132-byte song metadata (sid, BPM, 7 levels, 7 note counts, 5 string hashes)
                   [12] UTF-16LE string table (u32 hash -> null-terminated UTF-16LE)
  Rhythm.pak     AC archive:
                   [0..90]    keysound bank AC archives (sub[0]=VP 8B*N table, sub[1..]=VAGp samples)
                   [91..690]  pop'n 14 compatible 8-byte event charts (<IBBH)
  Party.arc      AC archive; entry [271] holds 244x58 INDEX8 GIM banners.
  Sound/bt/      ATRAC3plus backing tracks (<stem>.at3), empirical trim = fact_delay - 58 samples.
  Sound/pre/     ATRAC3plus previews (<stem>.at3).
  DLC (POPDLxxx) PGD (drm_type=1) encrypted AC archive containing banner GIM, bank AC, 7 charts,
                 metadata, plus bt/DLBGMxxx.EDAT and pre/DLBGMxxx.EDAT.
"""
import os, io, re, json, zlib, struct, hashlib
import numpy as np
from scipy.signal import resample_poly
from PIL import Image
import av

from iso import Iso
from proto_stage2 import BANK14
from popn_pmp import (
    HEADER14, BANK_TONES, BANK_DIR,
    parse_chart_events, reconstruct_ac_chart, container_pmp,
)
import adpcm
import genrefont as GF
import pgd
import songs_pmp2 as SP2
import charbuild as CB
import psplayer as PL

AC_CHART_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'ac_charts_pmp2')
AT3_EXTRA_TRIM_PMP2 = -58  # empirical lead-in beyond RIFF fact_delay (total 1990 for fact_delay=2048)

_CP932_REPL = {
    'Ə': 'e', 'ə': 'e', 'Ё': 'E', 'ё': 'e', 'Я': 'R',
    '♥': ' ', '❤': ' ', '♡': ' ', '♪': '♪', '〜': '～',
    '\u2014': '―', '\u2212': '－', '\xa0': ' ',
}


def to_cp932(s):
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    out = []
    for ch in s:
        ch = _CP932_REPL.get(ch, ch)
        try:
            ch.encode('cp932')
            out.append(ch)
        except UnicodeEncodeError:
            out.append('?')
    return ''.join(out).encode('cp932')


def dec_zc(b):
    if b[:2] == b'ZC':
        mode = b[2]
        sz = struct.unpack_from('<I', b, 4)[0]
        return zlib.decompress(b[8:]) if mode == 1 else b[8:8 + sz]
    return b


def parse_ac(b):
    b = dec_zc(b)
    assert b[:2] == b'AC', f'Expected AC header, got {b[:16].hex()}'
    n, _ = struct.unpack_from('<HI', b, 2)
    ents = [struct.unpack_from('<3I', b, 8 + i * 12) for i in range(n)]
    return b, ents


def _poly31(s):
    h = 0
    for c in s.upper().encode('ascii'):
        h = (h * 31 + c) & 0xffffffff
    return h


def decode_gim(raw, keep_alpha=True):
    """Decode PSP GIM (INDEX4 fmt=4 or INDEX8 fmt=5, linear or 16x8 swizzled) to RGBA PIL Image."""
    raw = dec_zc(raw)
    assert raw[:12] == b'MIG.00.1PSP\x00', f'Not a GIM: {raw[:16].hex()}'
    img_blk = pal_blk = None
    pos = 16
    while pos + 16 <= len(raw):
        bid, _, nsz, _ = struct.unpack_from('<HHII', raw, pos)
        # 1 つの GIM に絵が 2 枚入っていることがある（パレット付きの本体 + 別の直接色の画像）: 最初の絵を使う。
        # 以前は後の画像ブロックで上書きし、カケルくん・カロリーヌ＆ヤンゲルスの体がほとんど空になっていた
        if bid == 0x04 and img_blk is None:
            img_blk = raw[pos + 16:pos + nsz]
        elif bid == 0x05 and pal_blk is None:
            pal_blk = raw[pos + 16:pos + nsz]
        pos += 16 if bid in (0x02, 0x03) else (nsz if nsz > 0 else 16)
    assert img_blk is not None, 'Missing GIM image block'

    ihdr_sz, _, ifmt, iord, w, h, bpp, palign = struct.unpack_from('<8H', img_blk, 0)
    idata_off = struct.unpack_from('<I', img_blk, 28)[0]
    if idata_off < ihdr_sz:
        idata_off = ihdr_sz + 16
    if ifmt in (0, 1, 2, 3):
        # 直接色（パレットなし）: 0 RGB565 / 1 RGBA5551 / 2 RGBA4444（2 バイト）/ 3 RGBA8888（4 バイト）。
        # 以前は INDEX8 として読み、カケルくん（PMP2）等の体がほとんど透明になっていた（REPORT 4.40）
        bpb = 4 if ifmt == 3 else 2
        row_b = w * bpb
        al = max(16, palign) if iord == 1 else (palign or 1)
        pitch = (row_b + al - 1) // al * al
        hb = ((h + 7) & ~7) if iord == 1 else h
        rb = np.frombuffer(img_blk[idata_off:idata_off + pitch * hb], dtype=np.uint8)
        if iord == 1:
            bw, bh = pitch // 16, hb // 8
            rb = rb[:bw * bh * 128].reshape(bh, bw, 8, 16).transpose(0, 2, 1, 3).reshape(bh * 8, bw * 16)
        else:
            rb = rb[:pitch * hb].reshape(hb, pitch)
        rb = np.ascontiguousarray(rb[:h, :row_b])
        out = np.zeros((h, w, 4), dtype=np.uint8)
        if ifmt == 3:
            out[:] = rb.reshape(h, w, 4)
        else:
            p16 = rb.view('<u2').reshape(h, w).astype(np.uint32)
            if ifmt == 0:
                out[..., 0] = (p16 & 0x1f) * 255 // 31; out[..., 1] = ((p16 >> 5) & 0x3f) * 255 // 63
                out[..., 2] = ((p16 >> 11) & 0x1f) * 255 // 31; out[..., 3] = 255
            elif ifmt == 1:
                out[..., 0] = (p16 & 0x1f) * 255 // 31; out[..., 1] = ((p16 >> 5) & 0x1f) * 255 // 31
                out[..., 2] = ((p16 >> 10) & 0x1f) * 255 // 31; out[..., 3] = (p16 >> 15) * 255
            else:
                out[..., 0] = (p16 & 0xf) * 17; out[..., 1] = ((p16 >> 4) & 0xf) * 17
                out[..., 2] = ((p16 >> 8) & 0xf) * 17; out[..., 3] = ((p16 >> 12) & 0xf) * 17
        if not keep_alpha:
            out[..., 3] = 255
        return Image.fromarray(out, 'RGBA')

    if ifmt == 4:  # INDEX4 (4 bpp: 2 pixels per byte, low nibble first; palign is in bytes, e.g. 16B = 32px)
        row_bytes = (w + 1) // 2
        align_b = max(16, palign) if iord == 1 else (palign or 1)
        pb = (row_bytes + align_b - 1) & ~(align_b - 1)
        hb = ((h + 7) & ~7) if iord == 1 else h
        raw_b = np.frombuffer(img_blk[idata_off:idata_off + pb * hb], dtype=np.uint8)
        if iord == 1:
            bw, bh = pb // 16, hb // 8
            raw_b = raw_b[:bw * bh * 128].reshape(bh, bw, 8, 16).transpose(0, 2, 1, 3).reshape(bh * 8, bw * 16)
        else:
            raw_b = raw_b.reshape(hb, pb)
        lo = raw_b & 0x0f
        hi = (raw_b >> 4) & 0x0f
        px_full = np.empty((hb, pb * 2), dtype=np.uint8)
        px_full[:, 0::2] = lo
        px_full[:, 1::2] = hi
        px = px_full[:h, :w]
    else:  # INDEX8 (8 bpp)
        pitch = (w + palign - 1) & ~(palign - 1) if palign else w
        if iord == 1:
            pitch = (pitch + 15) & ~15
            hb = (h + 7) & ~7
            px_raw = np.frombuffer(img_blk[idata_off:idata_off + pitch * hb], dtype=np.uint8)
            bw, bh = pitch // 16, hb // 8
            px_raw = px_raw[:bw * bh * 128].reshape(bh, bw, 8, 16).transpose(0, 2, 1, 3).reshape(bh * 8, bw * 16)
            px = px_raw[:h, :w]
        else:
            px_raw = np.frombuffer(img_blk[idata_off:idata_off + pitch * h], dtype=np.uint8)
            px = px_raw.reshape(h, pitch)[:h, :w]

    phdr_sz, _, pfmt, _, pw, _, pbpp, _ = struct.unpack_from('<8H', pal_blk, 0)
    pdata_off = struct.unpack_from('<I', pal_blk, 28)[0]
    if pdata_off < phdr_sz:
        pdata_off = phdr_sz + 16
    pal = np.zeros((256, 4), dtype=np.uint8)
    if pfmt == 0:  # RGB5650
        p16 = np.frombuffer(pal_blk[pdata_off:pdata_off + pw * 2], dtype='<u2')
        pal[:pw, 0] = ((p16 & 0x1f) * 255 // 31).astype(np.uint8)
        pal[:pw, 1] = (((p16 >> 5) & 0x3f) * 255 // 63).astype(np.uint8)
        pal[:pw, 2] = (((p16 >> 11) & 0x1f) * 255 // 31).astype(np.uint8)
        pal[:pw, 3] = 255
    elif pfmt == 1:  # RGBA5551
        p16 = np.frombuffer(pal_blk[pdata_off:pdata_off + pw * 2], dtype='<u2')
        pal[:pw, 0] = ((p16 & 0x1f) * 255 // 31).astype(np.uint8)
        pal[:pw, 1] = (((p16 >> 5) & 0x1f) * 255 // 31).astype(np.uint8)
        pal[:pw, 2] = (((p16 >> 10) & 0x1f) * 255 // 31).astype(np.uint8)
        pal[:pw, 3] = ((p16 >> 15) * 255).astype(np.uint8) if keep_alpha else 255
    elif pfmt == 2:  # RGBA4444
        p16 = np.frombuffer(pal_blk[pdata_off:pdata_off + pw * 2], dtype='<u2')
        pal[:pw, 0] = ((p16 & 0x0f) * 17).astype(np.uint8)
        pal[:pw, 1] = (((p16 >> 4) & 0x0f) * 17).astype(np.uint8)
        pal[:pw, 2] = (((p16 >> 8) & 0x0f) * 17).astype(np.uint8)
        pal[:pw, 3] = (((p16 >> 12) & 0x0f) * 17).astype(np.uint8) if keep_alpha else 255
    elif pfmt == 3:  # RGBA8888
        p32 = np.frombuffer(pal_blk[pdata_off:pdata_off + pw * 4], dtype=np.uint8).reshape(pw, 4)
        pal[:pw, :3] = p32[:, :3]
        pal[:pw, 3] = p32[:, 3] if keep_alpha else 255
    else:
        raise ValueError(f'Unsupported GIM palette format: {pfmt}')
    return Image.fromarray(pal[px], 'RGBA')


def decode_gim_banner(raw):
    """Decode PSP GIM banner to 244x58 RGBA Image."""
    im = decode_gim(raw, keep_alpha=False)
    return im if im.size == (244, 58) else im.resize((244, 58), Image.LANCZOS)


def _pmp2_dance_to_anim_entry(ac_bytes, cache_key):
    """Convert PMP2 DANCE_CHAR AC archive (AES + AEL + GIMs) -> pop'n 14 main anim IMAGE.DAT entry."""
    h = hashlib.sha1(('pmp2_an_v23:' + cache_key).encode('utf-8')).hexdigest()
    cp = os.path.join(adpcm.CACHE, h + '.img')
    if os.path.exists(cp):
        return open(cp, 'rb').read()

    buf, ents = parse_ac(ac_bytes)
    aes = dec_zc(buf[ents[0][1]:ents[0][1] + ents[0][2]])
    ael = dec_zc(buf[ents[1][1]:ents[1][1] + ents[1][2]])
    n_anim, _, off_layers = struct.unpack_from('<3I', ael, 4)
    _, off_idx, off_nam, _ = struct.unpack_from('<4I', ael, 0x18)

    gim_cache = {}
    def get_gim(gidx):
        if gidx not in gim_cache:
            if 2 <= gidx < len(ents):
                raw_g = dec_zc(buf[ents[gidx][1]:ents[gidx][1] + ents[gidx][2]])
                if raw_g[:12] == b'MIG.00.1PSP\x00':
                    gim_cache[gidx] = decode_gim(raw_g, keep_alpha=True)
                    return gim_cache[gidx]
            gim_cache[gidx] = None
        return gim_cache[gidx]

    # Collect layer records per action
    raw_acts = {}
    acts_by_idx = []                                   # アクション番号順（層の種別 3 = 入れ子のアクションの参照先）
    for ai in range(n_anim):
        so = struct.unpack_from('<I', ael, off_idx + 4 * ai)[0]
        nm = ael[off_nam + 24 * ai:off_nam + 24 * (ai + 1)].split(b'\0', 1)[0].decode('ascii', 'replace').lower()
        layers = []
        p = so
        while p + 2 <= off_idx:
            v = struct.unpack_from('<H', ael, p)[0]
            if v == 0xffff:
                break
            p += 2
            lo = off_layers + v * 2 - 2
            if 0 <= lo and lo + 34 <= len(aes):
                layers.append(CB.aes_layer(aes, lo))
        acts_by_idx.append(layers)
        if layers:
            raw_acts[nm] = layers

    wanted_names = PL.SLOTS
    rendered_acts = {}
    def get_rendered(nm):
        if nm not in rendered_acts:
            rendered_acts[nm] = CB.compose_aes_action(aes, off_layers, raw_acts[nm], get_gim, max_frames=5,
                                                       actions=acts_by_idx)
        return rendered_acts[nm]

    # 純正と同じ層の形式へ（滑らか。REPORT 4.47）。入らないときだけ、下のコマを焼き込む方式
    names = PL.slot_actions(raw_acts, lambda nm: bool(get_rendered(nm)))
    if names:
        out = PL.build_entry_layers(aes, off_layers, raw_acts, acts_by_idx, get_gim, names, label=cache_key)
        if out:
            os.makedirs(adpcm.CACHE, exist_ok=True)
            open(cp, 'wb').write(out)
            return out

    frames = []
    actions = []
    act_fidx_cache = {}
    for slot, cands in enumerate(wanted_names):
        chosen = None
        for nm in cands:
            if nm in raw_acts and get_rendered(nm):
                chosen = nm
                break
        if chosen is None:
            for nm in raw_acts:
                if get_rendered(nm):
                    chosen = nm
                    break
        if chosen is None:
            actions.append([])
            continue
        if chosen not in act_fidx_cache:
            aseq = []
            for im, ax, ay, dur in get_rendered(chosen):
                fidx = len(frames)
                frames.append((im, ax, ay))
                aseq.append((fidx, dur, 64, CB.PSP_FOOT_Y))
            act_fidx_cache[chosen] = aseq
        actions.append(act_fidx_cache[chosen])

    if not frames:
        for j in range(2, len(ents)):
            im = get_gim(j)
            if im is not None:
                bb = im.getbbox()
                spr = im.crop(bb) if bb else im
                sc = min(4.0 / 3.0, 145.0 / max(1, spr.width), 205.0 / max(1, spr.height))
                spr = spr.resize((max(4, int(round(spr.width * sc))), max(4, int(round(spr.height * sc)))), Image.LANCZOS)
                frames.append((spr, spr.width // 2, spr.height))
                break
        actions = [[(0, 16, 64, CB.PSP_FOOT_Y)] for _ in range(10)]

    else:
        frames = CB.crop_psp_frames(frames)
    out = CB.build_anim_entry(frames, actions, max_pages=6)
    os.makedirs(adpcm.CACHE, exist_ok=True)
    open(cp, 'wb').write(out)
    return out


def vp_bank_to_wp02(ac_bytes, hdr_vols=0x7878):
    """Convert PMP2 keysound bank AC archive (VP table + VAGp samples) to pop'n 14 'wp02' (cached)."""
    key = hashlib.sha1(b'pmp2_bk_v3' + ac_bytes[:4096] + struct.pack('<II', len(ac_bytes), hdr_vols)).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bank')
    if os.path.exists(path):
        return open(path, 'rb').read()

    buf, ents = parse_ac(ac_bytes)
    vp = dec_zc(buf[ents[0][1]:ents[0][1] + ents[0][2]])
    assert vp[:2] == b'VP', f'Expected VP header, got {vp[:8].hex()}'
    n_tones = (len(vp) - 4) // 8

    snds = {}
    for i in range(n_tones):
        sid, vag_idx, vol, pan, _, ch = struct.unpack_from('<HHBBBB', vp, 4 + i * 8)
        if sid > 0 and ch in (1, 2):
            snds[sid] = (vag_idx, vol, pan, ch)

    max_sid = max(snds) if snds else 0
    va_cache = {}
    # Native pop'n 14 wp02 pitch words (copy 44.1 kHz and 32 kHz VAGs losslessly without resampling!)
    NATIVE_SF = {44100: 0x3e44, 0: 0x3e44, 32000: 0x447d, 24000: 0x4800, 22050: 0x4a44, 16000: 0x507d}

    def get_vag(vi):
        if vi in va_cache:
            return va_cache[vi]
        _, off, sz = ents[vi]
        vag = dec_zc(buf[off:off + sz])
        assert vag[:4] == b'VAGp', f'Expected VAGp at {vi}, got {vag[:8].hex()}'
        dsz, rate = struct.unpack_from('>II', vag, 12)
        raw = vag[48:48 + dsz]
        if rate in NATIVE_SF:
            res, sf, r_eff = raw, NATIVE_SF[rate], (rate or 44100)
        else:
            x = adpcm.decode(raw).astype(np.float64)
            g = int(np.gcd(44100, rate))
            y = resample_poly(x, 44100 // g, rate // g)
            res = adpcm.encode_vag(np.clip(np.round(y), -32768, 32767).astype(np.int32))
            sf, r_eff = 0x3e44, 44100
        va_cache[vi] = (res, sf, r_eff)
        return res, sf, r_eff

    out_smp, idx14, tab, out_data = [], {}, bytearray(), bytearray()
    for sid in range(1, max_sid + 1):
        item = snds.get(sid)
        if not item:
            tab += bytes(16)
            continue
        vag_idx, vol, pan, ch = item
        va_key = (vag_idx, vag_idx + 1) if ch == 2 else (vag_idx,)
        if va_key not in idx14:
            got = [get_vag(v) for v in va_key]
            chans = [c[0] for c in got]
            sf, r_eff = got[0][1], got[0][2]
            m = max(len(c) for c in chans)
            chans = [c + bytes(m - len(c)) for c in chans]
            idx14[va_key] = (len(out_smp), r_eff)
            out_smp.append((len(out_data), m, ch, sf))
            for c in chans:
                out_data += c
        smp_i, r_eff = idx14[va_key]
        m = out_smp[smp_i][1]
        ms = m // 16 * 28 * 1000 // r_eff
        pans = (0x01, 0x7f) if ch == 2 else (max(0, min(127, pan)), max(0, min(127, pan)))
        vol14 = max(1, min(0x7f, vol))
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


def at3_to_bgm14_pmp2(raw, vol=0x72):
    """Decode PMP2 ATRAC3plus (.at3) -> 44.1 kHz stereo PS-ADPCM (01006408), cached."""
    key = hashlib.sha1(b'pmp2_at3_v1' + raw + struct.pack('<I', vol)).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.bgm')
    if os.path.exists(path):
        return open(path, 'rb').read()

    fi = raw.find(b'fact', 0, min(len(raw), 512))
    fact_delay = struct.unpack_from('<I', raw, fi + 12)[0] if fi >= 0 and fi + 16 <= len(raw) else 2048
    trim = max(0, fact_delay + AT3_EXTRA_TRIM_PMP2)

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


# DLC にはキャラ名の文字列がない（公式ネームプレート画像の表記に合わせる）
DLC_CHAR_NAMES = {87: 'フェルナンド', 102: 'DTO', 103: 'MZD', 104: 'MZD', 105: 'エージェント', 106: 'アルト２．０',
                  115: 'デクスター', 119: 'アリシア', 120: 'ケンジ', 121: 'オオカミ少年', 126: 'タタン', 136: 'マリン',
                  145: 'MZD', 146: 'エリカ'}


class DiscPMP2:
    _cache = {}

    def __init__(self, iso_path, dlc_dir=None):
        self.ver = 16
        self.iso_path = iso_path
        self.dlc_dir = dlc_dir
        self.iso = Iso(iso_path)
        self.files = {p.upper(): r for p, r in self.iso.walk() if not r['dir']}

        # Parse System.pak
        rs = self.files['/PSP_GAME/USRDIR/SYSTEM.PAK']
        sb, sents = parse_ac(self.iso.read(rs['lba'], rs['size']))

        # String table [12]
        d12 = dec_zc(sb[sents[12][1]:sents[12][1] + sents[12][2]])
        cnt = struct.unpack_from('<I', d12, 0)[0]
        pos, self.strs = 8, {}
        for _ in range(cnt):
            h = struct.unpack_from('<I', d12, pos)[0]; pos += 4
            end = pos
            while end + 1 < len(d12) and (d12[end] != 0 or d12[end + 1] != 0):
                end += 2
            self.strs[h] = d12[pos:end].decode('utf-16le', 'replace')
            pos = end + 2

        # Stems [1]
        d1 = dec_zc(sb[sents[1][1]:sents[1][1] + sents[1][2]])
        self.stems = {
            struct.unpack_from('<H', d1, o)[0]: d1[o + 2:o + 50].split(b'\x00', 1)[0].decode('ascii')
            for o in range(0, len(d1), 50)
        }
        # Hash map [2]: sid -> (bank_h, bank2_h, c5n, c5h, c7n, c7h, c9n, c9h, c9ex)
        d2 = dec_zc(sb[sents[2][1]:sents[2][1] + sents[2][2]])
        self.hmap = {
            struct.unpack_from('<I', d2, o)[0]: struct.unpack_from('<9I', d2, o + 4)
            for o in range(0, len(d2), 40)
        }
        # Asset/banner/character map [5]: sid -> 22 u32s
        d5 = dec_zc(sb[sents[5][1]:sents[5][1] + sents[5][2]])
        self.bmap, self.s5_map = {}, {}
        for o in range(0, len(d5), 88):
            u = struct.unpack_from('<22I', d5, o)
            if u[1] > 0:
                self.bmap[u[1]] = u[16]
                self.s5_map[u[1]] = u
        # Character archive filename table [4]: cid -> arc_name
        d4 = dec_zc(sb[sents[4][1]:sents[4][1] + sents[4][2]])
        self.s4_map = {}
        for o in range(0, len(d4), 26):
            cid = struct.unpack_from('<H', d4, o)[0]
            nm = d4[o + 2:o + 26].split(b'\x00', 1)[0].decode('ascii', 'replace')
            self.s4_map[cid] = nm
        # Song metadata [8]
        d8 = dec_zc(sb[sents[8][1]:sents[8][1] + sents[8][2]])
        self.meta_base = {}
        for i in range(1, len(d8) // 132):
            rec = d8[i * 132:(i + 1) * 132]
            sid = struct.unpack_from('<I', rec, 0)[0]
            lv = struct.unpack_from('<7I', rec, 0x2c)
            nt = struct.unpack_from('<7I', rec, 0x48)
            gh, th, ah, ch, cmh = struct.unpack_from('<5I', rec, 112)
            self.meta_base[sid] = dict(
                genre=self.strs.get(gh, ''), title=self.strs.get(th, ''),
                artist=self.strs.get(ah, ''), char_name=self.strs.get(ch, ''),
                comment=self.strs.get(cmh, ''),
                lv=lv, notes=nt,
            )

        # Rhythm.pak header
        self.r_rhy = self.files['/PSP_GAME/USRDIR/RHYTHM.PAK']
        rhdr = self.iso.read(self.r_rhy['lba'], 0x2800)
        rn, _ = struct.unpack_from('<HI', rhdr, 2)
        self.rdict = {
            struct.unpack_from('<I', rhdr, 8 + i * 12)[0]: struct.unpack_from('<2I', rhdr, 12 + i * 12)
            for i in range(rn)
        }

        # Party.arc: [271] banners, [267]/[297] 32x32 char icons, [268] 128x240 portraits
        rp = self.files['/PSP_GAME/USRDIR/PARTY.ARC']
        pb, pents = parse_ac(self.iso.read(rp['lba'], rp['size']))
        self.ban_buf, bents = parse_ac(pb[pents[271][1]:pents[271][1] + pents[271][2]])
        self.ban_dict = {h: (off, sz) for h, off, sz in bents}
        self.icon_buf1, ic1 = parse_ac(pb[pents[267][1]:pents[267][1] + pents[267][2]])
        self.icon_buf2, ic2 = parse_ac(pb[pents[297][1]:pents[297][1] + pents[297][2]])
        self.icon_dict = {h: (self.icon_buf1, off, sz) for h, off, sz in ic1}
        for h, off, sz in ic2:
            self.icon_dict.setdefault(h, (self.icon_buf2, off, sz))
        self.port_buf, pt_ents = parse_ac(pb[pents[268][1]:pents[268][1] + pents[268][2]])
        self.port_dict = {h: (off, sz) for h, off, sz in pt_ents}
        self.np_buf, np_ents = parse_ac(pb[pents[298][1]:pents[298][1] + pents[298][2]])
        self.np_dict = {h: (off, sz) for h, off, sz in np_ents}

        # CHR_BG.arc (340 x 96x192 stage BG GIM panels: NORMAL, MISS, FEVER1, FEVER2)
        rb = self.files['/PSP_GAME/USRDIR/CHR_BG.ARC']
        self.bg_buf, bg_ents = parse_ac(self.iso.read(rb['lba'], rb['size']))
        self.bg_dict = {h: (off, sz) for h, off, sz in bg_ents}

        # DANCE_CHAR.arc header
        self.r_dc = self.files['/PSP_GAME/USRDIR/AEP/DANCE_CHAR.ARC']
        dchdr = self.iso.read(self.r_dc['lba'], 0x2000)
        dcn, _ = struct.unpack_from('<HI', dchdr, 2)
        self.dc_dict = {
            struct.unpack_from('<I', dchdr, 8 + i * 12)[0]: struct.unpack_from('<2I', dchdr, 12 + i * 12)
            for i in range(dcn)
        }
        # Virtual character sheet & string store (duck-types P13/P8 char_src for proto_stage3)
        self.ver = 16
        self._vblobs = {}     # virtual IMAGE entry id -> bytes
        self._vnames = {}     # virtual str ptr -> cp932 bytes
        self._vicons = {}     # char_id -> PIL RGBA Image (32x32)
        self._vnameplates = {} # char_id -> PIL RGBA Image (88x32 official nameplate)
        self._char_cache = {} # char_id -> 44-word record bytes
        self._bg_cache = {}   # bg_key -> virtual IMAGE entry id

        # Cached decrypted DLC packages
        self._dlc_pkg = {}

        # Cached AC chart index
        idx_path = os.path.join(AC_CHART_DIR, 'index.json')
        self.ac_idx = json.load(open(idx_path, encoding='utf-8')) if os.path.exists(idx_path) else {}

    @classmethod
    def get(cls, iso_path, dlc_dir=None):
        key = (iso_path, dlc_dir)
        if key not in cls._cache:
            cls._cache[key] = cls(iso_path, dlc_dir)
        return cls._cache[key]

    def read_iso_file(self, iso_path):
        r = self.files[iso_path.upper()]
        return self.iso.read(r['lba'], r['size'])

    def read_rhythm(self, h):
        off, sz = self.rdict[h]
        raw = self.iso.read(self.r_rhy['lba'] + off // 2048, sz + (off % 2048))
        return dec_zc(raw[off % 2048:off % 2048 + sz])

    def _get_dlc(self, sid):
        if sid in self._dlc_pkg:
            return self._dlc_pkg[sid]
        assert self.dlc_dir, f'DLC directory required for sid={sid}'
        didx = SP2.DLC_NEW[sid]
        pdir = os.path.join(self.dlc_dir, f'POPDL{didx:03d}')
        dec = pgd.decrypt_edat(open(os.path.join(pdir, f'POPDL{didx:03d}.EDAT'), 'rb').read())
        buf, ents = parse_ac(dec)
        emap = {h: (off, sz) for h, off, sz in ents}
        d_meta = dec_zc(buf[ents[-3][1]:ents[-3][1] + ents[-3][2]])
        d_lv = dec_zc(buf[ents[-2][1]:ents[-2][1] + ents[-2][2]])
        d_hmap = dec_zc(buf[ents[-6][1]:ents[-6][1] + ents[-6][2]])
        parts = d_meta[22:].decode('utf-16le', 'replace').split('\x00')
        vals = struct.unpack_from('<10I', d_hmap, 0)
        # Find 244x58 banner GIM
        ban_raw = None
        for _, off, sz in ents:
            d = dec_zc(buf[off:off + sz])
            if d[:12] == b'MIG.00.1PSP\x00' and len(d) == 15568:
                ban_raw = d
                break
        pkg = dict(
            buf=buf, ents=ents, emap=emap, vals=vals, ban_raw=ban_raw, pdir=pdir, didx=didx,
            meta=dict(
                genre=parts[0], title=parts[1], artist=parts[2],
                char_name=parts[0],
                comment=parts[3] if len(parts) > 3 else '',
                lv=struct.unpack_from('<7I', d_lv, 0x20),
                notes=struct.unpack_from('<7I', d_lv, 0x3c),
            ),
        )
        self._dlc_pkg[sid] = pkg
        return pkg

    def raw(self, n):
        return self._vblobs[n]

    def cstr(self, ptr):
        return self._vnames.get(ptr, b'')

    def char_icon_im(self, cid):
        return self._vicons[cid]

    def char_nameplate_im(self, cid):
        return self._vnameplates.get(cid)

    def _alloc_blob(self, blob):
        eid = len(self._vblobs) + 1
        self._vblobs[eid] = blob
        return eid

    def _alloc_name(self, s):
        nid = len(self._vnames) + 1
        self._vnames[nid] = to_cp932(s or ' ')
        return nid

    def song_chars(self, sid, char_ver):
        """Build 1P / 2P pop'n 14 character records for PMP2 song `sid` (base or DLC)."""
        meta = self.song_meta(sid)
        cname = DLC_CHAR_NAMES.get(sid) or meta.get('char_name') or meta['genre']
        vbits = (1 << (char_ver - 1)) if 1 <= char_ver <= 14 else 0

        if sid <= 86:
            u = self.s5_map[sid]
            cids, recs = [], []
            for p in range(2):
                cid = u[2 + p]
                if cid in self._char_cache:
                    cids.append(cid); recs.append(self._char_cache[cid]); continue
                # Dance animation AC archive
                arc_nm = self.s4_map[cid]
                dc_off, dc_sz = self.dc_dict[_poly31(arc_nm)]
                dc_raw = self.iso.read(self.r_dc['lba'] + dc_off // 2048, ((dc_off % 2048) + dc_sz + 2047) // 2048 * 2048)
                dc_ac = dc_raw[dc_off % 2048:dc_off % 2048 + dc_sz]
                main_e = self._alloc_blob(_pmp2_dance_to_anim_entry(dc_ac, f'b_{cid}_{arc_nm}'))
                # Portrait GIM: 1P = u[8] (128x240) + u[9] (64x240), 2P = u[10] (128x240) + u[11] (64x240) -> 192x240
                ph_l, ph_r = u[8 + 2 * p], u[9 + 2 * p]
                if ph_l in self.port_dict:
                    po, ps = self.port_dict[ph_l]
                    pim_l = decode_gim(self.port_buf[po:po + ps], keep_alpha=True)
                    if ph_r in self.port_dict:
                        po2, ps2 = self.port_dict[ph_r]
                        pim_r = decode_gim(self.port_buf[po2:po2 + ps2], keep_alpha=True)
                        pim = Image.new('RGBA', (pim_l.width + pim_r.width, max(pim_l.height, pim_r.height)), (0, 0, 0, 0))
                        pim.paste(pim_l, (0, 0))
                        pim.paste(pim_r, (pim_l.width, 0))
                    else:
                        pim = pim_l
                else:
                    pim = Image.new('RGBA', (192, 240), (0, 0, 0, 0))
                port_e = self._alloc_blob(CB.build_portrait_entry(pim, cache_key=f'pmp2_p4_{cid}_{ph_l:x}_{ph_r:x}'))
                # Icon GIM (32x32)
                ih = u[17 + p]
                if ih in self.icon_dict:
                    ib, io_, is_ = self.icon_dict[ih]
                    iim = decode_gim(ib[io_:io_ + is_], keep_alpha=True)
                else:
                    iim = pim.resize((32, 32), Image.LANCZOS)
                self._vicons[cid] = iim
                # Official nameplate GIM (88x32 from Party.arc[298], indexed by s5_map col[6+p])
                nph = u[6 + p]
                if nph in self.np_dict:
                    npo, nps = self.np_dict[nph]
                    self._vnameplates[cid] = decode_gim(dec_zc(self.np_buf[npo:npo + nps]), keep_alpha=True)
                nptr = self._alloc_name(cname)
                rec = bytearray(CB.build_char_record(nptr, vbits, 0, port_e, main_e))
                struct.pack_into('<I', rec, 37 * 4, char_ver)
                self._char_cache[cid] = bytes(rec)
                cids.append(cid); recs.append(bytes(rec))
            return tuple(cids), recs

        # DLC song (sid > 86)
        pkg = self._get_dlc(sid)
        buf, ents = pkg['buf'], pkg['ents']
        # Find dance AC archives (size > 20KB, start with b'AC', exclude sound bank > 1MB)
        dc_acs = []
        port_gims, icon_gims, np_gims = [], [], []
        port_parts = []
        for _, off, sz in ents:
            d = dec_zc(buf[off:off + sz])
            if d[:2] == b'AC' and 10000 < len(d) < 1500000:
                dc_acs.append(d)
            elif d[:12] == b'MIG.00.1PSP\x00':
                if 15800 <= len(d) <= 35000:
                    im_p = decode_gim(d, keep_alpha=True)
                    if im_p.height == 240 and im_p.width in (128, 64):
                        port_parts.append(im_p)
                elif 1200 <= len(d) <= 2200:
                    im_g = decode_gim(d, keep_alpha=True)
                    if im_g.size == (88, 32):
                        np_gims.append(im_g)
                    else:
                        icon_gims.append(im_g)
        # Pair consecutive (128x240) + (64x240) halves into full 192x240 portraits
        pi = 0
        while pi < len(port_parts):
            im_l = port_parts[pi]
            if im_l.width == 128 and pi + 1 < len(port_parts) and port_parts[pi + 1].width == 64:
                im_r = port_parts[pi + 1]
                full = Image.new('RGBA', (192, 240), (0, 0, 0, 0))
                full.paste(im_l, (0, 0))
                full.paste(im_r, (128, 0))
                port_gims.append(full)
                pi += 2
            else:
                port_gims.append(im_l)
                pi += 1
        cids, recs = [], []
        for p in range(2):
            cid = 1000 + sid * 2 + p
            if cid in self._char_cache:
                cids.append(cid); recs.append(self._char_cache[cid]); continue
            dc_ac = dc_acs[min(p, len(dc_acs) - 1)]
            main_e = self._alloc_blob(_pmp2_dance_to_anim_entry(dc_ac, f'dlc_{sid}_{p}'))
            pim = port_gims[min(p, len(port_gims) - 1)] if port_gims else Image.new('RGBA', (192, 240), (0, 0, 0, 0))
            port_e = self._alloc_blob(CB.build_portrait_entry(pim, cache_key=f'pmp2_dlcp4_{sid}_{p}'))
            iim = icon_gims[min(p, len(icon_gims) - 1)] if icon_gims else pim.resize((32, 32), Image.LANCZOS)
            self._vicons[cid] = iim
            if np_gims:
                self._vnameplates[cid] = np_gims[min(p, len(np_gims) - 1)]
            nptr = self._alloc_name(cname)
            rec = bytearray(CB.build_char_record(nptr, vbits, 0, port_e, main_e))
            struct.pack_into('<I', rec, 37 * 4, char_ver)
            self._char_cache[cid] = bytes(rec)
            cids.append(cid); recs.append(bytes(rec))
        return tuple(cids), recs

    def extra_mimi_nyami(self):
        """Return playable pop'n 16 Mimi (345/346) & Nyami (349/350) with official portraits, icons & nameplates."""
        specs = [
            ('ミミ', 16, [
                (345, 0x0c2805ea, 0x0c361d6b, 0xc165074a, 0xa6add571),
                (346, 0x410e412b, 0x411c58ac, 0x54401a5a, 0xa6bbecf2),
            ]),
            ('ニャミ', 16, [
                (349, 0xba5dbdd8, 0xba6bd559, 0xf169849d, 0x4168010d),
                (350, 0xef43f919, 0xef52109a, 0xf1779c1e, 0x4176188e),
            ]),
        ]
        out = []
        for cname, char_ver, pair in specs:
            cids, recs = [], []
            for cid, ph_l, ph_r, ih, nph in pair:
                if cid not in self.s4_map:
                    continue
                if cid in self._char_cache:
                    cids.append(cid); recs.append(self._char_cache[cid]); continue
                arc_nm = self.s4_map[cid]
                dc_off, dc_sz = self.dc_dict[_poly31(arc_nm)]
                dc_raw = self.iso.read(self.r_dc['lba'] + dc_off // 2048, ((dc_off % 2048) + dc_sz + 2047) // 2048 * 2048)
                dc_ac = dc_raw[dc_off % 2048:dc_off % 2048 + dc_sz]
                main_e = self._alloc_blob(_pmp2_dance_to_anim_entry(dc_ac, f'b_{cid}_{arc_nm}'))
                po, ps = self.port_dict[ph_l]
                pim_l = decode_gim(self.port_buf[po:po + ps], keep_alpha=True)
                if ph_r in self.port_dict:
                    po2, ps2 = self.port_dict[ph_r]
                    pim_r = decode_gim(self.port_buf[po2:po2 + ps2], keep_alpha=True)
                    pim = Image.new('RGBA', (pim_l.width + pim_r.width, max(pim_l.height, pim_r.height)), (0, 0, 0, 0))
                    pim.paste(pim_l, (0, 0))
                    pim.paste(pim_r, (pim_l.width, 0))
                else:
                    pim = pim_l
                port_e = self._alloc_blob(CB.build_portrait_entry(pim, cache_key=f'pmp2_p4_{cid}_{ph_l:x}_{ph_r:x}'))
                ib, io_, is_ = self.icon_dict[ih]
                self._vicons[cid] = decode_gim(ib[io_:io_ + is_], keep_alpha=True)
                if nph in self.np_dict:
                    npo, nps = self.np_dict[nph]
                    self._vnameplates[cid] = decode_gim(dec_zc(self.np_buf[npo:npo + nps]), keep_alpha=True)
                nptr = self._alloc_name(cname)
                rec = bytearray(CB.build_char_record(nptr, 0, 0, port_e, main_e))
                struct.pack_into('<I', rec, 37 * 4, char_ver)
                self._char_cache[cid] = bytes(rec)
                cids.append(cid); recs.append(bytes(rec))
            if cids:
                out.append((tuple(cids), recs, char_ver))
        return out

    def song_bg(self, sid):
        """Build pop'n 14 512x276 stage BG IMAGE.DAT entry from PMP2 CHR_BG.ARC or DLC (cached)."""
        if sid <= 86:
            u = self.s5_map[sid]
            hs = tuple(u[12 + k] for k in range(4))
            if hs in self._bg_cache:
                return self._bg_cache[hs]
            panels = []
            for h in hs:
                o, sz = self.bg_dict[h]
                panels.append(decode_gim(dec_zc(self.bg_buf[o:o + sz]), keep_alpha=False))
            eid = self._alloc_blob(CB.build_bg_entry(panels, cache_key=f'pmp2_bg_{hs[0]:x}_{hs[1]:x}_{hs[2]:x}_{hs[3]:x}'))
            self._bg_cache[hs] = eid
            return eid
        if ('dlc', sid) in self._bg_cache:
            return self._bg_cache[('dlc', sid)]
        pkg = self._get_dlc(sid)
        panels = []
        for _, off, sz in pkg['ents']:
            d = dec_zc(pkg['buf'][off:off + sz])
            if d[:12] == b'MIG.00.1PSP\x00' and 18000 <= len(d) <= 21000:
                panels.append(decode_gim(d, keep_alpha=False))
                if len(panels) == 4:
                    break
        if not panels:
            panels = [Image.new('RGB', (128, 256), (0, 0, 0))] * 4
        eid = self._alloc_blob(CB.build_bg_entry(panels, cache_key=f'pmp2_dlcbg_{sid}'))
        self._bg_cache[('dlc', sid)] = eid
        return eid

    def song_meta(self, sid):
        return self.meta_base[sid] if sid <= 86 else self._get_dlc(sid)['meta']

    def song_bank_ac(self, sid):
        if sid <= 86:
            return self.read_rhythm(self.hmap[sid][0])
        pkg = self._get_dlc(sid)
        off, sz = pkg['emap'][pkg['vals'][1]]
        return dec_zc(pkg['buf'][off:off + sz])

    def song_chart_raw(self, sid, ci):
        """ci: 0=5N, 1=5H, 2=7N, 3=7H, 4=9N, 5=9H, 6=9EX."""
        if sid <= 86:
            ch = self.hmap[sid][2 + ci]
            return self.read_rhythm(ch) if ch and ch in self.rdict else None
        pkg = self._get_dlc(sid)
        ch = pkg['vals'][3 + ci]
        if ch and ch in pkg['emap']:
            off, sz = pkg['emap'][ch]
            return dec_zc(pkg['buf'][off:off + sz])
        return None

    def song_bgm_at3(self, sid):
        if sid <= 86:
            return self.read_iso_file(f'/PSP_GAME/USRDIR/Sound/bt/{self.stems[sid]}')
        pkg = self._get_dlc(sid)
        return pgd.decrypt_edat(open(os.path.join(pkg['pdir'], 'bt', f'DLBGM{pkg["didx"]:03d}.EDAT'), 'rb').read())

    def song_preview_at3(self, sid):
        if sid <= 86:
            return self.read_iso_file(f'/PSP_GAME/USRDIR/Sound/pre/{self.stems[sid]}')
        pkg = self._get_dlc(sid)
        return pgd.decrypt_edat(open(os.path.join(pkg['pdir'], 'pre', f'DLBGM{pkg["didx"]:03d}.EDAT'), 'rb').read())

    def song_banner(self, sid):
        if sid <= 86:
            bh = self.bmap[sid]
            off, sz = self.ban_dict[bh]
            return decode_gim_banner(self.ban_buf[off:off + sz])
        return decode_gim_banner(self._get_dlc(sid)['ban_raw'])

    def build_9btn_events(self, sid, diff):
        ci = {'N': 4, 'H': 5, 'EX': 6}[diff]
        raw = self.song_chart_raw(sid, ci)
        if raw is None:
            return None
        evs = parse_chart_events(raw)
        if (sid, diff) in SP2.KEEP_PSP_CHARTS:
            return evs
        ac_meta = self.ac_idx.get(str(sid), {}).get('charts', {})
        if diff in ac_meta:
            ac_obj = json.load(open(os.path.join(AC_CHART_DIR, ac_meta[diff]['file']), encoding='utf-8'))
            evs, _ = reconstruct_ac_chart(evs, ac_obj)
        return evs


def patch_container_slots(orig_chart, slot_events_map):
    """Replace selected slots (e.g. {3: evs_ex} or {1: evs_h, 3: evs_ex}) in a pop'n 14 chart container."""
    offs = list(struct.unpack_from('<8I', orig_chart, 0))
    # Extract existing 6 sections (raw bytes)
    secs_raw = []
    for i in range(6):
        s0 = offs[i]
        s1 = offs[i + 1] if offs[i + 1] > s0 else len(orig_chart)
        secs_raw.append(orig_chart[s0:s1])
    body, new_offs = bytearray(), []
    for i in range(6):
        new_offs.append(32 + len(body))
        if i in slot_events_map:
            for e in slot_events_map[i]:
                body += struct.pack('<IBBH', *e)
        else:
            body += secs_raw[i]
    new_offs.append(32 + len(body))
    out = struct.pack('<8I', *(new_offs + [0] * (8 - len(new_offs)))) + bytes(body)
    return out + bytes(-len(out) % 2048)


class PMP2:
    """One song from pop'n music portable 2 (ISO or DLC), compatible with proto_stage3."""

    def __init__(self, iso_path, sid, stand_in, dlc_dir=None):
        self.ver, self.index = 16, sid
        disc = self.disc = DiscPMP2.get(iso_path, dlc_dir)
        meta = disc.song_meta(sid)

        c9n = disc.build_9btn_events(sid, 'N')
        c9h = disc.build_9btn_events(sid, 'H')
        raw5n = disc.song_chart_raw(sid, 0)
        c5n = parse_chart_events(raw5n) if raw5n is not None else None
        c9ex = disc.build_9btn_events(sid, 'EX')
        chart = container_pmp([c9n, c9h, c5n, c9ex, c9n, c9n])

        bk = vp_bank_to_wp02(disc.song_bank_ac(sid))
        bgm = at3_to_bgm14_pmp2(disc.song_bgm_at3(sid))
        self.sd_files = [bk, chart, bgm]
        self.preview = at3_to_bgm14_pmp2(disc.song_preview_at3(sid))

        lv = meta['lv']  # [5N, 5H, 7N, 7H, 9N, 9H, 9EX]
        lv9n = lv[4] if lv[4] < 0x80 else 0
        lv9h = lv[5] if lv[5] < 0x80 else 0
        lv5n = lv[0] if lv[0] < 0x80 else 0
        lv9ex = lv[6] if (lv[6] < 0x80 and c9ex is not None) else 0
        self.levels = bytes([lv9n, lv9h, lv5n, lv9ex, lv9n, lv9n])

        self.genre = to_cp932(GF.full(meta['genre']))
        self.title = to_cp932(meta['title'])
        self.artist = to_cp932(meta['artist']).decode('cp932')
        # 曲名・アーティスト名の画像は元の表記で描く（cp932 の文字列は置き換え済み: uƏn -> uen、ＴЁЯＲＡ -> ＴERＲＡ）
        self.title_display = meta['title'].replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10))
        self.artist_display = meta['artist']
        self.comment = to_cp932(meta['comment'])
        self.band = SP2.BAND.get(sid, 0)
        orig = SP2.ORIGIN.get(sid, 20)
        self.char_ver = orig if isinstance(orig, int) else (20 if orig == 'cs' else 18)
        self.char_src = disc
        self.char_ids, self.chars = disc.song_chars(sid, self.char_ver)
        self.bg_src, self.bg = disc, disc.song_bg(sid)

    def image(self, off):
        if off == 0x10:
            return GF.render_title(self.title_display or self.title.decode('cp932'))
        if off == 0x18:
            return GF.render_title(self.artist_display or self.artist or ' ')
        if off == 0x40:
            import remybanners as RB
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'banners_pmp2', f'{self.index}.png')
            im = RB.get_banner(self.ver, self.index, self.title, self.genre, local_path=p)
            if im is not None:
                return im
            return self.disc.song_banner(self.index)
        raise KeyError(off)

    def sprite(self, off):
        raise KeyError(off)
