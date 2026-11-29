"""pop'n music 5 (PS1) key sounds: render each sound of a song's key-sound map to PCM.

Key-sound map (POPDATA file before the bank): 256 x 16 bytes (u32 0x?10 = used, u32 script offset from
0x1000, -1, -1), then the scripts: 4-byte commands, the last byte the command:
  d2  sample = byte 2 - 0x20 (bank entry)       d5  track volume (byte 2, 0..255); d7 = ADSR
  d8 / d9  ADSR                                  dd  pan (byte 1, signed, 0 = centre)
  d0 / d5 / f7 / e0 / de / f2  not used here     00-7f  note: the command is the note number, bytes
  00 00 fe ff  end                                      (velocity, ?, length)
Bank (the next file): u32 x 4 header, then 16-byte entries (u32 SPU address, volume, ADSR) until the
addresses stop rising (the last one is an end marker); sample data right after the list, sample at
data start + address - first address, ending at the ADPCM end flag; entry bytes 4 / 5 are the sample's note offset and fine tune.
Pitch (driver 0x8002ed7c): SPU pitch = PITCH[(note + offset) & 0x7f] (+ fine interpolation), PITCH = the
128 u32 values at SLPM_869.37 file offset 0x386bc (0x1000 = 44.1 kHz); the sample plays at
pitch / 0x1000 x 44.1 kHz.  Chart sound numbers 32.. are map entries 0..; smaller ones (20-31: type 5,
lane 0, every eighth note) are not key sounds (character motion cues).
"""
import struct
import numpy as np
from scipy.signal import resample_poly
import adpcm

PITCH_OFF = 0x386bc           # SLPM_869.37: SPU pitch per note
FIRST = 32                    # chart sound number of map entry 0
RATE = 44100


def bank_samples(bank):
    """Bank entry -> (mono float array, note offset, fine tune)."""
    ents = []
    o = 0x10
    while o + 16 <= len(bank):
        a = struct.unpack_from('<I', bank, o)[0]
        if ents and a <= ents[-1][0]:
            break
        ents.append((a, bank[o + 4], struct.unpack('b', bank[o + 5:o + 6])[0])); o += 16
    # the last entry (its address beyond the data) ends the list; the data follows the list and starts at
    # the first entry's SPU address (0x130 holds only for banks of 17 samples)
    data0, base = 0x10 + 16 * len(ents), ents[0][0]
    ents = ents[:-1]
    out = []
    for a, off, fine in ents:
        s = data0 + a - base
        e = s
        while e + 16 < len(bank) and not (bank[e + 1] & 1):
            e += 16
        out.append((adpcm.decode(bank[s:e + 16]).astype(np.float32), off, fine))
    return out


def scripts(keymap, n_entries=256, sample_base=0x20):
    """Map entry -> dict(sample, volume, pan, notes [(note, velocity, b, length)])."""
    base = n_entries * 16
    out = {}
    for j in range(n_entries):
        if struct.unpack_from('<I', keymap, 16 * j)[0] == 0:
            continue
        off0 = struct.unpack_from('<I', keymap, 16 * j + 4)[0]
        if off0 == 0xffffffff or base + off0 >= len(keymap):
            continue
        o = base + off0
        sc = dict(sample=None, volume=0x7f, pan=0, notes=[])
        while o + 4 <= len(keymap):
            w = keymap[o:o + 4]; o += 4
            if w == b'\0\0\xfe\xff':
                break
            op = w[3]
            if op == 0xd2:
                sc['sample'] = w[2] - sample_base
            elif op == 0xd5:                           # トラック音量 0..255（d7 は ADSR で音量ではない）
                sc['volume'] = w[2] * 127 // 255
            elif op == 0xdd:
                sc['pan'] = struct.unpack('b', w[1:2])[0]
            elif op < 0x80:
                sc['notes'].append((op, w[0], w[1], w[2]))
        out[j] = sc
    return out


