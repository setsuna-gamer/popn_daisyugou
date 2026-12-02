"""PSP NPDRM EDAT / PGD (drm_type=1) decryptor (AES: Windows CNG (bcrypt.dll), or the `cryptography` package elsewhere).

Implements the standard libkirk / amctrl BB-MAC + BB-Cipher PGD decryption
for drm_type=1 containers (key_index 1 / 2, DNAS fixed keys dnas_key1A90 / dnas_key1AA0).
No external Python crypto packages required on Windows. macOS / Linux need `pip install cryptography`.
"""
import ctypes
import json
import os
import struct
import sys

# Windows CNG (bcrypt.dll) AES-128-CBC wrapper
_bcrypt = ctypes.windll.bcrypt if sys.platform == 'win32' else None
_BCRYPT_AES_ALGORITHM = "AES"
_BCRYPT_CHAINING_MODE = "ChainingMode"
_BCRYPT_CHAIN_MODE_CBC = "ChainingModeCBC"


class _AesCbcWin:
    def __init__(self, key_bytes):
        self._alg = ctypes.c_void_p()
        self._key = ctypes.c_void_p()
        st = _bcrypt.BCryptOpenAlgorithmProvider(ctypes.byref(self._alg), _BCRYPT_AES_ALGORITHM, None, 0)
        assert st == 0, f"BCryptOpenAlgorithmProvider failed: {st:#x}"
        mode = _BCRYPT_CHAIN_MODE_CBC.encode('utf-16le') + b'\x00\x00'
        st = _bcrypt.BCryptSetProperty(self._alg, _BCRYPT_CHAINING_MODE, mode, len(mode), 0)
        assert st == 0, f"BCryptSetProperty failed: {st:#x}"
        st = _bcrypt.BCryptGenerateSymmetricKey(
            self._alg, ctypes.byref(self._key), None, 0,
            ctypes.c_char_p(key_bytes), len(key_bytes), 0
        )
        assert st == 0, f"BCryptGenerateSymmetricKey failed: {st:#x}"

    def _crypt(self, data, encrypt, iv=b'\x00' * 16):
        n = len(data)
        assert n % 16 == 0
        iv_buf = ctypes.create_string_buffer(iv, 16)
        out = ctypes.create_string_buffer(n)
        res = ctypes.c_ulong(0)
        fn = _bcrypt.BCryptEncrypt if encrypt else _bcrypt.BCryptDecrypt
        st = fn(self._key, ctypes.c_char_p(data), n, None, iv_buf, 16, out, n, ctypes.byref(res), 0)
        assert st == 0 and res.value == n, f"BCrypt failed: {st:#x} ({res.value}/{n})"
        return out.raw

    def encrypt(self, data, iv=b'\x00' * 16):
        return self._crypt(data, True, iv)

    def decrypt(self, data, iv=b'\x00' * 16):
        return self._crypt(data, False, iv)


class _AesCbcLib:
    """macOS / Linux: the `cryptography` package"""
    def __init__(self, key_bytes):
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        except ImportError:
            raise ImportError('--dlcpmp2 needs the cryptography package on this OS: pip install cryptography') from None
        self._new = lambda iv: Cipher(algorithms.AES(key_bytes), modes.CBC(iv))

    def encrypt(self, data, iv=b'\x00' * 16):
        e = self._new(iv).encryptor()
        return e.update(data) + e.finalize()

    def decrypt(self, data, iv=b'\x00' * 16):
        d = self._new(iv).decryptor()
        return d.update(data) + d.finalize()


_AesCbc = _AesCbcWin if _bcrypt is not None else _AesCbcLib


# The key values are not distributed with this project.  They are read from a local JSON file the first time a
# DLC file is decrypted: $POPN_PGD_KEYS, or build/pgd_keys.local.json (build/ is git-ignored).
KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'pgd_keys.local.json')
KEY_NAMES = ('kirk_38', 'kirk_39', 'kirk_63', 'loc_1CD4', 'loc_1CE4', 'loc_1CF4', 'dnas_1A90', 'dnas_1AA0')
_AES = {}
_LOC_1CD4 = _LOC_1CE4 = _LOC_1CF4 = _DNAS_1A90 = _DNAS_1AA0 = None


def load_keys(path=None):
    """Read the 8 keys (name -> 32 hex digits) from the local key file."""
    global _LOC_1CD4, _LOC_1CE4, _LOC_1CF4, _DNAS_1A90, _DNAS_1AA0
    path = path or os.environ.get('POPN_PGD_KEYS') or KEY_FILE
    if not os.path.exists(path):
        raise FileNotFoundError("PGD key file not found: %s (needed for --dlcpmp2, see README; "
                                "build without --dlcpmp2 to skip the DLC)" % os.path.normpath(path))
    with open(path, encoding='utf-8-sig') as f:
        raw = json.load(f)
    keys = {}
    for name in KEY_NAMES:
        try:
            keys[name] = bytes.fromhex(raw[name])
        except (KeyError, TypeError, ValueError):
            keys[name] = b''
        if len(keys[name]) != 16:
            raise ValueError('PGD key file %s: "%s" must be 32 hex digits' % (os.path.normpath(path), name))
    _LOC_1CD4, _LOC_1CE4, _LOC_1CF4 = keys['loc_1CD4'], keys['loc_1CE4'], keys['loc_1CF4']
    _DNAS_1A90, _DNAS_1AA0 = keys['dnas_1A90'], keys['dnas_1AA0']
    _AES.update({c: _AesCbc(keys['kirk_%02x' % c]) for c in (0x38, 0x39, 0x63)})


