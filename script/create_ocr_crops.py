#!/usr/bin/env python3
"""
STEP 4（レビュー用）: OCR.csv の「翻訳が必要」行をクロップして images_ocr/ に保存する

ファイル名は OCR の ID（例: 7.png）。
レビュアーはこのクロップ画像を確認し、余白過多・複数キーワード結合などの
問題がある場合は ID をメモして修正方針を伝える。
"""

import csv
from pathlib import Path
from PIL import Image

SCRIPT_DIR  = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
CSV_PATH    = PROJECT_DIR / 'OCR.csv'
IMG_DIR     = PROJECT_DIR / 'images'
OUT_DIR     = PROJECT_DIR / 'images_ocr'

# クロップ周囲の余白（px）— 小さめに保つことで隣接テキストの混入を防ぐ
MARGIN = 3

OUT_DIR.mkdir(exist_ok=True)

with open(CSV_PATH, encoding='utf-8') as f:
    rows = list(csv.DictReader(f))

targets = [r for r in rows if r['翻訳の有無'] == '翻訳が必要']
print(f'翻訳が必要: {len(targets)} 件 → images_ocr/ にクロップ保存')

errors = []
saved = 0

for r in targets:
    img_path = IMG_DIR / r['画像名']
    if not img_path.exists():
        errors.append(f"ID={r['ID']}: 画像なし ({r['画像名']})")
        continue

    try:
        x = int(r['位置情報x'])
        y = int(r['位置情報y'])
        w = int(r['位置情報w'])
        h = int(r['位置情報h'])
    except ValueError:
        errors.append(f"ID={r['ID']}: 位置情報が不正")
        continue

    with Image.open(img_path) as img:
        iw, ih = img.size
        left   = max(0, x - MARGIN)
        top    = max(0, y - MARGIN)
        right  = min(iw, x + w + MARGIN)
        bottom = min(ih, y + h + MARGIN)
        crop = img.crop((left, top, right, bottom))
        out_path = OUT_DIR / f"{r['ID']}.png"
        crop.save(out_path)
        saved += 1

print(f'保存完了: {saved} 件 → {OUT_DIR}')
if errors:
    print(f'エラー: {len(errors)} 件')
    for e in errors:
        print(f'  {e}')
