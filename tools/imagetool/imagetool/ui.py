"""The single-page front end, embedded so the tool is one self-contained package."""

INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Armora Image Tool</title>
<style>
:root{
  --bg0:#0B0D14; --bg1:#05060A; --accent:#F4F7FF; --accent2:#9FB6D6; --soft:#93A0B4;
  --hair:rgba(242,245,250,.16); --panel:rgba(13,18,32,.72); --panel2:rgba(9,13,22,.86);
  --danger:#FF8E8E; --safe:#8EE6B4; --caution:#F2D48E; --risky:#FF9E9E;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
*{box-sizing:border-box}
html,body{height:100%}
body{
  margin:0;color:var(--accent);font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  background:
    radial-gradient(1200px 600px at 20% -10%, rgba(201,211,230,.10), transparent 60%),
    radial-gradient(900px 500px at 90% 0%, rgba(159,182,214,.08), transparent 55%),
    linear-gradient(180deg,var(--bg0),var(--bg1));
  min-height:100%;
}
a{color:var(--accent2)}
.hair{height:1px;background:linear-gradient(90deg,transparent,var(--hair),transparent)}
header{display:flex;align-items:center;gap:16px;padding:14px 22px;flex-wrap:wrap}
.brand{font-weight:700;letter-spacing:.34em;font-size:12px;background:linear-gradient(180deg,#FFF,#9FB6D6);
  -webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--soft);font-size:11px;letter-spacing:.18em;text-transform:uppercase}
.spacer{flex:1}
.chip{font-family:var(--mono);font-size:11px;color:var(--soft);border:1px solid var(--hair);
  padding:4px 9px;border-radius:9px;background:rgba(255,255,255,.03)}
.chip b{color:var(--accent);font-weight:600}
main{display:grid;grid-template-columns:340px minmax(0,1fr) 360px;gap:14px;padding:0 22px 24px}
@media (max-width:1180px){main{grid-template-columns:1fr}}
.panel{background:linear-gradient(180deg,var(--panel),var(--panel2));border:1px solid var(--hair);
  border-radius:18px;backdrop-filter:blur(14px);overflow:hidden;display:flex;flex-direction:column;min-height:0}
.panel h2{margin:0;padding:13px 16px;font-size:10.5px;letter-spacing:.26em;text-transform:uppercase;
  color:var(--soft);display:flex;align-items:center;gap:8px}
.panel .body{padding:0 16px 16px;overflow:auto;min-height:0}
.row{display:flex;align-items:center;gap:10px}
input[type=text]{flex:1;background:rgba(255,255,255,.04);border:1px solid var(--hair);border-radius:11px;
  color:var(--accent);padding:9px 11px;font-family:var(--mono);font-size:12px;min-width:0}
input[type=text]:focus{outline:none;border-color:rgba(159,182,214,.6)}
button{background:rgba(255,255,255,.05);border:1px solid var(--hair);color:var(--accent);
  padding:8px 13px;border-radius:11px;cursor:pointer;font-size:12px;transition:.15s}
button:hover{background:rgba(255,255,255,.10);border-color:rgba(159,182,214,.5)}
button.primary{background:linear-gradient(135deg,#F4F7FF,#9FB6D6);color:#05060A;font-weight:650;border:none}
button.ghost{background:transparent}
button.danger{color:var(--danger);border-color:rgba(255,142,142,.35)}
button:disabled{opacity:.4;cursor:not-allowed}
.stats{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-top:12px}
.stat{border:1px solid var(--hair);border-radius:13px;padding:9px 11px;background:rgba(255,255,255,.02)}
.stat span{display:block;color:var(--soft);font-size:10px;letter-spacing:.14em;text-transform:uppercase}
.stat b{font-size:15px;font-weight:600;font-variant-numeric:tabular-nums}
.bar{height:4px;border-radius:3px;background:rgba(255,255,255,.08);margin-top:10px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#F4F7FF,#9FB6D6)}
.crumbs{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:12px 16px;border-bottom:1px solid var(--hair)}
.crumbs .seg{font-family:var(--mono);font-size:12px;color:var(--soft);cursor:pointer}
.crumbs .seg:hover{color:var(--accent)}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;font-size:10px;letter-spacing:.18em;text-transform:uppercase;color:var(--soft);
  font-weight:600;padding:9px 16px;border-bottom:1px solid var(--hair);position:sticky;top:0;background:#0A0D15}
td{padding:8px 16px;border-bottom:1px solid rgba(242,245,250,.05);vertical-align:middle}
tr.file:hover{background:rgba(255,255,255,.03)}
.name{font-family:var(--mono);cursor:pointer;display:flex;align-items:center;gap:8px}
.name .ico{opacity:.6;width:14px;text-align:center}
.size{font-family:var(--mono);color:var(--soft);font-size:12px;white-space:nowrap}
.badge{font-size:9.5px;letter-spacing:.12em;text-transform:uppercase;padding:2px 7px;border-radius:999px;
  border:1px solid currentColor}
.badge.safe{color:var(--safe)}.badge.caution{color:var(--caution)}.badge.risky{color:var(--risky)}
.item{display:flex;gap:10px;padding:9px 10px;border:1px solid var(--hair);border-radius:13px;margin-bottom:7px;
  background:rgba(255,255,255,.02);cursor:pointer;align-items:flex-start}
.item:hover{border-color:rgba(159,182,214,.45)}
.item.sel{border-color:rgba(159,182,214,.8);background:rgba(159,182,214,.10)}
.item input{margin-top:3px;accent-color:#9FB6D6}
.item .t{flex:1;min-width:0}
.item .t b{display:block;font-weight:600;font-size:12.5px}
.item .t small{display:block;color:var(--soft);font-size:11px;margin-top:2px}
.item .right{text-align:right;font-family:var(--mono);font-size:11px;color:var(--soft);white-space:nowrap}
.cat{margin:14px 0 6px;font-size:10px;letter-spacing:.2em;text-transform:uppercase;color:var(--soft);
  display:flex;justify-content:space-between}
.total{display:flex;justify-content:space-between;align-items:baseline;padding:12px 16px;
  border-bottom:1px solid var(--hair)}
.total b{font-size:20px;font-variant-numeric:tabular-nums}
textarea{width:100%;height:300px;resize:vertical;background:rgba(0,0,0,.35);color:var(--accent);
  border:1px solid var(--hair);border-radius:12px;padding:11px;font-family:var(--mono);font-size:11.5px;
  line-height:1.55;white-space:pre;overflow:auto}
.note{color:var(--soft);font-size:11.5px}
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%) translateY(20px);opacity:0;
  background:rgba(9,13,22,.96);border:1px solid var(--hair);border-radius:13px;padding:11px 16px;
  font-size:12.5px;transition:.22s;pointer-events:none;max-width:70vw}
.toast.show{opacity:1;transform:translateX(-50%) translateY(0)}
.err{color:var(--danger)}
.ok{color:var(--safe)}
footer{padding:0 22px 22px;color:var(--soft);font-size:11px}
kbd{font-family:var(--mono);border:1px solid var(--hair);border-radius:6px;padding:1px 5px;font-size:10.5px}
</style>
</head>
<body>
<header>
  <div>
    <div class="brand">ARMORA</div>
    <div class="sub">Image tool</div>
  </div>
  <div class="row" style="flex:1;min-width:320px;max-width:820px">
    <input id="path" type="text" placeholder="C:\ProgramData\BlueStacks_msi5\Engine\Pie64\Root.vhd  ·  system.img  ·  .vhd  ·  sparse .img">
    <button class="primary" onclick="openImage()">Open</button>
    <button class="ghost" onclick="exportSparse()" title="Wrap the current image as an Android sparse image">Sparse</button>
  </div>
  <div class="spacer"></div>
  <div class="chip" id="modeChip">no image</div>
</header>
<div class="hair"></div>
<main>
  <!-- left: image + debloat -->
  <section class="panel">
    <h2>Image</h2>
    <div class="body">
      <div class="row" style="gap:8px">
        <button onclick="backup()" style="flex:1">Backup</button>
        <button class="ghost" onclick="refresh()" style="flex:1">Refresh</button>
      </div>
      <div class="stats" id="stats"></div>
      <div class="bar"><i id="usedBar" style="width:0%"></i></div>
      <div class="note" id="features" style="margin-top:8px"></div>
    </div>
    <h2 style="border-top:1px solid var(--hair)">Debloat</h2>
    <div class="total"><div><span class="sub">Reclaimable</span><br><b id="reclaim">—</b></div>
      <button class="primary" id="applyBtn" onclick="applySelected()" disabled>Apply</button></div>
    <div class="body" id="debloat" style="max-height:52vh"></div>
  </section>

  <!-- centre: browser -->
  <section class="panel">
    <div class="crumbs" id="crumbs"><span class="seg" onclick="go('/')">/</span></div>
    <div class="body" style="padding:0">
      <table>
        <thead><tr><th>Name</th><th style="width:110px">Size</th><th style="width:150px"></th></tr></thead>
        <tbody id="rows"></tbody>
      </table>
    </div>
  </section>

  <!-- right: viewer / editor -->
  <section class="panel">
    <h2 id="viewTitle">File</h2>
    <div class="body">
      <div class="note" id="viewMeta">Select a file to inspect it.</div>
      <textarea id="editor" spellcheck="false" style="margin-top:10px;display:none"></textarea>
      <div class="row" style="margin-top:10px;gap:8px">
        <button id="saveBtn" class="primary" style="display:none" onclick="saveFile()">Save in place</button>
        <button id="deleteBtn" class="danger" style="display:none" onclick="deleteCurrent()">Delete</button>
      </div>
      <div class="note" style="margin-top:10px">Editing rewrites the file only if the new text fits its
        existing blocks — that keeps the filesystem valid without reallocation.</div>
    </div>
  </section>
</main>
<footer>
  <span id="status">Ready.</span> · deletes + in-place edits keep ext4 checksums consistent ·
  <kbd>Enter</kbd> in the path box opens · restart with <kbd>--write</kbd> to allow changes
</footer>
<div class="toast" id="toast"></div>

<script>
let state = {opened:false};
let cwd = '/';
let current = null;
let selected = new Set();
let scanData = {items:[], categories:{}};

const fmt = (n) => {
  if (n === 0 || n == null) return '0 B';
  const u = ['B','KB','MB','GB','TB'];
  let i = 0, v = n;
  while (v >= 1024 && i < u.length-1) { v /= 1024; i++; }
  return (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + ' ' + u[i];
};
const esc = (s) => (s||'').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

function toast(msg, bad) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.className = 'toast show' + (bad ? ' err' : '');
  clearTimeout(window._t);
  window._t = setTimeout(() => el.className = 'toast', 3200);
}
function status(msg) { document.getElementById('status').textContent = msg; }

async function api(path, body) {
  const res = await fetch(path, body ? {
    method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body)
  } : undefined);
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.error) throw new Error(data.error || ('HTTP ' + res.status));
  return data;
}

async function openImage() {
  const path = document.getElementById('path').value.trim();
  if (!path) return toast('Give me an image path first', true);
  status('Opening ' + path + ' …');
  try {
    const data = await api('/api/open', {path});
    state = data;
    applyState(data);
    cwd = '/';
    await go('/');
    await scan();
    toast('Opened ' + data.name + ' (' + data.container + ')');
    status('Writing is ' + (data.writable ? 'enabled' : 'disabled') + ' for this session.');
  } catch (e) { toast(e.message, true); status('Open failed.'); }
}

function applyState(s) {
  state = s;
  const chip = document.getElementById('modeChip');
  if (!s.opened) { chip.textContent = 'no image'; return; }
  chip.innerHTML = '<b>' + esc(s.container) + '</b> · ' + (s.writable ? 'read/write' : 'read-only');
  const st = s.stats;
  const used = st.total_bytes - st.free_bytes;
  const pct = st.total_bytes ? (used / st.total_bytes * 100) : 0;
  document.getElementById('stats').innerHTML = [
    ['Used', fmt(used)], ['Free', fmt(st.free_bytes)],
    ['Inodes', (st.inodes - st.free_inodes) + ' / ' + st.inodes], ['Block', fmt(st.block_size)]
  ].map(([k,v]) => '<div class="stat"><span>'+k+'</span><b>'+v+'</b></div>').join('');
  document.getElementById('usedBar').style.width = pct.toFixed(1) + '%';
  document.getElementById('features').textContent =
    (st.features || []).join(' · ') + (st.label ? ' · label "' + st.label + '"' : '');
  document.getElementById('applyBtn').disabled = !s.writable;
}

async function refresh() { if (!state.opened) return; const d = await api('/api/state'); applyState(d); go(cwd); scan(); }

async function backup() {
  try { const d = await api('/api/backup', {}); toast('Backup: ' + d.backup); }
  catch (e) { toast(e.message, true); }
}

async function exportSparse() {
  try { const d = await api('/api/export', {format:'sparse'}); toast('Wrote ' + d.path); }
  catch (e) { toast(e.message, true); }
}

async function go(path) {
  cwd = path;
  const crumbs = document.getElementById('crumbs');
  const parts = path.split('/').filter(Boolean);
  let acc = '';
  crumbs.innerHTML = '<span class="seg" onclick="go(\'/\')">/</span>';
  for (const p of parts) {
    acc += '/' + p;
    crumbs.innerHTML += '<span class="seg" onclick="go(\'' + acc + '\')">' + esc(p) + '</span>';
  }
  crumbs.innerHTML += '<span class="spacer" style="flex:1"></span>';
  if (path !== '/') {
    const up = '/' + parts.slice(0, -1).join('/');
    crumbs.innerHTML += '<button class="ghost" onclick="go(\'' + (up === '/' ? '/' : up) + '\')">↑ Up</button>';
  }
  try {
    const data = await api('/api/list?path=' + encodeURIComponent(path));
    const rows = data.entries.map(e => {
      const icon = e.type === 'dir' ? '▸' : e.type === 'symlink' ? '↗' : '·';
      return '<tr class="file"><td><span class="name" onclick="' +
        (e.type === 'dir' ? 'go(\'' + e.path.replace(/'/g, "\\'") + '\')' : 'open(\'' + e.path.replace(/'/g, "\\'") + '\')') +
        '"><span class="ico">' + icon + '</span>' + esc(e.name) + '</span></td>' +
        '<td class="size">' + (e.type === 'dir' ? '—' : fmt(e.size)) + '</td>' +
        '<td style="text-align:right"><button class="danger ghost" onclick="removePath(\'' +
        e.path.replace(/'/g, "\\'") + '\')">Delete</button></td></tr>';
    }).join('');
    document.getElementById('rows').innerHTML = rows || '<tr><td colspan="3" class="note" style="padding:16px">Empty directory.</td></tr>';
  } catch (e) { toast(e.message, true); }
}

async function open(path) {
  try {
    const d = await api('/api/read?path=' + encodeURIComponent(path));
    current = d;
    document.getElementById('viewTitle').textContent = path;
    document.getElementById('viewMeta').innerHTML = fmt(d.size) + (d.truncated ? ' · preview truncated' : '') +
      (d.text === null ? ' · binary file' : '');
    const editor = document.getElementById('editor');
    const saveBtn = document.getElementById('saveBtn');
    const del = document.getElementById('deleteBtn');
    del.style.display = 'inline-block';
    if (d.text !== null) {
      editor.value = d.text;
      editor.style.display = 'block';
      saveBtn.style.display = state.writable ? 'inline-block' : 'none';
      document.getElementById('viewMeta').innerHTML +=
        ' · <span class="note">in-place capacity: ' + fmt(d.capacity || d.size) + '</span>';
    } else {
      editor.style.display = 'none';
      saveBtn.style.display = 'none';
    }
  } catch (e) { toast(e.message, true); }
}

async function saveFile() {
  if (!current) return;
  try {
    await api('/api/write', {path: current.path, content: document.getElementById('editor').value});
    toast('Saved ' + current.path);
    open(current.path);
    refresh();
  } catch (e) { toast(e.message, true); }
}

async function deleteCurrent() { if (current) removePath(current.path); }

async function removePath(path) {
  if (!state.writable) return toast('Read-only session — restart with --write', true);
  if (!confirm('Delete ' + path + ' from the image?\nA backup is written first.')) return;
  try {
    const d = await api('/api/apply', {paths: [path], backup: true});
    toast('Deleted ' + path + ' (' + fmt(d.freed_bytes) + ' freed)');
    applyState(d.state);
    go(cwd); scan();
    document.getElementById('editor').style.display = 'none';
    document.getElementById('saveBtn').style.display = 'none';
    document.getElementById('deleteBtn').style.display = 'none';
    document.getElementById('viewMeta').textContent = 'Deleted ' + path;
  } catch (e) { toast(e.message, true); }
}

async function scan() {
  if (!state.opened) return;
  try {
    const d = await api('/api/scan');
    scanData = d;
    renderDebloat();
  } catch (e) { toast(e.message, true); }
}

function renderDebloat() {
  const items = scanData.items || [];
  document.getElementById('reclaim').textContent = fmt(scanData.total || 0);
  const byCat = {};
  for (const it of items) (byCat[it.category] = byCat[it.category] || []).push(it);
  let html = '';
  for (const [key, label] of Object.entries(scanData.categories || {})) {
    const group = byCat[key] || [];
    if (!group.length) continue;
    const size = group.reduce((a, b) => a + b.size, 0);
    html += '<div class="cat"><span>' + label + '</span><span>' + fmt(size) + '</span></div>';
    for (const it of group) {
      const sel = selected.has(it.key) ? ' sel' : '';
      html += '<label class="item' + sel + '"><input type="checkbox" ' + (selected.has(it.key) ? 'checked' : '') +
        ' onchange="toggle(\'' + it.key.replace(/'/g, "\\'") + '\', this.checked)">' +
        '<span class="t"><b>' + esc(it.title) + '</b><small>' + esc(it.note) + '</small></span>' +
        '<span class="right"><span class="badge ' + it.risk + '">' + it.risk + '</span><br>' + fmt(it.size) + '</span></label>';
    }
  }
  document.getElementById('debloat').innerHTML = html || '<div class="note">Nothing matched on this image.</div>';
  updateApply();
}

function toggle(key, on) {
  if (on) selected.add(key); else selected.delete(key);
  renderDebloat();
}

function updateApply() {
  const btn = document.getElementById('applyBtn');
  const count = [...selected].filter(k => (scanData.items || []).some(i => i.key === k)).length;
  btn.disabled = !state.writable || count === 0;
  btn.textContent = count ? 'Apply ' + count : 'Apply';
}

async function applySelected() {
  const paths = [...selected];
  if (!paths.length) return;
  const risky = (scanData.items || []).filter(i => paths.includes(i.key) && i.risk === 'risky');
  if (risky.length && !confirm('This selection includes core system components:\n\n' +
      risky.map(r => '· ' + r.title).join('\n') + '\n\nContinue?')) return;
  if (!confirm('Delete ' + paths.length + ' item(s) from the image? A backup is written first.')) return;
  try {
    const d = await api('/api/apply', {paths, backup: true});
    applyState(d.state);
    toast('Removed ' + d.removed.length + ' item(s), freed ' + fmt(d.freed_bytes) +
      (d.errors.length ? ' · ' + d.errors.length + ' error(s)' : ''));
    selected.clear();
    scan(); go(cwd);
  } catch (e) { toast(e.message, true); }
}

document.getElementById('path').addEventListener('keydown', e => { if (e.key === 'Enter') openImage(); });
api('/api/state').then(s => { if (s.opened) { applyState(s); go('/'); scan(); } }).catch(() => {});
</script>
</body>
</html>
"""
