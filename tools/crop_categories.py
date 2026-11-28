"""選曲画面のスクリーンショットから、中央（選択中）のカテゴリアイコンを切り出す。

使い方: python crop_categories.py [categoryimage ディレクトリ]

- 入力: categoryimage/<名前>.png（AC 動画のキャプチャ 1280x720、cs.png のみ PS2 実機 640x480）
- 出力:
    categoryimage/cropped/<id>.png         キャプチャ解像度のまま（背景を透過）
    categoryimage/cropped/native/<id>.png  PS2 画面（640x480）の大きさに縮小したもの
- 背景透過: 各アイコンの輪郭に沿った多角形/楕円で隣のアイコンを除き、
  その内側で緑の背景（と影）を外周から塗りつぶして透過にする。
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

# 動画キャプチャのゲーム画面 → PS2 ネイティブ座標の倍率（「STAGE 1」と選択行の位置から算出）
VIDEO_SCALE = (1.31, 1.20)

OUTLINE = 6  # 本体の外側に残す黒い輪郭線の太さ（キャプチャ解像度の px）
AC_BOX = (940, 290, 1180, 470)  # 動画キャプチャでのアイコン周辺の切り出し範囲
# id: (入力ファイル名, 切り出し範囲, 形状)
#   形状は切り出し範囲内の座標。('poly', [(x, y), ...]) または ('ellipse', (cx, cy, rx, ry))
ICONS = {
    '1-3': ('1,2,3', AC_BOX, ('poly', [(32, 11), (210, 11), (216, 30), (216, 160), (32, 162)])),
    '4-5': ('4,5', AC_BOX, ('ellipse', (130, 86, 84, 72))),
    '6-7': ('6,7', AC_BOX, ('poly', [(34, 92), (45, 52), (80, 28), (125, 20), (170, 30),
                                    (190, 74), (233, 75), (234, 125), (160, 148), (150, 154),
                                    (25, 148), (19, 125), (22, 108)])),
    '8': ('8', AC_BOX, ('ellipse', (129, 87, 82, 72))),
    '9': ('9', AC_BOX, ('poly', [(41, 13), (205, 13), (212, 30), (212, 158), (41, 158)])),
    '10': ('10', AC_BOX, ('poly', [(132, 10), (160, 45), (205, 78), (178, 110), (162, 160),
                                  (112, 132), (57, 145), (65, 92), (40, 52), (98, 47)])),
    '11': ('11', AC_BOX, ('ellipse', (131, 87, 84, 72))),
    '12': ('12', AC_BOX, ('poly', [(34, 88), (40, 78), (158, 20), (185, 24), (208, 128),
                                  (200, 147), (125, 148), (40, 125), (33, 100)])),
    '13': ('13', AC_BOX, ('poly', [(55, 10), (197, 10), (197, 105), (131, 163), (60, 115), (56, 60)])),
    'cs': ('cs', (390, 240, 550, 390), ('poly', [(14, 10), (152, 10), (152, 136), (14, 136)])),
    'bemani': ('bemani', (380, 250, 570, 380), ('ellipse', (93, 61, 82, 48))),
}


def shape_mask(size, shape):
    m = Image.new('L', size, 0)
    d = ImageDraw.Draw(m)
    kind, p = shape
    if kind == 'ellipse':
        cx, cy, rx, ry = p
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    else:
        d.polygon(p, fill=255)
    return np.array(m) > 0


def cut(img, box, shape):
    a = np.array(img.convert('RGB').crop(box))
    f = a.astype(float) / 255
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    keep = shape_mask((a.shape[1], a.shape[0]), shape)
    # 緑が支配的な画素（背景と、その上の暗い影）
    bg = (g > r + 0.12) & (g > b + 0.12)
    # 外周から連結している背景だけを透過にする（輪郭線で囲まれたアイコン内部の緑は残す）。
    # 隣のアイコンは、そのあとで形状マスクとの積を取って落とす
    lab, _ = ndi.label(bg)
    edge = np.unique(np.r_[lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    outside = np.isin(lab, edge[edge > 0])
    fg = ndi.binary_fill_holes(~outside & keep)
    # 小さな飛び地（隣のアイコンの切れ端）を除いて最大の連結成分だけ残す
    l2, n = ndi.label(fg)
    if n > 1:
        sizes = np.bincount(l2.ravel())
        sizes[0] = 0
        fg = l2 == sizes.argmax()
    disk = lambda r: np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r + 0.01
    # 黒い輪郭線の外側にある暗い影・隣のアイコンの暗部を落とす:
    # 明るい「本体」から OUTLINE px 以内だけを残す（輪郭線の太さをそろえる）
    body = fg & (np.asarray(a).max(-1) > 110)
    lb, nb = ndi.label(body)
    if nb:
        sizes = np.bincount(lb.ravel())
        sizes[0] = 0
        body = np.isin(lb, np.nonzero(sizes >= 150)[0])
    body = ndi.binary_fill_holes(ndi.binary_closing(body, disk(3)))
    fg &= ndi.binary_dilation(body, disk(OUTLINE))
    # 輪郭のガタつきと細いトゲ（隣のアイコンや影の切れ端）をならす
    fg = ndi.binary_opening(fg, disk(2))
    fg = ndi.binary_closing(fg, disk(2))
    fg = ndi.binary_fill_holes(fg)
    l2, n = ndi.label(fg)
    if n > 1:
        sizes = np.bincount(l2.ravel())
        sizes[0] = 0
        fg = l2 == sizes.argmax()
    # 縁の色かぶり除去: 縁 3px 以内で緑が支配的な画素は、黒い輪郭線と緑背景の混色なので
    # 緑成分を R/B の大きい方まで落とす（輪郭線の黒に戻す）
    dist = ndi.distance_transform_edt(fg)
    a = a.astype(np.int16)
    mx = np.maximum(a[..., 0], a[..., 2])
    spill = (dist <= 3) & (a[..., 1] > mx + 12)
    a[..., 1] = np.where(spill, mx, a[..., 1])
    a = a.astype(np.uint8)
    # 縁を 1px ほどぼかしてアンチエイリアスする
    pad = 2
    fgp = np.pad(fg, pad)
    ap = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode='edge')
    alpha = np.clip(ndi.gaussian_filter(fgp.astype(float), 0.7) * 255, 0, 255).astype(np.uint8)
    ys, xs = np.where(alpha > 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rgba = np.dstack([ap, alpha])[y0:y1, x0:x1]
    return Image.fromarray(rgba, 'RGBA')


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / 'categoryimage')
    out = root / 'cropped'
    (out / 'native').mkdir(parents=True, exist_ok=True)
    for k, (fn, box, shape) in ICONS.items():
        img = Image.open(root / f'{fn}.png')
        icon = cut(img, box, shape)
        icon.save(out / f'{k}.png')
        if img.size == (640, 480):
            native = icon
        else:
            w = round(icon.width / VIDEO_SCALE[0])
            h = round(icon.height / VIDEO_SCALE[1])
            native = icon.resize((w, h), Image.LANCZOS)
        native.save(out / 'native' / f'{k}.png')
        print(f'{k:4} {icon.size} -> native {native.size}')


if __name__ == '__main__':
    main()
