#!/usr/bin/env python3
"""
画面遷移図.png 専用翻訳スクリプト
問題: 元画像の外側背景が黒(0,0,0) → inpaint が黒で塗りつぶす
解決: 四隅からフラッドフィルで外側黒背景を白に変換 → 通常の inpaint 翻訳を実施
"""

import os, sys
import numpy as np
import cv2
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
# scipy の代わりに cv2.floodFill を使用

SCRIPT_DIR  = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
MD_PATH     = PROJECT_DIR / 'OCR.md'
SRC_PATH    = PROJECT_DIR / 'images' / '画面遷移図.png'
DST_PATH    = PROJECT_DIR / 'images_vn' / '画面遷移図.png'
IMG_NAME    = '画面遷移図.png'

_MD_COLUMNS = [
    'ID', '画像名', 'クロップ', '指摘',
    'OCR読み取り文言', '翻訳文言', 'conf',
    'x', 'y', 'w', 'h', 'font_size_px',
]
_PIPE_ESC = '\x00'

def parse_ocr_md(md_path, img_name):
    rows = []
    with open(md_path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line.startswith('|'):
                continue
            if '---' in line or 'ID' in line.split('|')[1:2]:
                continue
            line2 = line.replace(r'\|', _PIPE_ESC)
            cells = [c.strip().replace(_PIPE_ESC, '|') for c in line2.split('|')][1:-1]
            if len(cells) < len(_MD_COLUMNS):
                continue
            row = {_MD_COLUMNS[i]: cells[i] for i in range(len(_MD_COLUMNS))}
            if row.get('画像名') != img_name:
                continue
            has_crop   = bool(row.get('クロップ', '').strip())
            shiteki    = row.get('指摘', '')
            has_transl = bool(row.get('翻訳文言', '').strip())
            if has_crop and '不要' not in shiteki and has_transl:
                rows.append(row)
    return rows


FONT_REG  = '/usr/share/fonts/truetype/lato/Lato-Regular.ttf'
MAC_FONTS = [
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    '/System/Library/Fonts/Helvetica.ttc',
    '/Library/Fonts/Arial.ttf',
]

def get_font(size=14):
    for path in [FONT_REG] + MAC_FONTS:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()

def font_size_from_ocr(fp_int, fallback_h):
    if fp_int and 5 <= fp_int <= 72:
        return max(7, int(fp_int * 0.85))
    return max(7, min(24, fallback_h))

def best_font_size(text, max_w, max_h, min_fs=7, max_fs=24):
    for fs in range(max_fs, min_fs - 1, -1):
        font = get_font(fs)
        lines = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines]
        tw = max(b[2] - b[0] for b in bboxes)
        th = sum(b[3] - b[1] for b in bboxes) + (len(lines) - 1) * 2
        if tw <= max_w and th <= max_h:
            return font, fs
    return get_font(min_fs), min_fs


# --- STEP 1: 元画像の外側黒背景を白に変換 ---
print("STEP1: 外側黒背景を白に変換中...")
pil_orig = Image.open(SRC_PATH).convert('RGB')
arr = np.array(pil_orig)
IH, IW = arr.shape[:2]

# cv2.floodFill で四隅から外側黒背景を検出・白化
# グレースケール作業コピー
gray_u8 = (arr.mean(axis=2).clip(0, 255)).astype(np.uint8)

# フラッドフィル用マスク（cv2要件: (IH+2)×(IW+2)）
flood_mask = np.zeros((IH + 2, IW + 2), dtype=np.uint8)

# 四隅からフラッドフィル（黒=0の連結領域をマーキング色128に染める）
MARK = 128
corners = [(0, 0), (0, IW-1), (IH-1, 0), (IH-1, IW-1)]
gray_work = gray_u8.copy()
for (fy, fx) in corners:
    if gray_work[fy, fx] < 10:
        cv2.floodFill(gray_work, flood_mask, (fx, fy),
                      newVal=MARK, loDiff=10, upDiff=10,
                      flags=cv2.FLOODFILL_FIXED_RANGE)

# マーキング色 128 の領域 = 外側背景
bg_mask = (gray_work == MARK)
arr_fixed = arr.copy()
arr_fixed[bg_mask] = 255
print(f"  外側背景を白化: {bg_mask.sum():,} px")

