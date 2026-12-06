"""pop'n music PS2 LZ (IMAGE.DAT subfiles). Decoder mirrors the game routine at VA 0x135848.

Token (first byte b0):
  7F FF          end of stream
  00-7F b1       copy: length (b0>>2)+2, distance 0x400 - ((b0&3)<<8 | b1)  (1..1024)
  80-9F ...      (b0&0x1F)+1 literal bytes
  A0-BF ...      (b0&0x1F)+1 bytes, each written as 00 xx
  C0-DF b1       b1 repeated (b0&0x1F)+2 times
  E0-FE          (b0&0x1F)+1 zero bytes
  FF nn          nn+0x20 zero bytes
A subfile is: u32 decompressed size + token stream.
"""
import hashlib
import os
import struct
import zlib

# 展開・圧縮の結果のキャッシュ（中身のハッシュで引くので、元のデータが変われば別のキー。adpcm.CACHE と同じ場所）
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'cache')
CACHE_MIN = 4096                                       # これより小さい圧縮はキャッシュしない（ファイルを増やさない）


def _cache_path(kind, key):
    d = os.path.join(CACHE, kind, key[:2])
    return d, os.path.join(d, key)


def _cache_get(kind, key):
    try:
        with open(_cache_path(kind, key)[1], 'rb') as f:
            return f.read()
    except OSError:
        return None


def _cache_put(kind, key, data):
    d, p = _cache_path(kind, key)
    try:
        os.makedirs(d, exist_ok=True)
        tmp = p + '.%d.tmp' % os.getpid()
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, p)
    except OSError:
        pass


