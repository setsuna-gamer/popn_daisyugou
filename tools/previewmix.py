"""Music select previews with the key sounds: the BGM window of cut_preview with the chart's key sounds mixed in.

pop'n BGMs leave out the sounds the player plays (notes) and the chart's auto sounds, so a preview cut from
the BGM alone sounds bare.  Inputs are the song's pop'n 14 files (bank, chart container, BGM):
  bank   '77 70 02 00', +8 key volume; tones from 0x10 (00 ff 00 channels, u32 ms, pan L, pan R,
         u16 sample, u32 volume), samples at 0x8000 (count, total, 0, 0, then offset, size, u16 channels,
         u16 ADSR, 0), sample data after the sample table (stereo: left then right, each `size` bytes).
  chart  events (u32 ms, u8 lane, u8 type, u16 value): type 2 assigns sound value & 0x7ff to the lane,
         type 1 plays the lane's sound, type 7 plays sound `value` at once.  Sound numbers count
         from 1 (sound n = tone n - 1; 0 = none): the largest number a chart uses equals its bank's tone count.  The BGM starts at chart time 0.
The 5-button chart (else NORMAL) supplies the sounds: its
played sounds plus its auto sounds sit more evenly on the BGM than a HYPER chart's.  The key sounds are
mixed KEY_GAIN lower than their own volume.  Results are cached in build/cache.
"""
import os, struct, hashlib
import numpy as np
from scipy.signal import resample_poly
import adpcm
from proto_stage2 import PREVIEW_START, PREVIEW_SECONDS, BGM_BYTES_PER_S

RATE = 44100
BANK14 = bytes.fromhex('77700200')
KEY_GAIN = 0.6                                     # key sounds against the BGM (1.0 stood out too much)
SF_RATE = {0x3e44: 44100, 0: 44100, 0x447d: 32000, 0x4800: 24000, 0x4a44: 22050, 0x507d: 16000, 0x5400: 12000, 0x5644: 11025}


def sf_rate(sf):
    """サンプルの再生レート符号 -> Hz。上位バイトが半音（大きいほど低い）、下位バイトが 1/128 半音の微調整
    （大きいほど高い）で、0x3e44 = 44.1 kHz: 半音差 d = (hi - 0x3e) - (lo - 0x44) / 128、rate = 44100 * 2^(-d/12)。
    表の 7 値（32000 / 24000 / 22050 / 16000 / 12000 / 11025）と 0.1% 以内で一致。以前は表にない符号
    （pop'n 11〜13 で多い 0x4102 ≒ 36 kHz 等）を 44.1 kHz とみなし、自前プレビューのキー音が数半音高く
    なっていた（pop'n 11 サウンドトラック）。"""
    if sf == 0:
        return 44100
    d = ((sf >> 8) - 0x3e) - ((sf & 0xff) - 0x44) / 128.0
    return int(round(44100 * 2 ** (-d / 12)))


def _channels(t):
    """Channels of a tone entry (1 = mono, 2 = stereo, 0 = empty): byte 3 is always the channel count
    (byte 1 is the voice choke/polyphony group: 0xff = free, 1..4 = group)."""
    return t[3] if t[3] in (1, 2) else 0


