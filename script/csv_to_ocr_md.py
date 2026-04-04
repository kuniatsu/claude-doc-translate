#!/usr/bin/env python3
"""
OCR.csv → OCR.md 変換スクリプト（移行用・一回限り）

処理内容:
  1. OCR.csv を読み込み
  2. 翻訳が必要 の行: images_ocr/{ID}.png を生成
  3. 各クロップを自動解析（余白大・複数キーワード・英数のみ）
  4. OCR.md に Markdown テーブルとして出力

OCR.md テーブル形式:
| ID | 画像名 | クロップ | 指摘 | OCR読み取り文言 | 翻訳文言 | conf | x | y | w | h | font_size_px |

- クロップ: ![](images_ocr/{ID}.png) または 空欄
- 指摘: 不要 / 不要（英数のみ）/ ⚠️余白大(NN%) / ⚠️複数キーワード可能性(N領域) / 空欄
"""

import csv
import re
from pathlib import Path

try:
    from PIL import Image
    import numpy as np
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    print('⚠️  PIL/numpy が使えないため画像解析をスキップします')

SCRIPT_DIR  = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
CSV_PATH    = PROJECT_DIR / 'OCR.csv'
IMG_DIR     = PROJECT_DIR / 'images'
CROPS_DIR   = PROJECT_DIR / 'images_ocr'
OUT_MD      = PROJECT_DIR / 'OCR.md'

CROP_MARGIN = 3   # クロップ周囲の余白(px)

# --- 解析閾値 ---
MARGIN_RATIO_TOTAL = 0.40   # 左右余白合計 / 幅 がこれ以上なら余白大
MARGIN_RATIO_SINGLE = 0.35  # 片側余白 / 幅 がこれ以上なら余白大
GAP_RATIO = 0.12            # 内部ギャップ / 幅 がこれ以上なら複数キーワード候補
GAP_MIN_PX = 15             # ギャップの最小ピクセル数


