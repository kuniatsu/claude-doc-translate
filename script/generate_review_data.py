#!/usr/bin/env python3
"""
ocr_data.json を読み込み、review_data.js を生成する。

review.html（雛形テンプレート）と同じフォルダに配置する。
review.html は固定、review_data.js だけを毎回再生成する。

初回実行時は review.html も生成する（--force で上書き可能）。
"""

import json
import base64
import sys
from pathlib import Path

from ocr_data import load_ocr_data, extract_crop_id, PROJECT_DIR

CROPS_DIR = PROJECT_DIR / 'images_ocr'
INPAINT_DIR = PROJECT_DIR / 'images_ocr_inpaint'
TRANSLATE_DIR = PROJECT_DIR / 'images_ocr_translate'
OUT_DATA = PROJECT_DIR / 'review_data.js'
OUT_HTML = PROJECT_DIR / 'review.html'


def embed_b64(dir_path, filename):
    img_path = dir_path / filename
    if not img_path.exists():
        return ''
    with open(img_path, 'rb') as f:
        return f'data:image/png;base64,{base64.b64encode(f.read()).decode()}'


def generate_data(rows):
    crop_rows = []
    for r in rows:
        crop = r.get('crop', '')
        crop_id = extract_crop_id(crop)
        if crop_id is None:
            continue
        b64_crop = embed_b64(CROPS_DIR, f'{crop_id}.png')
        if not b64_crop:
            continue
        b64_inpaint = embed_b64(INPAINT_DIR, f'{crop_id}.png')
        b64_translate = embed_b64(TRANSLATE_DIR, f'{crop_id}.png')
        flags = r.get('flags', {})
        bbox = r.get('bbox', {})
        crop_rows.append({
            'id': crop_id,
            'image_name': r['image_name'],
            'ocr_text': r['ocr_text'],
            'translation': r.get('translation', ''),
            'range_short': flags.get('range_short', False),
            'margin_excess': flags.get('margin_excess', False),
            'multi_mixed': flags.get('multi_mixed', False),
            'ocr_error': flags.get('ocr_error', False),
            'translation_error': flags.get('translation_error', False),
            'other': r.get('other', ''),
            'b64': b64_crop,
            'b64_inpaint': b64_inpaint,
            'b64_translate': b64_translate,
            'x': bbox.get('x', 0), 'y': bbox.get('y', 0),
            'w': bbox.get('w', 0), 'h': bbox.get('h', 0),
        })
    return crop_rows


def write_data_js(crop_rows):
    # プロジェクト識別子 = フォルダ名（別PDFプロジェクトでlocalStorageが衝突しない）
    project_id = PROJECT_DIR.name
    js = (
        f'const PROJECT_ID = {json.dumps(project_id, ensure_ascii=False)};\n'
        f'const ROWS = {json.dumps(crop_rows, ensure_ascii=False)};'
    )
    with open(OUT_DATA, 'w', encoding='utf-8') as f:
        f.write(js)


