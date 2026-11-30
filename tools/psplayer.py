"""PSP（PMP1 の Shade / PMP2 の AES）のキャラアニメを、pop'n 14 の本体シート（純正と同じ層の形式）へ移す。

純正の記録（48 バイト、描画 0x1391e0）との対応は、同じ絵の pop'n 14 ビックバイパー（キャラ 96）と PMP1 #253 の
記録を並べて確認した（REPORT 4.47）:
  +0x00 種別（0 = 画像、2 = 入れ子）, +0x08 スプライト / アクション番号, +0x10 フラグ（4 = 加算、8 = 減算）,
  +0x12 時間の伸縮 %（0 = 等倍）, +0x14 / +0x16 開始・終了, +0x18 中身の開始位置, +0x1c / +0x1e アンカー,
  +0x20 位置 (t, x, y, 0), +0x24 拡大 % (t, x, y, 0), +0x28 不透明度 (s16 t, s8 a, s8 b)（通常は b = 100 - a、
  加算は b = 100）, +0x2c 回転 (t, 0, 0, 度)。キーの終わりは t = -1。
PSP の層（17 語）: [1] 種別（1 画像・3 入れ子）, [2][3] 大きさ, [5] 番号, [7] 中身の開始位置, [10] 時間の伸縮 %,
  [11][12] 開始・終了, [13] キー列の数 n, [14..] キー列 n 本（可変長、charbuild.aes_layer）。キー列の種別: 1 アンカー, 2 拡大,
  3 回転, 4 位置, 5 不透明度, 6 加算の強さ, 7 減算の強さ。
"""
import math
import struct
import numpy as np
from PIL import Image
import charbuild as CB
from plz import build_entry

# pop'n 14 のアクション枠（状態 → 枠の表 0x22b2f0 と、状態を変える 0x15cf40 / 0x15d110 の呼び出しから。REPORT 4.47）:
# 0 FEVER, 1 GOOD, 2 GREAT, 3 おじゃま 1, 4 おじゃま 2（レーンのダンス）, 5 負け, 6 BAD, 7 通常, 8 勝ち, 9 FEVER 勝ち
SLOTS = [
    ('fev', 'fever', 'gre', 'neu'),
    ('goo', 'good', 'gre', 'neu'),
    ('gre', 'great', 'goo', 'neu'),
    ('jam1', 'dan', 'patapata', 'fev', 'neu'),
    ('jam2', 'jam1', 'dan', 'fev', 'neu'),
    ('los', 'lose', 'mis', 'neu'),
    ('mis', 'bad', 'los', 'neu'),
    ('neu', 'wait', 'wai', 'stand', 'stamd'),
    ('win1', 'win', 'fev', 'gre', 'neu'),
    ('win2', 'win1', 'win', 'fev', 'neu'),
]


# 曲中の映像のようなキャラ（PMP2 のマジカル★４・ポップンドリーム、REPORT 4.59）: 通常（neu）が約 2 分の映像で、判定の
# アクション（gre / goo / mis / fev）は 1 枚の空の絵。判定では動きを変えず、映像を流し続ける
MOVIE = '*movie'
MOVIE_MIN = 3600                                       # neu がこれ以上（60 コマ / 秒）なら映像とみなす
MOVIE_DELAY = 81                                       # 映像を始めるまで待つコマ数。映像は曲の頭の 114 コマ前に始まる作り（場面の
                                                       # 変わり目と小節の照合）だが、pop'n 14 のキャラは 195 コマ前から動き出す

MOVIE_HOLD = 600                                       # 映像が終わった後、最後のコマを保つ長さ（曲の終わりから勝敗の絵まで）


