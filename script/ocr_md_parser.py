#!/usr/bin/env python3
"""OCR.md パーサーと共通ユーティリティ（STEP 5-7 共通）"""

import os
from pathlib import Path
from PIL import ImageFont

SCRIPT_DIR = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
MD_PATH = PROJECT_DIR / 'OCR.md'

MD_COLUMNS = [
    'ID', '画像名', 'クロップ', '範囲不足', '余白過剰', '複数混在', 'OCR誤り', 'その他',
    'OCR読み取り文言', '翻訳文言', 'conf', 'x', 'y', 'w', 'h', 'font_size_px',
]

FONT_REG = '/usr/share/fonts/truetype/lato/Lato-Regular.ttf'
FONT_BOLD = '/usr/share/fonts/truetype/lato/Lato-Bold.ttf'
MAC_FONTS = [
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    '/System/Library/Fonts/Helvetica.ttc',
    '/Library/Fonts/Arial.ttf',
]

CROP_MARGIN = 3
MASK_PAD = 4
DILATE_PX = 3
INPAINT_R = 15
TEXT_PAD = 3


def parse_ocr_md(md_path=None):
    """OCR.md のテーブル行を dict のリストとして返す。"""
    md_path = md_path or MD_PATH
    rows = []
    pipe_esc = '\x00'
    with open(md_path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line.startswith('|'):
                continue
            if '---' in line or any('ID' in cell for cell in line.split('|')[1:2]):
                continue
            line2 = line.replace(r'\|', pipe_esc)
            cells = [c.strip().replace(pipe_esc, '|') for c in line2.split('|')][1:-1]
            if len(cells) < len(MD_COLUMNS):
                continue
            row = {MD_COLUMNS[i]: cells[i] for i in range(len(MD_COLUMNS))}
            rows.append(row)
    return rows


def get_translatable_rows():
    """翻訳対象の行を返す（クロップあり、不要でない、チェックなし、翻訳文言あり）。"""
    targets = []
    for row in parse_ocr_md():
        has_crop = bool(row.get('クロップ', '').strip())
        other_col = row.get('その他', '')
        range_short = row.get('範囲不足', '')
        margin_excess = row.get('余白過剰', '')
        multi_mixed = row.get('複数混在', '')
        has_transl = bool(row.get('翻訳文言', '').strip())
        needs_fix = '[x]' in range_short or '[x]' in margin_excess or '[x]' in multi_mixed
        if has_crop and '不要' not in other_col and not needs_fix and has_transl:
            targets.append(row)
    return targets


def extract_crop_id(crop_cell):
    if 'images_ocr/' not in crop_cell:
        return None
    start = crop_cell.index('images_ocr/') + len('images_ocr/')
    end = crop_cell.index('.png', start)
    return crop_cell[start:end]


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
