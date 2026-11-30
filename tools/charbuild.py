"""Generic pop'n music 14 character sheet, portrait, and record builder.

Converts arbitrary RGBA animation frames + portrait + icon (from PSP PMP/PMP2, PS1 pop'n 2-6, etc.)
into native pop'n 14 IMAGE.DAT entries (PLZ-compressed SpriteDef + 512x512 PSMT8 texture pages) and
44-word character table records.  Results are content-hashed and cached in build/cache/.
"""
import bisect, os, struct, hashlib
import numpy as np
from PIL import Image
from plz import build_entry, raw_subs, dec
from tex import _map, csm
import adpcm

# Native pop'n 14 portrait sheet sub[0] (144 bytes, verbatim from sheet 0xc9: 1 page, rect 0 = 0,0,248,320)
PORTRAIT_SUB0 = bytes.fromhex(
    '0000010001000000100000008000000000000000f80040010000000000000000'
    'ffff000000000000ffffffffffffffff00000000ffff00000000000000000000'
    '00000000000000000000000000000000feff000000000000ffffffffffffffff'
    '0000000000000000000000000000000000000000000000000000000000000000'
    '20000000500000000000000000000000'
)
# Native pop'n 14 stage BG sheet sub[0] (144 bytes, verbatim from sheet 560: 1 page, rect 0 = 0,0,512,276)
BG_SUB0 = bytes.fromhex(
    '0000010001000000100000008000000000000000000214010000000000000000'
    'ffff000000000000ffffffffffffffff00000000ffff00000000000000000000'
    '00000000000000000000000000000000feff000000000000ffffffffffffffff'
    '0000000000000000000000000000000000000000000000000000000000000000'
    '20000000500000000000000000000000'
)

PAGE_HDR = struct.pack('<HHIII', 512, 512, 0x00090009, 0x00000008, 0)
_SWIZ_512 = None
_CSM_INV = [0] * 256
for _i in range(256):
    _CSM_INV[csm(_i)] = _i


def _swizzle_512(lin_u8):
    """Fast numpy PSMT8 swizzle for a 512x512 uint8 array."""
    global _SWIZ_512
    if _SWIZ_512 is None:
        _SWIZ_512 = np.array(_map(512, 512), dtype=np.int32)
    out = np.empty(512 * 512, dtype=np.uint8)
    out[_SWIZ_512] = lin_u8.reshape(-1)
    return out.tobytes()


