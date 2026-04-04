# PDF翻訳パイプライン — Claude Code 向け指示

## 重要ルール

> **STEP 1〜10 を必ず順番通りに実行すること。**
> テキストを直接翻訳するなどのショートカットは禁止。
> 画像内の日本語テキストも含めて完全にベトナム語化するために、各STEPは省略不可。

## パイプライン開始時の表示（必須）

処理を開始する前に、以下のSTEP一覧テーブルを必ずユーザーに表示すること。

| STEP | 内容 | 実行方法 |
|------|------|----------|
| 事前チェック | APIキー・PDF存在確認 | Claude Code が自動確認 |
| STEP 1 | PDF → 日本語MD + 画像抽出 | python3 script/step1_extract.py |
| STEP 2 | 日本語MD Claudeレビュー | Claude Code が .claude/agents/md-review.md に従い修正 |
| STEP 3 | OCR + クロップ生成 + クロップClaudeレビュー | python3 script/ocr_gcp.py + サブエージェント並列 |
| STEP 4 | 翻訳文言入力 | Claude Code が ocr_data.json に入力 |
| STEP 5 | インペイントクロップ作成 | python3 script/inpaint_crops.py |
| STEP 6 | 翻訳版クロップ作成 | python3 script/translate_crops.py |
| STEP 7 | images_vn/ 合成 | python3 script/composite_images.py |
| STEP 8 | images Claudeレビュー | サブエージェント並列 |
| STEP 9 | ベトナム語 Markdown 生成 | Claude Code が翻訳・作成 |
| STEP 10 | 人間レビュー準備 | python3 script/generate_review_data.py + open review.html |

## 事前チェック（STEP 1 の前に必ず実行）

### 1. Google Cloud Vision API キーの確認

`script/config.json` を読み込み、`GCP_API_KEY` が設定されているか確認する。

- ファイルが存在しない場合: `script/config.example.json` をコピーして `script/config.json` を自動作成する
- `GCP_API_KEY` が空の場合: ユーザーに案内して処理を中断
  > `script/config.json` の `GCP_API_KEY` に発行したキーを設定してください。

### 2. 翻訳対象PDFの確認

プロジェクトフォルダ直下に `.pdf` ファイルが存在するか確認する。

- 0件: ユーザーに配置を案内して中断
- 複数: ファイル一覧を表示し、どのPDFを対象とするか確認

## パイプライン全体像

```
PDF
 ▼ STEP 1: PDF → 日本語MD + images/
 ▼ STEP 2: MDレビュー（PDFと照合し構造修正）
 ▼ STEP 3: OCR + クロップ + クロップレビュー → ocr_data.json
 ▼ STEP 4: 翻訳文言入力
 ▼ STEP 5: インペイントクロップ作成
 ▼ STEP 6: 翻訳版クロップ作成
 ▼ STEP 7: images_vn/ 合成
 ▼ STEP 8: 翻訳済み画像レビュー（問題あれば STEP 5 から再実行）
 ▼ STEP 9: ベトナム語 Markdown 生成
 ▼ STEP 10: 人間レビュー準備（必ず実行）
```

## エージェント

| エージェント | ファイル | 使用STEP |
|------------|---------|---------|
| MDレビュー | .claude/agents/md-review.md | STEP 2 |
| クロップレビュー | .claude/agents/crop-review.md | STEP 3 |
| 画像レビュー | .claude/agents/image-review.md | STEP 8 |

## 詳細ルール参照

- 各STEPの詳細手順: `.claude/rules/pipeline-steps.md`
- 翻訳ルール: `.claude/rules/translation-rules.md`
- データスキーマ: `.claude/rules/ocr-data-schema.md`
