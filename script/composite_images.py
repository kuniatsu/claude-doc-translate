#!/usr/bin/env python3
"""
STEP 7: images_vn 合成

元画像（images/{画像名}.png）の上に、翻訳版クロップ（images_ocr_translate/{ID}.png）を
XYWH 座標に合わせて配置し、images_vn/{画像名}.png を生成する。
"""

import shutil
from pathlib import Path
from collections import defaultdict
from PIL import Image

from ocr_data import (
    PROJECT_DIR, get_translatable_rows, extract_crop_id, CROP_MARGIN,
)

IMG_DIR = PROJECT_DIR / 'images'
TRANSLATE_DIR = PROJECT_DIR / 'images_ocr_translate'
OUT_DIR = PROJECT_DIR / 'images_vn'


def main():
    rows = get_translatable_rows()

    groups = defaultdict(list)
    for row in rows:
        groups[row['image_name']].append(row)

    total = sum(len(v) for v in groups.values())
    print(f'翻訳対象: {total} 件, {len(groups)} 画像')

    OUT_DIR.mkdir(exist_ok=True)

    all_images = sorted(IMG_DIR.glob('*.png'))
    for src_path in all_images:
        img_name = src_path.name
        dst_path = OUT_DIR / img_name
        target_rows = groups.get(img_name, [])

        if not target_rows:
            shutil.copy2(src_path, dst_path)
            print(f'コピー (翻訳なし): {img_name}')
            continue

        print(f'処理中: {img_name} ({len(target_rows)} 箇所) ...')

        base = Image.open(src_path).convert('RGB')

        for row in target_rows:
            crop_id = extract_crop_id(row['crop'])
            if not crop_id:
                continue

            translate_path = TRANSLATE_DIR / f'{crop_id}.png'
            if not translate_path.exists():
                print(f'  スキップ (翻訳版クロップなし): {crop_id}')
                continue

            bbox = row['bbox']
            paste_x = max(0, bbox['x'] - CROP_MARGIN)
            paste_y = max(0, bbox['y'] - CROP_MARGIN)

            crop_img = Image.open(translate_path).convert('RGB')
            base.paste(crop_img, (paste_x, paste_y))

        base.save(dst_path, 'PNG')
        print(f'  ✅ 保存: {dst_path.name}')

    print(f'\n🎉 全完了 → {OUT_DIR}')


if __name__ == '__main__':
    main()