# --- STEP 1b: P-05 ボックス内部を元画像から復元 ---
# P-05 の右ボーダー列(x≈1487-1509)がフラッドフィルで外側背景に繋がっていたため、
# P-05 テキスト文字もフラッドフィルで白化された。右ボーダー列を除く内側のみ元に戻す。
P05_INNER_X1, P05_INNER_X2 = 1240, 1487  # 左端を1240に拡張して「P」文字全体を含む
P05_INNER_Y1, P05_INNER_Y2 = 296, 352
arr_fixed[P05_INNER_Y1:P05_INNER_Y2, P05_INNER_X1:P05_INNER_X2] = \
    arr[P05_INNER_Y1:P05_INNER_Y2, P05_INNER_X1:P05_INNER_X2]
bg_mask[P05_INNER_Y1:P05_INNER_Y2, P05_INNER_X1:P05_INNER_X2] = False
print(f"  P-05ボックス内部を復元: x={P05_INNER_X1}-{P05_INNER_X2}, y={P05_INNER_Y1}-{P05_INNER_Y2}")

# --- STEP 2: 通常の inpaint 翻訳 ---
print("STEP2: inpaint 翻訳中...")
rows = parse_ocr_md(MD_PATH, IMG_NAME)
print(f"  翻訳対象: {len(rows)}件")

PAD_L = 160   # 左余白（一部のOCR x座標が実際のテキスト開始より160px右のケースあり）
PAD_R = 160   # 右余白（OCR bbox が最大135px狭いため）
PAD_T = 4     # 上余白（小さめにして隣接ラベルを守る）
PAD_B = 4     # 下余白
TEXT_PAD = 3

img_rgb = arr_fixed.copy()

# 背景が白になったので inpaint 不要 → 白塗り直接
result_pil = Image.fromarray(arr_fixed).convert('RGBA')
fill_draw = ImageDraw.Draw(result_pil)

for row in rows:
    x, y = int(row['x']), int(row['y'])
    w, h = int(row['w']), int(row['h'])
    x1 = max(0, x - PAD_L)
    y1 = max(0, y - PAD_T)
    x2 = min(IW, x + w + PAD_R)
    y2 = min(IH, y + h + PAD_B)
    fill_draw.rectangle([x1, y1, x2, y2], fill=(255, 255, 255, 255))

# テキスト描画レイヤー
text_layer = Image.new('RGBA', result_pil.size, (0, 0, 0, 0))
draw = ImageDraw.Draw(text_layer)

