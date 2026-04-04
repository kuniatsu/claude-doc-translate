#!/usr/bin/env python3
"""
OpenCV inpaint を使ったテキスト置換スクリプト（品質改善版 v2）

改善点:
  [テキスト消去]
    - マスクに DILATE 処理を追加（文字のかすれ・はみ出しを確実に覆う）
    - inpaint 半径を大きくして背景補完をより自然に

  [フォント整合]
    - OCR.md の font_size_px 列（GCP symbol高さ中央値）を使って
      元画像のフォントサイズに近い描画サイズを直接指定
    - font_size_px がない/0 の行は従来の best_font_size() にフォールバック

処理フロー:
  1. OCR.md から翻訳対象の位置情報・翻訳文言・font_size_px を読み込む
     （指摘列に「不要」を含む行はスキップ）
  2. DILATE でマスクを少し膨張させてテキスト領域を確実に覆う
  3. cv2.inpaint (TELEA) でテキスト消去・背景補完
  4. font_size_px を基準にフォントサイズを決定してテキスト描画
  5. images_vn/ に保存
"""

import os, sys, shutil
import numpy as np
import cv2
from pathlib import Path
from collections import defaultdict
from PIL import Image, ImageDraw, ImageFont

# --- 設定 ---
SCRIPT_DIR  = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent          # pdfTranslation2/
MD_PATH     = PROJECT_DIR / 'OCR.md'
IMG_DIR     = PROJECT_DIR / 'images'
OUT_DIR     = PROJECT_DIR / 'images_vn'


# --- OCR.md パーサー ---
_MD_COLUMNS = [
    'ID', '画像名', 'クロップ', '範囲不足', '余白過剰', '複数混在', 'OCR誤り', 'その他',
    'OCR読み取り文言', '翻訳文言', 'conf',
    'x', 'y', 'w', 'h', 'font_size_px',
]

_PIPE_ESC = '\x00'

def _parse_ocr_md(md_path: Path) -> list:
    """OCR.md のテーブル行を dict のリストとして返す（\\| エスケープ対応）。"""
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
            rows.append(row)
    return rows

FONT_REG   = '/usr/share/fonts/truetype/lato/Lato-Regular.ttf'
FONT_BOLD  = '/usr/share/fonts/truetype/lato/Lato-Bold.ttf'

# macOS用フォントフォールバック
MAC_FONTS = [
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    '/System/Library/Fonts/Helvetica.ttc',
    '/Library/Fonts/Arial.ttf',
]

# images/ ディレクトリから動的に取得
IMAGES = sorted(
    f.name for f in IMG_DIR.glob('*.png')
    if not f.name.startswith('_tmp_')
) if IMG_DIR.exists() else []

MASK_PAD    = 4     # マスクの余白(px) — 文字ピッタリに絞る
DILATE_PX   = 3     # マスク膨張(px) — かすれ・アンチエイリアス部分を覆う
INPAINT_R   = 15    # inpaint半径(px) — v1(12)より大きくして背景補完を自然に
TEXT_PAD    = 3     # テキスト描画時の余白(px)


# --- フォント設定 ---
def get_font(bold=False, size=14):
    candidates = [FONT_BOLD if bold else FONT_REG] + MAC_FONTS
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def font_size_from_ocr(font_size_px: int, fallback_h: int) -> int:
    """OCR の font_size_px を PIL フォントサイズ(pt ≈ px)に変換する。

    GCP の symbol BBOX 高さは文字の ascender〜descender を含む全高。
    Lato の場合、実際の描画サイズ ≈ BBOX 高さ × 0.85 程度。
    値が 0 や極端に大きい場合は bbox 高さをフォールバックとして使用。
    """
    if font_size_px and 5 <= font_size_px <= 72:
        # 係数 0.85: Lato フォントのキャップハイト補正
        return max(7, int(font_size_px * 0.85))
    # フォールバック: bbox 高さをそのままフォントサイズの上限に
    return max(7, min(24, fallback_h))


def best_font_size(text, max_w, max_h, bold=False, min_fs=7, max_fs=24):
    """テキストが max_w × max_h に収まる最大フォントサイズを探す（フォールバック用）。"""
    for fs in range(max_fs, min_fs - 1, -1):
        font = get_font(bold, fs)
        lines = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines]
        tw = max(b[2] - b[0] for b in bboxes)
        th = sum(b[3] - b[1] for b in bboxes) + (len(lines) - 1) * 2
        if tw <= max_w and th <= max_h:
            return font, fs
    return get_font(bold, min_fs), min_fs


# --- OCR.md 読み込み ---
# 翻訳対象: クロップがあり(=元は翻訳が必要)、指摘に「不要」が含まれず、翻訳文言が入力済みの行
groups = defaultdict(list)
for row in _parse_ocr_md(MD_PATH):
    has_crop     = bool(row.get('クロップ', '').strip())
    other_col    = row.get('その他', '')
    range_short  = row.get('範囲不足', '')
    margin_excess = row.get('余白過剰', '')
    multi_mixed  = row.get('複数混在', '')
    has_transl   = bool(row.get('翻訳文言', '').strip())
    needs_fix    = '[x]' in range_short or '[x]' in margin_excess or '[x]' in multi_mixed
    if has_crop and '不要' not in other_col and not needs_fix and has_transl:
        groups[row['画像名']].append(row)

