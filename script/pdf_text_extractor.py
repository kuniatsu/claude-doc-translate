"""PDFテキスト・テーブル抽出モジュール - pdfplumberを使用"""

from typing import Optional

import pdfplumber


def extract_text_and_tables(pdf_path: str) -> list[dict]:
    """PDFから各ページのテキストとテーブルを抽出する。

    テーブル領域のテキストは除外し、テーブルはMarkdown用に構造化して返す。
    テキストはフォントサイズ付きの行リストとして返す。
    画像の位置情報（y座標）も取得して返す。

    Args:
        pdf_path: PDFファイルのパス

    Returns:
        ページごとのテキスト・テーブルデータ・画像位置のリスト
    """
    results = []

    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        print(f"  総ページ数: {total_pages}")

        for page in pdf.pages:
            page_number = page.page_number

            try:
                tables_raw = page.find_tables()
                table_bboxes = [t.bbox for t in tables_raw]

                tables = page.extract_tables() or []
                formatted_tables = []
                for i, table in enumerate(tables):
                    if not table:
                        continue
                    ft = _format_table(table)
                    if i < len(table_bboxes):
                        ft["y_position"] = table_bboxes[i][1]
                    else:
                        ft["y_position"] = 9999
                    formatted_tables.append(ft)

                lines = _extract_lines_without_tables(page)

                image_positions = _get_image_positions(page)

                if not lines and not formatted_tables and not image_positions:
                    print(f"  [スキップ] ページ{page_number}: 内容なし")
                    continue

                results.append({
                    "page_number": page_number,
                    "lines": lines,
                    "tables": formatted_tables,
                    "image_positions": image_positions,
                })

                table_count = len(formatted_tables)
                line_count = len(lines)
                print(f"  [抽出] ページ{page_number}: {line_count}行, テーブル{table_count}個")

            except Exception as e:
                print(f"  [警告] ページ{page_number}: 抽出エラー - {e}")
                continue

    return results


def _get_image_positions(page) -> list[dict]:
    """pdfplumber の page.images から画像のy座標と寸法を取得する。

    Returns:
        [{"y": top座標, "width": 幅, "height": 高さ, "index": ページ内連番}, ...]
    """
    positions = []
    page_images = page.images if hasattr(page, 'images') else []
    for i, img in enumerate(page_images):
        positions.append({
            "y": img["top"],
            "width": abs(img["x1"] - img["x0"]),
            "height": abs(img["bottom"] - img["top"]),
        })
    # y座標でソート
    positions.sort(key=lambda p: p["y"])
    return positions


def _extract_lines_without_tables(page) -> list[dict]:
    """テーブル領域を除外し、フォントサイズ付きの行リストを返す。

    Returns:
        [{"text": "行テキスト", "font_size": 最大フォントサイズ}, ...]
    """
    table_bboxes = [table.bbox for table in page.find_tables()]

    chars = page.chars
    if table_bboxes:
        chars = [
            c for c in chars
            if not _char_in_any_bbox(c, table_bboxes)
        ]

    if not chars:
        return []

    # 文字をY座標（top）でグループ化して行にする
    lines = _group_chars_into_lines(chars)
    return lines


def _char_in_any_bbox(char: dict, bboxes: list[tuple]) -> bool:
    """文字がいずれかのバウンディングボックス内にあるか判定する。"""
    cx = (char["x0"] + char["x1"]) / 2
    cy = (char["top"] + char["bottom"]) / 2
    for bbox in bboxes:
        x0, top, x1, bottom = bbox
        if x0 <= cx <= x1 and top <= cy <= bottom:
            return True
    return False


def _group_chars_into_lines(chars: list[dict]) -> list[dict]:
    """文字をY座標でグループ化し、行テキストと最大フォントサイズを返す。"""
    # スペースのみの文字を除外（フォントサイズ誤検出の原因になる）
    chars = [c for c in chars if c["text"].strip()]

    if not chars:
        return []

    # topでソートしてグループ化（同一行の判定は2pt以内）
    sorted_chars = sorted(chars, key=lambda c: (c["top"], c["x0"]))

    lines = []
    current_line_chars = [sorted_chars[0]]
    current_top = sorted_chars[0]["top"]

    for char in sorted_chars[1:]:
        if abs(char["top"] - current_top) <= 3:
            current_line_chars.append(char)
        else:
            line = _build_line(current_line_chars)
            if line:
                lines.append(line)
            current_line_chars = [char]
            current_top = char["top"]

    # 最後の行
    line = _build_line(current_line_chars)
    if line:
        lines.append(line)

    return lines


def _build_line(chars: list[dict]) -> Optional[dict]:
    """文字リストから行データを構築する。"""
    sorted_by_x = sorted(chars, key=lambda c: c["x0"])
    text = "".join(c["text"] for c in sorted_by_x).strip()

    if not text:
        return None

    max_font_size = max(c.get("size", 11.0) for c in sorted_by_x)
    y_position = min(c["top"] for c in sorted_by_x)
    x_position = sorted_by_x[0]["x0"]

    return {
        "text": text,
        "font_size": max_font_size,
        "y_position": y_position,
        "x_position": x_position,
    }


def _format_table(table: list[list]) -> dict:
    """生のテーブルデータを構造化された辞書に変換する。"""
    if not table or len(table) < 1:
        return {"headers": [], "rows": []}

    cleaned_table = [
        [_clean_cell(cell) for cell in row]
        for row in table
    ]

    return {
        "headers": cleaned_table[0],
        "rows": cleaned_table[1:],
    }


def _clean_cell(cell) -> str:
    """セルの値をクリーンな文字列に変換する。"""
    if cell is None:
        return ""
    return str(cell).strip().replace("\n", " ")
