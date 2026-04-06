#!/usr/bin/env python3
"""
review_results.json の translation_error 行を処理する。

1. ocr_data.json の translation を更新
2. 対象行の翻訳版クロップを再生成 (images_ocr_translate/)
3. 影響する画像の images_vn/ を再合成

使い方:
  python3 script/apply_translation_fix.py review_results.json
"""

import json
import shutil
import sys
from collections import defaultdict
from pathlib import Path

from PIL import Image

from ocr_data import (
    PROJECT_DIR, load_ocr_data, save_ocr_data,
    get_translatable_rows, extract_crop_id, CROP_MARGIN,
)
from translate_crops import draw_translation

INPAINT_DIR = PROJECT_DIR / 'images_ocr_inpaint'
CROPS_DIR = PROJECT_DIR / 'images_ocr'
TRANSLATE_DIR = PROJECT_DIR / 'images_ocr_translate'
IMG_DIR = PROJECT_DIR / 'images'
VN_DIR = PROJECT_DIR / 'images_vn'


def main():
    if len(sys.argv) < 2:
        print('使い方: python3 script/apply_translation_fix.py review_results.json')
        sys.exit(1)

    json_path = Path(sys.argv[1])
    if not json_path.exists():
        print(f'エラー: {json_path} が見つかりません')
        sys.exit(1)

    with open(json_path, encoding='utf-8') as f:
        review = json.load(f)

    # translation_error の行だけ抽出
    fix_ids = {
        rid for rid, r in review.items()
        if r.get('translation_error') and r.get('translation_edit', '').strip()
    }

    if not fix_ids:
        print('翻訳誤りの対象行がありません')
        return

    # 1. ocr_data.json の translation を更新
    rows = load_ocr_data()
    affected_images = set()
    updated_rows = {}

    for row in rows:
        rid = str(row['id'])
        if rid not in fix_ids:
            continue
        r = review[rid]
        row['translation'] = r['translation_edit']
        row['flags']['translation_error'] = False
        updated_rows[rid] = row
        affected_images.add(row['image_name'])

    save_ocr_data(rows)
    print(f'ocr_data.json を更新: {len(updated_rows)} 行')

    # 2. 翻訳版クロップを再生成
    TRANSLATE_DIR.mkdir(exist_ok=True)
    regen_count = 0

    for rid, row in updated_rows.items():
        crop_id = extract_crop_id(row.get('crop', ''))
        if not crop_id:
            continue

        inpaint_path = INPAINT_DIR / f'{crop_id}.png'
        crop_path = CROPS_DIR / f'{crop_id}.png'
        out_path = TRANSLATE_DIR / f'{crop_id}.png'

        if not inpaint_path.exists():
            print(f'  スキップ (インペイントなし): {crop_id}')
            continue

        draw_translation(inpaint_path, crop_path, row['image_name'], row, out_path)
        regen_count += 1
        print(f'  翻訳版クロップ再生成: {crop_id}')

    print(f'翻訳版クロップ再生成: {regen_count} 件')

    # 3. 影響する画像の images_vn/ を再合成
    translatable = get_translatable_rows(rows)
    groups = defaultdict(list)
    for row in translatable:
        groups[row['image_name']].append(row)

    VN_DIR.mkdir(exist_ok=True)
    composite_count = 0

    for img_name in affected_images:
        src_path = IMG_DIR / img_name
        dst_path = VN_DIR / img_name
        target_rows = groups.get(img_name, [])

        if not src_path.exists():
            print(f'  スキップ (元画像なし): {img_name}')
            continue

        if not target_rows:
            shutil.copy2(src_path, dst_path)
            continue

        base = Image.open(src_path).convert('RGB')

        for row in target_rows:
            crop_id = extract_crop_id(row['crop'])
            if not crop_id:
                continue
            translate_path = TRANSLATE_DIR / f'{crop_id}.png'
            if not translate_path.exists():
                continue
            bbox = row['bbox']
            paste_x = max(0, bbox['x'] - CROP_MARGIN)
            paste_y = max(0, bbox['y'] - CROP_MARGIN)
            crop_img = Image.open(translate_path).convert('RGB')
            base.paste(crop_img, (paste_x, paste_y))

        base.save(dst_path, 'PNG')
        composite_count += 1
        print(f'  images_vn 再合成: {img_name}')

    print(f'images_vn 再合成: {composite_count} 画像')


if __name__ == '__main__':
    main()