def _hold_end(acts_by_idx, k, extra, seen=None):
    """アクション k の終わりまである層（入れ子の中も）を extra コマ延ばす。"""
    seen = set() if seen is None else seen
    L = acts_by_idx[k]
    if k in seen or not L:
        return
    seen.add(k)
    end = max(r[12] for r in L)
    for i, r in enumerate(L):
        if r[12] == end and r[1] in (1, 3):
            L[i] = type(r)(list(r[:12]) + [end + extra] + list(r[13:]))
            if r[1] == 3 and 0 <= r[5] < len(acts_by_idx):
                _hold_end(acts_by_idx, r[5], extra, seen)


def slot_actions(acts, usable):
    """枠 0..9 に使うアクション名。usable(名前) が偽のもの（小道具だけ・空）は飛ばす。使えるものがなければ None。"""
    if max([r[12] for r in acts.get('neu', ())] or [0]) >= MOVIE_MIN:
        end = [next((c for c in cands if c in acts), 'neu') for cands in (('los', 'win1'), ('win1',), ('win2', 'win1'))]
        dance = 'jam2' if 'jam2' in acts else 'neu'
        return [MOVIE, MOVIE, MOVIE, dance, dance, end[0], MOVIE, MOVIE, end[1], end[2]]
    any_ok = next((c for c in acts if usable(c)), None)
    if any_ok is None:
        return None
    return [next((c for c in cands if c in acts and usable(c)), None) or any_ok for cands in SLOTS]


def page_bytes_rgba(canvas):
    """512x512 RGBA -> 256 色（半透明の色も残す）のテクスチャページ。透明は 0 番。"""
    arr = np.asarray(canvas.convert('RGBA')).copy()
    a = arr[..., 3]
    arr[a < 6] = 0
    arr[a > 247, 3] = 255
    flat = arr.reshape(-1, 4).astype(np.uint32)
    key = (flat[:, 0] << 24) | (flat[:, 1] << 16) | (flat[:, 2] << 8) | flat[:, 3]
    uq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    cols = np.stack([(uq >> 24) & 255, (uq >> 16) & 255, (uq >> 8) & 255, uq & 255], 1).astype(np.float32)
    live = cols[:, 3] > 0
    pal = np.zeros((256, 4), dtype=np.float32)
    lut = np.zeros(len(uq), dtype=np.uint8)
    if live.any():
        c, w = cols[live], cnt[live].astype(np.float32)
        if len(c) <= 255:
            pal[1:1 + len(c)] = c
            lut[live] = np.arange(1, 1 + len(c), dtype=np.uint8)
        else:
            # 乗算済みの色とアルファの空間で分割する（半透明の色は見え方の差が小さい）
            f = np.concatenate([c[:, :3] * (c[:, 3:] / 255.0), c[:, 3:]], 1)

            def spread(ix):
                v, ww = f[ix], w[ix][:, None]
                m = (v * ww).sum(0) / ww.sum()
                return ((v - m) ** 2 * ww).sum(0)
            boxes = [np.arange(len(c))]
            sp = [spread(boxes[0])]
            while len(boxes) < 255:
                k = int(np.argmax([s.max() if len(b) > 1 else -1.0 for s, b in zip(sp, boxes)]))
                ix = boxes[k]
                if len(ix) < 2 or sp[k].max() <= 0:
                    break
                o = ix[np.argsort(f[ix, int(sp[k].argmax())], kind='stable')]
                cw = np.cumsum(w[o])
                cut = min(len(o) - 1, max(1, int(np.searchsorted(cw, cw[-1] / 2.0))))
                boxes[k], sp[k] = o[:cut], spread(o[:cut])
                boxes.append(o[cut:])
                sp.append(spread(o[cut:]))
            cen = np.stack([(f[ix] * w[ix][:, None]).sum(0) / w[ix].sum() for ix in boxes])
            near = np.empty(len(c), dtype=np.int64)        # 一番近い代表色へ
            for s in range(0, len(c), 8192):
                near[s:s + 8192] = ((f[s:s + 8192, None, :] - cen[None]) ** 2).sum(2).argmin(1)
            for k in range(len(cen)):
                m = near == k
                if m.any():
                    cen[k] = (f[m] * w[m][:, None]).sum(0) / w[m].sum()
            al = np.maximum(cen[:, 3:], 1.0)
            pal[1:1 + len(cen)] = np.concatenate([np.clip(cen[:, :3] / (al / 255.0), 0, 255), cen[:, 3:]], 1)
            lut[live] = (near + 1).astype(np.uint8)
    out = np.round(pal).astype(np.uint8)
    out[:, 3] = np.round(pal[:, 3] * 128.0 / 255.0).astype(np.uint8)
    return CB.page_from_indices(lut[inv].reshape(512, 512), out)


