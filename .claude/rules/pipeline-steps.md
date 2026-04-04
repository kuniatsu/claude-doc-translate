# パイプライン各STEP詳細

## 必須ルール

パイプライン実行時は、作業を開始する前に必ず実行予定の全STEPを一覧表示すること。
STEPを表示する前に作業を開始してはならない。

PDF内の画像をMermaid記法に変換してはならない。精度が低く実用に耐えないため、画像はそのまま `images/` から参照すること。

対象PDFはGlobで自動検索すること。1つしかない場合はユーザーに確認せず即実行する。複数ある場合のみリスト表示して選択を求める。

STEP一覧表示の前に以下の事前チェックを実施し、問題があれば作業を開始せずユーザーに案内すること:
- `script/config.json` が存在し、`GCP_API_KEY` が設定されているか
  - `script/config.json` が存在しない場合: `script/config.example.json` をコピーして自動作成し、ユーザーに `GCP_API_KEY` の入力を案内する
- プロジェクトルートにPDFファイルが存在するか

---

## STEP 1：PDF → 日本語 Markdown + 画像抽出

### 実行

```bash
python3 script/step1_extract.py "翻訳対象.pdf" --output-dir .
```

### 出力

- `01_japanese_formatted.md` — 日本語Markdown
- `images/{画像名}.png` — 抽出画像

### 透明背景の白背景変換

| ケース | pdfimages の出力 | 対策 |
|--------|-----------------|------|
| RGBA/PA モード | 1ファイル（mode=RGBA） | `ensure_white_background()` で白背景合成 |
| RGB本体 + 別ファイルの smask | 2ファイル（RGB + mode=L の smask） | smask をアルファチャンネルとして合成 → 白背景変換 |

### Markdown生成ルール

| ルール | 内容 |
|---|---|
| 目次 | PDFに目次がある場合はそのまま再現。ない場合は自動生成 |
| 見出し階層 | PDFのフォントサイズに基づいて再現 |
| テーブル | pdfplumber の `extract_tables()` で取得し Markdown テーブルに変換 |
| 画像 | pdfimages で抽出し `images/` に保存、`![名前](images/ファイル名)` で挿入 |

### 画像挿入位置の注意点

`pdfimages` CLI はページ内の xy 座標を提供しない。`pdfplumber` の `page.images` で座標を取得し、テキスト行の y 座標と比較して挿入位置を自動計算する。

> **セクションタイトルと画像の「論理的な関係」だけで位置を推測しない。**
> 必ずPDFの実際のレイアウトを確認すること。

---

## STEP 2：日本語MD Claudeレビュー（必須）

STEP 1 で生成した `01_japanese_formatted.md` を元PDFと照合し、品質を検証・修正する。

### 実行方法

Claude Code が `.claude/agents/md-review.md` のプロンプトに従い、PDFを読み取りながらレビュー・修正する。

### レビュー観点

| 観点 | 内容 |
|---|---|
| 目次の整形 | テキスト行として出力された目次をリスト形式に整形 |
| 改ページによる不要な分割 | 同一段落・同一文が改ページをまたいで分割されている場合は結合 |
| 不要な空行 | 改ページ境界で挿入された不要な空行を削除 |
| 見出し階層 | PDF上の見出し構造が正しく再現されているか |
| テーブル構造 | 改ページで分断されたテーブルは結合 |
| 箇条書き | `●`/`○`/`・` 等が適切にインデントされているか |
| 画像位置 | 画像がPDFの実際のレイアウトと同じ位置に挿入されているか |
| 画像のページまたぎ分断 | ページ境界で分割された画像を検出し、同一の図であれば結合して `images/` に保存し直す |

### 修正ルール

- 修正は `01_japanese_formatted.md` に直接適用する（Edit ツール使用）
- テキスト内容の追加・削除・書き換えはしない（レイアウト修正のみ）
- 画像参照パス（`images/xxx.png`）は変更しない

---

## STEP 3：OCR + クロップ生成 + クロップClaudeレビュー

### 実行

```bash
python3 script/ocr_gcp.py
```

### 出力

- `ocr_data.json` — OCR結果（中央データストア）
- `images_ocr/{ID}.png` — 翻訳対象テキストのクロップ画像

### クロップClaudeレビュー（サブエージェント方式・必須）

1. `.claude/agents/crop-review.md` を読み込む
2. `ocr_data.json` から画像名一覧を取得
3. 画像名ごとに Agent tool でサブエージェントを並列起動
4. 結果JSONを集約し `ocr_data.json` に一括更新
5. `multi_mixed` の行を分割（下記参照）

### レビュー後の修正フロー

