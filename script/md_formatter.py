"""Markdownフォーマッターモジュール - 抽出データをMarkdownに整形する（Pure Python）

フォントサイズに基づいて見出し階層を自動検出する。
"""

import re


def format_to_markdown(
    pages_data: list[dict],
    images_metadata: list[dict],
) -> str:
    """抽出データをMarkdownに整形する。

    テキスト行・テーブル・画像をPDF上のy座標順に配置する。
    ページ間の水平線は挿入しない。

    Args:
        pages_data: ページごとの行データ（font_size付き）・テーブルデータ・画像位置
        images_metadata: 抽出された画像のメタデータ

    Returns:
        整形されたMarkdown文字列
    """
    heading_sizes = _detect_heading_sizes(pages_data)
    base_x = _detect_base_x(pages_data, heading_sizes)
    images_by_page = _group_images_by_page(images_metadata)
    sections = []

    for page in pages_data:
        page_num = page["page_number"]
        lines = page.get("lines", [])
        tables = page["tables"]
        image_positions = page.get("image_positions", [])
        page_images = images_by_page.get(page_num, [])

        # y座標付きの要素リストを構築し、y座標順にソートする
        elements = []  # [(y, type, content), ...]

        # テキスト行: 各行のy座標を保持
        if lines:
            joined_lines = _join_broken_lines(lines)
            for line in joined_lines:
                heading_level = _get_heading_level(line["font_size"], heading_sizes)
                text = line["text"].strip()
                if not text:
                    continue
                if heading_level > 0:
                    prefix = "#" * heading_level
                    md_text = f"{prefix} {text}"
                else:
                    x = line.get("x_position", 0)
                    indent = _calc_indent(x, base_x, line.get("font_size", 11.0))
                    md_text = indent + text
                y = line.get("y_position", 0)
                elements.append((y, "text", md_text))

        # テーブル: y_position を使用
        for table in tables:
            md_table = _table_to_markdown(table)
            if md_table:
                y = table.get("y_position", 9999)
                elements.append((y, "table", md_table))

        # 画像: image_positions（pdfplumber）とpage_images（pdfimages）をマッチング
        # pdfplumber は装飾画像も含むため、サイズで最も近いものを選ぶ
        for img in page_images:
            y = _match_image_y(img, image_positions)
            md_img = f"![{img['filename']}](images/{img['filename']})"
            elements.append((y, "image", md_img))

        # y座標でソートして結合
        elements.sort(key=lambda e: e[0])
        page_parts = [content for _, _, content in elements]

        if page_parts:
            sections.append("\n\n".join(page_parts))

    return "\n\n".join(sections)


def _detect_heading_sizes(pages_data: list[dict]) -> list[float]:
    """全ページからフォントサイズを収集し、見出しサイズを大きい順に返す。

    本文サイズ（最頻出）より大きいサイズを見出しとして扱う。
    """
    size_counts = {}
    for page in pages_data:
        for line in page.get("lines", []):
            size = round(line["font_size"], 1)
            size_counts[size] = size_counts.get(size, 0) + 1

    if not size_counts:
        return []

    # 最頻出サイズ = 本文サイズ
    body_size = max(size_counts, key=size_counts.get)

    # 本文より大きいサイズを見出しとして降順に返す
    heading_sizes = sorted(
        [s for s in size_counts if s > body_size],
        reverse=True,
    )

    return heading_sizes


def _detect_base_x(pages_data: list[dict], heading_sizes: list[float]) -> float:
    """本文行のx座標から基準インデント位置を検出する。

    見出し行を除く本文行のx座標で最も頻出するものを基準とする。
    """
    x_counts = {}
    for page in pages_data:
        for line in page.get("lines", []):
            level = _get_heading_level(line["font_size"], heading_sizes)
            if level > 0:
                continue
            x = round(line.get("x_position", 0), 0)
            x_counts[x] = x_counts.get(x, 0) + 1

    if not x_counts:
        return 0

    return max(x_counts, key=x_counts.get)


def _calc_indent(x: float, base_x: float, font_size: float) -> str:
    """x座標と基準位置の差からMarkdown用のインデント文字列を返す。

    フォントサイズを1段のインデント幅の基準とする。
    基準位置より右にある場合のみインデントを付与する。
    """
    diff = x - base_x
    if diff < font_size * 0.8:
        return ""

    # フォントサイズ2文字分を1段のインデントとみなす
    step = font_size * 2 if font_size > 0 else 20
    levels = int(diff / step)
    levels = max(1, min(levels, 5))

    return "　" * levels