def _xor16(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _lshift1(b):
    t0 = 0x87 if (b[0] & 0x80) else 0
    out = bytearray(16)
    for i in range(15):
        out[i] = ((b[i] << 1) | (b[i + 1] >> 7)) & 0xff
    out[15] = ((b[15] << 1) ^ t0) & 0xff
    return bytes(out)


def _bbmac_compute(data, mac_type):
    """Compute intermediate BB-MAC (before final vkey XOR + kirk4)."""
    code = 0x38
    aes = _AES[code]
    n = len(data)
    rem = n & 0x0f
    if rem == 0 and n > 0:
        rem = 16
    body_len = n - rem
    pad = bytearray(data[body_len:])
    key = bytes(16)
    # Process body in chunks up to 0x800
    pos = 0
    while pos < body_len:
        chunk = bytearray(data[pos:pos + min(0x800, body_len - pos)])
        for i in range(16):
            chunk[i] ^= key[i]
        enc = aes.encrypt(bytes(chunk))
        key = enc[-16:]
        pos += len(chunk)

    tmp = _lshift1(aes.encrypt(bytes(16)))
    if len(pad) < 16:
        tmp = _lshift1(tmp)
        pad.append(0x80)
        pad.extend(bytes(16 - len(pad)))
    blk = _xor16(bytes(pad), tmp)
    blk = _xor16(blk, key)
    tmp1 = aes.encrypt(blk)
    return _xor16(tmp1, _LOC_1CD4)


def _bbmac_check(data, mac_type, expected_mac, fkey):
    tmp1 = _bbmac_compute(data, mac_type)
    tmp1 = _AES[0x38].encrypt(_xor16(tmp1, fkey))
    exp = _AES[0x63].decrypt(expected_mac) if mac_type == 3 else expected_mac
    return tmp1 == exp


def _bbmac_getkey(data, mac_type, bbmac):
    tmp = _bbmac_compute(data, mac_type)
    dec = _AES[0x63].decrypt(bbmac) if mac_type == 3 else bbmac
    dec = _AES[0x38].decrypt(dec)
    return _xor16(tmp, dec)


def _bbcipher_decrypt(data, header_key, vkey, seed_init=0):
    """Decrypt data using sceDrmBBCipher (type=1, mode=2)."""
    ckey = _xor16(header_key, vkey)
    k = _xor16(_AES[0x39].decrypt(_xor16(ckey, _LOC_1CF4)), _LOC_1CE4)
    seed = seed_init + 1
    out = bytearray(data)
    aes63 = _AES[0x63]
    k_prefix = k[:12]

    for off in range(0, len(out), 0x800):
        sz = min(0x800, len(out) - off)
        iv = bytes(16) if seed == 1 else (k_prefix + struct.pack('<I', seed - 1))
        # Build counter blocks
        nblk = sz // 16
        cblocks = bytearray(sz)
        for bi in range(nblk):
            cblocks[bi * 16:bi * 16 + 12] = k_prefix
            struct.pack_into('<I', cblocks, bi * 16 + 12, seed)
            seed += 1
        # sub_1F8: CBC decrypt with key 0x63 and iv
        ks = aes63.decrypt(bytes(cblocks), iv)
        # XOR keystream with out[off:off+sz]
        # Note: in amctrl sub_1F8, CBC decrypt uses zero IV inside kirk7 and XORs first 16B with iv,
        # which is mathematically identical to AES-CBC decrypt with IV=iv!
        for i in range(sz):
            out[off + i] ^= ks[i]
    return bytes(out)


def decrypt_edat(raw):
    """Decrypt a PSPEDAT / PGD (drm_type=1) buffer and return the plain payload bytes."""
    if not _AES:
        load_keys()
    if raw[:8] == b'\x00PSPEDAT':
        ver, hsz_flag = struct.unpack_from('<II', raw, 8)
        pgd_off = hsz_flag & 0xffff
        edat_flag = hsz_flag >> 16
        pgd = raw[pgd_off:]
    elif raw[:4] == b'\x00PGD':
        pgd = raw
        edat_flag = 0
    else:
        raise ValueError(f"Not a PSPEDAT/PGD file: {raw[:16].hex()}")

    assert pgd[:4] == b'\x00PGD', f"Missing PGD header: {pgd[:16].hex()}"
    key_index, drm_type = struct.unpack_from('<II', pgd, 4)
    assert drm_type == 1, f"Unsupported PGD drm_type={drm_type} (only drm_type=1 supported)"
    mac_type = 3 if key_index > 1 else 1

    # Try dnas_key1A90 (flag&2) and dnas_key1AA0 (flag&1)
    fkey = None
    for cand in (_DNAS_1A90, _DNAS_1AA0):
        if _bbmac_check(pgd[:0x80], mac_type, pgd[0x80:0x90], cand):
            fkey = cand
            break
    if fkey is None:
        raise ValueError(f"PGD MAC_80 check failed, wrong keys or damaged file (key_index={key_index}, drm_type={drm_type})")

    vkey = _bbmac_getkey(pgd[:0x70], mac_type, pgd[0x70:0x80])
    desc = _bbcipher_decrypt(pgd[0x30:0x60], pgd[0x10:0x20], vkey, 0)
    dkey = desc[:16]
    data_size, block_size, data_offset = struct.unpack_from('<III', desc, 0x14)

    align_size = (data_size + 15) & ~15
    out = bytearray()
    for boff in range(0, align_size, block_size):
        chunk = pgd[data_offset + boff:data_offset + boff + block_size]
        if len(chunk) < block_size:
            chunk = chunk + bytes(block_size - len(chunk))
        out += _bbcipher_decrypt(chunk, dkey, vkey, boff >> 4)
    return bytes(out[:data_size])