```
1. レビュー結果を ocr_data.json に反映する
   - Claudeレビューの場合: 結果JSONに基づき ocr_data.json を直接更新
   - 人間レビューの場合: python3 script/apply_review.py review_results.json

2. multi_mixed 行の分割用 review_results.json を生成する
   ※ Claudeレビューで multi_mixed フラグを直接設定した場合:

   python3 -c "
   import json
   with open('ocr_data.json') as f:
       data = json.load(f)
   results = {}
   for row in data['rows']:
       if row['flags']['multi_mixed'] and row['crop']:
           results[str(row['id'])] = {'multi_mixed': True}
   with open('review_results.json', 'w') as f:
       json.dump(results, f, ensure_ascii=False, indent=2)
   "

3. python3 script/split_multi_crops.py review_results.json

4. 分割で生成された新行に翻訳文言を入力する（STEP 4）

5. STEP 5〜7 を実行する
```

---

## STEP 4：翻訳文言入力

Claude Code が `ocr_data.json` の `translation` フィールドにベトナム語・英語訳を入力する。

翻訳ルールの詳細は `.claude/rules/translation-rules.md` を参照。

---

## STEP 5：インペイントクロップ作成

```bash
python3 script/inpaint_crops.py
```

`images_ocr/{ID}.png` から日本語テキストを消去（cv2.inpaint）。
出力: `images_ocr_inpaint/{ID}.png`

---

## STEP 6：翻訳版クロップ作成

```bash
python3 script/translate_crops.py
```

`images_ocr_inpaint/{ID}.png` に翻訳テキストを描画。
出力: `images_ocr_translate/{ID}.png`

---

## STEP 7：images_vn/ 合成

```bash
python3 script/composite_images.py
```

元画像の上に翻訳版クロップを XYWH 座標に合わせて配置。
出力: `images_vn/{画像名}.png`

### クロップ処理の流れ

```
images_ocr/{ID}.png          ← 日本語テキスト入りクロップ
        ↓ cv2.inpaint
images_ocr_inpaint/{ID}.png  ← 背景のみ
        ↓ PIL テキスト描画
images_ocr_translate/{ID}.png ← 翻訳テキスト入り
        ↓ 元画像に貼り付け
images_vn/{画像名}.png        ← 翻訳済み画像（完成）
```

---

## STEP 8：images Claudeレビュー（サブエージェント方式）

1. `.claude/agents/image-review.md` を読み込む
2. `images_vn/` の画像を2-3枚ずつグループ分け
3. グループごとに Agent tool でサブエージェントを並列起動
4. 結果JSONを集約
5. `japanese_remaining` の問題がある場合:
   - `wrongly_excluded` → 該当行を不要から復帰、必要なら分割
   - `missed_by_ocr` → 新行を `ocr_data.json` に追加
   - STEP 5 から再実行
6. 問題がない場合: STEP 9 に進む

### クロップClaudeレビュー（STEP 3）との違い

| 観点 | クロップレビュー（STEP 3） | 画像レビュー（STEP 8） |
|---|---|---|
| 対象 | images_ocr/{ID}.png（クロップ単位） | images_vn/{画像名}.png（画像全体） |
| 目的 | OCR精度・クロップ範囲の検証 | 翻訳漏れ・配置品質の検証 |
| 検出できる問題 | OCR誤り、複数混在、不要行 | 翻訳漏れ、はみ出し、背景不自然 |
| 検出できない問題 | 翻訳漏れ（OCR未検出のテキスト） | OCR誤り（既に翻訳済み） |

---

## STEP 9：ベトナム語 Markdown 生成

Claude Code が `01_japanese_formatted.md` をベトナム語に翻訳し、画像パスを `images_vn/` に変更。
出力: `02_vietnamese.md`

---

## STEP 10：人間レビュー準備（必須）

```bash
python3 script/generate_review_data.py
open review.html
```

> STEP 9 完了後に**必ず実行すること**。省略すると人間が翻訳品質を確認できない。

### review.html の仕様

- テンプレート分離: review.html（雛形固定）+ review_data.js（行データ、画像base64埋め込み）
- サーバー不要: ダブルクリックで開ける
- テーブル表示: クロップ / インペイント / 翻訳版の3列表示
- チェックボックス: 範囲不足 / 余白過剰 / 複数混在 / OCR誤り
- 画像ポップアップ: クロップ画像クリックで全画面拡大
- フィルタ: 要対応のみ / 不要を隠す / 画像名絞り込み / テキスト検索
- 自動保存: チェック状態は localStorage に即時保存
- JSON出力:「保存(JSON)」ボタン → `review_results.json` ダウンロード
- 反映: `python3 script/apply_review.py review_results.json` で ocr_data.json に書き戻し
