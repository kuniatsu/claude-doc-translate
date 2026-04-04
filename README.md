# PDF翻訳パイプライン

日本語PDFドキュメントを、テキスト・図解画像ともにベトナム語に翻訳する自動化パイプライン。
Python + GCP Vision API + Claude Code で全工程を実行する。

---

## 前提条件

- Claude Code（CLIまたはIDE拡張）がインストール済みであること
- Claudeアカウントを持っていること

---

## クイックスタート

### 1. リポジトリ取得

```bash
git clone git@github.com:kuniatsu/claude-doc-translate.git
cd claude-doc-translate
```

### 2. 環境構築

```bash
# Python ライブラリ
pip install pdfplumber opencv-python Pillow numpy pdf2image

# PDF画像抽出（Poppler）
brew install poppler    # macOS
# apt install poppler-utils  # Ubuntu/Debian
```

### 3. GCP Vision API セットアップ

1. [Google Cloud Console](https://console.cloud.google.com/) でプロジェクト作成
2. Cloud Vision API を有効化
3. 請求アカウントを設定（月1,000リクエストまで無料）
4. APIキーを発行
5. `script/config.json` に保存:
   ```json
   {"GCP_API_KEY": "AIzaSy..."}
   ```

### 4. 翻訳対象PDFを配置

翻訳したい日本語PDFをプロジェクトフォルダ直下にコピーする。

```bash
cp /path/to/翻訳したい文書.pdf .
```

### 5. Claude Codeで実行

Cursorを立ち上げてプロジェクトファイルを開く

ターミナルを開く
   Mac: ⌘+J

Claude Code立ち上げ
初回
```bash 
claude 
```

複数回実施してる場合
```bash 
claude --dangerously-skip-permissions
```

プロンプト:
```
プロジェクトファイル内のPDFを翻訳してください。
```

### 6. 成果物の確認

翻訳が完了すると以下が生成される:

- `02_vietnamese.md` — ベトナム語Markdown
- `images_vn/` — 翻訳済み画像
- `review.html` — ブラウザで開いて翻訳品質をレビュー

### 7. 人間レビュー後の修正

review.htmlで問題を発見した場合、JSONを保存してClaudeに修正を依頼する:

```
@review_results.json を作成しました。指摘に従って修正お願いします。
```

---

## パイプライン概要

| STEP | 内容 |
|------|------|
| 事前チェック | APIキー・PDF存在確認 |
| STEP 1 | PDF → 日本語Markdown + 画像抽出 |
| STEP 2 | 日本語MDレビュー（PDFと照合し構造修正） |
| STEP 3 | OCR + クロップ生成 + クロップレビュー |
| STEP 4 | 翻訳文言入力 |
| STEP 5 | インペイントクロップ作成 |
| STEP 6 | 翻訳版クロップ作成 |
| STEP 7 | 翻訳済み画像合成 |
| STEP 8 | 翻訳済み画像レビュー |
| STEP 9 | ベトナム語Markdown生成 |
| STEP 10 | 人間レビュー準備 |

---

## ファイル構成

### プロジェクトルート

| ファイル | 説明 |
|---------|------|
| `{翻訳対象}.pdf` | 翻訳元の日本語PDF |
| `01_japanese_formatted.md` | 日本語版Markdown（STEP 1 出力） |
| `02_vietnamese.md` | ベトナム語版Markdown（STEP 9 出力） |
| `ocr_data.json` | OCR結果 + 翻訳文言（全STEPの中央データストア） |
| `review.html` | レビューUI雛形（固定ファイル） |
| `review_data.js` | レビューデータ（STEP 10 で毎回再生成） |
| `review_results.json` | 人間レビュー結果（ブラウザからダウンロード） |
| `CLAUDE.md` | Claude Code 向けパイプライン実行指示 |

### 画像ディレクトリ

| ディレクトリ | 説明 |
|------------|------|
| `images/` | PDFから抽出した元画像（STEP 1 出力） |
| `images_ocr/` | OCRクロップ画像（STEP 3 出力） |
| `images_ocr_inpaint/` | インペイント済みクロップ（STEP 5 出力） |
| `images_ocr_translate/` | 翻訳テキスト描画済みクロップ（STEP 6 出力） |
| `images_vn/` | 翻訳済み完成画像（STEP 7 出力） |

### script/

| ファイル | 説明 |
|---------|------|
| `config.json` | GCP APIキー設定 |
| `step1_extract.py` | STEP 1: PDF → 画像 + 日本語Markdown |
| `pdf_text_extractor.py` | テキスト・テーブル抽出（pdfplumber） |
| `md_formatter.py` | Markdown整形 |
| `ocr_gcp.py` | STEP 3: GCP OCR + クロップ生成 |
| `ocr_data.py` | ocr_data.json 読み書き + 共通ユーティリティ |
| `inpaint_crops.py` | STEP 5: クロップからインペイント生成 |
| `translate_crops.py` | STEP 6: インペイントに翻訳テキスト描画 |
| `composite_images.py` | STEP 7: 翻訳版クロップを元画像に合成 |
| `generate_review_data.py` | STEP 10: review_data.js 生成 |
| `apply_review.py` | review_results.json → ocr_data.json 反映 |
| `split_multi_crops.py` | 複数混在クロップの自動分割（GCP API再OCR） |
| `repair_and_rebuild.py` | レビュー指摘の一括修正 |

### .claude/

| ファイル | 説明 |
|---------|------|
| `agents/md-review.md` | STEP 2: 日本語MDレビュー エージェント |
| `agents/crop-review.md` | STEP 3: クロップレビュー エージェント |
| `agents/image-review.md` | STEP 8: 翻訳済み画像レビュー エージェント |
| `rules/pipeline-steps.md` | 各STEPの詳細手順 |
| `rules/translation-rules.md` | 翻訳ルール（文字種別の変換先等） |
| `rules/ocr-data-schema.md` | ocr_data.json / review_results.json のスキーマ |

---

## 外部API

| API | 用途 | 費用 |
|---|---|---|
| Google Cloud Vision API | 画像内の日本語OCR | 月1,000回まで無料 |

## フォント

| OS | ベトナム語対応フォント |
|---|---|
| macOS | `/System/Library/Fonts/Supplemental/Arial.ttf`（標準搭載） |
| Ubuntu | `sudo apt install fonts-lato` |

---

## 注意事項

- `script/config.json`（GCP APIキー）は `.gitignore` で除外されています。各自で作成してください。
- 翻訳対象のPDFも `.gitignore` で除外されています。プロジェクトルートに配置してください。
- 実行ごとに生成される成果物（`01_japanese_formatted.md`, `02_vietnamese.md`, `images/` 等）も除外されています。