total_translated = sum(len(v) for v in groups.values())
print(f'翻訳対象: {total_translated}件')
if total_translated == 0:
    print('⚠️  OCR.md の「翻訳文言」列が空です。')
    sys.exit(0)

os.makedirs(OUT_DIR, exist_ok=True)

# DILATE カーネル（マスク膨張用）
dilate_kernel = cv2.getStructuringElement(
    cv2.MORPH_RECT, (DILATE_PX * 2 + 1, DILATE_PX * 2 + 1)
)

# --- 画像処理 ---
for img_name in IMAGES:
    src_path = IMG_DIR / img_name
    dst_path = OUT_DIR / img_name
    rows = groups.get(img_name, [])

    if not src_path.exists():
        print(f'スキップ (ファイルなし): {img_name}')
        continue

    # 翻訳対象がない画像はそのままコピー
    if not rows:
        shutil.copy2(src_path, dst_path)
        print(f'コピー (翻訳なし): {img_name}')
        continue

    print(f'処理中: {img_name} ({len(rows)}箇所) ...')

    # 元画像をOpenCV(BGR)とPIL(RGB)の両方で読み込む
    img_bgr = cv2.imread(str(src_path))
    if img_bgr is None:
        # グレースケール PNG を RGB に変換して再試行
        try:
            pil_img = Image.open(src_path).convert('RGB')
            img_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        except Exception as e:
            print(f'  ❌ 読み込みエラー: {img_name} ({e})')
            continue
    IH, IW = img_bgr.shape[:2]
    img_rgb = img_bgr[:, :, ::-1].copy()  # BGR→RGB

    # --- ① マスク生成（白=消去対象）+ DILATE で膨張 ---
    mask = np.zeros((IH, IW), dtype=np.uint8)
    for row in rows:
        x = int(row['x'])
        y = int(row['y'])
        w = int(row['w'])
        h = int(row['h'])
        x1 = max(0, x - MASK_PAD)
        y1 = max(0, y - MASK_PAD)
        x2 = min(IW, x + w + MASK_PAD)
        y2 = min(IH, y + h + MASK_PAD)
        mask[y1:y2, x1:x2] = 255

    # DILATE: 文字のかすれ・アンチエイリアス部分まで確実にマスク
    mask = cv2.dilate(mask, dilate_kernel, iterations=1)

    # --- ② cv2.inpaint でテキスト消去 ---
    inpainted_bgr = cv2.inpaint(img_bgr, mask, INPAINT_R, cv2.INPAINT_TELEA)
    inpainted_rgb = inpainted_bgr[:, :, ::-1].copy()

    result_pil = Image.fromarray(inpainted_rgb).convert('RGBA')

    # --- ③ 翻訳テキストを描画（背景透明）---
    text_layer = Image.new('RGBA', result_pil.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)

    for row in rows:
        x = int(row['x'])
        y = int(row['y'])
        w = int(row['w'])
        h = int(row['h'])
        text = row['翻訳文言']

        # --- フォントサイズ決定 ---
        # font_size_px 列がある場合はそれを優先（元画像のフォントサイズに近い）
        fp_raw = row.get('font_size_px', '0')
        try:
            fp_int = int(fp_raw) if fp_raw else 0
        except ValueError:
            fp_int = 0

        if fp_int > 0:
            # OCR から推定したサイズを基準に、bbox に収まるかチェックして調整
            base_fs = font_size_from_ocr(fp_int, h)
            font = get_font(False, base_fs)
            lines_text = text.split('\n')
            bboxes = [font.getbbox(l) for l in lines_text]
            tw = max(b[2] - b[0] for b in bboxes)
            th = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
            # bbox に収まらない場合は小さくする（最大5段階縮小）
            for _ in range(5):
                if tw <= w + TEXT_PAD * 2 and th <= h + TEXT_PAD * 2:
                    break
                base_fs = max(7, base_fs - 1)
                font = get_font(False, base_fs)
                bboxes = [font.getbbox(l) for l in lines_text]
                tw = max(b[2] - b[0] for b in bboxes)
                th = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
        else:
            # font_size_px がない場合は bbox フィットで決定
            font, base_fs = best_font_size(text, w + TEXT_PAD * 2, h + TEXT_PAD * 2)

        # --- 文字色決定（背景輝度から自動）---
        region = img_rgb[
            max(0, y):min(IH, y + h),
            max(0, x):min(IW, x + w)
        ]
        if region.size > 0:
            lum = (0.299 * np.median(region[:, :, 0]) +
                   0.587 * np.median(region[:, :, 1]) +
                   0.114 * np.median(region[:, :, 2]))
            fg = (255, 255, 255, 255) if lum < 100 else (20, 20, 20, 255)
        else:
            fg = (20, 20, 20, 255)

        # --- テキスト描画（中央揃え）---
        lines_text = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines_text]
        total_h = sum(b[3] - b[1] for b in bboxes) + (len(lines_text) - 1) * 2
        cy = y + max(0, (h - total_h) // 2)

        for line, bbox in zip(lines_text, bboxes):
            lw = bbox[2] - bbox[0]
            cx = x + max(0, (w - lw) // 2)
            draw.text((cx, cy), line, font=font, fill=fg)
            cy += (bbox[3] - bbox[1]) + 2

    # --- ④ 合成して保存 ---
    final = Image.alpha_composite(result_pil, text_layer).convert('RGB')
    final.save(dst_path, 'PNG')
    print(f'  ✅ 保存: {dst_path.name}')

print(f'\n🎉 全完了 → {OUT_DIR}')
