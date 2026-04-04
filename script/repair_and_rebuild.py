#!/usr/bin/env python3
"""
レビュー指摘に基づくクロップ修正 → 再ビルド

review_results.json を読み、以下を順番に実行する:
  1. apply_review.py    → OCR.md にチェック状態を反映
  2. split_multi_crops.py → 複数混在クロップを分割（GCP API呼び出し）
  3. 翻訳文言入力       → 新規分割行に翻訳文言を入力（Claude Code が別途実行）
  4. inpaint_crops.py   → 全翻訳対象のインペイントクロップを再生成
  5. translate_crops.py → 全翻訳対象の翻訳版クロップを再生成
  6. composite_images.py → images_vn/ を再合成

使い方:
  python3 script/repair_and_rebuild.py review_results.json
"""

import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent


def run(cmd, desc):
    print(f'\n{"="*60}')
    print(f'  {desc}')
    print(f'{"="*60}')
    result = subprocess.run(cmd, cwd=SCRIPT_DIR.parent)
    if result.returncode != 0:
        print(f'❌ エラー: {desc}')
        sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print('使い方: python3 script/repair_and_rebuild.py review_results.json')
        sys.exit(1)

    json_path = sys.argv[1]

    run(['python3', 'script/apply_review.py', json_path],
        'STEP 1/5: OCR.md にレビュー結果を反映')

    run(['python3', 'script/split_multi_crops.py', json_path],
        'STEP 2/5: 複数混在クロップを分割')

    print(f'\n{"="*60}')
    print(f'  ⚠️  新規分割行の翻訳文言を入力してください')
    print(f'  （Claude Code: OCR.md の翻訳文言が空の行に入力）')
    print(f'{"="*60}')
    print(f'  → 翻訳文言入力後、以下を実行:')
    print(f'    python3 script/inpaint_crops.py')
    print(f'    python3 script/translate_crops.py')
    print(f'    python3 script/composite_images.py')
    print(f'    python3 script/generate_review_data.py')


if __name__ == '__main__':
    main()
