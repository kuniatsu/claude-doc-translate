#!/usr/bin/env python3
"""
STEP 3: Google Cloud Vision API で画像から日本語テキストを検出し OCR.md を生成する

処理フロー:
  1. images/ 内の各 PNG を GCP Vision TEXT_DETECTION で解析
  2. 単語単位 BBOX → 行グループ化 → OCR 結果を取得
  3. 翻訳が必要 の行は images_ocr/{ID}.png としてクロップ保存
  4. 各クロップを自動解析（余白大・複数キーワード・英数のみ）
  5. OCR.md に Markdown テーブルとして出力（既処理済み画像はスキップ）

OCR.md テーブル形式:
| ID | 画像名 | クロップ | 指摘 | OCR読み取り文言 | 翻訳文言 | conf | x | y | w | h | font_size_px |

- クロップ: ![](images_ocr/{ID}.png) または 空欄（不要行）
- 指摘: 不要 / 不要（英数のみ）/ ⚠️余白大(NN%) / ⚠️複数キーワード可能性(N領域) / 空欄

注意: このスクリプトは GCP API を呼び出すため、
      インターネット接続が必要な Mac 上で run_ocr_gcp.command から実行してください。
"""

import os
import json
import base64
import re
import csv
from pathlib import Path
import urllib.request as urlreq
import urllib.error as urlerr

try:
    from PIL import Image
    import numpy as np
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    print('⚠️  PIL/numpy が使えないためクロップ解析をスキップします')

# --- 設定 ---
SCRIPT_DIR  = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
CONFIG_PATH = SCRIPT_DIR / 'config.json'
IMG_DIR     = PROJECT_DIR / 'images'
CROPS_DIR   = PROJECT_DIR / 'images_ocr'

# images/ ディレクトリから画像ファイルを動的に取得（ハードコード廃止）
IMAGES = sorted(
    f.name for f in IMG_DIR.glob('*.png')
    if not f.name.startswith('_tmp_')
) if IMG_DIR.exists() else []

CROP_MARGIN = 3   # クロップ周囲の余白(px)

# --- 解析閾値 ---
MARGIN_RATIO_TOTAL  = 0.40
MARGIN_RATIO_SINGLE = 0.35
GAP_RATIO           = 0.12
GAP_MIN_PX          = 15


# --- GCP API 設定 ---
with open(CONFIG_PATH, encoding='utf-8') as f:
    API_KEY = json.load(f)['GCP_API_KEY']

VISION_URL = f'https://vision.googleapis.com/v1/images:annotate?key={API_KEY}'


# ============================================================
# ユーティリティ
# ============================================================

def has_japanese(text: str) -> bool:
    return bool(re.search(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]', text))


def escape_md(v) -> str:
    return str(v).replace('|', '\\|')


# ============================================================
# GCP Vision API
# ============================================================

def call_vision_api(img_path: Path) -> dict:
    with open(img_path, 'rb') as f:
        img_b64 = base64.b64encode(f.read()).decode()
    payload = json.dumps({
        'requests': [{
            'image': {'content': img_b64},
            'features': [{'type': 'TEXT_DETECTION', 'maxResults': 200}],
            'imageContext': {'languageHints': ['ja', 'en']}
        }]
    }).encode('utf-8')
    req = urlreq.Request(
        VISION_URL,
        data=payload,
        headers={'Content-Type': 'application/json'}
    )
    with urlreq.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode())


def _symbol_heights(word: dict) -> list:
    heights = []
    for sym in word.get('symbols', []):
        verts = sym.get('boundingBox', {}).get('vertices', [])
        if len(verts) >= 2:
            ys = [v.get('y', 0) for v in verts]
            h = max(ys) - min(ys)
            if h > 0:
                heights.append(h)
    return heights


def _median(values: list) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 else (s[mid - 1] + s[mid]) / 2.0


