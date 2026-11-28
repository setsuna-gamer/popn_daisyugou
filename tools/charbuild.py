"""Generic pop'n music 14 character sheet, portrait, and record builder.

Converts arbitrary RGBA animation frames + portrait + icon (from PSP PMP/PMP2, PS1 pop'n 2-6, etc.)
into native pop'n 14 IMAGE.DAT entries (PLZ-compressed SpriteDef + 512x512 PSMT8 texture pages) and
44-word character table records.  Results are content-hashed and cached in build/cache/.
"""
import os, struct, hashlib
import numpy as np
from PIL import Image
from plz import build_entry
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


def compose_aes_action(aes_buf, off_limit, layers, get_im, max_frames=6):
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
    if len(times) > max_frames:
        step = len(times) / float(max_frames)
        times = [times[min(len(times) - 1, int(i * step))] for i in range(max_frames)]

    CANV_W, CANV_H = 192, 272
    CX_OFF = 32   # PS2 x=64 maps to canvas x=96
    BASE_Y = 246  # PS2 char play-box baseline y

    out_frames = []
    for ti, t in enumerate(times):
        t_next = times[ti + 1] if ti + 1 < len(times) else max_t
        dur = max(3, min(24, t_next - t))
        cv = Image.new('RGBA', (CANV_W, CANV_H), (0, 0, 0, 0))
        drawn = False
        # Draw back-to-front (reversed layer list)
        for rec in reversed(layers):
            gidx, t0, t1, rw, rh = rec[5], rec[11], rec[12], rec[2], rec[3]
            if not (t0 <= t < t1):
                continue
            im = get_im(gidx)
            if im is None:
                continue
            tw = rw if rw > 0 else max(2, int(round(im.width * 4.0 / 3.0)))
            th = rh if rh > 0 else max(2, int(round(im.height * 4.0 / 3.0)))
            px, py = _eval_track_xy(aes_buf, rec[16], 4, t, (64.0, 160.0), off_limit)
            ax, ay = _eval_track_xy(aes_buf, rec[14], 1, t, (tw * 0.5, th * 0.5), off_limit)
            sx, sy = _eval_track_xy(aes_buf, rec[15], 2, t, (100.0, 100.0), off_limit)
            if abs(sx) < 1.0 or abs(sy) < 1.0:
                continue
            flip_x = sx < 0
            flip_y = sy < 0
            sx_s = min(3.0, abs(sx) / 100.0)
            sy_s = min(3.0, abs(sy) / 100.0)

            sw = max(2, min(CANV_W, int(round(tw * sx_s))))
            sh = max(2, min(CANV_H, int(round(th * sy_s))))
            spr = im.resize((sw, sh), Image.LANCZOS) if im.size != (sw, sh) else im
            if flip_x:
                spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
                ax = tw - ax
            if flip_y:
                spr = spr.transpose(Image.FLIP_TOP_BOTTOM)
                ay = th - ay
            dx = int(round(px - ax * sx_s)) + CX_OFF
            dy = int(round(py - ay * sy_s))
            sx0 = max(0, -dx); sy0 = max(0, -dy)
            dx0 = max(0, dx);  dy0 = max(0, dy)
            cw = min(sw - sx0, CANV_W - dx0)
            ch = min(sh - sy0, CANV_H - dy0)
            if cw > 0 and ch > 0:
                patch = spr.crop((sx0, sy0, sx0 + cw, sy0 + ch))
                cv.alpha_composite(patch, (dx0, dy0))
                drawn = True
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
        out_frames.append((trimmed, anc_x, anc_y, dur))
    return out_frames