def _samples(bank):
    """Tone number -> (left, right float arrays, gain left, gain right)."""
    n = struct.unpack_from('<I', bank, 0x8000)[0]
    smp = [struct.unpack_from('<IIHH', bank, 0x8010 + 16 * j) for j in range(n)]
    data = 0x8010 + 16 * n
    keyvol = bank[8] / 127 * KEY_GAIN
    dec, out = {}, {}
    for k in range((0x8000 - 0x10) // 16):
        t = bank[0x10 + 16 * k:0x20 + 16 * k]
        ch = _channels(t)
        if not ch:
            continue
        pl, pr = t[8], t[9]
        j, vol = struct.unpack_from('<HI', t, 10)
        if j >= n or not ch:
            continue
        if j not in dec:
            off, size, c, sf = smp[j]
            sr = SF_RATE.get(sf) or sf_rate(sf)
            l = adpcm.decode(bank[data + off:data + off + size]).astype(np.float32)
            r = adpcm.decode(bank[data + off + size:data + off + 2 * size]).astype(np.float32) if c == 2 else l
            if sr != RATE:
                g_sr = int(np.gcd(RATE, sr))
                l = resample_poly(l, RATE // g_sr, sr // g_sr).astype(np.float32)
                r = resample_poly(r, RATE // g_sr, sr // g_sr).astype(np.float32) if c == 2 else l
            dec[j] = (l, r)
        l, r = dec[j]
        g = keyvol * min(vol, 127) / 127
        if ch == 2:
            out[k] = (l, r, g, g)
        else:
            p = pl / 127                               # 0 left .. 1 right (0x40: centre)
            out[k] = (l, r, g * min(1, 2 * (1 - p)), g * min(1, 2 * p))
    return out


def _events(chart):
    offs = struct.unpack_from('<8I', chart, 0)
    ends = [min([x for x in offs if x > a] + [len(chart)]) if a else 0 for a in offs]

    def notes(k):
        a, z = offs[k], ends[k]
        return sum(1 for j in range(a, z - 7, 8) if chart[j + 5] == 1) if a else 0
    k = 2 if notes(2) > 3 else 0                      # the 5-button chart (fewer played notes), else NORMAL
    return [struct.unpack_from('<IBBH', chart, j) for j in range(offs[k], ends[k] - 7, 8)]


def mix_preview(bank, chart, bgm):
    """SDP preview file: the cut_preview window of the BGM with the key sounds mixed in."""
    # 表にないレート符号を含むバンクだけ作り直す（pv7）。それ以外は以前のキャッシュ（pv6）のまま
    odd = bank[:4] == BANK14 and any(
        struct.unpack_from('<H', bank, 0x8010 + 16 * j + 10)[0] not in SF_RATE
        for j in range(struct.unpack_from('<I', bank, 0x8000)[0]))
    key = hashlib.sha1((b'pv7' if odd else b'pv6') + bank + chart + bgm).hexdigest()
    path = os.path.join(adpcm.CACHE, key + '.sdp')
    if os.path.exists(path):
        return open(path, 'rb').read()
    size = struct.unpack_from('<I', bgm, 12)[0]
    start = int(size * PREVIEW_START) // 0x800 * 0x800
    n = min(PREVIEW_SECONDS * BGM_BYTES_PER_S // 0x800 * 0x800, (size - start) // 0x800 * 0x800)
    l, r = adpcm.split(bgm[0x800 + start:0x800 + start + n])
    mix = [adpcm.decode(l).astype(np.float32), adpcm.decode(r).astype(np.float32)]
    t0 = start // 32 * 28                              # first sample of the window (32 bytes: one stereo block)
    length = len(mix[0])
    if bank[:4] == BANK14:
        tones = _samples(bank)
        evs = _events(chart)
        # BGM sample 0 plays at chart time t3 (the type-3 event, 0 if absent; pop'n 11-14 engine 0x1779f8)
        t3 = next((t for t, ln, typ, v in evs if typ == 3), 0)
        lane = {}
        voices = []                                    # (start sample, tone, lane or None)
        for t, ln, typ, v in sorted(evs, key=lambda e: (e[0], e[2] != 2)):
            if typ == 2:
                lane[ln] = (v & 0x7ff) - 1
            elif typ == 1 and ln in lane:
                voices.append(((t - t3) * RATE // 1000 - t0, lane[ln], ln))
            elif typ == 7:
                voices.append(((t - t3) * RATE // 1000 - t0, (v & 0x7ff) - 1, None))
        last = {}                                      # a lane's new note cuts its previous sound
        cut = [None] * len(voices)
        for i, (s, tone, ln) in enumerate(voices):
            if ln is not None:
                if ln in last:
                    cut[last[ln]] = s
                last[ln] = i
        for (s, tone, ln), c in zip(voices, cut):
            if tone not in tones or s >= length:
                continue
            sl, sr, gl, gr = tones[tone]
            m = len(sl) if c is None else min(len(sl), max(0, c - s))
            a, b = max(0, s), min(length, s + m)
            if b <= a:
                continue
            mix[0][a:b] += sl[a - s:b - s] * gl
            mix[1][a:b] += sr[a - s:b - s] * gr
    # loudness: scaled down only as far as needed for the 99.9th percentile to fit; the rare peaks above it
    # are clipped (scaling by the single largest peak made the previews quieter than the BGM alone)
    level = max(1.0, float(np.percentile(np.abs(np.concatenate(mix)), 99.9)) / 30000)
    chans = [adpcm.encode(np.clip(np.round(m / level), -32768, 32767).astype(np.int32)) for m in mix]
    data = adpcm.join(*chans)
    head = bytearray(bgm[:0x800])
    struct.pack_into('<I', head, 12, len(data))
    out = bytes(head) + data + bytes(-len(data) % 0x800)
    os.makedirs(adpcm.CACHE, exist_ok=True)
    open(path, 'wb').write(out)
    return out


def check(bank, chart):
    """(sounds the preview chart uses, how many of them have no tone in the bank): a bank that is not the
    chart's own shows up as missing tones."""
    if bank[:4] != BANK14:
        return 0, 0
    tones = {k for k in range((0x8000 - 0x10) // 16) if _channels(bank[0x10 + 16 * k:0x20 + 16 * k])}
    used = {(v & 0x7ff) - 1 for t, ln, typ, v in _events(chart) if typ in (2, 7)} - {-1}
    return len(used), len(used - tones)
