#!/usr/bin/env python3
"""
IOPaint（LaMaモデル）を使った高品質テキスト置換スクリプト

処理フロー:
  1. OCR.md から翻訳対象の位置情報・翻訳文言を読み込む
     （指摘列に「不要」を含む行はスキップ）
  2. テキスト領域のマスク画像を生成
  3. IOPaint（LaMa）でテキストを消去し背景を自然補完
  4. 翻訳テキストを背景透明で描画
  5. images_vn/ に保存

使い方:
  pip install iopaint
  → OCR.md の「翻訳文言」列を埋める（指摘が空の行のみ）
  → python3 translate_iopaint.py
"""

import os, sys, numpy as np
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
    'ID', '画像名', 'クロップ', '指摘',
    'OCR読み取り文言', '翻訳文言', 'conf',
    'x', 'y', 'w', 'h', 'font_size_px',
]

def _parse_ocr_md(md_path: Path) -> list:
    """OCR.md のテーブル行を dict のリストとして返す。"""
    rows = []
    with open(md_path, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line.startswith('|'):
                continue
            if '---' in line or 'ID' in line.split('|')[1:2]:
                continue
            cells = [c.strip() for c in line.split('|')][1:-1]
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

MASK_PAD = 8   # マスクの余白(px) - 文字の端をしっかり含める
TEXT_PAD = 4   # テキスト描画時の余白(px)


# --- IOPaint チェック ---
try:
    from iopaint.model_manager import ModelManager
    from iopaint.schema import InpaintRequest, HDStrategy, LDMSampler
    IOPAINT_VERSION = 'new'
except ImportError:
    try:
        from lama_cleaner.model_manager import ModelManager
        from lama_cleaner.schema import Config, HDStrategy, LDMSampler
        IOPAINT_VERSION = 'old'
    except ImportError:
        print('❌ IOPaint がインストールされていません')
        print('   pip install iopaint  を実行してください')
        sys.exit(1)

print(f'✅ IOPaint 検出: {IOPAINT_VERSION}')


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


# --- IOPaint モデルロード ---
print('LaMaモデルをロード中... (初回は自動ダウンロード ~200MB)')
model = ModelManager(name='lama', device='cpu')
print('✅ モデルロード完了\n')


# --- OCR.md 読み込み ---
# 翻訳対象: クロップがあり(=元は翻訳が必要)、指摘に「不要」が含まれず、翻訳文言が入力済みの行
groups = defaultdict(list)
for row in _parse_ocr_md(MD_PATH):
    has_crop   = bool(row.get('クロップ', '').strip())
    shiteki    = row.get('指摘', '')
    has_transl = bool(row.get('翻訳文言', '').strip())
    if has_crop and '不要' not in shiteki and has_transl:
        groups[row['画像名']].append(row)

total_translated = sum(len(v) for v in groups.values())
print(f'翻訳対象: {total_translated}件')
if total_translated == 0:
    print('⚠️  OCR.md の「翻訳文言」列が空です。翻訳文を入力してから実行してください。')
    sys.exit(0)

os.makedirs(OUT_DIR, exist_ok=True)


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
        import shutil
        shutil.copy2(src_path, dst_path)
        print(f'コピー (翻訳なし): {img_name}')
        continue

    print(f'処理中: {img_name} ({len(rows)}箇所) ...')

    # 元画像をRGBで読み込み
    img_pil = Image.open(src_path).convert('RGB')
    img_np  = np.array(img_pil)
    IH, IW  = img_np.shape[:2]

    # --- ① マスク生成（白=消去対象, 黒=保持）---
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

    # --- ② IOPaint でインペイント ---
    if IOPAINT_VERSION == 'new':
        config = InpaintRequest(
            hd_strategy=HDStrategy.ORIGINAL,
            hd_strategy_crop_margin=32,
        )
        result_np = model(img_np, mask, config)
    else:
        config = Config(
            hd_strategy=HDStrategy.ORIGINAL,
            hd_strategy_crop_margin=32,
            ldm_steps=20,
        )
        result_np = model(img_np, mask, config)

    result_pil = Image.fromarray(result_np.astype(np.uint8)).convert('RGBA')

    # --- ③ 翻訳テキストを描画（背景透明）---
    text_layer = Image.new('RGBA', result_pil.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)

    for row in rows:
        x = int(row['x'])
        y = int(row['y'])
        w = int(row['w'])
        h = int(row['h'])
        text = row['翻訳文言']

        # 元の背景色から文字色を決定（暗背景→白文字、明背景→黒文字）
        region = img_np[
            max(0, y):min(IH, y+h),
            max(0, x):min(IW, x+w)
        ]
        if region.size > 0:
            lum = 0.299*np.median(region[:,:,0]) + \
                  0.587*np.median(region[:,:,1]) + \
                  0.114*np.median(region[:,:,2])
            fg = (255, 255, 255, 255) if lum < 100 else (20, 20, 20, 255)
        else:
            fg = (20, 20, 20, 255)

        # フォントサイズ自動調整
        font, _ = best_font_size(text, w + TEXT_PAD*2, h + TEXT_PAD*2)

        lines = text.split('\n')
        bboxes = [font.getbbox(l) for l in lines]
        total_h = sum(b[3]-b[1] for b in bboxes) + (len(lines)-1)*2
        cy = y + max(0, (h - total_h) // 2)

        for line, bbox in zip(lines, bboxes):
            lw = bbox[2] - bbox[0]
            cx = x + max(0, (w - lw) // 2)
            draw.text((cx, cy), line, font=font, fill=fg)
            cy += (bbox[3] - bbox[1]) + 2

    # 合成（インペイント済み背景 + テキストレイヤー）
    final = Image.alpha_composite(result_pil, text_layer).convert('RGB')
    final.save(dst_path, 'PNG')
    print(f'  ✅ 保存: {dst_path.name}')

print(f'\n🎉 全完了 → {OUT_DIR}')
