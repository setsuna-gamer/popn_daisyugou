"""PS-ADPCM (SPU) streams: decode, resample and re-encode.

pop'n 14 plays its BGM at 44.1 kHz; pop'n 8 / BEST HITS! BGMs are 32 kHz.  A stereo stream alternates
16-byte blocks (28 samples) of the left and right channel.  Conversions are cached on disk (build/cache) since
the encoder is plain Python.
"""
import os
import hashlib
import struct
import numpy as np
from scipy.signal import resample_poly

COEF = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'cache')


def decode(data):
    """Mono block stream -> int16 samples."""
    n = len(data) // 16
    out = np.empty(n * 28, np.int32)
    h1 = h2 = 0
    d = memoryview(bytes(data))
    k = 0
    for b in range(n):
        o = b * 16
        if d[o + 1] == 7:                       # VAG end-mute block (00 07 77 77...): stop without decoding dummy 7s
            return out[:k]
        sf = d[o]
        sh, f = sf & 15, min(sf >> 4, 4)
        f0, f1 = COEF[f]
        for j in range(14):
            byte = d[o + 2 + j]
            for nib in (byte & 15, byte >> 4):
                v = nib - 16 if nib >= 8 else nib
                s = ((v << 12) >> sh) + ((h1 * f0 + h2 * f1 + 32) >> 6)
                s = -32768 if s < -32768 else 32767 if s > 32767 else s
                out[k] = s; k += 1
                h2 = h1; h1 = s
    return out


def encode(pcm):
    """int samples -> mono block stream.  The filter of each block is chosen on the input signal (numpy, all
    blocks at once), its shift from the largest prediction error; quantisation then runs on the decoded
    history as the player does."""
    pcm = np.asarray(pcm, np.int64)
    n = -(-len(pcm) // 28)
    x = np.zeros(n * 28, np.int64); x[:len(pcm)] = pcm
    h1 = np.concatenate(([0], x[:-1])).reshape(n, 28)
    h2 = np.concatenate(([0, 0], x[:-2])).reshape(n, 28)
    xb = x.reshape(n, 28)
    errs = np.stack([np.abs(xb - ((h1 * f0 + h2 * f1 + 32) >> 6)).max(axis=1) for f0, f1 in COEF])
    filt = errs.argmin(axis=0)
    mx = errs.min(axis=0)
    shifts = np.full(n, 12)
    for sh in range(12, -1, -1):            # largest shift whose range (7 << (12 - sh)) holds the error
        shifts = np.where(mx <= (7 << (12 - sh)), sh, shifts) if sh == 12 else             np.where((mx > (7 << (12 - sh - 1))) & (mx <= (7 << (12 - sh))), sh, shifts)
    shifts = np.where(mx > (7 << 12), 0, shifts)
    out = bytearray(n * 16)
    xs = x.tolist(); fl = filt.tolist(); sl = shifts.tolist()
    p1 = p2 = 0
    for b in range(n):
        f = fl[b]; sh = sl[b]
        f0, f1 = COEF[f]
        o = b * 16
        out[o] = (f << 4) | sh
        base = b * 28
        for j in range(28):
            pred = (p1 * f0 + p2 * f1 + 32) >> 6
            v = ((xs[base + j] - pred) << sh) + 2048
            v = v >> 12 if v >= 0 else -((-v + 4095) >> 12)
            v = -8 if v < -8 else 7 if v > 7 else v
            s = ((v << 12) >> sh) + pred
            s = -32768 if s < -32768 else 32767 if s > 32767 else s
            p2 = p1; p1 = s
            out[o + 2 + (j >> 1)] |= (v & 15) << (4 * (j & 1))
    return bytes(out)


def encode_vag(pcm):
    """int samples -> Sony VAG / PS2 SPU2 one-shot sample matching native pop'n 14 wp02:
    16-byte silent start block, audio blocks with flag=1 on the last block (SPU2 mute on end),
    and trailing 00 07 77... loop-end target block."""
    body = bytearray(encode(pcm))
    if len(body) >= 16:
        body[-15] = 1                                   # LOOP_END without LOOP -> mute voice cleanly
    return bytes(16) + bytes(body) + b'\x00\x07' + b'\x77' * 14


def split(data, il=16):
    l = b''.join(data[o:o + il] for o in range(0, len(data) - il + 1, 2 * il))
    r = b''.join(data[o + il:o + 2 * il] for o in range(0, len(data) - 2 * il + 1, 2 * il))
    return l, r


def join(l, r, il=16):
    n = min(len(l), len(r))
    return b''.join(l[o:o + il] + r[o:o + il] for o in range(0, n, il))


def resample_stereo(data, rate_in, rate_out=44100):
    """Interleaved stereo stream at rate_in -> interleaved stereo stream at rate_out (cached)."""
    key = hashlib.sha1(data + struct.pack('<II', rate_in, rate_out)).hexdigest()
    path = os.path.join(CACHE, key + '.adpcm')
    if os.path.exists(path):
        return open(path, 'rb').read()
    g = np.gcd(rate_in, rate_out)
    chans = []
    for ch in split(data):
        x = decode(ch).astype(np.float64)
        y = resample_poly(x, rate_out // g, rate_in // g)
        chans.append(encode(np.clip(np.round(y), -32768, 32767).astype(np.int32)))
    out = join(*chans)
    os.makedirs(CACHE, exist_ok=True)
    open(path, 'wb').write(out)
    return out
