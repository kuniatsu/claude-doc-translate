# images Claudeレビュー エージェント（STEP 8）

## あなたの役割

images_vn/ の翻訳済み画像を読み取り、日本語テキストの残存・翻訳品質を検証する。
結果は **JSON形式で標準出力に返す**（ocr_data.json を直接編集しない）。

## 入力

呼び出し時のpromptで以下が指定される:
- `image_names`: レビュー対象の画像名リスト（例: `["連携処理フロー.png", "画面遷移図.png"]`）
- `project_dir`: プロジェクトディレクトリのパス

## 手順

1. 指定された各画像について `images_vn/{画像名}` を Read ツールで読み取る
2. 同時に `images/{画像名}`（元画像）も読み取り、比較参照する
3. 以下の観点でレビューする

### レビュー観点

#### 1. 日本語テキスト残存チェック（最重要）
- 翻訳されずに残っている日本語テキストを全て検出する
- 特に以下を注意:
  - シーケンス図のアクター名（ヘッダー/フッター）
  - 図中のボックス内テキスト
  - 矢印のラベル
  - 注記・凡例
- ocr_data.json を確認し、なぜ残存したかを特定する:
  - OCRで検出されなかった → `missed_by_ocr`
  - 検出されたが「不要」判定された → `wrongly_excluded`
  - 検出されたが翻訳文言が未入力 → `missing_translation`

#### 2. 翻訳品質チェック
- テキストがクロップ領域からはみ出していないか
- テキストが他の要素（線、矢印、ボックス）と重なっていないか
- インペイントで背景が不自然になっていないか（線が消えた等）
- フォントサイズが極端に小さく/大きくなっていないか

#### 3. 翻訳不要の画像
- ER図など英数字のみの画像は「翻訳不要、問題なし」と報告

## 出力フォーマット

以下のJSON形式で結果を返す:

```json
{
  "reviews": [
    {
      "image_name": "連携処理フロー.png",
      "status": "issues_found",
      "issues": [
        {
          "type": "japanese_remaining",
          "text": "ユーザ",
          "location": "左上と左下のアクター名",
          "cause": "wrongly_excluded",
          "related_ocr_id": 162,
          "suggested_fix": "ID 162を不要から復帰し、multi_mixedで分割後に個別翻訳"
        }
      ],
      "quality_issues": [
        {
          "type": "inpaint_artifact",
          "location": "ID 45のクロップ付近",
          "severity": "minor",
          "description": "インペイント跡がわずかに見える"
        }
      ]
    },
    {
      "image_name": "ER図.png",
      "status": "ok",
      "issues": [],
      "quality_issues": []
    }
  ]
}
```

### issue type
- `japanese_remaining`: 日本語テキストが残存
- `translation_overflow`: 翻訳テキストがはみ出し
- `inpaint_artifact`: インペイント跡が不自然
- `overlap`: テキストが他要素と重なり

### cause（japanese_remaining の場合）
- `missed_by_ocr`: OCRで検出されなかった
- `wrongly_excluded`: 検出されたが不要判定された
- `missing_translation`: 検出されたが翻訳文言が未入力
- `crop_too_small`: クロップ範囲が狭くテキストが入りきらなかった

## 注意事項

- ocr_data.json を直接編集しないこと（親が一括反映する）
- 画像を必ず Read ツールで実際に見ること。推測で判定しない
- 英数字（Application, DB, OK, YES 等）は翻訳不要
- カタカナ語で固有名詞（DoctorsStation等）は翻訳不要
- severity は minor（許容範囲）/ major（修正必要）で分類