for row in rows:
    x, y = int(row['x']), int(row['y'])
    w, h = int(row['w']), int(row['h'])
    text = row['翻訳文言']

    fp_raw = row.get('font_size_px', '0')
    try:
        fp_int = int(fp_raw) if fp_raw else 0
    except ValueError:
        fp_int = 0

    if fp_int > 0:
        base_fs = font_size_from_ocr(fp_int, h)
        font = get_font(base_fs)
        lines_text = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines_text]
        tw = max(b[2] - b[0] for b in bboxes)
        th = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
        for _ in range(5):
            if tw <= w + TEXT_PAD * 2 and th <= h + TEXT_PAD * 2:
                break
            base_fs = max(7, base_fs - 1)
            font = get_font(base_fs)
            bboxes = [font.getbbox(l) for l in lines_text]
            tw = max(b[2] - b[0] for b in bboxes)
            th = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
    else:
        font, base_fs = best_font_size(text, w + TEXT_PAD * 2, h + TEXT_PAD * 2)

    # 文字色（元画像の背景輝度から）
    region = img_rgb[max(0,y):min(IH,y+h), max(0,x):min(IW,x+w)]
    if region.size > 0:
        lum = (0.299 * np.median(region[:,:,0]) +
               0.587 * np.median(region[:,:,1]) +
               0.114 * np.median(region[:,:,2]))
        fg = (255, 255, 255, 255) if lum < 100 else (20, 20, 20, 255)
    else:
        fg = (20, 20, 20, 255)

    lines_text = text.split('\n')
    bboxes = [font.getbbox(l) for l in lines_text]
    total_h = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
    cy = y + max(0, (h - total_h) // 2)
    for line, bbox in zip(lines_text, bboxes):
        lw = bbox[2] - bbox[0]
        cx = x + max(0, (w - lw) // 2)
        draw.text((cx, cy), line, font=font, fill=fg)
        cy += (bbox[3] - bbox[1]) + 2

# 合成
composited = Image.alpha_composite(result_pil, text_layer).convert('RGB')

# --- STEP 3: 「不要」ラベル（P-01, P-02 など）を元画像から復元 ---
# 翻訳処理で白塗りが不要ラベルに重なった場合に備えて復元する
print("STEP3: 不要ラベルを元画像から復元中...")

_PIPE_ESC2 = '\x00'
all_rows = []
with open(MD_PATH, encoding='utf-8') as f:
    for line in f:
        line = line.rstrip('\n')
        if not line.startswith('|'): continue
        if '---' in line or 'ID' in line.split('|')[1:2]: continue
        line2 = line.replace(r'\|', _PIPE_ESC2)
        cells = [c.strip().replace(_PIPE_ESC2, '|') for c in line2.split('|')][1:-1]
        if len(cells) < len(_MD_COLUMNS): continue
        row = {_MD_COLUMNS[i]: cells[i] for i in range(len(_MD_COLUMNS))}
        if row.get('画像名') == IMG_NAME:
            all_rows.append(row)

# 翻訳対象row IDセット
translated_ids = {r['ID'] for r in rows}

# 元の（外側黒→白変換済み）画像
orig_fixed = Image.fromarray(arr_fixed).convert('RGB')
composited_arr = np.array(composited)
# 復元用に元画像とflood fillマスクを保持
orig_raw_arr    = arr.copy()         # flood fill前の元画像（P-0X文字の黒ピクセルを保持）
orig_fixed_arr  = arr_fixed.copy()   # flood fill後の画像（外側背景=白）
# bg_mask は STEP1 で作成済（True = 外側背景として白化されたピクセル）

restored = 0
for row in all_rows:
    shiteki = row.get('指摘', '')
    # 「不要」ラベルのみ復元
    if '不要' not in shiteki:
        continue
    try:
        x, y = int(row['x']), int(row['y'])
        w, h = int(row['w']), int(row['h'])
    except ValueError:
        continue
    # 元画像の暗ピクセル（テキスト）のみ復元（白背景はそのまま）
    x1 = max(0, x - 210)  # 「P」文字がOCR x座標より最大200px左にあるため余裕を持たせる
    y1 = max(0, y - 5)
    x2 = min(IW, x + w + 60)  # OCR bbox が実際の文字幅より狭いため右に余裕
    y2 = min(IH, y + h + 5)   # 下は小さく — 隣接翻訳行を上書きしないよう注意
    raw_patch   = orig_raw_arr[y1:y2, x1:x2]   # flood fill前
    fixed_patch = orig_fixed_arr[y1:y2, x1:x2]  # flood fill後（外側=白）
    bg_patch    = bg_mask[y1:y2, x1:x2]          # 外側背景マスク（True=外側背景）
    # テキスト文字判定: 暗い かつ 周辺16px以内に白(>200)ピクセルが存在する かつ 外側背景でない
    #   → 白背景のボックス内テキスト  （外側黒背景のピクセルはbg_maskで除外）
    dark_map   = (raw_patch.min(axis=2) < 128).astype(np.uint8)
    white_map  = (raw_patch.max(axis=2) > 200).astype(np.uint8)
    # 白ピクセルを半径16px膨張させて、暗ピクセルの「白隣接」を検出（P文字の高さ≈27pxに対応）
    near_white = cv2.dilate(white_map, np.ones((33, 33), np.uint8))
    is_text    = dark_map.astype(bool) & near_white.astype(bool) & ~bg_patch
    patch = composited_arr[y1:y2, x1:x2].copy()
    patch[is_text]  = raw_patch[is_text]     # 文字 → 元の黒
    patch[~is_text] = fixed_patch[~is_text]  # 背景 → 白
    composited_arr[y1:y2, x1:x2] = patch
    restored += 1

print(f"  {restored}件の不要ラベルを復元")

final = Image.fromarray(composited_arr)
final.save(DST_PATH, 'PNG')
print(f"✅ 保存完了: {DST_PATH}")
