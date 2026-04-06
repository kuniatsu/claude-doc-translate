#!/usr/bin/env python3
"""ocr_data.json の読み書きと共通ユーティリティ（全STEP共通）

ocr_data.json はパイプラインの中央データストア。
人間の確認は review.html で行う。OCR.md は廃止済み。
"""

import json
import os
from pathlib import Path
from PIL import ImageFont

SCRIPT_DIR = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
JSON_PATH = PROJECT_DIR / 'ocr_data.json'
# --- フォント設定 ---
FONT_REG = '/usr/share/fonts/truetype/lato/Lato-Regular.ttf'
FONT_BOLD = '/usr/share/fonts/truetype/lato/Lato-Bold.ttf'
MAC_FONTS = [
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    '/System/Library/Fonts/Helvetica.ttc',
    '/Library/Fonts/Arial.ttf',
]

# --- 画像処理パラメータ ---
CROP_MARGIN = 3
MASK_PAD = 4
DILATE_PX = 3
INPAINT_R = 15
TEXT_PAD = 3


# =============================================================================
# JSON 読み書き
# =============================================================================

def load_ocr_data(json_path=None):
    """ocr_data.json を読み込み、行リストを返す。"""
    json_path = json_path or JSON_PATH
    if not json_path.exists():
        return []
    with open(json_path, encoding='utf-8') as f:
        data = json.load(f)
    return data.get('rows', [])


def save_ocr_data(rows, json_path=None):
    """行リストを ocr_data.json に保存する。"""
    json_path = json_path or JSON_PATH
    data = {'version': 1, 'rows': rows}
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def next_id(rows):
    """次に使えるIDを返す。"""
    if not rows:
        return 1
    return max(r['id'] for r in rows) + 1


# =============================================================================
# 行の作成・フィルタ
# =============================================================================

def make_row(id, image_name, crop='', ocr_text='', translation='',
             conf=0, x=0, y=0, w=0, h=0, font_size_px=0,
             range_short=False, margin_excess=False,
             multi_mixed=False, ocr_error=False,
             translation_error=False, other=''):
    """行 dict を生成する。"""
    return {
        'id': id,
        'image_name': image_name,
        'crop': crop,
        'flags': {
            'range_short': range_short,
            'margin_excess': margin_excess,
            'multi_mixed': multi_mixed,
            'ocr_error': ocr_error,
            'translation_error': translation_error,
        },
        'other': other,
        'ocr_text': ocr_text,
        'translation': translation,
        'conf': conf,
        'bbox': {'x': x, 'y': y, 'w': w, 'h': h},
        'font_size_px': font_size_px,
    }


def get_translatable_rows(rows=None):
    """翻訳対象の行を返す。

    条件:
      - crop が空でない
      - other に「不要」を含まない
      - flags の range_short / margin_excess / multi_mixed がいずれも False
      - translation が空でない
    """
    if rows is None:
        rows = load_ocr_data()
    targets = []
    for row in rows:
        if not row.get('crop'):
            continue
        if '不要' in row.get('other', ''):
            continue
        flags = row.get('flags', {})
        if flags.get('range_short') or flags.get('margin_excess') or flags.get('multi_mixed'):
            continue
        if not row.get('translation', '').strip():
            continue
        targets.append(row)
    return targets


def extract_crop_id(crop_path):
    """クロップパスからIDを抽出する。例: 'images_ocr/20.png' → '20'"""
    if not crop_path or 'images_ocr/' not in crop_path:
        return None
    start = crop_path.index('images_ocr/') + len('images_ocr/')
    end = crop_path.index('.png', start)
    return crop_path[start:end]


# =============================================================================
# フォント・描画ユーティリティ
# =============================================================================

def get_font(bold=False, size=14):
    candidates = [FONT_BOLD if bold else FONT_REG] + MAC_FONTS
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def font_size_from_ocr(font_size_px, fallback_h):
    if font_size_px and 5 <= font_size_px <= 72:
        return max(7, int(font_size_px * 0.85))
    return max(7, min(24, fallback_h))


def best_font_size(text, max_w, max_h, bold=False, min_fs=7, max_fs=24):
    for fs in range(max_fs, min_fs - 1, -1):
        font = get_font(bold, fs)
        lines = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines]
        tw = max(b[2] - b[0] for b in bboxes)
        th = sum(b[3] - b[1] for b in bboxes) + (len(lines) - 1) * 2
        if tw <= max_w and th <= max_h:
            return font, fs
    return get_font(bold, min_fs), min_fs