def write_html_template(force=False):
    if OUT_HTML.exists() and not force:
        return False

    html = '''<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>OCR クロップレビュー</title>
<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: #1a1a2e; color: #e0e0e0; padding-bottom: 80px;
}
.header {
  position: sticky; top: 0; z-index: 100;
  background: #16213e; padding: 12px 20px;
  border-bottom: 2px solid #0f3460;
  display: flex; align-items: center; gap: 16px;
}
.header h1 { font-size: 18px; color: #e94560; }
.header .stats { font-size: 13px; color: #999; }
.filter-bar {
  position: sticky; top: 52px; z-index: 99;
  background: #16213e; padding: 8px 20px;
  border-bottom: 1px solid #0f3460;
  display: flex; gap: 12px; align-items: center; flex-wrap: wrap;
}
.filter-bar label {
  font-size: 13px; cursor: pointer;
  display: flex; align-items: center; gap: 4px;
}
.filter-bar input[type="checkbox"] { accent-color: #e94560; }
.filter-bar select, .filter-bar input[type="text"] {
  background: #0f3460; color: #e0e0e0; border: 1px solid #333;
  padding: 4px 8px; border-radius: 4px; font-size: 13px;
}
table { width: 100%; border-collapse: collapse; }
thead { position: sticky; top: 93px; z-index: 98; }
thead th {
  background: #0f3460; color: #e0e0e0;
  padding: 8px 4px; font-size: 11px; font-weight: 600;
  border: 1px solid #1a1a2e; text-align: center; white-space: nowrap;
}
tbody tr { border-bottom: 1px solid #2a2a4a; transition: background 0.15s; }
tbody tr:hover { background: #1e2a4a; }
tbody tr.flagged { background: #2d1b1b; }
tbody tr.unnecessary { opacity: 0.4; }
tbody td {
  padding: 4px 6px; border: 1px solid #2a2a4a;
  vertical-align: middle; font-size: 12px;
}
td.id-col { text-align: center; font-weight: 700; color: #e94560; width: 36px; }
td.img-name { font-size: 10px; color: #888; max-width: 100px; word-break: break-all; }
td.crop-col { text-align: center; padding: 2px; }
td.crop-col img {
  max-height: 36px; min-width: 50px; max-width: 250px;
  image-rendering: pixelated; image-rendering: crisp-edges;
  cursor: pointer; border: 1px solid #333; border-radius: 3px;
  transition: transform 0.15s;
}
td.crop-col img:hover { transform: scale(1.3); border-color: #e94560; }
td.crop-col .no-img { color: #555; font-size: 10px; }
td.cb-col { text-align: center; width: 40px; }
td.cb-col input { width: 16px; height: 16px; accent-color: #e94560; cursor: pointer; }
td.other-col input {
  width: 100%; background: #0f3460; color: #e0e0e0;
  border: 1px solid #333; padding: 3px 5px; border-radius: 3px; font-size: 11px;
}
td.other-col input:focus { border-color: #e94560; outline: none; }
td.ocr-col { font-size: 11px; max-width: 200px; word-break: break-all; color: #bbb; }
td.ocr-col input {
  width: 100%; background: #2d1b1b; color: #ffaa00; border: 1px solid #e94560;
  padding: 3px 5px; border-radius: 3px; font-size: 11px;
}
td.ocr-col .readonly { cursor: default; }
td.trans-col { font-size: 11px; max-width: 160px; word-break: break-all; color: #7ec8e3; }
td.trans-col input {
  width: 100%; background: #1b2d1b; color: #7ec8e3; border: 1px solid #e94560;
  padding: 3px 5px; border-radius: 3px; font-size: 11px;
}
td.trans-col .readonly { cursor: default; }
td.btn-col { text-align: center; }
td.btn-col button {
  background: #333; color: #999; border: 1px solid #555;
  padding: 2px 6px; border-radius: 3px; cursor: pointer; font-size: 10px;
}
td.btn-col button:hover { background: #e94560; color: #fff; border-color: #e94560; }
td.btn-col button.active { background: #e94560; color: #fff; border-color: #e94560; }

.overlay {
  display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(0,0,0,0.85); z-index: 1000;
  justify-content: center; align-items: center; cursor: pointer;
}
.overlay.active { display: flex; }
.overlay img {
  max-width: 90vw; max-height: 85vh;
  image-rendering: pixelated; image-rendering: crisp-edges;
  border: 3px solid #e94560; border-radius: 6px;
}
.overlay .popup-info {
  position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%);
  background: #16213e; padding: 10px 20px; border-radius: 8px;
  font-size: 14px; color: #e0e0e0; text-align: center; border: 1px solid #0f3460;
}
.overlay .popup-nav {
  position: fixed; top: 50%; transform: translateY(-50%);
  font-size: 48px; color: #e94560; cursor: pointer; user-select: none; padding: 20px;
}
.overlay .popup-nav:hover { color: #fff; }
.popup-nav.prev { left: 10px; }
.popup-nav.next { right: 10px; }

.footer {
  position: fixed; bottom: 0; left: 0; right: 0;
  background: #16213e; border-top: 2px solid #e94560;
  padding: 12px 20px; z-index: 200;
  display: flex; align-items: center; gap: 16px;
}
.footer button {
  padding: 8px 24px; border: none; border-radius: 6px;
  font-size: 14px; font-weight: 600; cursor: pointer; transition: background 0.2s;
}
.btn-save { background: #e94560; color: #fff; }
.btn-save:hover { background: #c23152; }
.btn-reset { background: #333; color: #e0e0e0; }
.btn-reset:hover { background: #555; }
.footer .save-status { font-size: 12px; color: #7ec8e3; }
</style>
</head>
<body>
<div class="header">
  <h1>OCR クロップレビュー</h1>
  <span class="stats" id="stats"></span>
</div>
<div class="filter-bar">
  <label><input type="checkbox" id="filter-flagged" onchange="applyFilters()"> 要対応のみ</label>
  <label><input type="checkbox" id="filter-hide-unnecessary" onchange="applyFilters()"> 不要を隠す</label>
  <select id="filter-image" onchange="applyFilters()"><option value="">全画像</option></select>
  <input type="text" id="filter-search" placeholder="テキスト検索..." oninput="applyFilters()" style="width:160px;">
</div>
<table>
<thead><tr>
  <th>ID</th><th>不要</th><th>画像名</th>
  <th>クロップ</th>
  <th>範囲<br>不足</th><th>余白<br>過剰</th><th>複数<br>混在</th><th>OCR<br>誤り</th>
  <th>その他</th><th>OCR読み取り</th>
  <th>インペイント</th><th>翻訳版</th>
  <th>翻訳<br>誤り</th><th>翻訳文言</th>
</tr></thead>
<tbody id="tbody"></tbody>
</table>

<div class="overlay" id="overlay" onclick="closePopup(event)">
  <span class="popup-nav prev" onclick="popupNav(event,-1)">&#8249;</span>
  <span class="popup-nav next" onclick="popupNav(event,1)">&#8250;</span>
  <img id="popup-img" src="" alt="">
  <div class="popup-info" id="popup-info"></div>
</div>

<div class="footer">
  <button class="btn-save" onclick="downloadJSON()">保存 (JSON)</button>
  <button class="btn-reset" onclick="resetAll()">リセット</button>
  <span class="save-status" id="save-status"></span>
</div>

<script src="review_data.js"></script>
<script>
const STORAGE_KEY = 'ocr_review_' + (typeof PROJECT_ID !== 'undefined' ? PROJECT_ID : 'default');
let state = {};
let popupIndex = -1;

function init() {
  try { const saved = localStorage.getItem(STORAGE_KEY); if (saved) state = JSON.parse(saved); } catch(e) {}
  ROWS.forEach(r => {
    if (!(r.id in state)) {
      state[r.id] = {
        range_short: false, margin_excess: false,
        multi_mixed: false, ocr_error: false,
        translation_error: false,
        other: '', unnecessary: false,
        ocr_text_edit: '', translation_edit: '',
      };
    } else {
      if (!('translation_error' in state[r.id])) state[r.id].translation_error = false;
      if (!('translation_edit' in state[r.id])) state[r.id].translation_edit = '';
    }
  });
  const names = [...new Set(ROWS.map(r => r.image_name))];
  const sel = document.getElementById('filter-image');
  names.forEach(n => { const o = document.createElement('option'); o.value = n; o.textContent = n; sel.appendChild(o); });
  renderTable(); updateStats();
}

function renderTable() {
  const tbody = document.getElementById('tbody');
  tbody.innerHTML = '';
  ROWS.forEach((r, idx) => {
    const s = state[r.id] || {};
    const flagged = s.range_short || s.margin_excess || s.multi_mixed || s.ocr_error || s.translation_error;
    const unnecessary = s.unnecessary;
    const tr = document.createElement('tr');
    tr.id = 'row-' + r.id; tr.dataset.idx = idx;
    tr.dataset.imageName = r.image_name;
    tr.dataset.ocrText = r.ocr_text.toLowerCase();
    if (flagged) tr.classList.add('flagged');
    if (unnecessary) tr.classList.add('unnecessary');

    const ocrDisplay = s.ocr_error
      ? `<input type="text" value="${escHtml(s.ocr_text_edit || r.ocr_text)}" onchange="onOcrEdit('${r.id}',this)">`
      : `<span class="readonly">${escHtml(r.ocr_text)}</span>`;

    const transDisplay = s.translation_error
      ? `<input type="text" value="${escHtml(s.translation_edit || r.translation)}" onchange="onTransEdit('${r.id}',this)">`
      : `<span class="readonly">${escHtml(r.translation)}</span>`;

    const imgTag = (src, id) => src
      ? `<img src="${src}" alt="${id}" onclick="openPopup(event,${idx})">`
      : `<span class="no-img">-</span>`;

    tr.innerHTML = `
      <td class="id-col">${r.id}</td>
      <td class="btn-col"><button class="${unnecessary?'active':''}" onclick="onUnnecessary('${r.id}',this)">不要</button></td>
      <td class="img-name">${r.image_name}</td>
      <td class="crop-col">${imgTag(r.b64, r.id)}</td>
      <td class="cb-col"><input type="checkbox" ${s.range_short?'checked':''} onchange="onCb('${r.id}','range_short',this)"></td>
      <td class="cb-col"><input type="checkbox" ${s.margin_excess?'checked':''} onchange="onCb('${r.id}','margin_excess',this)"></td>
      <td class="cb-col"><input type="checkbox" ${s.multi_mixed?'checked':''} onchange="onCb('${r.id}','multi_mixed',this)"></td>
      <td class="cb-col"><input type="checkbox" ${s.ocr_error?'checked':''} onchange="onOcrErrorCb('${r.id}',this)"></td>
      <td class="other-col"><input type="text" value="${escHtml(s.other||'')}" onchange="onOther('${r.id}',this)" placeholder="メモ..."></td>
      <td class="ocr-col">${ocrDisplay}</td>
      <td class="crop-col">${imgTag(r.b64_inpaint, r.id)}</td>
      <td class="crop-col">${imgTag(r.b64_translate, r.id)}</td>
      <td class="cb-col"><input type="checkbox" ${s.translation_error?'checked':''} onchange="onTransErrorCb('${r.id}',this)"></td>
      <td class="trans-col">${transDisplay}</td>
    `;
    tbody.appendChild(tr);
  });
}

function escHtml(s) { return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }

function save() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  document.getElementById('save-status').textContent = '自動保存 ' + new Date().toLocaleTimeString();
  updateStats();
}

function onCb(id, key, el) {
  if (!state[id]) state[id] = {};
  state[id][key] = el.checked;
  updateRowClass(id); save();
}

function onOcrErrorCb(id, el) {
  if (!state[id]) state[id] = {};
  state[id].ocr_error = el.checked;
  // OCR誤りチェック時にOCR読み取りを編集可能にする（再描画）
  updateRowClass(id);
  const tr = document.getElementById('row-' + id);
  const idx = parseInt(tr.dataset.idx);
  const r = ROWS[idx];
  const s = state[id];
  const ocrTd = tr.querySelector('.ocr-col');
  if (el.checked) {
    ocrTd.innerHTML = `<input type="text" value="${escHtml(s.ocr_text_edit || r.ocr_text)}" onchange="onOcrEdit('${id}',this)">`;
  } else {
    ocrTd.innerHTML = `<span class="readonly">${escHtml(r.ocr_text)}</span>`;
  }
  save();
}

function onOcrEdit(id, el) {
  if (!state[id]) state[id] = {};
  state[id].ocr_text_edit = el.value;
  save();
}

function onTransErrorCb(id, el) {
  if (!state[id]) state[id] = {};
  state[id].translation_error = el.checked;
  updateRowClass(id);
  const tr = document.getElementById('row-' + id);
  const idx = parseInt(tr.dataset.idx);
  const r = ROWS[idx];
  const s = state[id];
  const transTd = tr.querySelector('.trans-col');
  if (el.checked) {
    transTd.innerHTML = `<input type="text" value="${escHtml(s.translation_edit || r.translation)}" onchange="onTransEdit('${id}',this)">`;
  } else {
    transTd.innerHTML = `<span class="readonly">${escHtml(r.translation)}</span>`;
  }
  save();
}

function onTransEdit(id, el) {
  if (!state[id]) state[id] = {};
  state[id].translation_edit = el.value;
  save();
}

function onOther(id, el) {
  if (!state[id]) state[id] = {};
  state[id].other = el.value; save();
}

function onUnnecessary(id, btn) {
  if (!state[id]) state[id] = {};
  state[id].unnecessary = !state[id].unnecessary;
  btn.classList.toggle('active');
  document.getElementById('row-' + id).classList.toggle('unnecessary');
  save();
}

function updateRowClass(id) {
  const s = state[id] || {};
  const tr = document.getElementById('row-' + id);
  if (s.range_short || s.margin_excess || s.multi_mixed || s.ocr_error || s.translation_error) tr.classList.add('flagged');
  else tr.classList.remove('flagged');
}

function updateStats() {
  const total = ROWS.length;
  const flagged = ROWS.filter(r => { const s = state[r.id]; return s && (s.range_short || s.margin_excess || s.multi_mixed || s.ocr_error || s.translation_error); }).length;
  const unnecessary = ROWS.filter(r => state[r.id]?.unnecessary).length;
  document.getElementById('stats').textContent = `全${total}件 | OK: ${total-flagged-unnecessary} | 要対応: ${flagged} | 不要: ${unnecessary}`;
}

function applyFilters() {
  const fo = document.getElementById('filter-flagged').checked;
  const hu = document.getElementById('filter-hide-unnecessary').checked;
  const im = document.getElementById('filter-image').value;
  const se = document.getElementById('filter-search').value.toLowerCase();
  document.querySelectorAll('#tbody tr').forEach(tr => {
    const id = tr.id.replace('row-',''); const s = state[id] || {};
    const fl = s.range_short || s.margin_excess || s.multi_mixed || s.ocr_error || s.translation_error;
    let show = true;
    if (fo && !fl) show = false;
    if (hu && s.unnecessary) show = false;
    if (im && tr.dataset.imageName !== im) show = false;
    if (se && !tr.dataset.ocrText.includes(se)) show = false;
    tr.style.display = show ? '' : 'none';
  });
}

function openPopup(ev, idx) { ev.stopPropagation(); popupIndex = idx; showPopup(); }
function showPopup() {
  const r = ROWS[popupIndex]; if (!r) return;
  document.getElementById('popup-img').src = r.b64;
  document.getElementById('popup-info').innerHTML =
    `<b>ID: ${r.id}</b> | ${escHtml(r.image_name)} | ${escHtml(r.ocr_text.substring(0,80))}`;
  document.getElementById('overlay').classList.add('active');
  document.querySelectorAll('#tbody tr').forEach(tr => tr.style.outline = '');
  const t = document.getElementById('row-' + r.id);
  if (t) t.style.outline = '2px solid #e94560';
}
function closePopup(ev) {
  if (ev.target.tagName === 'IMG' || ev.target.classList.contains('popup-nav')) return;
  document.getElementById('overlay').classList.remove('active');
  document.querySelectorAll('#tbody tr').forEach(tr => tr.style.outline = '');
}
function popupNav(ev, dir) {
  ev.stopPropagation();
  const vis = Array.from(document.querySelectorAll('#tbody tr')).filter(tr => tr.style.display !== 'none').map(tr => parseInt(tr.dataset.idx));
  const pos = vis.indexOf(popupIndex) + dir;
  if (pos >= 0 && pos < vis.length) { popupIndex = vis[pos]; showPopup(); }
}
document.addEventListener('keydown', ev => {
  if (!document.getElementById('overlay').classList.contains('active')) return;
  if (ev.key==='ArrowLeft'||ev.key==='ArrowUp') { popupNav(ev,-1); ev.preventDefault(); }
  if (ev.key==='ArrowRight'||ev.key==='ArrowDown') { popupNav(ev,1); ev.preventDefault(); }
  if (ev.key==='Escape') document.getElementById('overlay').classList.remove('active');
});

function downloadJSON() {
  const result = {};
  ROWS.forEach(r => {
    const s = state[r.id] || {};
    result[r.id] = {
      image_name: r.image_name,
      range_short: !!s.range_short, margin_excess: !!s.margin_excess,
      multi_mixed: !!s.multi_mixed, ocr_error: !!s.ocr_error,
      translation_error: !!s.translation_error,
      ocr_text_edit: s.ocr_text_edit || '',
      translation_edit: s.translation_edit || '',
      other: s.other || '', unnecessary: !!s.unnecessary,
      ocr_text: r.ocr_text, translation: r.translation,
    };
  });
  const blob = new Blob([JSON.stringify(result, null, 2)], {type: 'application/json'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = 'review_results.json'; a.click();
  document.getElementById('save-status').textContent = 'review_results.json をダウンロードしました';
}

function resetAll() {
  if (!confirm('全てのチェック状態をリセットしますか？')) return;
  state = {}; localStorage.removeItem(STORAGE_KEY); init();
}

init();
</script>
</body>
</html>'''

    with open(OUT_HTML, 'w', encoding='utf-8') as f:
        f.write(html)
    return True


def main():
    force = '--force' in sys.argv

    rows = load_ocr_data()
    print(f'ocr_data.json から {len(rows)} 行を読み込み')

    crop_rows = generate_data(rows)
    write_data_js(crop_rows)
    print(f'review_data.js を生成: {len(crop_rows)} 枚のクロップ')

    created = write_html_template(force)
    if created:
        print(f'review.html を生成しました（雛形テンプレート）')
    else:
        print(f'review.html は既に存在（--force で上書き）')

    inpaint_count = sum(1 for r in crop_rows if r['b64_inpaint'])
    translate_count = sum(1 for r in crop_rows if r['b64_translate'])
    print(f'  クロップ: {len(crop_rows)} | インペイント: {inpaint_count} | 翻訳版: {translate_count}')
    print(f'  open "{OUT_HTML}"')


if __name__ == '__main__':
    main()
