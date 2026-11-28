"""PS1 XA-ADPCM streams (CD-ROM XA, mode 2 form 2): read one channel of an interleaved XA file and decode it.

pop'n music 1-6 (PS1) keep all BGMs in one XA file (e.g. POP5XA.PAK) with 4 channels interleaved sector by
sector; the song tables give (channel, start sector, length in sectors) counted within that channel.
Sector: sync 12, header 4, subheader 8 (file, channel, submode, coding; twice), 18 sound groups of 128 bytes
(16 parameter bytes, 112 data bytes), padding.  Coding 0x01 = stereo, 37.8 kHz, 4 bit: per group 4 pairs
of units (left, right), 28 samples each -> 2016 samples per channel per sector.
"""
import struct
import numpy as np

RAW = 2352
K0 = (0, 60, 115, 98)
K1 = (0, 0, -52, -55)


def channel_sectors(path, lba, nsec, channel):
    """Raw sectors of one channel of an XA file, in order (audio sectors only)."""
    out = []
    with open(path, 'rb') as f:
        f.seek(lba * RAW)
        for _ in range(nsec):
            s = f.read(RAW)
            if len(s) < RAW:
                break
            if s[17] == channel and s[18] & 0x04:          # submode bit 2: audio
                out.append(s)
    return out


def decode_sectors(sectors):
    """Stereo 4-bit sectors -> (left, right) int16 arrays."""
    chans = [[], []]
    hist = [[0, 0], [0, 0]]
    for s in sectors:
        g0 = 24
        for g in range(18):
            grp = s[g0 + 128 * g:g0 + 128 * (g + 1)]
            params = grp[4:12]
            data = np.frombuffer(grp[16:128], np.uint8).reshape(28, 4)
            for u in range(8):
                ch = u & 1
                p = params[u]
                shift, filt = p & 15, min((p >> 4) & 3, 3)
                nib = (data[:, u >> 1] >> (4 * (u & 1))) & 15
                x = nib.astype(np.int32)
                x = np.where(x >= 8, x - 16, x) << 12 >> shift
                h1, h2 = hist[ch]
                k0, k1 = K0[filt], K1[filt]
                out = np.empty(28, np.int32)
                xs = x.tolist()
                for n in range(28):
                    v = xs[n] + ((h1 * k0 + h2 * k1 + 32) >> 6)
                    v = -32768 if v < -32768 else 32767 if v > 32767 else v
                    out[n] = v
                    h2, h1 = h1, v
                hist[ch] = [h1, h2]
                chans[ch].append(out)
    return [np.concatenate(c) if c else np.zeros(0, np.int32) for c in chans]


def read_song(path, lba, nsec, channel, start, length):
    """Decoded (left, right) of one song: `length` sectors from `start` within the channel."""
    secs = channel_sectors(path, lba, nsec, channel)
    return decode_sectors(secs[start:start + length])