def _match_image_y(
    img_meta: dict,
    image_positions: list[dict],
) -> float:
    """pdfimages で抽出した画像に最も近い pdfplumber の画像位置を見つけ、y座標を返す。

    サイズのアスペクト比が最も近いものを選ぶ。
    マッチするものがなければ 9999（ページ末尾）を返す。
    """
    if not image_positions:
        return 9999

    img_w = img_meta.get("width", 0)
    img_h = img_meta.get("height", 0)
    if img_w == 0 or img_h == 0:
        # サイズ不明の場合は最大の画像位置を使う
        largest = max(image_positions, key=lambda p: p["width"] * p["height"])
        return largest["y"]

    img_ratio = img_w / img_h

    best_pos = None
    best_score = float("inf")
    for pos in image_positions:
        pw = pos["width"]
        ph = pos["height"]
        if pw == 0 or ph == 0:
            continue
        pos_ratio = pw / ph
        score = abs(img_ratio - pos_ratio)
        if score < best_score:
            best_score = score
            best_pos = pos

    if best_pos is not None and best_score < 0.5:
        return best_pos["y"]

    return 9999


def _group_images_by_page(images_metadata: list[dict]) -> dict[int, list[dict]]:
    """画像メタデータをページ番号でグループ化する。"""
    grouped = {}
    for img in images_metadata:
        page = img["page"]
        if page not in grouped:
            grouped[page] = []
        grouped[page] = [*grouped[page], img]
    return grouped


def _join_broken_lines(lines: list[dict]) -> list[dict]:
    """PDF特有の行途中改行を結合する。

    フォントサイズが同じで、文の途中で切れている行を結合する。
    """
    if len(lines) <= 1:
        return lines

    result = []
    i = 0
    while i < len(lines):
        current = {**lines[i]}

        while i + 1 < len(lines):
            next_line = lines[i + 1]
            # フォントサイズが異なる場合は結合しない（見出し→本文の境界）
            if abs(current["font_size"] - next_line["font_size"]) > 1:
                break

            if _is_broken_mid_sentence(current["text"], next_line["text"]):
                current = {
                    "text": current["text"] + next_line["text"],
                    "font_size": current["font_size"],
                    "y_position": current.get("y_position", 0),
                    "x_position": current.get("x_position", 0),
                }
                i += 1
            else:
                break

        result.append(current)
        i += 1

    return result


def _is_broken_mid_sentence(current: str, next_text: str) -> bool:
    """前の行が文の途中で切れているかどうか判定する。"""
    # 次の行が箇条書き・記号・数字・URL・テーブル始まり
    if re.match(r"^[●○・\-\*#\d|]", next_text):
        return False
    if next_text.startswith("http"):
        return False

    # 現在の行が句読点・記号で完結
    if current.endswith(("。", "：", ":", "）", ")", "」", "※")):
        return False

    # 現在の行が数字で終わる（目次のページ番号等）
    if re.search(r"\d+$", current):
        return False

    # 現在の行が短い（見出しの可能性）
    if len(current) < 20:
        return False

    # 現在の行が長い（35文字以上）かつ日本語文字で終わる
    if len(current) >= 35 and re.search(r"[\u3040-\u309f\u30a0-\u30ff\u4e00-\u9fff]$", current):
        if len(next_text) < 10 and not re.match(r"^[\u3040-\u309f]", next_text):
            return False
        return True

    return False


def _format_lines(lines: list[dict], heading_sizes: list[float]) -> str:
    """フォントサイズに基づいて見出しを付与し、整形されたテキストを返す。"""
    formatted = []

    for line in lines:
        text = line["text"].strip()
        if not text:
            continue

        heading_level = _get_heading_level(line["font_size"], heading_sizes)

        if heading_level > 0:
            prefix = "#" * heading_level
            formatted.append(f"{prefix} {text}")
        else:
            formatted.append(text)

    return "\n\n".join(formatted)


def _get_heading_level(font_size: float, heading_sizes: list[float]) -> int:
    """フォントサイズから見出しレベル（1〜N）を返す。本文は0。"""
    rounded = round(font_size, 1)
    for i, size in enumerate(heading_sizes):
        if abs(rounded - size) < 1:
            return i + 1
    return 0


def _table_to_markdown(table: dict) -> str:
    """テーブルデータをMarkdownテーブル構文に変換する。"""
    headers = table.get("headers", [])
    rows = table.get("rows", [])

    if not headers and not rows:
        return ""

    if not headers and rows:
        headers = rows[0]
        rows = rows[1:]

    if not headers:
        return ""

    if all(not h.strip() for h in headers):
        return ""

    col_count = len(headers)

    filtered_rows = [
        row for row in rows
        if any(cell.strip() for cell in _pad_row(row, col_count))
    ]

    header_line = "| " + " | ".join(_escape_pipe(h) for h in headers) + " |"
    separator = "| " + " | ".join("---" for _ in range(col_count)) + " |"

    row_lines = [
        "| " + " | ".join(_escape_pipe(cell) for cell in _pad_row(row, col_count)) + " |"
        for row in filtered_rows
    ]

    parts = [header_line, separator, *row_lines]
    return "\n".join(parts)


def _escape_pipe(text: str) -> str:
    """Markdownテーブル内のパイプ文字をエスケープする。"""
    return text.replace("|", "\\|")


def _pad_row(row: list[str], col_count: int) -> list[str]:
    """行のセル数をヘッダーの列数に合わせる。"""
    if len(row) >= col_count:
        return row[:col_count]
    return [*row, *["" for _ in range(col_count - len(row))]]