def extract_words(response: dict) -> list:
    """TextAnnotation の word 単位で BBOX・文字列・font_size_px を取得する。"""
    results = []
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
                        x = min(xs); y = min(ys)
                        w = max(xs) - x; h = max(ys) - y
                        conf = word.get('confidence', 0)
                        sym_heights = _symbol_heights(word)
                        font_size_px = int(_median(sym_heights)) if sym_heights else h
                        results.append({
                            'text': text,
                            'conf': int(conf * 100),
                            'x': x, 'y': y, 'w': w, 'h': h,
                            'font_size_px': font_size_px,
                        })
    except (KeyError, IndexError):
        pass
    return results


def group_into_lines(words: list, line_gap: int = 8) -> list:
    """近い y 座標の単語を同一行にグルーピングし、font_size_px 中央値を保持する。"""
    if not words:
        return []
    words_sorted = sorted(words, key=lambda w: (w['y'], w['x']))
    lines = []
    cur_line = [words_sorted[0]]
    for w in words_sorted[1:]:
        prev = cur_line[-1]
        if abs(w['y'] - prev['y']) <= line_gap:
            cur_line.append(w)
        else:
            lines.append(cur_line)
            cur_line = [w]
    lines.append(cur_line)

    merged = []
    for line in lines:
        line_sorted = sorted(line, key=lambda w: w['x'])
        text       = ''.join(w['text'] for w in line_sorted)
        avg_conf   = int(sum(w['conf'] for w in line_sorted) / len(line_sorted))
        x          = min(w['x'] for w in line_sorted)
        y          = min(w['y'] for w in line_sorted)
        x2         = max(w['x'] + w['w'] for w in line_sorted)
        y2         = max(w['y'] + w['h'] for w in line_sorted)
        all_fp     = [w['font_size_px'] for w in line_sorted if w['font_size_px'] > 0]
        font_size_px = int(_median(all_fp)) if all_fp else (y2 - y)
        merged.append({
            'text': text, 'conf': avg_conf,
            'x': x, 'y': y, 'w': x2 - x, 'h': y2 - y,
            'font_size_px': font_size_px,
        })
    return merged


# ============================================================
# クロップ生成 & 解析
# ============================================================

def analyze_crop(crop_img) -> str:
    """クロップ画像を解析して指摘文字列を返す。問題なければ空文字。"""
    if not PIL_AVAILABLE:
        return ''
    W, H = crop_img.size
    if W < 4 or H < 4:
        return ''
    gray = crop_img.convert('L')
    arr = np.array(gray)
    dark = arr < 200
    col_proj = dark.sum(axis=0)
    text_cols = np.where(col_proj > 0)[0]
    if len(text_cols) == 0:
        return ''

    left_margin  = int(text_cols[0])
    right_margin = int(W - 1 - text_cols[-1])
    total_margin = left_margin + right_margin

    if W > 0 and (
        total_margin / W > MARGIN_RATIO_TOTAL
        or max(left_margin, right_margin) / W > MARGIN_RATIO_SINGLE
    ):
        pct = int(total_margin / W * 100)
        return f'⚠️余白大({pct}%)'

    text_range = col_proj[text_cols[0]:text_cols[-1] + 1]
    max_gap = 0; cur_gap = 0
    for v in text_range:
        if v == 0:
            cur_gap += 1
            if cur_gap > max_gap:
                max_gap = cur_gap
        else:
            cur_gap = 0

    gap_threshold = max(W * GAP_RATIO, GAP_MIN_PX)
    if max_gap > gap_threshold:
        regions = 0; in_region = False
        for v in col_proj:
            if v > 0 and not in_region:
                regions += 1; in_region = True
            elif v == 0:
                in_region = False
        if regions >= 2:
            return f'⚠️複数キーワード可能性({regions}領域)'

    return ''