def dec(src, at=0, maxout=1 << 25):
    out = bytearray()
    while True:
        b0 = src[at]; b1 = src[at + 1] if at + 1 < len(src) else 0
        if b0 == 0x7f and b1 == 0xff:
            return bytes(out), at + 2
        if b0 < 0x80:
            n = (b0 >> 2) + 2; d = ((((b0 & 3) << 8) | b1) ^ 0x3ff) + 1
            if d > len(out):
                raise ValueError('bad dist %d at %x' % (d, at))
            s = len(out) - d
            if d >= n:                                 # 重ならない: まとめて写す
                out += out[s:s + n]
            else:                                      # 重なる: d バイトの繰り返し
                out += (out[s:] * (n // d + 1))[:n]
            at += 2
        elif b0 < 0xa0:
            n = (b0 & 0x1f) + 1; out += src[at + 1:at + 1 + n]; at += 1 + n
        elif b0 < 0xc0:
            n = (b0 & 0x1f) + 1
            w = bytearray(2 * n); w[1::2] = src[at + 1:at + 1 + n]; out += w
            at += 1 + n
        elif b0 < 0xe0:
            out += bytes([b1]) * ((b0 & 0x1f) + 2); at += 2
        elif b0 == 0xff:
            out += bytes(b1 + 0x20); at += 2
        else:
            out += bytes((b0 & 0x1f) + 1); at += 1
        if len(out) > maxout:
            raise ValueError('too big')


def sub(blob, o):
    size = struct.unpack_from('<I', blob, o)[0]
    out, end = dec(blob, o + 4)
    return size, out, end


def enc(data, window=1024, chain=32):
    """Greedy encoder producing a stream `dec` (and the game) can read. Returns tokens + 7F FF."""
    n = len(data)
    out = bytearray()
    lit = bytearray()
    heads = {}

    def flush():
        i = 0
        while i < len(lit):
            k = min(32, len(lit) - i)
            out.append(0x80 | (k - 1)); out.extend(lit[i:i + k]); i += k
        lit.clear()

    def insert(p):
        if p + 2 <= n:
            heads.setdefault(data[p:p + 2], []).append(p)

    pos = 0
    while pos < n:
        b = data[pos]
        # zero run
        z = 0
        while pos + z < n and data[pos + z] == 0 and z < 0x11f:
            z += 1
        # same-byte run
        r = 1
        while pos + r < n and data[pos + r] == b and r < 33:
            r += 1
        # back reference
        best_l, best_d = 0, 0
        cand = heads.get(data[pos:pos + 2], [])
        for p in reversed(cand[-chain:]):
            d = pos - p
            if d > window:
                break
            l = 0
            while l < 33 and pos + l < n and data[p + l] == data[pos + l]:
                l += 1
            if l > best_l:
                best_l, best_d = l, d
                if l == 33:
                    break
        if best_l == 33 and best_d == 1:
            best_l = 32                       # (len 33, dist 1) would encode as the 7F FF end marker
        if z >= 2 or (z == 1 and best_l < 2 and r < 2):
            flush()
            if z <= 31:
                out.append(0xe0 | (z - 1))
            else:
                out += bytes([0xff, z - 0x20])
            step = z
        elif best_l >= 3 and best_l >= r:
            flush()
            v = (best_d - 1) ^ 0x3ff
            out += bytes([((best_l - 2) << 2) | (v >> 8), v & 0xff])
            step = best_l
        elif r >= 3:
            flush()
            out += bytes([0xc0 | (r - 2), b])
            step = r
        else:
            lit.append(b)
            step = 1
        for q in range(pos, pos + step):
            insert(q)
        pos += step
    flush()
    out += b'\x7f\xff'
    return bytes(out)


def enc_opt(data, window=1024, chain=1024):
    """Optimal-parse encoder (minimum stream size). Slower than `enc`; used for edited pages."""
    n = len(data)
    # longest back reference at every position
    heads = {}
    mlen = [0] * n; mdist = [0] * n
    for i in range(n):
        if i + 2 <= n:
            key = data[i:i + 2]
            lst = heads.get(key)
            if lst:
                bl = bd = 0
                for p in reversed(lst[-chain:]):
                    d = i - p
                    if d > window:
                        break
                    l = 2
                    while l < 33 and i + l < n and data[p + l] == data[i + l]:
                        l += 1
                    if l > bl:
                        bl, bd = l, d
                        if l == 33:
                            break
                if bl == 33 and bd == 1:
                    bl = 32
                mlen[i], mdist[i] = bl, bd
                lst.append(i)
            else:
                heads[key] = [i]
    # zero-run and same-byte-run lengths
    zr = [0] * (n + 1); rr = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        zr[i] = zr[i + 1] + 1 if data[i] == 0 else 0
        rr[i] = rr[i + 1] + 1 if i + 1 < n and data[i] == data[i + 1] else 1
    INF = 1 << 60
    cost = [INF] * (n + 1); how = [None] * (n + 1)
    cost[n] = 0
    for i in range(n - 1, -1, -1):
        best, h = INF, None
        z = min(zr[i], 0x11f)
        if z:
            for l in (min(z, 31), z) if z > 31 else (z,):
                c = cost[i + l] + (1 if l <= 31 else 2)
                if c < best:
                    best, h = c, ('z', l)
        r = min(rr[i], 33)
        if r >= 2:
            c = cost[i + r] + 2
            if c < best:
                best, h = c, ('r', r)
        L = mlen[i]
        for l in range(2, L + 1):
            c = cost[i + l] + 2
            if c < best:
                best, h = c, ('m', l)
        for k in range(1, min(32, n - i) + 1):
            c = cost[i + k] + 1 + k
            if c < best:
                best, h = c, ('l', k)
        cost[i], how[i] = best, h
    out = bytearray(); i = 0
    while i < n:
        t, l = how[i]
        if t == 'z':
            out += bytes([0xe0 | (l - 1)]) if l <= 31 else bytes([0xff, l - 0x20])
        elif t == 'r':
            out += bytes([0xc0 | (l - 2), data[i]])
        elif t == 'm':
            v = (mdist[i] - 1) ^ 0x3ff
            out += bytes([((l - 2) << 2) | (v >> 8), v & 0xff])
        else:
            out.append(0x80 | (l - 1)); out += data[i:i + l]
        i += l
    out += b'\x7f\xff'
    return bytes(out)


def enc_fast(data):
    """Very fast RLE (zero-run + same-byte-run + literal) encoder. ~1000x faster than enc_opt."""
    import numpy as np
    arr = np.frombuffer(data, dtype=np.uint8)
    n = len(arr)
    if n == 0:
        return b'\x7f\xff'
    # Find run boundaries in C via numpy
    diff = np.empty(n, dtype=bool)
    diff[0] = True
    diff[1:] = arr[1:] != arr[:-1]
    starts = np.flatnonzero(diff)
    lens = np.diff(np.append(starts, n))
    vals = arr[starts]

    out = bytearray()
    lit = bytearray()
    for s, ln, v in zip(starts.tolist(), lens.tolist(), vals.tolist()):
        if v == 0 and ln >= 2:
            if lit:
                i = 0
                while i < len(lit):
                    k = min(32, len(lit) - i)
                    out.append(0x80 | (k - 1)); out.extend(lit[i:i + k]); i += k
                lit.clear()
            rem = ln
            while rem > 0:
                if rem <= 31:
                    out.append(0xe0 | (rem - 1))
                    rem = 0
                else:
                    k = min(0x11f, rem)
                    out.append(0xff); out.append(k - 0x20)
                    rem -= k
        elif ln >= 3:
            if lit:
                i = 0
                while i < len(lit):
                    k = min(32, len(lit) - i)
                    out.append(0x80 | (k - 1)); out.extend(lit[i:i + k]); i += k
                lit.clear()
            rem = ln
            while rem >= 3:
                k = min(33, rem)
                out.append(0xc0 | (k - 2)); out.append(v)
                rem -= k
            while rem > 0:
                lit.append(v); rem -= 1
        else:
            lit.extend(data[s:s + ln])
    if lit:
        i = 0
        while i < len(lit):
            k = min(32, len(lit) - i)
            out.append(0x80 | (k - 1)); out.extend(lit[i:i + k]); i += k
    out += b'\x7f\xff'
    return bytes(out)


def pack_sub(data, opt=False, fast=False):
    """Subfile bytes: u32 size + stream, padded to 16 bytes. 圧縮した結果はキャッシュする（同じ中身なら同じ結果）。"""
    mode = b'f' if fast else (b'o' if opt else b'g')
    key = None
    if len(data) >= CACHE_MIN:
        key = hashlib.sha1(b'plz_pack_v1' + mode + bytes(data)).hexdigest()
        got = _cache_get('plz_pack', key)
        if got is not None:
            return got
    s = struct.pack('<I', len(data)) + (enc_fast(data) if fast else (enc_opt(data) if opt else enc(data)))
    s += bytes(-len(s) % 16)
    if key:
        _cache_put('plz_pack', key, s)
    return s


def read_subs(raw):
    """IMAGE.DAT のエントリ → 展開したサブファイルの並び。展開した結果をキャッシュする（ビルドで 14 分かかっていた）。"""
    hs = struct.unpack_from('<I', raw, 0)[0]
    offs = [o for o in struct.unpack_from('<%dI' % (hs // 4), raw, 0) if o]
    body = bytes(raw[:offs[-1]])                       # パディングは含めない
    key = hashlib.sha1(b'plz_ent_v1' + body).hexdigest()
    got = _cache_get('plz_ent', key)
    if got is not None:
        try:
            got = zlib.decompress(got)
            n = struct.unpack_from('<I', got, 0)[0]
            lens = struct.unpack_from('<%dI' % n, got, 4)
            out, at = [], 4 + 4 * n
            for ln in lens:
                out.append(got[at:at + ln]); at += ln
            if n == len(offs) - 1 and at == len(got):
                return out
        except (zlib.error, struct.error):
            pass
    out = [dec(raw, o + 4)[0] for o in offs[:-1]]
    blob = struct.pack('<%dI' % (len(out) + 1), len(out), *map(len, out)) + b''.join(out)
    _cache_put('plz_ent', key, zlib.compress(blob, 1))
    return out


def raw_subs(raw):
    """Split an IMAGE.DAT entry into its packed subfiles (size word + stream + padding), untouched."""
    hs = struct.unpack_from('<I', raw, 0)[0]
    offs = [o for o in struct.unpack_from('<%dI' % (hs // 4), raw, 0) if o]
    return [raw[offs[i]:offs[i + 1]] for i in range(len(offs) - 1)]


def build_entry(subs, keep=None, fast=False):
    """IMAGE.DAT entry: offset header + subfiles, padded to 2048.
    subs: decompressed subfiles; keep: optional list of already-packed subfiles (None = re-encode)."""
    hdr_words = len(subs) + 1
    hs = (hdr_words * 4 + 15) // 16 * 16
    body = bytearray(); offs = []
    for j, d in enumerate(subs):
        offs.append(hs + len(body))
        body += keep[j] if keep and keep[j] is not None else pack_sub(d, opt=not fast, fast=fast)
    offs.append(hs + len(body))
    head = struct.pack('<%dI' % len(offs), *offs); head += bytes(hs - len(head))
    blob = head + body
    return blob + bytes(-len(blob) % 2048)
