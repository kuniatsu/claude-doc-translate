#!/usr/bin/env python3
"""
STEP 4 レビュー反映: ユーザーの指摘に基づき OCR.csv を修正する

変更内容:
  - 不要に変更: 7, 11, 17, 95, 96
  - 分割: 22,66,71,72,74,86,87,90,112,116,118,119,120,
          123,124,125,127,128,137,138,139,158,160,162,190
"""
import csv
from pathlib import Path
import re

SCRIPT_DIR  = Path(__file__).parent
PROJECT_DIR = SCRIPT_DIR.parent
CSV_PATH    = PROJECT_DIR / 'OCR.csv'
OUT_PATH    = PROJECT_DIR / 'OCR.csv'

FIELDNAMES = [
    'ID', '画像名', '画像内ID', '翻訳の有無',
    'OCR読み取り文言', '翻訳文言', 'conf',
    '位置情報x', '位置情報y', '位置情報w', '位置情報h', 'font_size_px',
]

def has_japanese(text):
    return bool(re.search(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF]', text))

# --- 不要に変更するID ---
SET_FUYOU = {'7', '11', '17', '95', '96'}

# --- 分割定義 ---
# 各IDに対して (text, x, y, w, h) のリスト
# 翻訳の有無 は has_japanese() で自動判定
SPLITS = {
    '22': [
        ('外部サービス',          122,  279,  120, 16),
        ('webページ',            1200,  279,  118, 16),
    ],
    '66': [
        ('DB',                   610,  201,   40, 24),   # 不要
        ('管理者',                909,  201,  121, 24),
    ],
    '71': [
        ('ドクターズID基盤',       200,  308,  140, 21),
        ('テナント向け',           505,  308,  160, 21),
    ],
    '72': [
        ('全体管理画面',           217,  342,  106, 21),
        ('管理画面',               515,  342,  127, 21),
    ],
    '74': [
        ('ログイン管理API',        202,  463,  183, 23),
        ('ユーザ管理API',          589,  463,  153, 23),
        ('ログイン画面',          1047,  463,  173, 23),
    ],
    '86': [
        ('表示切り分け',           689,  363,  180, 36),  # 中央のみ残す
    ],
    '87': [
        ('処理',                  840,  397,   65, 28),  # 右側のみ残す
    ],
    '90': [
        ('ユーザ',                  10,   65,   60, 21),
        ('連携先アプリ',           155,   65,   90, 21),
        ('DoctorsStation',        290,   65,  115, 21),   # 不要
        ('ログイン管理API',        440,   65,  130, 21),
        ('データベース',           620,   65,   67, 21),
    ],
    '112': [
        ('連携',                  512,  740,   26, 12),
        ('済み',                  538,  740,   26, 12),
    ],
    '116': [
        ('ユーザ',                   1,  874,   60, 80),
        ('連携先アプリ',            146,  874,   90, 80),
        ('DoctorsStation',         281,  874,  115, 80),  # 不要
        ('ログイン管理API',         431,  874,  130, 80),
        ('データベース',            616,  874,   71, 80),
    ],
    '118': [
        ('ログイン成功',            282,  147,  200, 46),
        ('ログイン',               885,  147,  200, 46),
    ],
    '119': [
        ('連携先',                 133,  301,  132, 46),
        ('P-01',                  593,  301,  115, 46),  # 不要
        ('新規登録',               893,  301,  205, 46),
        ('P-05',                 1393,  301,  115, 46),  # 不要
        ('P-06',                 1743,  301,  115, 46),  # 不要
        ('新規登録招待',           2203,  301,  225, 46),
    ],
    '120': [
        ('アプリケーション',          33,  356,  273, 39),
        ('ログイン',                573,  356,  187, 39),
        ('新規登録',               1084,  356,  234, 39),
        ('仮登録完了',             1666,  356,  234, 39),
        ('メール',                2202,  356,  163, 39),
    ],
    '123': [
        ('パスワード',              598,  687,  206, 40),
        ('新規登録招待',           1191,  687,  229, 40),
    ],
    '124': [
        ('リセットリクエスト',       524,  736,  307, 42),
        ('メール再送',             1095,  736,  307, 42),
    ],
    '125': [
        ('メールアドレス入力',       518,  892,  264, 41),
        ('メールアドレス入力',      1218,  892,  264, 41),
    ],
    '127': [
        ('ご案内メール',            581, 1082,  210, 42),
        ('ご案内メール',           1210, 1082,  210, 42),
    ],
    '128': [
        ('送信完了',               617, 1135,  190, 41),
        ('送信完了',              1186, 1135,  189, 41),
    ],
    '137': [
        ('連携アプリケーション',     119,   56,  189, 20),
        ('ID基盤',                 761,   56,  114, 20),
    ],
    '138': [
        ('管理画面',               136,  133,   98, 18),
        ('ID基盤',                 689,  133,   97, 18),
    ],
    '139': [
        ('管理者',                  14,  149,   80, 20),
        ('DB',                    400,  149,   50, 20),  # 不要
    ],
    '158': [
        ('管理者',                  13,  845,   80, 29),
        ('管理画面',               193,  845,  100, 29),
        ('DB',                    363,  845,   50, 29),  # 不要
        ('ID基盤',                 678,  845,   80, 29),
        ('DB',                    868,  845,   93, 29),  # 不要
    ],
    '160': [
        ('連携先アプリケーション',   160,   44,  150, 34),
        ('DxUtility',             360,   44,  100, 34),  # 不要
        ('ID基盤',                 550,   44,  130, 34),
    ],
    '162': [
        ('ユーザ',                  38,  101,   60, 22),
        ('連携先アプリケーション',   179,  101,  141, 22),
        ('DB',                    320,  101,   70, 22),  # 不要
        ('認証基盤',               461,  101,  141, 22),
        ('DB',                    602,  101,  140, 22),  # 不要
    ],
    '190': [
        ('ユーザ',                  38, 1016,   60, 20),
        ('連携先アプリケーション',   179, 1016,  141, 20),
        ('DB',                    320, 1016,   70, 20),  # 不要
        ('認証基盤',               461, 1016,  141, 20),
        ('DB',                    602, 1016,  140, 20),  # 不要
    ],
}

# --- 読み込み ---
with open(CSV_PATH, encoding='utf-8') as f:
    original_rows = list(csv.DictReader(f))

rows_by_id = {r['ID']: r for r in original_rows}
max_id = max(int(r['ID']) for r in original_rows)

# 画像ごとの最大画像内ID
max_img_id = {}
for r in original_rows:
    img = r['画像名']
    max_img_id[img] = max(max_img_id.get(img, 0), int(r['画像内ID']))

new_rows = []  # 追加行（元行の後に追加）
modified = {}  # 修正行 {ID: row}

# --- 不要に変更 ---
for id_str in SET_FUYOU:
    if id_str in rows_by_id:
        r = dict(rows_by_id[id_str])
        r['翻訳の有無'] = '不要'
        modified[id_str] = r

# --- 分割処理 ---
for id_str, items in SPLITS.items():
    if id_str not in rows_by_id:
        print(f'  警告: ID={id_str} が見つかりません')
        continue
    parent = rows_by_id[id_str]
    img_name = parent['画像名']
    conf = parent.get('conf', '0%')
    fp = parent.get('font_size_px', '0')

    for i, (text, x, y, w, h) in enumerate(items):
        transl = '翻訳が必要' if has_japanese(text) else '不要'
        if i == 0:
            # 元行を上書き
            r = dict(parent)
            r.update({
                'OCR読み取り文言': text,
                '翻訳の有無': transl,
                '翻訳文言': '',
                '位置情報x': x, '位置情報y': y,
                '位置情報w': w, '位置情報h': h,
            })
            modified[id_str] = r
        else:
            max_id += 1
            max_img_id[img_name] = max_img_id.get(img_name, 0) + 1
            r = {
                'ID': max_id,
                '画像名': img_name,
                '画像内ID': max_img_id[img_name],
                '翻訳の有無': transl,
                'OCR読み取り文言': text,
                '翻訳文言': '',
                'conf': conf,
                '位置情報x': x, '位置情報y': y,
                '位置情報w': w, '位置情報h': h,
                'font_size_px': fp,
            }
            new_rows.append(r)

# --- 出力 ---
output_rows = []
for r in original_rows:
    id_str = r['ID']
    if id_str in modified:
        output_rows.append(modified[id_str])
    else:
        output_rows.append(r)
# 追加行を末尾に
output_rows.extend(new_rows)

with open(OUT_PATH, 'w', encoding='utf-8', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction='ignore')
    writer.writeheader()
    writer.writerows(output_rows)

# --- 集計 ---
total = len(output_rows)
need = sum(1 for r in output_rows if r['翻訳の有無'] == '翻訳が必要')
fuyou = sum(1 for r in output_rows if r['翻訳の有無'] == '不要')
print(f'✅ OCR.csv 更新完了: 合計 {total} 行 (翻訳が必要: {need}, 不要: {fuyou})')
print(f'   追加行: {len(new_rows)} 行 (ID {max_id - len(new_rows) + 1}〜{max_id})')