def generate_crop_and_analyze(img_path: Path, x: int, y: int, w: int, h: int,
                               crop_path: Path) -> tuple:
    """元画像からクロップを生成して保存し、(成功フラグ, 指摘文字列) を返す。"""
    if not PIL_AVAILABLE or not img_path.exists():
        return False, ''
    try:
        with Image.open(img_path) as img:
            iw, ih = img.size
            left   = max(0, x - CROP_MARGIN)
            top    = max(0, y - CROP_MARGIN)
            right  = min(iw, x + w + CROP_MARGIN)
            bottom = min(ih, y + h + CROP_MARGIN)
            crop = img.crop((left, top, right, bottom)).copy()
        crop.save(crop_path)
        return True, analyze_crop(crop)
    except Exception as e:
        print(f'  クロップエラー ({crop_path.name}): {e}')
        return False, ''


# ============================================================
# メイン処理
# ============================================================
from ocr_data import load_ocr_data, save_ocr_data, make_row

CROPS_DIR.mkdir(exist_ok=True)

# 既存 ocr_data.json から処理済み画像を確認
existing_rows = load_ocr_data()
done_images   = set(r['image_name'] for r in existing_rows)
global_id     = max((r['id'] for r in existing_rows), default=0) + 1

all_rows = list(existing_rows)

for img_name in IMAGES:
    img_path = IMG_DIR / img_name
    if not img_path.exists():
        print(f'スキップ (ファイルなし): {img_name}')
        continue
    if img_name in done_images:
        print(f'スキップ (既存): {img_name}')
        continue

    print(f'処理中: {img_name} ...', end=' ', flush=True)
    try:
        response = call_vision_api(img_path)
        words    = extract_words(response)
        lines    = group_into_lines(words)

        img_count = 0
        for line in lines:
            text = line['text'].strip()
            if not text:
                continue

            row_id = global_id
            is_jp  = has_japanese(text)

            crop_path_str = ''
            margin_excess = False
            multi_mixed = False
            other = ''

            if is_jp:
                crop_path = CROPS_DIR / f'{row_id}.png'
                ok, analysis = generate_crop_and_analyze(
                    img_path, line['x'], line['y'],
                    line['w'], line['h'], crop_path
                )
                if ok:
                    crop_path_str = f'images_ocr/{row_id}.png'
                    if '余白大' in analysis:
                        margin_excess = True
                    if '複数キーワード' in analysis:
                        multi_mixed = True
            else:
                other = '不要（英数のみ）'

            all_rows.append(make_row(
                id=row_id,
                image_name=img_name,
                crop=crop_path_str,
                ocr_text=text,
                conf=line['conf'],
                x=line['x'], y=line['y'],
                w=line['w'], h=line['h'],
                font_size_px=line['font_size_px'],
                margin_excess=margin_excess,
                multi_mixed=multi_mixed,
                other=other,
            ))
            global_id += 1
            img_count += 1

        print(f'完了 ({img_count} 行検出)')

    except urlerr.HTTPError as e:
        body = e.read().decode('utf-8', errors='ignore')
        print(f'エラー {e.code}: {body[:500]}')
    except Exception as e:
        print(f'エラー: {e}')

# ============================================================
# ocr_data.json 書き出し
# ============================================================

save_ocr_data(all_rows)

total     = len(all_rows)
clean     = sum(1 for r in all_rows if r['crop'] and not r['other'] and not any(r['flags'].values()))
fuyou     = sum(1 for r in all_rows if '不要' in r.get('other', ''))
warnings  = sum(1 for r in all_rows if r['flags'].get('margin_excess') or r['flags'].get('range_short') or r['flags'].get('multi_mixed'))

print(f'\n✅ 完了: {total} 行 → ocr_data.json')
print(f'   翻訳が必要（指摘なし）: {clean} 件')
print(f'   不要（英数のみを含む）: {fuyou} 件')
print(f'   ⚠️ 要確認            : {warnings} 件')
print('   ※ review.html を生成してブラウザでレビューしてください')
