#!/usr/bin/env python3
"""Step 1: PDFからテキスト・画像を抽出し、日本語版Markdownを生成する

どんなPDFでも同じコマンドで動く汎用版。
画像は pdfimages -list のメタデータを使って自動命名・ページ番号取得する。

依存:
  pdfplumber  (pip install pdfplumber)
  pdfimages   (poppler-utils / Ubuntu: apt install poppler-utils)
  PIL         (pip install Pillow)
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image as PILImage

from pdf_text_extractor import extract_text_and_tables
from md_formatter import format_to_markdown


def ensure_white_background(img):
    """透明背景の画像を白背景RGBに変換する。

    RGBA/PA/LA モードの画像は透明部分が黒になるため、
    白背景の上に合成してRGBに変換する。
    """
    if img.mode in ('RGBA', 'PA'):
        if img.mode == 'PA':
            img = img.convert('RGBA')
        background = PILImage.new('RGB', img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[3])
        return background
    elif img.mode == 'LA':
        background = PILImage.new('L', img.size, 255)
        background.paste(img, mask=img.split()[1])
        return background.convert('RGB')
    elif img.mode == 'L':
        return img.convert('RGB')
    elif img.mode != 'RGB':
        return img.convert('RGB')
    return img


def parse_pdfimages_list(pdf_path: str) -> list[dict]:
    """pdfimages -list を実行してメタデータを取得する。

    Returns:
        [{"num": 0, "page": 4, "type": "image", "width": 1409, "height": 1210}, ...]
    """
    result = subprocess.run(
        ["pdfimages", "-list", pdf_path],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"  [警告] pdfimages -list エラー: {result.stderr.strip()}")
        return []

    entries = []
    for line in result.stdout.strip().split('\n'):
        # ヘッダー行と区切り行をスキップ
        line = line.strip()
        if not line or line.startswith('page') or line.startswith('---'):
            continue
        parts = line.split()
        if len(parts) < 7:
            continue
        try:
            entries.append({
                "page": int(parts[0]),
                "num": int(parts[1]),
                "type": parts[2],      # "image" or "smask"
                "width": int(parts[3]),
                "height": int(parts[4]),
            })
        except (ValueError, IndexError):
            continue

    return entries


def extract_images_pdfimages(pdf_path: str, output_dir: str) -> list[dict]:
    """pdfimages CLI を使って PDF から画像を抽出する（汎用版）。

    画像は image_001.png, image_002.png, ... と連番命名する。
    smask は RGB本体と合成して白背景変換する。

    Returns:
        抽出された画像のメタデータリスト
    """
    os.makedirs(output_dir, exist_ok=True)
    tmp_prefix = os.path.join(output_dir, "_tmp_img")

    # pdfimages -list でメタデータ取得
    list_entries = parse_pdfimages_list(pdf_path)

    # pdfimages -png で全画像を抽出
    result = subprocess.run(
        ["pdfimages", "-png", pdf_path, tmp_prefix],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"  [警告] pdfimages エラー: {result.stderr.strip()}")

    tmp_files = sorted(Path(output_dir).glob("_tmp_img-*.png"))
    print(f"  pdfimages が {len(tmp_files)} 件の画像を生成しました")

    # -list の num と抽出ファイルの連番を対応付ける
    # _tmp_img-000.png → num=0, _tmp_img-001.png → num=1, ...
    num_to_entry = {e["num"]: e for e in list_entries}
    num_to_path = {}
    for tmp_path in tmp_files:
        match = re.search(r'-(\d+)\.png$', tmp_path.name)
        if match:
            num_to_path[int(match.group(1))] = tmp_path

    # smask のペアリング: smask エントリの直前の image エントリがRGB本体
    smask_for_num = {}  # image_num → smask_path
    for entry in list_entries:
        if entry["type"] == "smask":
            # 同じページで直前の image を探す
            for prev in list_entries:
                if (prev["type"] == "image"
                        and prev["page"] == entry["page"]
                        and prev["width"] == entry["width"]
                        and prev["height"] == entry["height"]
                        and prev["num"] < entry["num"]):
                    if entry["num"] in num_to_path:
                        smask_for_num[prev["num"]] = num_to_path[entry["num"]]

    # image エントリのみ処理（smask は単独では処理しない）
    extracted = []
    img_counter = 1

    for entry in list_entries:
        if entry["type"] != "image":
            continue
        num = entry["num"]
        tmp_path = num_to_path.get(num)
        if tmp_path is None:
            continue

        dest_name = f"image_{img_counter:03d}.png"
        dest_path = Path(output_dir) / dest_name
        img = PILImage.open(tmp_path)

        # smask があれば合成
        smask_path = smask_for_num.get(num)
        if smask_path is not None:
            smask = PILImage.open(smask_path).convert('L')
            img = img.convert('RGBA')
            img.putalpha(smask)
            smask.close()
            print(f"  [smask合成+白背景] {tmp_path.name} → {dest_name}")

        # 白背景変換
        img_rgb = ensure_white_background(img)

        # 背景が黒でないか検証
        pixels = img_rgb.load()
        w, h = img_rgb.size
        corners = [pixels[0, 0], pixels[w-1, 0], pixels[0, h-1], pixels[w-1, h-1]]
        avg_brightness = sum(sum(c) / 3 for c in corners) / 4
        if avg_brightness < 10:
            print(f"  [警告] {dest_name}: 背景が黒い可能性あり（四隅平均輝度={avg_brightness:.0f}）")

        img_rgb.save(dest_path, "PNG")
        if img_rgb is not img:
            img_rgb.close()
        img.close()

        action = "smask合成" if smask_path else ("変換" if img.mode != 'RGB' else "抽出")
        print(f"  [{action}] {tmp_path.name} → {dest_name} (p.{entry['page']}, {entry['width']}x{entry['height']})")

        extracted.append({
            "page": entry["page"],
            "filename": dest_name,
            "path": str(dest_path),
            "width": entry["width"],
            "height": entry["height"],
        })
        img_counter += 1

    # 一時ファイル削除
    for tmp_path in tmp_files:
        try:
            tmp_path.unlink()
        except OSError:
            pass

    return extracted


def build_images_metadata(extracted: list[dict]) -> list[dict]:
    """md_formatter が期待する形式にメタデータを整形する。"""
    return [
        {"page": e["page"], "filename": e["filename"], "path": e["path"],
         "width": e.get("width", 0), "height": e.get("height", 0)}
        for e in extracted
    ]


def main():
    args = _parse_args()
    pdf_path = args.pdf

    if not os.path.exists(pdf_path):
        print(f"エラー: ファイルが見つかりません: {pdf_path}")
        sys.exit(1)

    output_dir = args.output_dir
    output_file = os.path.join(output_dir, "01_japanese_formatted.md")
    images_dir = os.path.join(output_dir, "images")

    print("=== Step 1: PDF抽出・日本語MD生成 ===")
    print(f"入力: {pdf_path}")
    print(f"出力: {output_file}")
    print(f"画像: {images_dir}")
    print()

    print("[1/3] 画像抽出中...")
    extracted = extract_images_pdfimages(pdf_path, images_dir)
    images_metadata = build_images_metadata(extracted)
    print(f"  → {len(images_metadata)} 枚の画像を抽出\n")

    print("[2/3] テキスト・テーブル抽出中...")
    pages_data = extract_text_and_tables(pdf_path)
    print(f"  → {len(pages_data)} ページのデータを抽出\n")

    print("[3/3] Markdown整形中...")
    markdown = format_to_markdown(pages_data, images_metadata)
    print()

    os.makedirs(output_dir, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(markdown)

    print("=== 完了 ===")
    print(f"出力ファイル: {output_file}")
    print(f"抽出画像数:   {len(images_metadata)}")
    print(f"処理ページ数: {len(pages_data)}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="PDFからテキスト・画像を抽出し、日本語版Markdownを生成する"
    )
    parser.add_argument("pdf", help="翻訳対象のPDFファイルパス")
    parser.add_argument(
        "--output-dir",
        default=".",
        help="出力ディレクトリ（デフォルト: カレントディレクトリ）",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
