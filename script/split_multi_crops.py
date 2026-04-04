#!/usr/bin/env python3
"""
複数混在クロップの自動分割

review_results.json で multi_mixed: true のクロップを検出し、
元画像から該当領域を再OCRして個別テキストごとに分割する。

処理フロー:
  1. review_results.json から multi_mixed: true の ID を取得
  2. 各 ID の元画像（images/{画像名}.png）の XYWH 領域を GCP Vision API で再OCR
  3. word 単位の BBOX からテキストクラスタを検出（近接する word をグループ化）
  4. 各クラスタを新しい行として OCR.md に追加、新クロップを生成
  5. 元の複数混在行を OCR.md から削除
  6. 新クロップに対してインペイント → 翻訳文言入力 → 翻訳版クロップ生成を実行

使い方:
  python3 script/split_multi_crops.py review_results.json
"""

import json
import sys
import re
import base64
from pathlib import Path

import numpy as np
import urllib.request as urlreq
from PIL import Image

from ocr_data import (
    PROJECT_DIR, load_ocr_data, save_ocr_data, make_row,
    next_id as get_next_id, CROP_MARGIN,
)

SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / 'config.json'
IMG_DIR = PROJECT_DIR / 'images'
CROPS_DIR = PROJECT_DIR / 'images_ocr'

with open(CONFIG_PATH, encoding='utf-8') as f:
    API_KEY = json.load(f)['GCP_API_KEY']
VISION_URL = f'https://vision.googleapis.com/v1/images:annotate?key={API_KEY}'