def build_anim_entry(frames, actions, max_pages=2, cache_key=None):
    """Build pop'n 14 main character animation IMAGE.DAT entry.

    frames: list of (PIL RGBA Image, anchor_x, anchor_y)
    actions: list of 10 action sequences; each is [(frame_idx, dur_frames, pos_x, pos_y), ...]
             order: 0=WAIT, 1=GREAT, 2=FEVER, 3=GOOD, 4=BAD, 5=DANCE, 6=WIN, 7=LOSE, 8=WIN2, 9=LOSE2
    """
    if cache_key:
        h = hashlib.sha1(('cb_anim_v3:' + cache_key).encode('utf-8')).hexdigest()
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
    while len(ptrs) < 12:
        ptrs.append(ptrs[0])
    off_a = len(out)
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


def build_nameplate_sheets(items, cell_wh=(104, 40)):
    """Pack a list of (name_str, optional_official_PIL_im) into 512x512 pop'n 14 IMAGE.DAT sheets.
    Uses official nameplate images verbatim when provided; falls back to render_nameplate(name_str).
    Returns (list_of_entry_bytes, list_of_(sheet_local_idx, sprite_idx)) — 1:1 with `items`."""
    cw, ch = cell_wh
    cols, rows = 512 // (cw + 2), 512 // (ch + 2)
    per_sheet = cols * rows  # 4 * 12 = 48 nameplates per 512x512 sheet
    entries = []
    mapping = []
    for base in range(0, len(items), per_sheet):
        chunk = items[base:base + per_sheet]
        h = hashlib.sha1(b'cb_np_v3:')
        for nm, im in chunk:
            h.update((nm or '').encode('utf-8') + b'\0')
            if im is not None:
                h.update(im.tobytes())
        cpath = os.path.join(adpcm.CACHE, h.hexdigest() + '.img')
        sidx = len(entries)
        for j in range(len(chunk)):
            mapping.append((sidx, j))
        if os.path.exists(cpath):
            entries.append(open(cpath, 'rb').read())
            continue
        canvas = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
        rects = []
        for j, (nm, official_im) in enumerate(chunk):
            rx = (j % cols) * (cw + 2) + 1
            ry = (j // cols) * (ch + 2) + 1
            if official_im is not None:
                im = official_im.convert('RGBA')
                if im.width > cw or im.height > ch:
                    sc = min(cw / im.width, ch / im.height)
                    im = im.resize((max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))), Image.LANCZOS)
                canvas.alpha_composite(im, (rx + (cw - im.width) // 2, ry + (ch - im.height) // 2))
            else:
                np_im = render_nameplate(nm, (cw, ch))
                canvas.alpha_composite(np_im, (rx, ry))
            rects.append((rx, ry, cw, ch))
        # Minimal static SpriteDef sub[0]: header(16B) + rects(8B * n)
        sub0 = bytearray(struct.pack('<HHIII', 0, 1, 0, 0x10, 0x10 + 8 * len(rects)))
        for rx, ry, rw, rh in rects:
            sub0 += struct.pack('<HHHH', rx, ry, rw, rh)
        blob = build_entry([bytes(sub0), rgba_to_page_bytes(canvas)], fast=True)
        os.makedirs(adpcm.CACHE, exist_ok=True)
        open(cpath, 'wb').write(blob)
        entries.append(blob)
    return entries, mapping


def build_char_record(name_ptr, ver_bits, icon_idx, portrait_sheet, main_sheet, size_wh=(0x60, 0x80)):
    """Build 44-word (0xb0 byte) pop'n 14 character record."""
    w = [0] * 44
    w[0] = name_ptr
    w[1] = ver_bits
    w[2], w[3] = 0, 0   # nameplate filled by proto_stage3.build_nameplate_sheets (avoids double-body bug)
    w[4], w[5] = icon_idx, 4 << 16
    w[6], w[7] = 1, main_sheet << 16
    w[8], w[9] = 2, main_sheet << 16
    w[11] = portrait_sheet << 16
    w[12] = (size_wh[0] << 16) | (size_wh[1] & 0xffff)
    w[13] = main_sheet
    for j in range(10):
        w[14 + 2 * j] = j
        w[15 + 2 * j] = main_sheet << 16
    w[34], w[35], w[36] = 0x20, 0x20, 0x20
    return struct.pack('<44I', *w)
