# 翻訳ルール

## 文字種別の変換先

| 文字種 | 変換先 |
|---|---|
| カタカナ | 英語（例：ユーザー → User） |
| 漢字・ひらがな | ベトナム語 |
| アルファベット・数字 | そのまま |
| ノイズ・記号のみ | `不要` に設定 |

## ナレッジ参照

ユーザーが用語辞書・背景資料等を指定した場合、翻訳前に読み込んで反映する:

1. 用語辞書の該当用語はそのまま採用（一貫性の確保）
2. プロジェクト背景・文脈を踏まえて適切な訳語を選択
3. 固有名詞はそのまま残す
4. ナレッジにない用語は文脈から翻訳し、新規用語をユーザーに報告

## 複数混在クロップの自動分割

OCRの行グルーピングが別々のテキストを1行に結合してしまう場合:

```
1. review.html で「複数混在」チェック → JSON保存
2. python3 script/split_multi_crops.py review_results.json
   → 元画像の該当領域を GCP Vision API で再OCR
   → word 単位の BBOX からテキストクラスタを自動検出
   → 各クラスタごとに新行を ocr_data.json に追加 + 新クロップ生成
3. 新行に翻訳文言を入力
4. STEP 5〜7 を再実行
5. python3 script/generate_review_data.py で review_data.js 再生成
```

一括実行:
```bash
python3 script/repair_and_rebuild.py review_results.json
```

## bbox 修正時のクロップ再生成

`ocr_data.json` の `bbox` を修正しても、`images_ocr/{ID}.png` は自動更新されない。
bbox を変更した場合は以下でクロップを手動再生成する:

```python
python3 -c "
from PIL import Image
import json

with open('ocr_data.json') as f:
    data = json.load(f)

target_id = 228  # 再生成したいID
row = next(r for r in data['rows'] if r['id'] == target_id)
bbox = row['bbox']

img = Image.open(f'images/{row[\"image_name\"]}')
margin = 3  # 余白過剰の場合は小さめに。通常は 6（CROP_MARGIN）
x, y, w, h = bbox['x'], bbox['y'], bbox['w'], bbox['h']
left = max(0, x - margin)
top = max(0, y - margin)
right = min(img.width, x + w + margin)
bottom = min(img.height, y + h + margin)

crop = img.crop((left, top, right, bottom))
crop.save(f'images_ocr/{target_id}.png')
print(f'クロップ再生成: ({left},{top},{right},{bottom}) size={crop.size}')
"
```

クロップ再生成後は STEP 5〜7 を再実行して `images_vn/` を更新する。

> **注意**: `inpaint_crops.py` / `translate_crops.py` / `composite_images.py` は
> `ocr_data.json` の `bbox` を使って合成位置を決定するが、クロップ画像自体は再生成しない。