def has_japanese(text):
    return bool(re.search(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]', text))


def call_vision_api_region(img_path, x, y, w, h):
    """元画像の指定領域を切り出してGCP Vision APIでOCRする。"""
    with Image.open(img_path) as img:
        iw, ih = img.size
        left = max(0, x - 10)
        top = max(0, y - 10)
        right = min(iw, x + w + 10)
        bottom = min(ih, y + h + 10)
        region = img.crop((left, top, right, bottom))

    import io
    buf = io.BytesIO()
    region.save(buf, format='PNG')
    img_b64 = base64.b64encode(buf.getvalue()).decode()

    payload = json.dumps({
        'requests': [{
            'image': {'content': img_b64},
            'features': [{'type': 'TEXT_DETECTION', 'maxResults': 200}],
            'imageContext': {'languageHints': ['ja', 'en']}
        }]
    }).encode('utf-8')
    req = urlreq.Request(VISION_URL, data=payload, headers={'Content-Type': 'application/json'})
    with urlreq.urlopen(req, timeout=60) as resp:
        response = json.loads(resp.read().decode())

    # word 単位で取得、座標を元画像基準に変換
    words = []
    try:
        pages = response['responses'][0]['fullTextAnnotation']['pages']
        for page in pages:
            for block in page['blocks']:
                for para in block['paragraphs']:
                    for word in para['words']:
                        text = ''.join(s['text'] for s in word['symbols'])
                        verts = word['boundingBox']['vertices']
                        xs = [v.get('x', 0) for v in verts]
                        ys = [v.get('y', 0) for v in verts]
                        wx = min(xs) + left  # 元画像座標に変換
                        wy = min(ys) + top
                        ww = max(xs) - min(xs)
                        wh = max(ys) - min(ys)
                        # symbol 高さ中央値
                        sym_h = []
                        for s in word.get('symbols', []):
                            sv = s.get('boundingBox', {}).get('vertices', [])
                            if len(sv) >= 2:
                                sh = max(v.get('y', 0) for v in sv) - min(v.get('y', 0) for v in sv)
                                if sh > 0:
                                    sym_h.append(sh)
                        fp = int(sorted(sym_h)[len(sym_h) // 2]) if sym_h else wh
                        words.append({
                            'text': text, 'conf': int(word.get('confidence', 0) * 100),
                            'x': wx, 'y': wy, 'w': ww, 'h': wh, 'font_size_px': fp,
                        })
    except (KeyError, IndexError):
        pass
    return words


def cluster_words(words, gap_threshold=20):
    """word をx座標の近接度でクラスタリングする。
    gap_threshold px 以上離れたら別クラスタ。"""
    if not words:
        return []
    # y でグループ化してから x でクラスタリング
    sorted_words = sorted(words, key=lambda w: (w['y'], w['x']))

    # まず y 方向で行グループ
    lines = []
    cur = [sorted_words[0]]
    for w in sorted_words[1:]:
        if abs(w['y'] - cur[-1]['y']) <= 8:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    lines.append(cur)

    # 各行内で x 方向のギャップでクラスタ分割
    clusters = []
    for line in lines:
        line_sorted = sorted(line, key=lambda w: w['x'])
        cur_cluster = [line_sorted[0]]
        for w in line_sorted[1:]:
            prev_end = cur_cluster[-1]['x'] + cur_cluster[-1]['w']
            gap = w['x'] - prev_end
            if gap > gap_threshold:
                clusters.append(cur_cluster)
                cur_cluster = [w]
            else:
                cur_cluster.append(w)
        clusters.append(cur_cluster)

    # 各クラスタを1つのテキスト領域にまとめる
    results = []
    for cluster in clusters:
        text = ''.join(w['text'] for w in cluster)
        cx = min(w['x'] for w in cluster)
        cy = min(w['y'] for w in cluster)
        cx2 = max(w['x'] + w['w'] for w in cluster)
        cy2 = max(w['y'] + w['h'] for w in cluster)
        all_fp = [w['font_size_px'] for w in cluster if w['font_size_px'] > 0]
        fp = int(sorted(all_fp)[len(all_fp) // 2]) if all_fp else (cy2 - cy)
        conf = int(sum(w['conf'] for w in cluster) / len(cluster))
        results.append({
            'text': text, 'conf': conf,
            'x': cx, 'y': cy, 'w': cx2 - cx, 'h': cy2 - cy,
            'font_size_px': fp,
        })
    return results


def generate_crop(img_path, x, y, w, h, out_path):
    """元画像からクロップを生成する。"""
    with Image.open(img_path) as img:
        iw, ih = img.size
        left = max(0, x - CROP_MARGIN)
        top = max(0, y - CROP_MARGIN)
        right = min(iw, x + w + CROP_MARGIN)
        bottom = min(ih, y + h + CROP_MARGIN)
        crop = img.crop((left, top, right, bottom))
    crop.save(out_path)


def main():
    if len(sys.argv) < 2:
        print('使い方: python3 script/split_multi_crops.py review_results.json')
        sys.exit(1)

    json_path = Path(sys.argv[1])
    with open(json_path, encoding='utf-8') as f:
        review = json.load(f)

    # multi_mixed: true の ID を取得
    multi_ids = {int(rid) for rid, r in review.items() if r.get('multi_mixed')}
    if not multi_ids:
        print('複数混在のクロップはありません')
        return

    print(f'複数混在クロップ: {len(multi_ids)} 件')

    all_rows = load_ocr_data()
    nid = get_next_id(all_rows)

    new_rows = []
    split_count = 0
    for row in all_rows:
        rid = row['id']
        if rid not in multi_ids:
            new_rows.append(row)
            continue

        img_name = row['image_name']
        img_path = IMG_DIR / img_name
        if not img_path.exists():
            print(f'  スキップ (画像なし): {img_name}')
            new_rows.append(row)
            continue

        bbox = row['bbox']
        x, y, w, h = bbox['x'], bbox['y'], bbox['w'], bbox['h']
        print(f'  分割中: ID={rid} ({img_name}) x={x} y={y} w={w} h={h}')

        words = call_vision_api_region(img_path, x, y, w, h)
        if not words:
            print(f'    → OCR結果なし、元行を保持')
            new_rows.append(row)
            continue

        clusters = cluster_words(words)
        if len(clusters) <= 1:
            print(f'    → 分割不要（1クラスタ）、元行を保持')
            row['flags']['multi_mixed'] = False
            new_rows.append(row)
            continue

        print(f'    → {len(clusters)} クラスタに分割')

        for cluster in clusters:
            text = cluster['text']
            is_jp = has_japanese(text)

            crop_path_str = ''
            other = ''
            if is_jp:
                crop_path = CROPS_DIR / f'{nid}.png'
                generate_crop(img_path, cluster['x'], cluster['y'],
                              cluster['w'], cluster['h'], crop_path)
                crop_path_str = f'images_ocr/{nid}.png'
            else:
                other = '不要（英数のみ）'

            new_rows.append(make_row(
                id=nid, image_name=img_name, crop=crop_path_str,
                ocr_text=text, conf=cluster['conf'],
                x=cluster['x'], y=cluster['y'],
                w=cluster['w'], h=cluster['h'],
                font_size_px=cluster['font_size_px'],
                other=other,
            ))
            print(f'      ID={nid}: "{text}" ({cluster["x"]},{cluster["y"]},{cluster["w"]},{cluster["h"]})')
            nid += 1
            split_count += 1

        # 元のクロップ画像を削除
        old_crop = CROPS_DIR / f'{rid}.png'
        if old_crop.exists():
            old_crop.unlink()

    save_ocr_data(new_rows)
    print(f'\n✅ 分割完了: {len(multi_ids)} 件 → {split_count} 件の新行を生成')
    print(f'   ocr_data.json 更新: {len(new_rows)} 行')


if __name__ == '__main__':
    main()
