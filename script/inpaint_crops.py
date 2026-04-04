#!/usr/bin/env python3
"""
STEP 5: インペイントクロップ作成

images_ocr/{ID}.png から日本語テキストを消去（cv2.inpaint）し、
背景のみの images_ocr_inpaint/{ID}.png を生成する。
"""

import numpy as np
import cv2
from pathlib import Path
from PIL import Image

from ocr_data import (
    PROJECT_DIR, get_translatable_rows, extract_crop_id,
    MASK_PAD, DILATE_PX, INPAINT_R,
)

CROPS_DIR = PROJECT_DIR / 'images_ocr'
OUT_DIR = PROJECT_DIR / 'images_ocr_inpaint'

dilate_kernel = cv2.getStructuringElement(
    cv2.MORPH_RECT, (DILATE_PX * 2 + 1, DILATE_PX * 2 + 1)
)


def inpaint_crop(crop_path, out_path):
    """クロップ画像のテキストを消去して背景のみにする。"""
    img_bgr = cv2.imread(str(crop_path))
    if img_bgr is None:
        pil_img = Image.open(crop_path).convert('RGB')
        img_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    h, w = img_bgr.shape[:2]
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)

    _, mask = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY_INV)
    mask = cv2.dilate(mask, dilate_kernel, iterations=1)
    inpainted = cv2.inpaint(img_bgr, mask, INPAINT_R, cv2.INPAINT_TELEA)

    cv2.imwrite(str(out_path), inpainted)


def main():
    rows = get_translatable_rows()
    print(f'翻訳対象: {len(rows)} 件')

    OUT_DIR.mkdir(exist_ok=True)
    count = 0

    for row in rows:
        crop_id = extract_crop_id(row['crop'])
        if not crop_id:
            continue

        crop_path = CROPS_DIR / f'{crop_id}.png'
        out_path = OUT_DIR / f'{crop_id}.png'

        if not crop_path.exists():
            print(f'  スキップ (クロップなし): {crop_id}')
            continue

        inpaint_crop(crop_path, out_path)
        count += 1

    print(f'✅ インペイントクロップ生成: {count} 件 → {OUT_DIR}')


if __name__ == '__main__':
    main()
