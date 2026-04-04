#!/usr/bin/env python3
"""
STEP 6: 翻訳版クロップ作成

images_ocr_inpaint/{ID}.png（背景のみ）に翻訳テキストを描画し、
images_ocr_translate/{ID}.png を生成する。
"""

import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw

from ocr_data import (
    PROJECT_DIR, get_translatable_rows, extract_crop_id,
    get_font, font_size_from_ocr, best_font_size, TEXT_PAD, CROP_MARGIN,
)

from collections import Counter

INPAINT_DIR = PROJECT_DIR / 'images_ocr_inpaint'
CROPS_DIR = PROJECT_DIR / 'images_ocr'
IMG_DIR = PROJECT_DIR / 'images'
OUT_DIR = PROJECT_DIR / 'images_ocr_translate'


def _detect_text_color(region: np.ndarray) -> tuple:
    """元画像のクロップ領域からテキストのピクセル色を推定する。

    背景色（最頻出色付近）と純白/純白に近いピクセルを除外し、
    残ったピクセルの中からテキスト色を抽出する。
    色付きテキスト（緑・青・赤等）もそのまま再現する。
    """
    h, w = region.shape[:2]
    if h == 0 or w == 0:
        return (20, 20, 20, 255)

    pixels = region.reshape(-1, 3)

    # 各ピクセルの輝度を計算
    lum = 0.299 * pixels[:, 0] + 0.587 * pixels[:, 1] + 0.114 * pixels[:, 2]

    # 背景色を推定: 四隅のピクセルの平均
    corners = []
    for cy, cx in [(0, 0), (0, w-1), (h-1, 0), (h-1, w-1)]:
        corners.append(region[cy, cx])
    bg_color = np.mean(corners, axis=0)
    bg_lum = 0.299 * bg_color[0] + 0.587 * bg_color[1] + 0.114 * bg_color[2]

    # 背景と十分異なるピクセルをテキスト候補として抽出
    diff = np.sqrt(np.sum((pixels.astype(float) - bg_color.astype(float)) ** 2, axis=1))
    text_mask = diff > 30

    # 背景が明るい場合（輝度100以上）のみ、純白に近いピクセルも除外
    # これにより灰色背景+黒文字+白領域のケースでも正しく検出できる
    # 背景が暗い場合は白文字を拾う必要があるため除外しない
    if bg_lum >= 100:
        not_white_mask = lum < 240
        text_mask = text_mask & not_white_mask

    text_pixels = pixels[text_mask]

    if len(text_pixels) < 3:
        # テキストピクセルが少ない場合:
        # 暗いピクセル（輝度100未満）があればそれを採用
        dark_mask = lum < 100
        dark_pixels = pixels[dark_mask]
        if len(dark_pixels) >= 3:
            r = int(np.median(dark_pixels[:, 0]))
            g = int(np.median(dark_pixels[:, 1]))
            b = int(np.median(dark_pixels[:, 2]))
            return (r, g, b, 255)
        # それもなければ輝度ベースのフォールバック
        return (255, 255, 255, 255) if bg_lum < 100 else (20, 20, 20, 255)

    # テキストピクセルの中央値を文字色とする
    r = int(np.median(text_pixels[:, 0]))
    g = int(np.median(text_pixels[:, 1]))
    b = int(np.median(text_pixels[:, 2]))

    return (r, g, b, 255)


def draw_translation(inpaint_path, crop_path, img_name, row, out_path):
    """インペイントクロップに翻訳テキストを描画する。"""
    inpaint_img = Image.open(inpaint_path).convert('RGBA')
    cw, ch = inpaint_img.size

    text = row['translation']
    bbox = row['bbox']
    x, y, w, h = bbox['x'], bbox['y'], bbox['w'], bbox['h']
    fp_int = row.get('font_size_px', 0)

    if fp_int > 0:
        base_fs = font_size_from_ocr(fp_int, h)
        font = get_font(False, base_fs)
        lines_text = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines_text]
        tw = max(b[2] - b[0] for b in bboxes)
        th = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
        for _ in range(5):
            if tw <= cw and th <= ch:
                break
            base_fs = max(7, base_fs - 1)
            font = get_font(False, base_fs)
            bboxes = [font.getbbox(l) for l in lines_text]
            tw = max(b[2] - b[0] for b in bboxes)
            th = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
    else:
        font, base_fs = best_font_size(text, cw, ch)

    # 文字色決定（元画像のクロップ領域からテキストの色を抽出）
    fg = (20, 20, 20, 255)
    img_path = IMG_DIR / img_name
    if img_path.exists():
        try:
            with Image.open(img_path) as src:
                src_rgb = np.array(src.convert('RGB'))
                ih, iw = src_rgb.shape[:2]
                region = src_rgb[
                    max(0, y):min(ih, y + h),
                    max(0, x):min(iw, x + w)
                ]
                if region.size > 0:
                    fg = _detect_text_color(region)
        except Exception:
            pass

    # テキスト描画（クロップ内で中央揃え）
    text_layer = Image.new('RGBA', inpaint_img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)
    lines_text = text.split('\n')
    bboxes = [font.getbbox(l) for l in lines_text]
    total_h = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
    cy = max(0, (ch - total_h) // 2)

    for line, bb in zip(lines_text, bboxes):
        lw = bb[2] - bb[0]
        cx = max(0, (cw - lw) // 2)
        draw.text((cx, cy), line, font=font, fill=fg)
        cy += (bb[3] - bb[1]) + 2

    result = Image.alpha_composite(inpaint_img, text_layer).convert('RGB')
    result.save(out_path, 'PNG')


def main():
    rows = get_translatable_rows()
    print(f'翻訳対象: {len(rows)} 件')

    OUT_DIR.mkdir(exist_ok=True)
    count = 0

    for row in rows:
        crop_id = extract_crop_id(row['crop'])
        if not crop_id:
            continue

        inpaint_path = INPAINT_DIR / f'{crop_id}.png'
        crop_path = CROPS_DIR / f'{crop_id}.png'
        out_path = OUT_DIR / f'{crop_id}.png'

        if not inpaint_path.exists():
            print(f'  スキップ (インペイントなし): {crop_id}')
            continue

        draw_translation(inpaint_path, crop_path, row['image_name'], row, out_path)
        count += 1

    print(f'✅ 翻訳版クロップ生成: {count} 件 → {OUT_DIR}')


if __name__ == '__main__':
    main()
