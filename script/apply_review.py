#!/usr/bin/env python3
"""
review_results.json の内容を ocr_data.json に反映する。

使い方:
  python3 script/apply_review.py review_results.json
"""

import json
import sys
from pathlib import Path

from ocr_data import load_ocr_data, save_ocr_data


def main():
    if len(sys.argv) < 2:
        print('使い方: python3 script/apply_review.py review_results.json')
        sys.exit(1)

    json_path = Path(sys.argv[1])
    if not json_path.exists():
        print(f'エラー: {json_path} が見つかりません')
        sys.exit(1)

    with open(json_path, encoding='utf-8') as f:
        review = json.load(f)

    rows = load_ocr_data()

    updated = 0
    for row in rows:
        rid = str(row['id'])
        if rid not in review:
            continue

        r = review[rid]

        row['flags']['range_short'] = bool(r.get('range_short'))
        row['flags']['margin_excess'] = bool(r.get('margin_excess'))
        row['flags']['multi_mixed'] = bool(r.get('multi_mixed'))
        row['flags']['ocr_error'] = bool(r.get('ocr_error'))
        row['flags']['translation_error'] = bool(r.get('translation_error'))

        # OCR読み取り修正
        ocr_edit = r.get('ocr_text_edit', '')
        if ocr_edit and r.get('ocr_error'):
            row['ocr_text'] = ocr_edit

        # 翻訳文言修正
        trans_edit = r.get('translation_edit', '')
        if trans_edit and r.get('translation_error'):
            row['translation'] = trans_edit

        # その他列
        other = r.get('other', '')
        if r.get('unnecessary') and '不要' not in other:
            other = '不要' if not other else other
        if other:
            row['other'] = other

        updated += 1

    save_ocr_data(rows)

    print(f'ocr_data.json を更新しました: {updated} 行')


if __name__ == '__main__':
    main()