def parse_tracks(keymap, n_entries=256, sample_base=0x20):
    """Map entry -> list of note events across all simultaneous tracks (up to 3 tracks per entry):
    each event is (t_sec, sample, note, velocity, volume, pan, detune).
    Handles multi-track chords (0x210/0x310), 0x120 entries, multi-d2/multi-note sequences,
    tempo (0xd0), rest (0xf2), and detune (0xe0)."""
    base = n_entries * 16
    out = {}
    for j in range(n_entries):
        flags = struct.unpack_from('<I', keymap, 16 * j)[0]
        if flags == 0:
            continue
        nt = max(1, min(3, (flags >> 8) & 0xff))
        evs = []
        for trk in range(nt):
            off_t = struct.unpack_from('<I', keymap, 16 * j + 4 + 4 * trk)[0]
            if off_t == 0xffffffff or base + off_t >= len(keymap):
                continue
            o = base + off_t
            sample, volume, pan, detune, bpm, t_sec = None, 0x7f, 0, 0, 250, 0.0
            while o + 4 <= len(keymap):
                w = keymap[o:o + 4]; o += 4
                if w == b'\0\0\xfe\xff':
                    break
                op = w[3]
                if op == 0xd0:
                    bpm = w[2] or 250
                elif op == 0xd2:
                    sample = w[2] - sample_base
                elif op == 0xd5:                       # トラック音量 0..255 -> 0..127（d7 は ADSR。REPORT 4.39）
                    volume = w[2] * 127 // 255
                elif op == 0xdd:
                    pan = struct.unpack('b', w[1:2])[0]
                elif op == 0xe0:
                    detune = struct.unpack('b', w[2:3])[0]
                elif op == 0xf2:
                    t_sec += w[2] * 60.0 / (bpm * 48.0)
                elif op < 0x80:
                    vel, _gate, dur = w[0], w[1], w[2]
                    if sample is not None:
                        evs.append((t_sec, sample, op, vel, volume, pan, detune))
                    t_sec += dur * 60.0 / (bpm * 48.0)
        if evs:
            out[j] = evs
    return out


def pitch_ratio(pitch, note, off, fine, detune=0):
    """Playback speed against 44.1 kHz matching SLPM_869.37 driver 0x8002ed7c.
    detune: e0 命令の値。ドライバは 4 倍して 1/256 半音単位で足す（0x8003066c `sll v0, v0, 2`、
    pop'n 1〜6・アニメロ・ディズニー共通）。以前は 4 倍せず、キー音が BGM より数十セントずれていた（REPORT 4.39）"""
    pf = ((note + off) << 8) + fine + detune * 4
    i = (pf >> 8) & 0x7f
    frac = pf & 0xff
    p = pitch[i] + (pitch[min(i + 1, 127)] - pitch[i]) * frac / 256.0
    return pf, p / 0x1000


def pitch_table(exe):
    return struct.unpack_from('<128I', exe, PITCH_OFF)


def render(keymap, bank, pitch):
    """Map entry -> (left, right) float arrays at 44.1 kHz (the first note of each script).
    pitch: pitch_table(executable)."""
    smp = bank_samples(bank)
    out = {}
    for j, sc in scripts(keymap).items():
        if sc['sample'] is None or not sc['notes'] or not (0 <= sc['sample'] < len(smp)):
            continue
        note, vel = sc['notes'][0][:2]
        x, off, fine = smp[sc['sample']]
        i = (note + off) & 0x7f
        p = pitch[i] + (pitch[min(i + 1, 127)] - pitch[i]) * (fine & 0xff) / 256 if fine > 0 else pitch[i]
        up, down = _frac(p / 0x1000)                    # playback speed against 44.1 kHz
        y = resample_poly(x, down, up) if (up, down) != (1, 1) else x
        g = sc['volume'] / 127 * min(vel, 127) / 127
        pn = max(-64, min(63, sc['pan'])) / 64
        out[j] = (y * g * min(1, 1 - pn), y * g * min(1, 1 + pn))
    return out


def _frac(r, limit=200):
    from fractions import Fraction
    f = Fraction(r).limit_denominator(limit)
    return f.numerator, f.denominator