def rgba_to_page_bytes(im_512):
    """512x512 PIL RGBA Image -> pop'n 14 PSMT8 texture page subfile (263,184 bytes)."""
    im = im_512.convert('RGBA')
    assert im.size == (512, 512)
    arr = np.asarray(im)
    alpha = arr[..., 3]
    opaque_mask = alpha >= 0x40

    # Quantize opaque pixels to <= 255 colors (slot 0 reserved for transparent)
    pal_rgba = np.zeros((256, 4), dtype=np.uint8)
    idx_map = np.zeros((512, 512), dtype=np.uint8)
    if np.any(opaque_mask):
        rgb = arr[..., :3]
        # Replace transparent pixels with median opaque color so quantizer doesn't waste slots
        opq_rgb = rgb[opaque_mask]
        sample = opq_rgb[::max(1, len(opq_rgb) // 16384)]
        sw = Image.fromarray(sample.reshape(1, -1, 3), 'RGB')
        q = sw.quantize(255, method=Image.Quantize.MEDIANCUT)
        raw_p = q.getpalette()[:255 * 3]
        n_col = len(raw_p) // 3
        pal_rgb = np.array(raw_p, dtype=np.uint8).reshape(n_col, 3)
        pal_rgba[1:1 + n_col, :3] = pal_rgb
        pal_rgba[1:1 + n_col, 3] = 0x80

        # Map all pixels via PIL quantize (fast C implementation)
        pal_img = Image.new('P', (1, 1))
        flat = list(pal_rgb.reshape(-1)) + [0, 0, 0] * (256 - n_col)
        pal_img.putpalette(flat[:768])
        q_full = im.convert('RGB').quantize(palette=pal_img, dither=Image.Dither.NONE)
        q_idx = np.asarray(q_full, dtype=np.uint8)
        idx_map = np.where(opaque_mask, np.minimum(q_idx, n_col - 1) + 1, 0).astype(np.uint8)

    # Reorder palette into CSM1 layout
    pal_csm = pal_rgba[_CSM_INV].tobytes()
    return PAGE_HDR + pal_csm + _swizzle_512(idx_map)


def page_from_indices(idx_map, pal_rgba):
    """512x512 の番号と 256 色（RGBA、アルファは 0..0x80）-> テクスチャページ。"""
    return PAGE_HDR + pal_rgba[_CSM_INV].tobytes() + _swizzle_512(idx_map)


def build_portrait_entry(im_rgba, cache_key=None):
    """Any PIL RGBA portrait -> pop'n 14 248x320 portrait IMAGE.DAT entry (cached)."""
    if cache_key:
        h = hashlib.sha1(('cb_port_v2:' + cache_key).encode('utf-8')).hexdigest()
        p = os.path.join(adpcm.CACHE, h + '.img')
        if os.path.exists(p):
            return open(p, 'rb').read()
    im = im_rgba.convert('RGBA')
    # Fit inside 248x320 preserving aspect ratio, bottom-center aligned
    sc = min(248.0 / max(1, im.width), 320.0 / max(1, im.height))
    nw, nh = max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))
    if (nw, nh) != im.size:
        im = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    canvas.paste(im, ((248 - nw) // 2, 320 - nh))
    out = build_entry([PORTRAIT_SUB0, rgba_to_page_bytes(canvas)], fast=True)
    if cache_key:
        os.makedirs(adpcm.CACHE, exist_ok=True)
        open(p, 'wb').write(out)
    return out


def build_bg_entry(panels_4, cache_key=None):
    """4 stage BG PIL Images [NORMAL, MISS, FEVER1, FEVER2] -> pop'n 14 512x276 BG IMAGE.DAT entry (cached)."""
    if cache_key:
        h = hashlib.sha1(('cb_bg_v2:' + cache_key).encode('utf-8')).hexdigest()
        p = os.path.join(adpcm.CACHE, h + '.img')
        if os.path.exists(p):
            return open(p, 'rb').read()
    canvas = Image.new('RGBA', (512, 512), (0, 0, 0, 255))
    for k in range(4):
        im = panels_4[min(k, len(panels_4) - 1)].convert('RGB')
        if im.size != (128, 256):
            im = im.resize((128, 256), Image.LANCZOS)
        canvas.paste(im, (k * 128, 0))
    out = build_entry([BG_SUB0, rgba_to_page_bytes(canvas)], fast=True)
    if cache_key:
        os.makedirs(adpcm.CACHE, exist_ok=True)
        open(p, 'wb').write(out)
    return out


def _pack_shelves(sizes, max_pages=2):
    """Simple shelf packer into 512x512 pages. Returns (rects, n_pages) or None if doesn't fit."""
    pages = []
    cur_y, cur_x, row_h = 0, 0, 0
    rects = []
    pidx = 0
    for w, h in sizes:
        if w > 512 or h > 512:
            return None
        if cur_x + w > 512:
            cur_y += row_h
            cur_x = 0
            row_h = 0
        if cur_y + h > 512:
            pidx += 1
            if pidx >= max_pages:
                return None
            cur_y = cur_x = row_h = 0
        rects.append((pidx, cur_x, cur_y, w, h))
        cur_x += w
        if h > row_h:
            row_h = h
    return rects, pidx + 1


def _eval_track_xy(buf, word_idx, expected_tag, t, default_xy, off_limit):
    """Evaluate an AES 2D keyframe track at (word_idx + 2) * 2: (tag, count, [t0, x0, y0, ...])."""
    o = (word_idx + 2) * 2
    if o < 0 or o + 4 > off_limit:
        return default_xy
    tag, n = struct.unpack_from('<2h', buf, o)
    if tag != expected_tag or n <= 0 or o + 4 + n * 6 > off_limit:
        return default_xy
    keys = [struct.unpack_from('<3h', buf, o + 4 + i * 6) for i in range(n)]
    if t <= keys[0][0] or n == 1:
        return float(keys[0][1]), float(keys[0][2])
    if t >= keys[-1][0]:
        return float(keys[-1][1]), float(keys[-1][2])
    for i in range(n - 1):
        t0, x0, y0 = keys[i]
        t1, x1, y1 = keys[i + 1]
        if t0 <= t <= t1:
            if t1 == t0:
                return float(x0), float(y0)
            f = (t - t0) / float(t1 - t0)
            return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
    return float(keys[-1][1]), float(keys[-1][2])


_AES_KEY_WORDS = {1: 3, 2: 3, 4: 3, 3: 2, 5: 2, 6: 2, 7: 2}      # 種別ごとのキー 1 個の語数（1 アンカー, 2 拡大, 4 位置: t, x, y / 3 回転, 5 不透明度: t, v）


def aes_layer(buf, lo):
    """層の記録（可変長: 14 語 + キー列の数 rec[13] だけの参照）。"""
    n = struct.unpack_from('<H', buf, lo + 26)[0]
    n = n if n <= 8 and lo + 28 + 2 * n <= len(buf) else 0
    return struct.unpack_from('<14H', buf, lo) + struct.unpack_from('<%dH' % n, buf, lo + 28)


def _aes_tracks(buf, rec, off_limit):
    """層のキーフレーム列 -> {種別: 語の位置}。参照は rec[14] から rec[13] 本（aes_layer。以前は 3 本だけ読んで残りを
    「隣の列」と推測していたため、別の層の加算や不透明度の列を拾うことがあった: REPORT 4.47）。"""
    out = {}
    lim = off_limit // 2 - 2
    for q in rec[14:]:
        if 0 <= q < lim:
            tag, n = struct.unpack_from('<2h', buf, (q + 2) * 2)
            if tag in _AES_KEY_WORDS and 0 < n < 1000:
                out.setdefault(tag, q)
    return out


def _eval_track_1d(buf, word_idx, expected_tag, t, default, off_limit):
    """1 次元のキーフレーム列（t, v）を時刻 t で補間する。"""
    if word_idx is None:
        return default
    o = (word_idx + 2) * 2
    if o < 0 or o + 4 > off_limit:
        return default
    tag, n = struct.unpack_from('<2h', buf, o)
    if tag != expected_tag or n <= 0 or o + 4 + n * 4 > off_limit:
        return default
    keys = [struct.unpack_from('<2h', buf, o + 4 + i * 4) for i in range(n)]
    if t <= keys[0][0] or n == 1:
        return float(keys[0][1])
    if t >= keys[-1][0]:
        return float(keys[-1][1])
    for i in range(n - 1):
        (t0, v0), (t1, v1) = keys[i], keys[i + 1]
        if t0 <= t <= t1:
            return float(v0) if t1 == t0 else v0 + (v1 - v0) * (t - t0) / float(t1 - t0)
    return float(keys[-1][1])


# PSP（PMP / PMP2）のキャラは pop'n 14 と同じ座標（枠 128×256、足元 y = 246）。等倍で置く。
# 足元の位置（アクションの位置 y）
PSP_FOOT_Y = 246
PSP_WIN_W, PSP_WIN_H = 128, 256


def crop_psp_frames(frames):
    """PMP / PMP2 のフレームから、プレイ画面の枠（128×256）の外を切り落とす。1 ページに必ず 8 枚入り、最大 45 枚が
    6 ページに等倍で収まる（以前は 3 ページに収めるため 0.5〜0.85 倍に縮み、小さく浮いて見えた: REPORT 4.43）。"""
    out = []
    for im, ax, ay in frames:
        x0, x1 = max(0, ax - PSP_WIN_W // 2), min(im.width, ax + PSP_WIN_W // 2)
        y0, y1 = max(0, ay - PSP_FOOT_Y), min(im.height, ay - PSP_FOOT_Y + PSP_WIN_H)
        if x1 - x0 < 2 or y1 - y0 < 2:                     # 枠の外だけの絵
            out.append((Image.new('RGBA', (2, 2)), 1, 1))
            continue
        out.append((im.crop((x0, y0, x1, y1)), ax - x0, ay - y0))
    return out


def _additive_rgba(im, amount):
    """加算合成の近似: 不透明度 = 明るさ（RGB の最大）× 元の不透明度 × amount、色は明るさで割って元の明るさへ。
    黒は透明になり、明るい所ほど不透明になる（背景が暗いほど本物の加算に近い）。"""
    import numpy as np
    a = np.asarray(im.convert('RGBA')).astype(np.float32)
    m = a[..., :3].max(axis=2)
    out = np.empty_like(a)
    out[..., :3] = a[..., :3] * (255.0 / np.maximum(m, 1.0))[..., None]
    out[..., 3] = m * (a[..., 3] / 255.0) * amount
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGBA')


def _aff_mul(m, n):
    """2 次元アフィン変換の合成 m∘n（(a, b, c, d, e, f): x' = a x + b y + c, y' = d x + e y + f）。"""
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return (a * g + b * j, a * h + b * k, a * i + b * l + c, d * g + e * j, d * h + e * k, d * i + e * l + f)


def _draw_aes_layers(cv, aes_buf, off_limit, layers, get_im, t, mat, actions, depth, cx_off, alpha0=1.0):
    """AES の層を時刻 t でキャンバスへ描く（後ろの層から）。mat は入れ子の親までの変換（座標 → 画面）。
    - 層の種別 rec[1] == 3 は画像ではなく「アクション rec[5] を入れ子で再生」（PMP2 の A.I.ダークネスの ALT 等。
      以前は rec[5] を画像番号として描き、体のない絵になっていた）。親の層の開始からの経過時間で描く（長さで繰り返す）。
    - 変換は 位置 · 回転 · 拡大 · −アンカー。入れ子の層の拡大・回転・不透明度も中身に掛かる（以前は位置だけで、
      サトウさんの踊りの 30% の小さな自転車が等倍で二重に描かれていた）。
    - キーフレームは種別で引く（`_aes_tracks`）: 1 アンカー, 2 拡大, 3 回転（度）, 4 位置, 5 不透明度（0〜100）,
      6 加算合成の強さ（0〜100）, 7 減算合成の強さ（0〜100）。"""
    import math
    CANV_W, CANV_H = cv.size
    drawn = False
    for rec in reversed(layers):
        gidx, t0, t1, rw, rh = rec[5], rec[11], rec[12], rec[2], rec[3]
        if not (t0 <= t < t1):
            continue
        tr = _aes_tracks(aes_buf, rec, off_limit)
        alpha = alpha0 * _eval_track_1d(aes_buf, tr.get(5), 5, t, 100.0, off_limit) / 100.0
        if alpha <= 0.02:
            continue
        if rec[1] not in (1, 3):                           # 画像・入れ子以外（文字・音など）
            continue
        nested = rec[1] == 3 and actions is not None
        im = None
        if nested:
            if depth >= 4 or not (0 <= gidx < len(actions)) or not actions[gidx]:
                continue
            tw, th = rw, rh
        else:
            im = get_im(gidx)
            if im is None:
                continue
            tw = rw if rw > 0 else max(2, int(round(im.width * 4.0 / 3.0)))
            th = rh if rh > 0 else max(2, int(round(im.height * 4.0 / 3.0)))
        px, py = _eval_track_xy(aes_buf, tr.get(4, -9), 4, t, (64.0, 160.0), off_limit)
        ax, ay = _eval_track_xy(aes_buf, tr.get(1, -9), 1, t, (rw * 0.5, rh * 0.5), off_limit)
        sx, sy = _eval_track_xy(aes_buf, tr.get(2, -9), 2, t, (100.0, 100.0), off_limit)
        rot = math.radians(_eval_track_1d(aes_buf, tr.get(3), 3, t, 0.0, off_limit))
        if abs(sx) < 1.0 or abs(sy) < 1.0:
            continue
        sx, sy = max(-30.0, min(30.0, sx / 100.0)), max(-30.0, min(30.0, sy / 100.0))
        co, si = math.cos(rot), math.sin(rot)              # 画面は y 下向き: 正の角度 = 時計回り
        loc = _aff_mul((co, -si, px, si, co, py), (sx, 0.0, -ax * sx, 0.0, sy, -ay * sy))
        m = _aff_mul(mat, loc)
        if nested:
            sub = actions[gidx]
            # rec[7] = 中身の開始位置、rec[10] = 時間の伸縮（%）: 長さ × 伸縮 − 開始位置 = 層の長さ（PMP1 で確認）
            # （中身が終わった後は何も描かない。純正 0x1391e0 と同じ）
            lt = (t - t0 + rec[7]) * 100.0 / (rec[10] or 100)
            if _draw_aes_layers(cv, aes_buf, off_limit, sub, get_im, lt, m, actions, depth + 1, cx_off, alpha):
                drawn = True
            continue
        lx, ly = math.hypot(m[0], m[3]), math.hypot(m[1], m[4])     # 画面上での 1 座標の長さ
        if tw * lx < 1.0 or th * ly < 1.0:
            continue
        # 画像を画面上の大きさに縮小・拡大してから、残り（回転・反転・平行移動）を掛ける
        sw = max(2, min(CANV_W * 8, int(round(tw * lx)))); sh = max(2, min(CANV_H * 8, int(round(th * ly))))
        spr = im if im.size == (sw, sh) else im.resize((sw, sh), Image.LANCZOS)
        add = _eval_track_1d(aes_buf, tr.get(6), 6, t, -1.0, off_limit) if 6 in tr else -1.0
        if add >= 0:
            # 種別 6 = 加算合成の強さ（0〜100）。ノクスの FEVER の星空・カロリーヌ＆ヤンゲルスの半透明の体など。
            # 画像は普通の重ね合わせしかできないので、明るさを不透明度に置き換えて近づける（黒は透明）
            if add * alpha <= 2:
                continue
            spr = _additive_rgba(spr, alpha * add / 100.0)
        elif 7 in tr:                                      # 減算合成: 明るい所ほど暗くする（黒で近づける）
            sub = _eval_track_1d(aes_buf, tr[7], 7, t, 100.0, off_limit)
            spr = _additive_rgba(spr, alpha * sub / 100.0)
            spr = Image.merge('RGBA', [Image.new('L', spr.size, 0)] * 3 + [spr.getchannel('A')])
        elif alpha < 0.999:
            spr = spr.copy()
            spr.putalpha(spr.getchannel('A').point(lambda v: int(v * alpha)))
        kx, ky = tw / float(sw), th / float(sh)
        a, b, c, d, e, f = m[0] * kx, m[1] * ky, m[2] + cx_off, m[3] * kx, m[4] * ky, m[5]   # spr の画素 → 画面
        if abs(b) < 1e-3 and abs(d) < 1e-3:                # 回転なし
            if a < 0:
                spr = spr.transpose(Image.FLIP_LEFT_RIGHT); c -= sw
            if e < 0:
                spr = spr.transpose(Image.FLIP_TOP_BOTTOM); f -= sh
            dx, dy = int(round(c)), int(round(f))
            sx0, sy0, dx0, dy0 = max(0, -dx), max(0, -dy), max(0, dx), max(0, dy)
            cw, ch = min(sw - sx0, CANV_W - dx0), min(sh - sy0, CANV_H - dy0)
            if cw <= 0 or ch <= 0:
                continue
            cv.alpha_composite(spr.crop((sx0, sy0, sx0 + cw, sy0 + ch)), (dx0, dy0))
        else:
            det = a * e - b * d
            if abs(det) < 1e-4:
                continue
            ia, ib, id_, ie = e / det, -b / det, -d / det, a / det
            # 透明の縁 1 px を足してから変換（縁の切れ目を防ぐ）。出力画素 → 元画素
            pad = Image.new('RGBA', (sw + 2, sh + 2), (0, 0, 0, 0)); pad.paste(spr, (1, 1))
            ic = -(ia * c + ib * f) + 1.0; if_ = -(id_ * c + ie * f) + 1.0
            # 透明画素の色がにじまないよう、乗算済みアルファで変換する
            pre = pad.convert('RGBa').transform((CANV_W, CANV_H), Image.AFFINE, (ia, ib, ic, id_, ie, if_),
                                                resample=Image.BILINEAR)
            out = pre.convert('RGBA')
            if not out.getbbox():
                continue
            cv.alpha_composite(out)
        drawn = True
    return drawn


def _nested_times(layers, actions, base, lo, hi, depth):
    """入れ子の中の層が切り替わる時刻（外側の時刻に直したもの、lo 以上 hi 未満）。"""
    out = set()
    for rec in layers:
        t0, t1 = max(lo, base + rec[11]), min(hi, base + rec[12])
        if t0 >= t1:
            continue
        out.add(t0)
        if rec[1] == 3 and actions is not None and depth < 3 and 0 <= rec[5] < len(actions) and actions[rec[5]]:
            sub = actions[rec[5]]
            length = max(1, max(r[12] for r in sub))
            sc = (rec[10] or 100) / 100.0                  # 時間の伸縮。中身の時刻 s は外側の b + s × sc
            inner = _nested_times(sub, actions, 0, 0, length, depth + 1)
            b = base + rec[11] - rec[7]
            while b < t1 and len(out) < 400:               # 長さで繰り返す
                out |= {u for u in (int(round(b + s * sc)) for s in inner) if t0 <= u < t1}
                b += max(1.0, length * sc)
    return out


def compose_aes_action(aes_buf, off_limit, layers, get_im, max_frames=6, actions=None):
    """Render an AES/AEL multi-layer animation action (PMP1/PMP2) into composited PS2-scale frames.

    Returns list of (PIL_RGBA_trimmed, anchor_x, anchor_y, dur_frames).
    Uses exact AES keyframe tracks:
      - rec[16]+2: tag=4 POSITION (t, x, y)
      - rec[14]+2: tag=1 ANCHOR   (t, ax, ay)
      - rec[15]+2: tag=2 SCALE    (t, sx, sy)  (100 = 1.0, negative = flip)
      - rec[2], rec[3]: PS2-resolution layer size (w, h)
    """
    if not layers:
        return []
    times = sorted({rec[11] for rec in layers if rec[12] > rec[11]})
    if not times:
        return []
    max_t = max(rec[12] for rec in layers)
    # コマを取る時刻: 層の切り替わり（入れ子の中も）。足りなければ等間隔の時刻も足す（入れ子 1 枚やキーフレームだけで
    # 動くアクションは、外側の層の開始だけでは 1 コマしか取れず止まって見えた）
    cand = set(times) | _nested_times(layers, actions, 0, 0, max_t, 0)
    if len(cand) < max_frames:
        cand |= {int(max_t * k / max_frames) for k in range(max_frames)}
    cand = sorted(t for t in cand if 0 <= t < max_t) or times
    if len(cand) > max_frames:
        span = (max_t - cand[0]) / float(max_frames)
        times = sorted({cand[max(0, bisect.bisect_right(cand, cand[0] + span * k) - 1)] for k in range(max_frames)})
    else:
        times = cand

    CANV_W, CANV_H = 192, 272
    CX_OFF = 32   # PS2 x=64 maps to canvas x=96
    BASE_Y = 246  # PS2 char play-box baseline y

    out_frames = []
    for ti, t in enumerate(times):
        t_next = times[ti + 1] if ti + 1 < len(times) else max_t
        dur = max(3, min(24, t_next - t))
        cv = Image.new('RGBA', (CANV_W, CANV_H), (0, 0, 0, 0))
        drawn = _draw_aes_layers(cv, aes_buf, off_limit, layers, get_im, t, (1.0, 0.0, 0.0, 0.0, 1.0, 0.0),
                                 actions, 0, CX_OFF)
        if not drawn:
            continue
        bb = cv.getbbox()
        if not bb:
            continue
        bw, bh = bb[2] - bb[0], bb[3] - bb[1]
        if bw < 40 and bh < 40:
            continue
        trimmed = cv.crop(bb)
        anc_x = max(0, min(bw, (CX_OFF + 64) - bb[0]))
        anc_y = max(1, BASE_Y - bb[1])
        if out_frames and out_frames[-1][1:3] == (anc_x, anc_y) and out_frames[-1][0].size == trimmed.size                 and out_frames[-1][0].tobytes() == trimmed.tobytes():
            out_frames[-1] = out_frames[-1][:3] + (min(48, out_frames[-1][3] + dur),)      # 同じ絵: 長さだけ延ばす
            continue
        out_frames.append((trimmed, anc_x, anc_y, dur))
    if all(f[0].width < 64 and f[0].height < 64 for f in out_frames):
        return []                                          # 小道具だけ（マジカル★4 の jam1 のボール等）: 別のアクションを使う
    return out_frames


def build_anim_entry(frames, actions, max_pages=2, cache_key=None):
    """Build pop'n 14 main character animation IMAGE.DAT entry.

    frames: list of (PIL RGBA Image, anchor_x, anchor_y)
    actions: list of 10 action sequences; each is [(frame_idx, dur_frames, pos_x, pos_y), ...]
             order: 0=WAIT, 1=GREAT, 2=FEVER, 3=GOOD, 4=BAD, 5=DANCE, 6=WIN, 7=LOSE, 8=WIN2, 9=LOSE2
    """
    if cache_key:
        h = hashlib.sha1(('cb_anim_v4:' + cache_key).encode('utf-8')).hexdigest()
        p = os.path.join(adpcm.CACHE, h + '.img')
        if os.path.exists(p):
            return open(p, 'rb').read()

    assert frames, 'at least 1 frame required'
    assert len(actions) == 10, '10 actions required'

    # Try packing at scale 1.0, then shrink slightly if needed to fit within max_pages
    scale = 1.0
    packed = None
    for sc in (1.0, 0.85, 0.72, 0.6, 0.5, 0.4):
        szs = [(max(2, int(round(im.width * sc))), max(2, int(round(im.height * sc)))) for im, _, _ in frames]
        res = _pack_shelves(szs, max_pages=max_pages)
        if res is not None:
            scale = sc
            packed = res
            break
    if scale < 1.0:
        print('  build_anim_entry: %d frames shrunk x%.2f to fit %d pages' % (len(frames), scale, max_pages), flush=True)
    assert packed is not None, f'Could not pack {len(frames)} frames into {max_pages} pages'
    rects_p, n_pages = packed

    canvases = [Image.new('RGBA', (512, 512), (0, 0, 0, 0)) for _ in range(n_pages)]
    scaled_anchors = []
    rects_sdef = []
    for (im, ax, ay), (pidx, x, y, w, h) in zip(frames, rects_p):
        im_s = im.convert('RGBA')
        if im_s.size != (w, h):
            im_s = im_s.resize((w, h), Image.LANCZOS)
        canvases[pidx].paste(im_s, (x, y))
        rects_sdef.append((x, pidx * 512 + y, w, h))
        scaled_anchors.append((max(0, int(round(ax * scale))), max(0, int(round(ay * scale)))))

    # Build SpriteDef sub[0]:
    #   0x00..0x0f: header (0, n_pages, 10, 0x10, pa)
    #   0x10..    : rects (8B * n_rects)
    #   kf_area   : 24B per action frame [(t0, px, py, 0), (t1, px, py, 0), (0xffff, 0, 0, 0)]
    #   start..pa : 48B anim records (16B aligned)
    #   pa..end-16: 10 x u32 action pointers
    #   end-16..  : (off_a, off_b, 0, 0)
    out = bytearray(16)
    for x, y, w, h in rects_sdef:
        out += struct.pack('<HHHH', x, y, w, h)

    # Pre-emit keyframes and remember offsets per action
    act_recs = []
    for seq in actions:
        if not seq:
            seq = [(0, 16, 64, 246)]
        t = 0
        recs = []
        for fidx, dur, px, py in seq:
            dur = max(1, int(dur))
            fidx = min(max(0, fidx), len(frames) - 1)
            kf_off = len(out)
            out += struct.pack('<HHHH', t, px & 0xffff, py & 0xffff, 0)
            out += struct.pack('<HHHH', t + dur, px & 0xffff, py & 0xffff, 0)
            out += struct.pack('<HHHH', 0xffff, 0, 0, 0)
            ax, ay = scaled_anchors[fidx]
            recs.append((fidx, t, t + dur, ax, ay, kf_off))
            t += dur
        act_recs.append((recs, t))

    # Align to 16 bytes before 48-byte animation records
    if len(out) % 16:
        out += bytes(16 - (len(out) % 16))
    start = len(out)
    ptrs = []
    for recs, total_t in act_recs:
        ptrs.append(len(out))
        for fidx, t0, t1, ax, ay, kf_off in recs:
            out += struct.pack('<QqIHHIHHIIII', 0, fidx, 0, t0, t1, 0, ax, ay, kf_off, 0, 0, 0)
        # End-of-animation sentinel record
        out += struct.pack('<QqIHHIHHIIII', 0xffff, -1, 0, 0, total_t, 0, 0, 0, 0, 0, 0, 0)

    # Pad pointer table to 12 entries (matching native pop'n 14 main sheets) and append the
    # native 48-byte empty overlay sentinel (0xfffe, -1, 0, ...) at off_a with off_b = 0.
    off_a = len(out)
    while len(ptrs) < 12:                              # 最後のアクションの長さは次のポインタの直前から読まれる（REPORT 4.59）
        ptrs.append(off_a)
    out += struct.pack('<QqIHHIHHIIII', 0xfffe, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)

    pa = len(out)
    struct.pack_into('<HHIII', out, 0, 0, n_pages, len(ptrs), 0x10, pa)
    out += struct.pack('<%dI' % len(ptrs), *ptrs)
    out += struct.pack('<IIII', off_a, 0, 0, 0)

    page_blobs = [rgba_to_page_bytes(c) for c in canvases]
    res = build_entry([bytes(out)] + page_blobs, fast=True)
    if cache_key:
        os.makedirs(adpcm.CACHE, exist_ok=True)
        open(p, 'wb').write(res)
    return res


def build_layered_anim_entry(sprites, kf_blob, kf_base, actions, max_pages=6, cache_key=None, flag_map=None):
    """レイヤー記録形式のアニメ（PS1 pop'n 6 の AE など）-> pop'n 14 キャラ本体シート。

    sprites: スプライト番号順の RGBA 画像（None = 空き）。番号は変えずに矩形表へ並べる。
    kf_blob / kf_base: 元のキーフレーム領域とその元オフセット（記録のキー参照を付け替える）。
    actions: [(記録の並び, 長さ)]。記録は (種別, スプライト, A, t0, t1, B, ax, ay, キー1, キー2, キー3, 0)。
    ポインタ表はアクションの並びのまま（種別 2 の入れ子参照がアクション番号のため）。"""
    if cache_key:
        h = hashlib.sha1(('cb_layer_v1:' + cache_key).encode('utf-8')).hexdigest()
        p = os.path.join(adpcm.CACHE, h + '.img')
        if os.path.exists(p):
            return open(p, 'rb').read()
    live = [(i, im.convert('RGBA')) for i, im in enumerate(sprites) if im is not None]
    packed = _pack_shelves([(im.width + 2, im.height + 2) for _, im in live], max_pages=max_pages)
    assert packed is not None, 'sprites do not fit %d pages' % max_pages
    rects_p, n_pages = packed
    canvases = [Image.new('RGBA', (512, 512), (0, 0, 0, 0)) for _ in range(n_pages)]
    rects = [(0, 0, 0, 0)] * len(sprites)
    for (i, im), (pg, x, y, _, _) in zip(live, rects_p):
        canvases[pg].paste(im, (x + 1, y + 1))
        rects[i] = (x + 1, pg * 512 + y + 1, im.width, im.height)
    out = bytearray(16)
    for r in rects:
        out += struct.pack('<HHHH', *r)
    out += bytes(-len(out) % 16)
    kf_at = len(out)
    out += kf_blob
    out += bytes(-len(out) % 16)
    reb = lambda k: k - kf_base + kf_at if k else 0
    ptrs = []
    for recs, total in actions:
        ptrs.append(len(out))
        for kind, spr, fa, t0, t1, fb, ax, ay, k1, k2, k3, _ in recs:
            fa = flag_map(fa) if flag_map else fa
            out += struct.pack('<QqIHHIHHIIII', kind, spr, fa, t0, t1, fb, ax, ay, reb(k1), reb(k2), reb(k3), 0)
        out += struct.pack('<QqIHHIHHIIII', 0xffff, -1, 0, 0, total, 0, 0, 0, 0, 0, 0, 0)
    off_a = len(out)
    out += struct.pack('<QqIHHIHHIIII', 0xfffe, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    pa = len(out)
    struct.pack_into('<HHIII', out, 0, 0, n_pages, len(ptrs), 0x10, pa)
    out += struct.pack('<%dI' % len(ptrs), *ptrs)
    out += struct.pack('<IIII', off_a, 0, 0, 0)
    res = build_entry([bytes(out)] + [rgba_to_page_bytes(c) for c in canvases], fast=True)
    if cache_key:
        os.makedirs(adpcm.CACHE, exist_ok=True)
        open(p, 'wb').write(res)
    return res


def render_nameplate(name_str, size=(120, 34)):
    """Render a pop'n-style character nameplate (white bold text + colorful outline + black border) as RGBA."""
    from PIL import ImageDraw, ImageFont
    w, h = size
    W, H = w * 2, h * 2
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    text = (name_str or '').strip()
    if not text:
        return im.resize((w, h), Image.LANCZOS)
    # Pick a Japanese-capable bold font on Windows/Linux
    font_paths = (
        'C:/Windows/Fonts/meiryob.ttc',
        'C:/Windows/Fonts/YuGothB.ttc',
        'C:/Windows/Fonts/msgothic.ttc',
        'C:/Windows/Fonts/arialbd.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    )
    def get_font(sz):
        for fp in font_paths:
            if os.path.exists(fp):
                try:
                    return ImageFont.truetype(fp, sz)
                except Exception:
                    pass
        return ImageFont.load_default()

    fsz = 44
    f = get_font(fsz)
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    while (tw > W - 24 or th > H - 16) and fsz > 16:
        fsz -= 2
        f = get_font(fsz)
        bb = d.textbbox((0, 0), text, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (W - tw) // 2 - bb[0]
    ty = (H - th) // 2 - bb[1]
    # Double outline: outer black + inner cyan-blue + bright white fill (legible on every play BG)
    d.text((tx, ty), text, font=f, fill=(255, 255, 255, 255), stroke_width=10, stroke_fill=(18, 18, 28, 255))
    d.text((tx, ty), text, font=f, fill=(255, 255, 255, 255), stroke_width=5, stroke_fill=(35, 130, 235, 255))
    d.text((tx, ty), text, font=f, fill=(255, 255, 255, 255))
    return im.resize((w, h), Image.LANCZOS)


def plate_text_only(im):
    """不透明な地（PS1 のネームプレートは黒い四角の上に文字）を透過して文字だけにする。
    四隅が同じ色で不透明なときだけ、その色の画素を透明にし、文字の周りに地の色で 1px の縁を残す
    （pop'n 14 純正のネームプレートと同じく文字だけ。縁で派手な背景の上でも読める）。
    すでに透過している画像（PS2 / PSP の公式画像など）はそのまま。"""
    import numpy as np
    bb0 = im.getbbox()                                # 地の四角の外側は元から透明なことがある
    if not bb0:
        return im
    im = im.crop(bb0)
    a = np.array(im.convert('RGBA'))
    h, w = a.shape[:2]
    if h < 3 or w < 3:
        return im
    corners = [a[0, 0], a[0, w - 1], a[h - 1, 0], a[h - 1, w - 1]]
    if any(c[3] < 255 for c in corners) or any((c[:3] != corners[0][:3]).any() for c in corners):
        return im
    bg = corners[0][:3].astype(int)
    text = (np.abs(a[..., :3].astype(int) - bg).sum(-1) > 24) & (a[..., 3] > 0)
    if not text.any() or text.mean() > 0.9:
        return im
    edge = np.zeros_like(text)                        # 文字の 1px 外周（8 近傍）
    p = np.pad(text, 1)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            edge |= p[dy:dy + h, dx:dx + w]
    out = a.copy()
    out[..., 3] = np.where(text | edge, 255, 0)
    out[edge & ~text, :3] = bg
    bb = Image.fromarray(out, 'RGBA').getbbox()
    return Image.fromarray(out, 'RGBA').crop(bb) if bb else im


def nameplate_cell(name_str, official_im=None, size=(104, 40)):
    """104x40 nameplate sprite: the official image (centred, shrunk if larger) or a rendered fallback."""
    if official_im is None:
        return render_nameplate(name_str, size)
    cw, ch = size
    im = plate_text_only(official_im.convert('RGBA'))
    if im.width > cw or im.height > ch:
        sc = min(cw / im.width, ch / im.height)
        im = im.resize((max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))), Image.LANCZOS)
    cell = Image.new('RGBA', size, (0, 0, 0, 0))
    cell.alpha_composite(im, ((cw - im.width) // 2, (ch - im.height) // 2))
    return cell


def _fit_old_box(sdef):
    """枠いっぱいの絵（128×234 = 7〜9 の枠の高さ）を 14 の枠（高さ 256）に合わせる。拡大率の記録がなく、位置が動かない記録だけ。
    下端はそのまま（枠の下端）で、縦だけ 110% にする（ミラクル★４の勝ち・負け、ポエット 4 の FEVER 勝ち。REPORT 4.59）。"""
    _, _, n_ptr, _, pa = struct.unpack_from('<HHIII', sdef, 0)
    tail = bytes(sdef[-16:])
    body, n = bytearray(sdef), 0                           # ポインタ表の最後は末尾 16 バイトに掛かることがあるので残す
    body += bytes(-len(body) % 8)
    new = bytearray()
    for p in sorted(set(struct.unpack_from('<%dI' % n_ptr, sdef, pa))):
        while p + 48 <= len(body):
            kind, spr = struct.unpack_from('<Qq', body, p)
            if kind >= 0xfffe:
                break
            ax, ay, k1, k2 = struct.unpack_from('<hhII', body, p + 0x1c)
            if kind == 0 and k1 and not k2 and struct.unpack_from('<2H', body, 0x10 + 8 * spr + 4) == (128, 234):
                ks, o = [], k1
                while struct.unpack_from('<h', body, o)[0] != -1:
                    ks.append(struct.unpack_from('<3h', body, o + 2)[:2]); o += 8
                if len(set(ks)) == 1 and ks[0][1] - ay + 234 >= 254:
                    y = 256 - int(round((234 - ay) * 1.1))
                    for at, v in ((p + 0x20, (ks[0][0], y)), (p + 0x24, (100, 110))):
                        struct.pack_into('<I', body, at, len(body) + len(new))
                        new += struct.pack('<4h', 0, v[0], v[1], 0) + struct.pack('<4h', -1, 0, 0, 0)
                    n += 1
            p += 48
    return (body + new + tail, n) if n else (sdef, 0)


def attach_sprites(entry, images, old_box=False):
    """Add RGBA images to a character sheet on one new 512x512 texture page.
    Returns (new entry bytes, sprite numbers, 1:1 with `images`).

    The play screen only loads a character's main sheet, so every sprite its record refers to
    (nameplate, face icons) has to live there.  Sprite i is read from sub[0] offset 0x10 + 8*i, so the
    new rects are appended at the end (no existing offset moves) and the old last 16 bytes repeated.

    A few native sheets carry one page more than their header counts (pop'n 13 / 12 / 8: one each), so
    the new page goes after the last subfile and the header is set to the resulting page total."""
    packed_subs = raw_subs(entry)
    sdef = bytearray(dec(packed_subs[0], 4)[0])
    if old_box:
        sdef, _ = _fit_old_box(sdef)
    n_pages = len(packed_subs) - 1
    assert struct.unpack_from('<H', sdef, 2)[0] <= n_pages, 'sheet header counts missing pages'
    packed = _pack_shelves([(im.width + 2, im.height + 2) for im in images], max_pages=1)
    assert packed is not None, 'extra character sprites do not fit one page'
    canvas = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    tail = bytes(sdef[-16:])
    sdef += bytes(-(len(sdef) - 0x10) % 8)
    first = (len(sdef) - 0x10) // 8
    for im, (_, x, y, _, _) in zip(images, packed[0]):
        canvas.paste(im.convert('RGBA'), (x + 1, y + 1))
        sdef += struct.pack('<HHHH', x + 1, n_pages * 512 + y + 1, im.width, im.height)
    sdef += tail
    struct.pack_into('<H', sdef, 2, n_pages + 1)
    n = len(packed_subs)
    out = build_entry([bytes(sdef)] + [None] * (n - 1) + [rgba_to_page_bytes(canvas)],
                      keep=[None] + packed_subs[1:] + [None], fast=True)
    return out, list(range(first, first + len(images)))


def build_char_record(name_ptr, ver_bits, icon_idx, portrait_sheet, main_sheet, size_wh=(0x60, 0x80)):
    """Build 44-word (0xb0 byte) pop'n 14 character record."""
    w = [0] * 44
    w[0] = name_ptr
    w[1] = ver_bits
    w[2], w[3] = 0, 0   # nameplate: proto_stage3 attaches it to the main sheet (attach_sprites)
    w[4], w[5] = icon_idx, 4 << 16
    w[6], w[7] = 1, main_sheet << 16
    w[8], w[9] = 2, main_sheet << 16
    w[11] = portrait_sheet << 16
    w[12] = (size_wh[0] << 16) | (size_wh[1] & 0xffff)
    w[13] = main_sheet
    for j in range(10):
        w[14 + 2 * j] = j
        w[15 + 2 * j] = main_sheet << 16
    w[34], w[35], w[36] = 0, 0, 0                          # 勝ち・FEVER 勝ち・負けの後に繰り返す先頭フレーム
    return struct.pack('<44I', *w)
