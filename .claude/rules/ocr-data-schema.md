# データスキーマ

## ocr_data.json

パイプラインの中央データストア。全STEPがこのファイルを読み書きする。

```json
{
  "version": 1,
  "rows": [
    {
      "id": 20,
      "image_name": "インフラ構成図.png",
      "crop": "images_ocr/20.png",
      "flags": {
        "range_short": false,
        "margin_excess": false,
        "multi_mixed": false,
        "ocr_error": false,
        "translation_error": false
      },
      "other": "",
      "ocr_text": "エンドユーザ",
      "translation": "Người dùng cuối",
      "conf": 0,
      "bbox": { "x": 1348, "y": 85, "w": 87, "h": 14 },
      "font_size_px": 13
    }
  ]
}
```

## review_results.json

review.html の「保存(JSON)」ボタンが出力するファイル。
`split_multi_crops.py` と `apply_review.py` の入力となる。

```json
{
  "42": {
    "range_short": false,
    "margin_excess": false,
    "multi_mixed": true,
    "ocr_error": false,
    "translation_error": false,
    "other": "",
    "translation": "Dịch vụ bên ngoài",
    "translation_edit": "",
    "ocr_text": "外部サービス"
  },
  "158": {
    "range_short": false,
    "margin_excess": true,
    "ocr_error": true,
    "multi_mixed": false,
    "translation_error": true,
    "other": "",
    "translation": "[Access Token hợp lệ]",
    "translation_edit": "[Access Token hợp lệ - sửa]",
    "ocr_text": "[Access Token正常]"
  }
}
```

- キーは文字列化された ID（`"42"` など）
- `split_multi_crops.py` は `multi_mixed: true` の行のみ処理する
- `apply_review.py` は全フィールドを `ocr_data.json` に書き戻す
- `apply_translation_fix.py` は `translation_error: true` かつ `translation_edit` が非空の行を処理し、翻訳版クロップと images_vn を再生成する