def build_entry_layers(trk, lim, acts, acts_by_idx, get_im, slot_names, max_pages=6, label=''):
    """trk / lim: キーフレーム列（charbuild._aes_tracks と同じ基準）。acts: 名前 -> 層の並び。
    acts_by_idx: 番号順の層の並び（入れ子の参照先）。get_im(rec[5]): 層の画像。slot_names: 枠 0..9 のアクション名。
    収まらないときは None。"""
    index, order = {}, []                                  # 番号 -> 出力番号（枠 0..9 の後ろ）、出力順の層
    movie = None
    for nm in slot_names:
        order.append([] if nm == MOVIE else acts[nm])
    if MOVIE in slot_names:                                # 映像の本体は別に持ち、枠からは入れ子で呼ぶ
        k = next(i for i, L in enumerate(acts_by_idx) if L is acts['neu'])
        acts_by_idx = [list(L) for L in acts_by_idx]
        _hold_end(acts_by_idx, k, MOVIE_HOLD)
        movie = index[k] = len(order)
        order.append(acts_by_idx[k])
    queue = [r[5] for L in order for r in L if r[1] == 3]
    while queue:
        k = queue.pop()
        if k in index or not (0 <= k < len(acts_by_idx)) or not acts_by_idx[k]:
            continue
        index[k] = len(order)
        order.append(acts_by_idx[k])
        queue += [r[5] for r in acts_by_idx[k] if r[1] == 3]
    # 画像は PSP の解像度のまま。入りきらなければ縮め、記録の拡大率で戻す
    used = []
    for L in order:
        for r in L:
            if r[1] == 1 and r[5] not in used and get_im(r[5]) is not None:
                used.append(r[5])
    if not used:
        return None
    packed = None
    for q in (1.0, 0.92, 0.84, 0.76, 0.68, 0.6, 0.5):
        # 小さい画像（背景の単色など、大きく引き伸ばすもの）は縮めない
        sz = {}
        for g in used:
            w, h = get_im(g).size
            qq = q if max(w, h) >= 40 else 1.0
            sz[g] = (max(2, int(round(w * qq))), max(2, int(round(h * qq))))
        ordg = sorted(used, key=lambda g: (-sz[g][1], -sz[g][0]))
        packed = CB._pack_shelves([(sz[g][0] + 2, sz[g][1] + 2) for g in ordg], max_pages=max_pages)
        if packed is not None:
            break
    if packed is None:
        return None
    if q < 1.0:
        print('  psp layers %s: %d images at x%.2f of PSP size' % (label, len(used), q), flush=True)
    rects_p, n_pages = packed
    canvases = [Image.new('RGBA', (512, 512), (0, 0, 0, 0)) for _ in range(n_pages)]
    spr, rects = {}, []
    for g, (pg, x, y, _, _) in zip(ordg, rects_p):
        im = get_im(g).convert('RGBA')
        if im.size != sz[g]:
            im = im.resize(sz[g], Image.LANCZOS)
        canvases[pg].paste(im, (x + 1, y + 1))
        spr[g] = len(rects)
        rects.append((x + 1, pg * 512 + y + 1, im.width, im.height))
    out = bytearray(16)
    for r in rects:
        out += struct.pack('<HHHH', *r)
    out += bytes(-len(out) % 16)
    blobs = {}

    def put(b, align=8):                                   # 同じキー列は共有する
        if b not in blobs:
            out.extend(bytes(-len(out) % align))
            blobs[b] = len(out)
            out.extend(b)
        return blobs[b]

    def keys(q_, n_val):
        o = (q_ + 2) * 2
        n = struct.unpack_from('<2h', trk, o)[1]
        return [struct.unpack_from('<%dh' % (n_val + 1), trk, o + 4 + i * 2 * (n_val + 1)) for i in range(n)]

    def thin(ks):
        """変化のないキー列は 1 つに。間を直線でつないでも同じになる途中のキーは省く（定義の大きさの節約）。"""
        if all(k[1:] == ks[0][1:] for k in ks):
            return [(0,) + tuple(ks[0][1:])]               # 時刻は関係ないので 0 に揃えて共有する
        out_k, i = [ks[0]], 0
        while i < len(ks) - 1:
            j = i + 1
            while j + 1 < len(ks):
                a, b = ks[i], ks[j + 1]
                ok = b[0] > a[0] and all(abs(a[v] + (b[v] - a[v]) * (k[0] - a[0]) / (b[0] - a[0]) - k[v]) <= 0.5
                                         for k in ks[i + 1:j + 1] for v in range(1, len(a)))
                if not ok:
                    break
                j += 1
            out_k.append(ks[j])
            i = j
        return out_k
    ck = lambda v: max(-32768, min(32767, int(v)))
    pct = lambda v: max(0, min(100, int(v)))
    # 拡大率の端数は切り上げ（体の部品どうしの継ぎ目にすき間ができないように）
    up = lambda v, f: int(math.copysign(math.ceil(abs(v) * f - 1e-6), v)) if v else 0
    end8, end4 = struct.pack('<4h', -1, 0, 0, 0), struct.pack('<hbb', -1, 0, 0)
    acts_out = []
    for n_o, L in enumerate(order):
        recs = []
        if movie is not None and n_o < len(slot_names) and slot_names[n_o] == MOVIE:
            z = put(struct.pack('<4h', 0, 0, 0, 0) + end8)
            total = max(r[12] for r in order[movie])
            recs = [(2, movie, 0x7fff << 16, 0, MOVIE_DELAY, 0, 0, 0, z, 0, 0, 0),     # 待つ間は最初のコマ（時間をほぼ止める）
                    (2, movie, 0, MOVIE_DELAY, MOVIE_DELAY + total, 0, 0, 0, z, 0, 0, 0)]
            acts_out.append((recs, MOVIE_DELAY + total))
            continue
        for r in L:
            kind, gi, t0, t1 = r[1], r[5], r[11], r[12]
            if t1 <= t0 or kind not in (1, 3):
                continue
            if kind == 3:
                if gi not in index:
                    continue
                num, fx, fy = index[gi], 1.0, 1.0
            else:
                if gi not in spr:
                    continue
                num = spr[gi]
                rw = r[2] if r[2] > 0 else get_im(gi).width * 4.0 / 3.0
                rh = r[3] if r[3] > 0 else get_im(gi).height * 4.0 / 3.0
                fx, fy = rw / float(sz[gi][0]), rh / float(sz[gi][1])
            tr = CB._aes_tracks(trk, r, lim)
            anc = keys(tr[1], 2)[0][1:] if 1 in tr else (r[2] * 0.5, r[3] * 0.5)      # アンカーは全層で固定
            ax, ay = int(round(anc[0] / fx)), int(round(anc[1] / fy))
            sk = thin(keys(tr[2], 2)) if 2 in tr else [(0, 100, 100)]
            sk = [(k[0], up(k[1], fx), up(k[2], fy)) for k in sk]
            rk = thin(keys(tr[3], 1)) if 3 in tr else [(0, 0)]
            pk = thin(keys(tr[4], 2)) if 4 in tr else [(0, 64, 160)]
            if len(sk) == 1 and len(rk) == 1:              # アンカーの端数（拡大率が大きいと数 px になる）を位置で補う
                dx, dy = (ax - anc[0] / fx) * sk[0][1] / 100.0, (ay - anc[1] / fy) * sk[0][2] / 100.0
                co, si = math.cos(math.radians(rk[0][1])), math.sin(math.radians(rk[0][1]))
                pk = [(k[0], int(round(k[1] + dx * co - dy * si)), int(round(k[2] + dx * si + dy * co))) for k in pk]
            k1 = put(b''.join(struct.pack('<4h', k[0], ck(k[1]), ck(k[2]), 0) for k in pk) + end8)
            k2 = k3 = k4 = flag = 0
            if len(sk) > 1 or sk[0][1:] != (100, 100):
                k2 = put(b''.join(struct.pack('<4h', k[0], ck(k[1]), ck(k[2]), 0) for k in sk) + end8)
            if 6 in tr:                                    # 加算合成の強さ
                flag = 4
                k3 = put(b''.join(struct.pack('<hbb', k[0], pct(k[1]), 100) for k in thin(keys(tr[6], 1))) + end4, 4)
            elif 7 in tr:                                  # 減算合成の強さ
                flag = 8
                k3 = put(b''.join(struct.pack('<hbb', k[0], pct(k[1]), 100) for k in thin(keys(tr[7], 1))) + end4, 4)
            elif 5 in tr:
                ok = thin(keys(tr[5], 1))
                if len(ok) > 1 or ok[0][1] != 100:
                    k3 = put(b''.join(struct.pack('<hbb', k[0], pct(k[1]), 100 - pct(k[1])) for k in ok) + end4, 4)
            if len(rk) > 1 or rk[0][1]:
                k4 = put(b''.join(struct.pack('<4h', k[0], 0, 0, ck(k[1])) for k in rk) + end8)
            st = r[10] if r[10] not in (0, 100) else 0
            recs.append((2 if kind == 3 else 0, num, flag | (st << 16), t0, t1, r[7] & 0xffff, ax & 0xffff, ay & 0xffff,
                         k1, k2, k3, k4))
        acts_out.append((recs, max([r[12] for r in L] or [1])))
    out += bytes(-len(out) % 16)
    # ゲームはアクション k の長さを「ポインタ k + 1 の直前の記録」から読む（0x13b7a0 / 0x13b210）ので、ポインタの順に続けて並べる。
    # 同じ内容の 2 つ目以降は共有せず、1 つ目を入れ子で呼ぶ記録 1 つにする（REPORT 4.59）
    ident = put(struct.pack('<4h', 0, 0, 0, 0) + end8)
    out += bytes(-len(out) % 16)
    ptrs, done = [], {}
    for k, (recs, total) in enumerate(acts_out):
        key = (tuple(recs), total)
        ptrs.append(len(out))
        if key in done and len(recs) > 1:
            recs = [(2, done[key], 0, 0, total, 0, 0, 0, ident, 0, 0, 0)]
        else:
            done.setdefault(key, k)
        for rc in recs:
            out += struct.pack('<QqIHHIHHIIII', *rc)
        out += struct.pack('<QqIHHIHHIIII', 0xffff, -1, 0, 0, total, 0, 0, 0, 0, 0, 0, 0)
    off_a = len(out)
    while len(ptrs) < 12:
        ptrs.append(off_a)
    out += struct.pack('<QqIHHIHHIIII', 0xfffe, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    pa = len(out)
    struct.pack_into('<HHIII', out, 0, 0, n_pages, len(ptrs), 0x10, pa)
    out += struct.pack('<%dI' % len(ptrs), *ptrs)
    out += struct.pack('<IIII', off_a, 0, 0, 0)
    if len(out) > 0x27f00:                                 # シート定義の枠は 0x28000 バイト（隣のシートを壊す）
        print('  psp layers %s: definition %#x bytes is too big' % (label, len(out)), flush=True)
        return None
    return build_entry([bytes(out)] + [page_bytes_rgba(c) for c in canvases], fast=True)