def has_japanese(text: str) -> bool:
    return bool(re.search(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]', text))


def analyze_crop(crop_img) -> str:
    """
    クロップ画像を解析して指摘文字列を返す。
    問題なければ空文字を返す。
    優先度: 余白大 > 複数キーワード
    """
    if not PIL_AVAILABLE:
        return ''

    W, H = crop_img.size
    if W < 4 or H < 4:
        return ''

    gray = crop_img.convert('L')
    import numpy as np
    arr = np.array(gray)

    # テキストピクセル = 輝度 < 200
    dark = arr < 200

    # 列ごとの暗ピクセル数（水平射影）
    col_proj = dark.sum(axis=0)

    text_cols = np.where(col_proj > 0)[0]
    if len(text_cols) == 0:
        return ''  # テキスト検出なし

    left_margin  = int(text_cols[0])
    right_margin = int(W - 1 - text_cols[-1])
    total_margin = left_margin + right_margin

    # --- 余白大チェック ---
    if W > 0 and (
        total_margin / W > MARGIN_RATIO_TOTAL
        or max(left_margin, right_margin) / W > MARGIN_RATIO_SINGLE
    ):
        pct = int(total_margin / W * 100)
        return f'⚠️余白大({pct}%)'

    # --- 複数キーワードチェック ---
    # テキスト範囲内のギャップ（連続する空列）の最大長を調べる
    text_range = col_proj[text_cols[0]:text_cols[-1] + 1]
    max_gap = 0
    cur_gap = 0
    for v in text_range:
        if v == 0:
            cur_gap += 1
            if cur_gap > max_gap:
                max_gap = cur_gap
        else:
            cur_gap = 0

    gap_threshold = max(W * GAP_RATIO, GAP_MIN_PX)
    if max_gap > gap_threshold:
        # テキスト領域の数を数える
        regions = 0
        in_region = False
        for v in col_proj:
            if v > 0 and not in_region:
                regions += 1
                in_region = True
            elif v == 0:
                in_region = False
        if regions >= 2:
            return f'⚠️複数キーワード可能性({regions}領域)'

    return ''


def generate_crop_and_analyze(img_path: Path, x: int, y: int, w: int, h: int,
                               crop_path: Path) -> tuple[bool, str]:
    """
    元画像からクロップを生成して保存し、解析結果を返す。
    戻り値: (成功フラグ, 指摘文字列)
    """
    if not PIL_AVAILABLE:
        return False, ''
    if not img_path.exists():
        return False, ''
    try:
        with Image.open(img_path) as img:
            iw, ih = img.size
            left   = max(0, x - CROP_MARGIN)
            top    = max(0, y - CROP_MARGIN)
            right  = min(iw, x + w + CROP_MARGIN)
            bottom = min(ih, y + h + CROP_MARGIN)
            crop = img.crop((left, top, right, bottom))
            crop_copy = crop.copy()
        crop_copy.save(crop_path)
        analysis = analyze_crop(crop_copy)
        return True, analysis
    except Exception as e:
        print(f'  クロップエラー ({crop_path.name}): {e}')
        return False, ''


def escape_md(v: str) -> str:
    """Markdown テーブルセル内の | をエスケープ。"""
    return str(v).replace('|', '\\|')


# ============================================================
# メイン処理
# ============================================================

CROPS_DIR.mkdir(exist_ok=True)

with open(CSV_PATH, encoding='utf-8') as f:
    rows = list(csv.DictReader(f))

print(f'OCR.csv 読み込み: {len(rows)} 行')

md_rows = []
saved_crops = 0
skip_errors = []

for r in rows:
    row_id     = r['ID']
    img_name   = r['画像名']
    text       = r['OCR読み取り文言']
    flag       = r['翻訳の有無']

    try:
        x = int(r['位置情報x'])
        y = int(r['位置情報y'])
        w = int(r['位置情報w'])
        h = int(r['位置情報h'])
    except (ValueError, KeyError):
        x = y = w = h = 0

    crop_cell = ''
    shiteki   = ''

    if flag == '翻訳が必要':
        crop_path = CROPS_DIR / f'{row_id}.png'
        img_path  = IMG_DIR / img_name

        ok, analysis = generate_crop_and_analyze(img_path, x, y, w, h, crop_path)

        if ok:
            crop_cell = f'![](images_ocr/{row_id}.png)'
            saved_crops += 1

            # 英数のみチェック（ピクセル解析より先に判定）
            if not has_japanese(text):
                shiteki = '不要（英数のみ）'
            else:
                shiteki = analysis  # 余白大 or 複数KW or 空欄
        else:
            skip_errors.append(f'ID={row_id}: 画像なし ({img_name})')
    else:
        # 翻訳不要行
        shiteki = '不要'

    md_rows.append({
        'ID':           row_id,
        '画像名':        img_name,
        'クロップ':      crop_cell,
        '指摘':          shiteki,
        'OCR読み取り文言': text,
        '翻訳文言':       r.get('翻訳文言', ''),
        'conf':          r.get('conf', ''),
        'x': x, 'y': y, 'w': w, 'h': h,
        'font_size_px':  r.get('font_size_px', ''),
    })

# ============================================================
# OCR.md 書き出し
# ============================================================

HEADER = ('| ID | 画像名 | クロップ | 指摘 | OCR読み取り文言 '
          '| 翻訳文言 | conf | x | y | w | h | font_size_px |')
SEP    = '|---|---|---|---|---|---|---|---|---|---|---|---|'

lines = [HEADER, SEP]
for r in md_rows:
    row_line = (
        f"| {escape_md(r['ID'])} "
        f"| {escape_md(r['画像名'])} "
        f"| {r['クロップ']} "
        f"| {escape_md(r['指摘'])} "
        f"| {escape_md(r['OCR読み取り文言'])} "
        f"| {escape_md(r['翻訳文言'])} "
        f"| {escape_md(r['conf'])} "
        f"| {escape_md(r['x'])} "
        f"| {escape_md(r['y'])} "
        f"| {escape_md(r['w'])} "
        f"| {escape_md(r['h'])} "
        f"| {escape_md(r['font_size_px'])} |"
    )
    lines.append(row_line)

with open(OUT_MD, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines) + '\n')

# ============================================================
# 集計レポート
# ============================================================

total        = len(md_rows)
fuyou        = sum(1 for r in md_rows if r['指摘'] == '不要')
eisu_only    = sum(1 for r in md_rows if '英数のみ' in r['指摘'])
warn_yohaku  = sum(1 for r in md_rows if '余白大' in r['指摘'])
warn_multi   = sum(1 for r in md_rows if '複数キーワード' in r['指摘'])
clean        = sum(1 for r in md_rows if r['クロップ'] and r['指摘'] == '')

print(f'\n✅ OCR.md 出力完了: {total} 行 → {OUT_MD}')
print(f'   クロップ保存: {saved_crops} 件 → {CROPS_DIR}')
print(f'\n--- 集計 ---')
print(f'  翻訳が必要（指摘なし）   : {clean} 件')
print(f'  不要（元から不要）       : {fuyou} 件')
print(f'  不要候補（英数のみ）     : {eisu_only} 件')
print(f'  ⚠️ 余白大              : {warn_yohaku} 件')
print(f'  ⚠️ 複数キーワード可能性 : {warn_multi} 件')
if skip_errors:
    print(f'  エラー（画像なし）: {len(skip_errors)} 件')
    for e in skip_errors:
        print(f'    {e}')
