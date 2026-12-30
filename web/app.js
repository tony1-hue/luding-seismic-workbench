'use strict';
/* 泸定 · 震相工作台 V2 —— 纯静态前端 + 本机 API（/api/*，全部相对同源） */
window.__errs = [];
window.addEventListener('error', (e) => window.__errs.push(String(e.message)));
window.addEventListener('unhandledrejection', (e) => window.__errs.push(String(e.reason)));

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const SVGNS = 'http://www.w3.org/2000/svg';
const HDR = { 'X-Workbench-Request': 'v2' };

const S = {
  manifest: null, samples: [], sampleMap: {}, arch: {}, feat: {},
  thresholds: null, acc: null, metrics: null, accept: null, env: null,
  model: 'eqtransformer', weight: 'candidate', sampleId: null,
  sel: { kind: 'leaf', block: 'encoder', leaf: 'encoder.convs.2' },
  expanded: new Set(), view: { k: 1, x: 0, y: 0 }, thr: 0.3, compare: true,
  tab: 'explore', sub: 'config', waveView: null, focus: false,
  runs: [], history: [], curRun: null, runTimer: null, runSeq: 0, runState: null, runData: null, runLines: [],
  thrCfg: { mode: 'joint', thrP: 0.3, thrS: 0.3, tol: 50, weight: 'candidate' },
  train: { cfg: null, preflight: null, job: null },
  jobTimer: null, healthOk: true, lastOk: 0, waveHover: null, dragSel: null,
  conf: null, lastEnvJob: null, _runLinesFor: null,
};

const MODEL_INFO = {
  phasenet: { name: 'PhaseNet', desc: '一维 U-Net 编解码 · N/P/S 三类 softmax' },
  eqtransformer: { name: 'EQTransformer', desc: '共享编码器 + ResCNN + BiLSTM + 自注意力 · D/P/S' },
};
const WEIGHTS = {
  eqtransformer: { original: { name: '原版权重', desc: 'seisbench original' }, candidate: { name: '候选权重', desc: 'run1 · 1 轮短训' } },
  phasenet: { original: { name: '原版权重', desc: 'seisbench original' }, candidate: { name: '候选权重', desc: '泸定 v1 · 历史权重' } },
};
const KIND_LABEL = {
  event_both: ['双相事件窗', 'ev'], event_p_only: ['仅 P 事件窗', 'ev'],
  event_s_only: ['仅 S 事件窗', 'ev'], background: ['背景窗', 'bg'],
};
const DEFAULT_SEL = {
  phasenet: { block: 'down2', leaf: 'down_branch.2.1' },
  eqtransformer: { block: 'encoder', leaf: 'encoder.convs.2' },
};
const TRAIN_DEFAULT = {
  model: 'eqtransformer', weight: 'original', dataset: 'official_clean_days', epochs: 1, batch: 8,
  lr: 5e-5, seed: 42, threads: 3, pos_w: 12, det_w: 0.5, label: 'gaussian',
  device: 'sjg-l20', mode: 'micro', steps: 90, freeze: [], scenario: 'normal', confirm: '',
};

/* ---------------- 小工具 ---------------- */
const fmtInt = (n) => (n == null ? '—' : Number(n).toLocaleString('en-US'));
const fmtNum = (v, d = 3) => (v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toFixed(d));
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const escXml = (s) => String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const shapeStr = (a) => (a && a.length ? a.join('×') : '—');
const pct = (v, d = 1) => (v == null ? '—' : (v * 100).toFixed(d) + '%');
const $el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const nowStr = () => new Date().toLocaleTimeString('zh-CN', { hour12: false });

function toast(msg, kind) {
  const t = $el('div', 'toast' + (kind === 'err' ? ' err' : kind === 'ok' ? ' ok' : ''), esc(msg));
  $('#toasts').appendChild(t);
  requestAnimationFrame(() => t.classList.add('show'));
  setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 260); }, 3200);
}
function download(name, blob) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

/* ---------------- API ---------------- */
async function api(path, opt) {
  opt = opt || {};
  const headers = Object.assign({ 'X-Workbench-Request': 'v2' }, opt.headers || {});
  if (opt.body && opt.json !== false) headers['Content-Type'] = 'application/json';
  const r = await fetch(path, {
    method: opt.method || 'GET', headers,
    body: opt.body ? (opt.json === false ? opt.body : JSON.stringify(opt.body)) : undefined,
    cache: 'no-store',
  });
  const ct = r.headers.get('content-type') || '';
  const data = ct.includes('json') ? await r.json() : await r.text();
  if (!r.ok) { const err = new Error((data && data.error) || ('HTTP ' + r.status)); err.status = r.status; err.data = data; throw err; }
  return data;
}
async function fetchJson(url) { const r = await fetch(url, { cache: 'no-store' }); if (!r.ok) throw new Error(url + ' → HTTP ' + r.status); return r.json(); }

/* ---------------- 加载 ---------------- */
async function loadAll() {
  const step = (p, text) => { $('#loadingBar').style.width = Math.round(p * 100) + '%'; if (text) $('#loadingText').textContent = text; };
  step(0.05, '读取 manifest…');
  const manifest = await fetchJson('data/manifest.json');
  const files = ['samples.json', 'arch_phasenet.json', 'arch_eqtransformer.json', 'features_phasenet.json',
    'features_eqtransformer.json', 'thresholds.json', 'train_acceptance.json', 'metrics.json', 'acceptance.json'];
  const out = {};
  for (let i = 0; i < files.length; i++) {
    step(0.08 + 0.82 * (i / files.length), '读取 ' + files[i] + ' …');
    out[files[i]] = await fetchJson('data/' + files[i]);
  }
  S.manifest = manifest;
  S.samples = out['samples.json'].samples;
  S.sampleMap = Object.fromEntries(S.samples.map((s) => [s.id, s]));
  S.arch.phasenet = out['arch_phasenet.json']; S.arch.eqtransformer = out['arch_eqtransformer.json'];
  S.feat.phasenet = out['features_phasenet.json']; S.feat.eqtransformer = out['features_eqtransformer.json'];
  S.thresholds = out['thresholds.json']; S.acc = out['train_acceptance.json']; S.metrics = out['metrics.json'];
  S.accept = out['acceptance.json'];
  S.leafDelta = {};
  ['phasenet', 'eqtransformer'].forEach((m) => {
    const ld = S.feat[m].paramDelta.leafDelta || {}; const map = {};
    Object.entries(ld).forEach(([k, v]) => {
      const leaf = k.includes('.') ? k.slice(0, k.lastIndexOf('.')) : k;
      const isBn = /running_|num_batches_tracked/.test(k);
      const e = map[leaf] || (map[leaf] = { max: 0, l2: 0, changed: false, bnMax: 0 });
      if (isBn) e.bnMax = Math.max(e.bnMax, v.max || 0);
      else { e.max = Math.max(e.max, v.max || 0); e.l2 += (v.l2 || 0) * (v.l2 || 0); e.changed = e.changed || !!v.changed; }
    });
    S.leafDelta[m] = map;
  });
  if (!S.train.cfg) S.train.cfg = Object.assign({}, TRAIN_DEFAULT);
  S.sampleId = S.samples[0].id;
  S.model = 'eqtransformer'; S.weight = 'candidate';
  S.sel = { kind: 'leaf', block: DEFAULT_SEL.eqtransformer.block, leaf: DEFAULT_SEL.eqtransformer.leaf };
  step(0.95, '读取环境快照…');
  try { S.env = await api('/api/env'); } catch (e) { S.env = null; }
  try { const r = await api('/api/runs'); S.runs = r.runs || []; S.history = r.history || []; } catch (e) { /* ignore */ }
  step(1, '完成');
  await new Promise((r) => setTimeout(r, 120));
  $('#loading').style.display = 'none';
}

/* ---------------- 顶栏 / 连接 ---------------- */
async function healthTick() {
  try {
    const h = await api('/api/health');
    S.healthOk = true; S.conf = h;
    const pill = $('#connPill');
    pill.className = 'conn';
    pill.innerHTML = '<i class="dot"></i><span>已连接 · 实机数据</span><em>' + esc((h.dataVersion || '').replace('T', ' ').slice(5, 19)) + '</em>';
    S.lastOk = Date.now();
  } catch (e) {
    if (S.healthOk) toast('连接中断：工作台服务不可达，显示最后状态', 'err');
    S.healthOk = false;
    const pill = $('#connPill');
    pill.className = 'conn bad';
    pill.innerHTML = '<i class="dot"></i><span>连接中断</span><em>' + esc(new Date(S.lastOk || Date.now()).toLocaleTimeString('zh-CN', { hour12: false })) + ' 快照</em>';
  }
}
function renderTop() {
  const ms = $('#modelSelect'); ms.innerHTML = '';
  ['phasenet', 'eqtransformer'].forEach((m) => {
    const o = $el('option'); o.value = m; o.textContent = MODEL_INFO[m].name;
    if (m === S.model) o.selected = true; ms.appendChild(o);
  });
  const ws = $('#weightSelect'); ws.innerHTML = '';
  ['original', 'candidate'].forEach((w) => {
    const o = $el('option'); o.value = w; o.textContent = WEIGHTS[S.model][w].name + ' · ' + WEIGHTS[S.model][w].desc;
    if (w === S.weight) o.selected = true; ws.appendChild(o);
  });
  const ds = S.manifest.dataset;
  $('#tabMeta').textContent = `official_clean_days · 训练 ${fmtInt(ds.train)} / 开发 ${fmtInt(ds.dev)} 窗 · 导出 ${(S.manifest.generatedAt || '').slice(0, 16).replace('T', ' ')}`;
}

/* ---------------- 模型探索：左栏 ---------------- */
function renderLeft() {
  const tree = $('#modelTree'); const m = S.manifest.models.find((x) => x.id === S.model);
  const info = MODEL_INFO[S.model];
  let html = `<div class="tree-model">${esc(m.name)}</div><div class="tree-desc">${esc(info.desc)}</div>
    <dl class="kv">
      <dt>输入</dt><dd>${shapeStr(m.inputShape)} · 100 Hz</dd>
      <dt>通道</dt><dd>${m.channels.join(' ')}</dd>
      <dt>参数量</dt><dd>${fmtInt(m.weights.original.totalParams)}</dd>
      <dt>叶子层</dt><dd>${m.weights.original.leafCount} 个</dd>
    </dl>
    <div class="tree-sub">权重</div>`;
  ['original', 'candidate'].forEach((w) => {
    const f = m.weights[w]; const wi = WEIGHTS[S.model][w];
    html += `<label class="wopt ${w === S.weight ? 'on' : ''}"><input type="radio" name="w" value="${w}" ${w === S.weight ? 'checked' : ''}>
      <div style="min-width:0"><div class="nm">${wi.name} <span class="chip param">${fmtInt(f.totalParams)}</span></div>
      <div class="ds">${esc(wi.desc)}</div><div class="sha">${esc(f.file.sha256.slice(0, 12))}… · ${fmtInt(f.file.bytes)} B</div></div></label>`;
  });
  html += `<div class="tree-sub">当前权重摘要</div><div class="sha mono" style="font-size:10.5px;color:var(--faint);overflow-wrap:anywhere">${esc(m.weights[S.weight].file.sha256)}</div>`;
  if (S.importInfo) html += `<div id="importInfo" style="margin-top:10px;font-size:11.5px;color:${S.importInfo.ok ? 'var(--ok)' : 'var(--warn)'}">最近导入：${esc(S.importInfo.file || '')}（${esc(S.importInfo.format || '未知格式')}）<br>${esc(S.importInfo.message || '')}</div>`;
  tree.innerHTML = html;
  $('#modelCount').textContent = S.model === 'phasenet' ? 'PN' : 'EQT';
  $$('#modelTree input[name=w]').forEach((r) => r.addEventListener('change', () => { S.weight = r.value; S.waveView = null; renderExplore(); }));

  const sl = $('#sampleList'); sl.innerHTML = '';
  S.samples.forEach((s) => {
    const kl = KIND_LABEL[s.kind] || [s.kind, ''];
    const a = (s[S.model] || {}).arrivals || {};
    const b = $el('button', 'sample-item' + (s.id === S.sampleId ? ' on' : ''),
      `<div class="sample-top"><span class="sample-sta">${esc(s.station)}</span><span class="sample-kind ${kl[1]}">${kl[0]}</span></div>
       <div class="sample-meta">${esc(s.eventId)} · 开发集</div>
       <div class="sample-meta">P ${a.P >= 0 ? (a.P / 100).toFixed(2) + ' s' : '—'} · S ${a.S >= 0 ? (a.S / 100).toFixed(2) + ' s' : '—'}</div>`);
    b.addEventListener('click', () => { S.sampleId = s.id; S.waveView = null; S.waveHover = null; renderExplore(); });
    sl.appendChild(b);
  });
  $('#sampleCount').textContent = S.samples.length + ' 个';
}

/* ---------------- 模型探索：架构画布 ---------------- */
const arch = () => S.arch[S.model];
const featAll = () => S.feat[S.model];
const featW = () => featAll().weights[S.weight];
const featS = () => featW().samples[S.sampleId];
const sampleNow = () => S.sampleMap[S.sampleId];
const blockById = (id) => arch().blocks.find((b) => b.id === id);

function blockShapes(b) {
  const sf = featS(); const ls = (sf && sf.leaf_shapes) || {};
  if (!b.childLeaves || !b.childLeaves.length) return { in: arch().inputShape, out: arch().inputShape };
  const f = b.childLeaves[0], l = b.childLeaves[b.childLeaves.length - 1];
  return { in: (ls[f] || {}).in, out: (ls[l] || {}).out };
}
function leafShapes(name) { return (((featS() || {}).leaf_shapes || {})[name]) || {}; }
function leafAct(name) { return (((featS() || {}).leaves || {})[name]) || null; }
function shortLeafName(block, ln) {
  const kids = block.childLeaves || [];
  if (kids.length < 2) return ln;
  let pre = kids[0];
  for (const k of kids) { let i = 0; while (i < pre.length && i < k.length && pre[i] === k[i]) i++; pre = pre.slice(0, i); }
  pre = pre.replace(/[^.]*$/, '');
  return pre && ln.startsWith(pre) ? (ln.slice(pre.length) || ln) : ln;
}
function sparkSvg(series, w = 58, h = 15, color = '#007C91', sw = 1.2) {
  const s = series || []; if (!s.length) return '';
  let mn = Math.min(...s), mx = Math.max(...s); if (mx === mn) mx = mn + 1;
  const pts = s.map((v, i) => `${(i / (s.length - 1) * w).toFixed(1)},${(h - 2 - ((v - mn) / (mx - mn)) * (h - 4)).toFixed(1)}`).join(' ');
  return `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${color}" stroke-width="${sw}" stroke-linejoin="round" points="${pts}"/></svg>`;
}

function blockCard(b) {
  const sh = blockShapes(b); const params = b.params || 0;
  const isSel = (S.sel.kind === 'block' && S.sel.block === b.id) || (S.sel.kind === 'leaf' && S.sel.block === b.id);
  const card = $el('div', 'block' + (S.expanded.has(b.id) ? ' expanded' : '') + (isSel ? ' sel' : ''));
  card.dataset.block = b.id;
  card.appendChild($el('div', 'block-h', `
    <div class="blk-name"><span>${esc(b.label)}</span><span class="chip frz">${b.virtual ? '输入' : (params ? '可训练' : '无参数')}</span>${b.residual ? '<span class="chip resbadge" title="块内残差相加（跳连）">↻ 残差</span>' : ''}</div>
    <div class="blk-sub">${esc(b.sub || '')}</div>
    <div class="blk-meta"><span class="chip shape" title="输出形状">${shapeStr(sh.out)}</span>${params ? `<span class="chip param">${fmtInt(params)} 参数</span>` : ''}</div>`));
  const nleaves = (b.childLeaves || []).length;
  const foot = $el('div', 'blk-foot', `<span><span class="tri">▸</span> ${b.virtual ? '虚拟输入节点' : nleaves + ' 个子层'}</span><span>${b.virtual ? '' : '点击展开'}</span>`);
  foot.addEventListener('click', (ev) => {
    ev.stopPropagation(); if (!nleaves) return;
    if (S.expanded.has(b.id)) S.expanded.delete(b.id); else S.expanded.add(b.id);
    renderCanvas(); setTimeout(() => { layoutEdges(); fitView(); }, 30);
  });
  card.appendChild(foot);
  if (nleaves) {
    const leaves = $el('div', 'leaves');
    b.childLeaves.forEach((ln) => {
      const li = arch().leaves[ln]; if (!li) return;
      const act = leafAct(ln);
      const row = $el('div', 'leaf' + (S.sel.kind === 'leaf' && S.sel.leaf === ln && S.sel.block === b.id ? ' sel' : ''));
      row.dataset.leaf = ln;
      row.innerHTML = `<div class="leaf-top"><span class="leaf-name" title="${esc(ln)}">${esc(shortLeafName(b, ln))}</span><span class="leaf-type">${esc(li.type)}</span><span class="leaf-params">${fmtInt(li.params)}</span></div>
        <div class="leaf-bot"><span class="leaf-shape">${shapeStr((leafShapes(ln)).out)}</span>${act ? sparkSvg(act.series) : ''}</div>`;
      row.addEventListener('click', (ev) => { ev.stopPropagation(); S.sel = { kind: 'leaf', block: b.id, leaf: ln }; renderCanvas(); renderInspector(); renderBreadcrumb(); });
      leaves.appendChild(row);
    });
    card.appendChild(leaves);
  }
  card.addEventListener('click', () => { S.sel = { kind: 'block', block: b.id, leaf: null }; renderCanvas(); renderInspector(); renderBreadcrumb(); });
  return card;
}

function renderCanvas() {
  const c = $('#canvas'); c.innerHTML = '';
  const A = arch();
  A.columns.forEach((col) => {
    const colEl = $el('div', 'col');
    colEl.appendChild($el('div', 'col-head', `<span>${esc(col.title)}</span>`));
    col.blocks.forEach((bid) => { const b = blockById(bid); if (b) colEl.appendChild(blockCard(b)); });
    c.appendChild(colEl);
  });
  const svg = document.createElementNS(SVGNS, 'svg');
  svg.setAttribute('id', 'edgeLayer'); svg.setAttribute('class', 'edges');
  c.appendChild(svg);
  requestAnimationFrame(layoutEdges);
  renderBreadcrumb();
}
function renderBreadcrumb() {
  const bc = $('#breadcrumb'); const A = arch();
  const b = blockById(S.sel.block);
  let html = `<button data-bc="root">${esc(A.name)}</button>`;
  if (b) html += `<span class="sep">/</span><button data-bc="block">${esc(b.label)}</button>`;
  if (S.sel.kind === 'leaf' && S.sel.leaf) html += `<span class="sep">/</span><span class="mono" style="font-size:11px">${esc(S.sel.leaf)}</span>`;
  bc.innerHTML = html;
  $$('#breadcrumb button').forEach((btn) => btn.addEventListener('click', () => {
    if (btn.dataset.bc === 'root') { S.expanded = new Set(); S.sel = { kind: 'block', block: A.blocks[0].id, leaf: null }; }
    else if (b) S.sel = { kind: 'block', block: b.id, leaf: null };
    renderCanvas(); renderInspector(); setTimeout(fitView, 30);
  }));
}

function anchorPath(e, s, d) {
  const sameCol = Math.abs(s.offsetLeft - d.offsetLeft) < 3;
  if (sameCol) {
    const x1 = s.offsetLeft + s.offsetWidth / 2, y1 = s.offsetTop + s.offsetHeight;
    const x2 = d.offsetLeft + d.offsetWidth / 2, y2 = d.offsetTop;
    const dy = Math.max(6, (y2 - y1) * 0.5);
    return { d: `M${x1},${y1} C${x1},${y1 + dy} ${x2},${y2 - dy} ${x2},${y2}` };
  }
  const x1 = s.offsetLeft + s.offsetWidth, y1 = s.offsetTop + Math.min(26, s.offsetHeight / 2);
  const x2 = d.offsetLeft, y2 = d.offsetTop + Math.min(26, d.offsetHeight / 2);
  // 跳连：从主干上方分层通过
  if (e.kind === 'skip') {
    const topY = Math.min(s.offsetTop, d.offsetTop) - 26;
    return { d: `M${x1},${y1} C${x1 + 18},${topY} ${x2 - 18},${topY} ${x2},${y2}` };
  }
  const cx1 = x1 + (x2 - x1) * 0.45, cx2 = x2 - (x2 - x1) * 0.45;
  return { d: `M${x1},${y1} C${cx1},${y1} ${cx2},${y2} ${x2},${y2}` };
}
function layoutEdges() {
  const c = $('#canvas'), svg = $('#edgeLayer'); if (!svg) return;
  const W = c.scrollWidth, H = c.scrollHeight;
  svg.setAttribute('width', W); svg.setAttribute('height', H); svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  const defs = `<defs>
    <marker id="arr-flow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path class="flow-arrow" d="M0,0 L7,3.5 L0,7 z"/></marker>
    <marker id="arr-skip" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path class="skip-arrow" d="M0,0 L7,3.5 L0,7 z"/></marker></defs>`;
  let body = '';
  (arch().edges || []).forEach((e) => {
    if (e.kind === 'residual') return;
    const s = c.querySelector(`[data-block="${e.from}"]`), d = c.querySelector(`[data-block="${e.to}"]`);
    if (!s || !d) return;
    const r = anchorPath(e, s, d);
    const cls = e.kind === 'skip' ? 'skip' : 'flow';
    const marker = e.kind === 'skip' ? 'arr-skip' : 'arr-flow';
    body += `<path class="edge ${cls}" marker-end="url(#${marker})" d="${r.d}"/>`;
  });
  svg.innerHTML = defs + body;
}
function applyView() {
  const c = $('#canvas');
  c.style.transform = `translate(${S.view.x}px, ${S.view.y}px) scale(${S.view.k})`;
  $('#zoomLbl').textContent = Math.round(S.view.k * 100) + '%';
}
function fitView() {
  const wrap = $('#canvasWrap'), c = $('#canvas');
  const cw = c.scrollWidth || 1, ch = c.scrollHeight || 1;
  let k = Math.min((wrap.clientWidth - 10) / cw, (wrap.clientHeight - 10) / ch, 1.18);
  k = Math.max(0.8, Math.min(1.18, k));
  const x = (wrap.clientWidth - cw * k) / 2, y = (wrap.clientHeight - ch * k) / 2;
  S.view = { k, x: Math.max(4, x), y: Math.max(4, y) }; applyView();
}
function zoomAt(factor, cx, cy) {
  const wrap = $('#canvasWrap'); const rect = wrap.getBoundingClientRect();
  if (cx == null) cx = rect.left + wrap.clientWidth / 2;
  if (cy == null) cy = rect.top + wrap.clientHeight / 2;
  const k0 = S.view.k, k = Math.max(0.35, Math.min(2.4, k0 * factor));
  const px = (cx - rect.left - S.view.x) / k0, py = (cy - rect.top - S.view.y) / k0;
  S.view.x = cx - rect.left - px * k; S.view.y = cy - rect.top - py * k; S.view.k = k; applyView();
}

/* ---------------- 右栏 inspector ---------------- */
function deltaRow(leaf) {
  const d = (S.leafDelta[S.model] || {})[leaf] || { max: 0, l2: 0, bnMax: 0 };
  return `<div class="delta-row"><span>候选 vs 原版 Δmax</span><b>${fmtNum(d.max, 5)}</b></div>
    <div class="delta-row"><span>候选 vs 原版 ΔL2</span><b>${fmtNum(d.l2, 4)}</b></div>
    ${d.bnMax ? `<div class="delta-row"><span>BN 统计量 Δmax</span><b>${fmtNum(d.bnMax, 5)}</b></div>` : ''}`;
}
function actChart(series, w = 264, h = 60, color = '#007C91') {
  if (!series || !series.length) return '<div class="hint">（该层无激活记录：可按需重新解析提取）</div>';
  let mn = Math.min(...series), mx = Math.max(...series); if (mn === mx) { mx = mn + 1; mn -= 1; }
  const X = (i) => (i / (series.length - 1) * (w - 8) + 4).toFixed(1);
  const Y = (v) => (h - 6 - ((v - mn) / (mx - mn)) * (h - 12)).toFixed(1);
  const pts = series.map((v, i) => `${X(i)},${Y(v)}`).join(' ');
  const zero = (mn <= 0 && mx >= 0) ? `<line x1="4" y1="${Y(0)}" x2="${w - 4}" y2="${Y(0)}" stroke="#D7E0EA" stroke-dasharray="3 3"/>` : '';
  const area = `M4,${h - 6} L${series.map((v, i) => `${X(i)},${Y(v)}`).join(' L')} L${w - 4},${h - 6} Z`;
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${zero}<path d="${area}" fill="rgba(0,124,145,.10)"/><polyline fill="none" stroke="${color}" stroke-width="1.5" stroke-linejoin="round" points="${pts}"/></svg>`;
}
function heatSvg(act, w = 264) {
  if (!act || !act.heat || !act.heat.length) return '<div class="hint">该层无热力图（激活缺失；点击“重新解析”提取）</div>';
  const H = act.heat, ch = H.length, bins = H[0].length, cw = w / bins, chH = 9, h = chH * ch;
  let mn = Infinity, mx = -Infinity;
  H.forEach((r) => r.forEach((v) => { if (v < mn) mn = v; if (v > mx) mx = v; }));
  const span = (mx - mn) || 1;
  let out = `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" shape-rendering="crispEdges">`;
  H.forEach((row, r) => row.forEach((v, k) => {
    const t = (v - mn) / span;
    // 青蓝单色刻度，位移保持连续可辨
    const c = `rgb(${Math.round(233 - 200 * t)},${Math.round(245 - 130 * t)},${Math.round(248 - 88 * t)})`;
    out += `<rect x="${(k * cw).toFixed(1)}" y="${r * chH}" width="${cw.toFixed(1)}" height="${chH}" fill="${c}"/>`;
  }));
  out += '</svg>';
  return `<div class="heat-wrap">${out}<div class="heat-legend"><span>通道 0–${ch - 1} · ${bins} 时间箱</span><span>${fmtNum(mn, 2)} → ${fmtNum(mx, 2)}</span></div></div>`;
}

function renderInspector() {
  const head = $('#inspHead'), body = $('#inspBody'); const A = arch();
  if (S.sel.kind === 'leaf' && S.sel.leaf) {
    const ln = S.sel.leaf; const li = A.leaves[ln]; if (!li) return;
    const lsh = leafShapes(ln); const act = leafAct(ln); const blk = blockById(S.sel.block);
    head.innerHTML = `<div class="insp-kicker">选中层 · ${esc(li.type)}</div><div class="insp-name">${esc(li.name)}</div>
      <div class="insp-path">${esc(blk ? blk.label + ' / ' : '')}${esc(ln)}</div>
      <div style="display:flex;gap:6px;margin-top:7px;flex-wrap:wrap"><span class="tag ${li.trainable ? 'pass' : ''}">${li.trainable ? '可训练' : (li.hasParams ? '冻结' : '无参数')}</span>
      <span class="chip">${fmtInt(li.params)} 参数</span><span class="chip">${esc(li.type)}</span></div>`;
    body.innerHTML = `
      <div class="sec-title">形状（真实前向）</div>
      <div class="stat-grid"><div class="stat"><div class="k">输入</div><div class="v">${shapeStr(lsh.in)}</div></div><div class="stat"><div class="k">输出</div><div class="v">${shapeStr(lsh.out)}</div></div></div>
      <div class="sec-title">激活统计 · 当前样本</div>
      ${(!S.sampleId && !act) ? '<div class="hint">当前窗口不是 4 个预载样本之一：未缓存逐层激活（波形与 P/S 概率仍按当前窗显示）。切到预载窗（TQU/GZA/JLO/XJI）可看激活曲线与热力图，或点击“重新解析”。</div>' : ''}
      ${act ? `<div class="stat-grid">
        <div class="stat"><div class="k">均值</div><div class="v">${fmtNum(act.mean, 3)}</div></div><div class="stat"><div class="k">标准差</div><div class="v">${fmtNum(act.std, 3)}</div></div>
        <div class="stat"><div class="k">峰值</div><div class="v">${fmtNum(act.peak, 3)}</div></div><div class="stat"><div class="k">零值比例</div><div class="v">${pct(act.sparsity)}</div></div></div>
      <div class="sec-title">激活曲线（48 点时间摘要）</div><div class="act-chart">${actChart(act.series)}<div class="act-foot"><span>${fmtNum(act.min, 2)}</span><span>${fmtNum(act.max, 2)}</span></div></div>
      <div class="sec-title">特征热力图 · 通道 × 时间</div>${heatSvg(act)}`
        : '<div class="hint">该层在当前样本下没有被调用，或激活未导出：点击上方“重新解析”按需提取。</div>'}
      <div class="sec-title">权重变化（候选 vs 原版）</div>${deltaRow(ln)}
      <div class="hint" style="margin-top:8px">特征时间轴映射：激活时序为卷积/池化后的相对时间，长度见输出形状；输入采样 ${A.window} 点 = ${(A.window / 100).toFixed(2)} s（100 Hz）。</div>`;
    return;
  }
  const b = blockById(S.sel.block) || A.blocks[0]; if (!b) return;
  const sh = blockShapes(b); const lMap = S.leafDelta[S.model] || {};
  let dmax = 0, dl2 = 0;
  (b.childLeaves || []).forEach((ln) => { const d = lMap[ln]; if (d) { dmax = Math.max(dmax, d.max); dl2 += d.l2 * d.l2; } });
  head.innerHTML = `<div class="insp-kicker">选中模块 · ${(b.childLeaves || []).length} 个子层</div><div class="insp-name">${esc(b.label)}</div>
    <div class="insp-path">${esc(b.sub || '')}</div><div style="display:flex;gap:6px;margin-top:7px"><span class="chip param">${fmtInt(b.params)} 参数</span><span class="chip shape">${shapeStr(sh.out)}</span></div>`;
  const kids = (b.childLeaves || []).map((ln) => {
    const li = A.leaves[ln]; const act = leafAct(ln);
    return `<div class="leaf" data-child="${esc(ln)}" style="cursor:pointer" title="${esc(ln)}"><div class="leaf-top"><span class="leaf-name">${esc(shortLeafName(b, ln))}</span><span class="leaf-type">${esc(li.type)}</span><span class="leaf-params">${fmtInt(li.params)}</span></div><div class="leaf-bot"><span class="leaf-shape">${shapeStr((leafShapes(ln)).out)}</span>${act ? sparkSvg(act.series) : ''}</div></div>`;
  }).join('');
  body.innerHTML = `<div class="sec-title">模块形状</div><div class="stat-grid"><div class="stat"><div class="k">输入</div><div class="v">${shapeStr(sh.in)}</div></div><div class="stat"><div class="k">输出</div><div class="v">${shapeStr(sh.out)}</div></div></div>
    <div class="sec-title">候选 vs 原版 · 模块内最大变化</div><div class="delta-row"><span>参数 Δmax</span><b>${fmtNum(dmax, 5)}</b></div><div class="delta-row"><span>参数 ΔL2</span><b>${fmtNum(Math.sqrt(dl2), 4)}</b></div>
    <div class="sec-title">子层（点击选中）</div>${kids || '<div class="hint">虚拟输入节点。</div>'}`;
  $$('#inspBody .leaf', body).forEach((n) => n.addEventListener('click', () => {
    S.sel = { kind: 'leaf', block: b.id, leaf: n.dataset.child };
    if (!S.expanded.has(b.id)) S.expanded.add(b.id);
    renderCanvas(); renderInspector(); renderBreadcrumb();
  }));
}

/* ---------------- 波形（拖拽框选 / 滚轮缩放 / 十字线 / 保峰降采样） ---------------- */
function waveRange(n) {
  const tMax = (n - 1) / 100;
  if (!S.waveView) return [0, tMax];
  return [Math.max(0, S.waveView[0]), Math.min(tMax, S.waveView[1])];
}
function displayWave() {
  const smp = sampleNow()[S.model]; const wave = smp.wave; const n = wave[0].length;
  const [t0, t1] = waveRange(n);
  return { wave, n, t0, t1, i0: Math.max(0, Math.floor(t0 * 100)), i1: Math.min(n - 1, Math.ceil(t1 * 100)) };
}
function drawWave(ctx, W, H, opts) {
  opts = opts || {};
  const model = S.model, w = S.weight, sid = S.sampleId;
  const s = S.sampleMap[sid]; if (!s) return;
  const smp = s[model]; const feat = S.feat[model].weights[w].samples[sid];
  const other = w === 'candidate' ? 'original' : 'candidate';
  const featOther = S.feat[model].weights[other].samples[sid];
  const n = smp.wave[0].length, sr = 100;
  const fam = getComputedStyle(document.body).fontFamily;
  ctx.save(); ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, W, H);
  const left = 54, right = 16, top = opts.header ? 48 : 10, bottom = 28;
  const [t0, t1] = opts.header ? [0, (n - 1) / sr] : waveRange(n);
  const plotW = W - left - right, plotH = H - top - bottom;
  const gap = H < 190 ? 5 : 8;
  let wl = Math.max(8, Math.min(34, Math.floor((plotH - Math.max(30, plotH * 0.32) - 3 * gap - 8) / 3)));
  const yp = top + 3 * (wl + gap) + 4;
  const ph = Math.max(24, H - bottom - yp);
  const X = (t) => left + (t - t0) / Math.max(1e-6, t1 - t0) * plotW;

  if (opts.header) {
    const a = smp.arrivals || {};
    ctx.fillStyle = '#17283B'; ctx.font = '700 13px ' + fam;
    ctx.fillText(`泸定 · 震相工作台 — ${MODEL_INFO[model].name} · ${WEIGHTS[model][w].name}`, 16, 20);
    ctx.fillStyle = '#50647A'; ctx.font = '12px ' + fam;
    ctx.fillText(`${sid} · 窗长 ${(n / sr).toFixed(2)} s · 100 Hz · ${smp.channels.join('')} · P ${a.P >= 0 ? (a.P / sr).toFixed(2) + ' s' : '—'} · S ${a.S >= 0 ? (a.S / sr).toFixed(2) + ' s' : '—'} · 阈值 ${S.thr.toFixed(2)}`, 16, 37);
    ctx.textAlign = 'right'; ctx.font = '12px ' + fam;
    let x = W - 16; [['S', '#BF5700'], ['P', '#007C91'], ['D', '#7552B8'], ['另一权重·虚线', '#8A9AAF']].forEach(([t, c]) => { ctx.fillStyle = c; ctx.fillText(t, x, 20); x -= ctx.measureText(t).width + 14; });
    ctx.textAlign = 'left';
  }
  // 网格与时间刻度
  ctx.strokeStyle = '#EDF2F7'; ctx.lineWidth = 1; ctx.font = '12px ' + fam; ctx.fillStyle = '#66788C';
  const span = t1 - t0; const step = span > 40 ? 10 : span > 18 ? 5 : span > 6 ? 2 : span > 2 ? 0.5 : 0.1;
  for (let t = Math.ceil(t0 / step) * step; t <= t1 + 1e-6; t += step) {
    const x = X(t); ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, H - bottom); ctx.stroke();
    ctx.fillText(t.toFixed(step < 1 ? 1 : 0) + ' s', x - 8, H - 9);
  }
  // 通道标签与基线
  const cols = { E: '#007C91', N: '#50647A', Z: '#17283B' };
  const comps = [];
  smp.channels.forEach((ch, ci) => {
    const y0 = top + ci * (wl + gap);
    comps.push({ ch, y0, h: wl, mid: y0 + wl / 2 });
    ctx.strokeStyle = '#F3F6FA'; ctx.beginPath(); ctx.moveTo(left, y0 + wl + gap / 2); ctx.lineTo(W - right, y0 + wl + gap / 2); ctx.stroke();
    ctx.fillStyle = '#50647A'; ctx.font = '12px ' + fam; ctx.fillText(ch, 10, y0 + wl / 2 + 4);
  });
  ctx.fillStyle = '#50647A'; ctx.font = '11px ' + fam; ctx.fillText('概率', 12, yp - 4);
  ctx.fillText('1.0', 36, yp + 10); ctx.fillText('0.0', 36, yp + ph - 1);
  // 波形（保峰降采样）
  comps.forEach((ln, ci) => {
    const arr = smp.wave[ci]; let mx = 0;
    for (let i = 0; i < n; i++) mx = Math.max(mx, Math.abs(arr[i])); mx = mx || 1;
    const amp = ln.h / 2 - 2; ctx.beginPath(); ctx.strokeStyle = cols[ln.ch] || '#334155'; ctx.lineWidth = 1.1;
    const i0 = Math.max(0, Math.floor(t0 * sr)), i1 = Math.min(n - 1, Math.ceil(t1 * sr));
    const perPx = (i1 - i0) / Math.max(1, plotW);
    if (perPx > 1.5) {
      for (let px = 0; px < plotW; px++) {
        const a = i0 + Math.floor(px * perPx), b = Math.min(i1, Math.floor((px + 1) * perPx) + 1);
        let mn = arr[a], mxv = arr[a];
        for (let k = a + 1; k < b; k++) { if (arr[k] < mn) mn = arr[k]; if (arr[k] > mxv) mxv = arr[k]; }
        const x = left + px;
        ctx.moveTo(x, ln.mid - (mxv / mx) * amp); ctx.lineTo(x, ln.mid - (mn / mx) * amp);
      }
    } else {
      for (let i = i0; i <= i1; i++) {
        const x = left + (i / sr - t0) / Math.max(1e-6, t1 - t0) * plotW, y = ln.mid - (arr[i] / mx) * amp;
        if (i === i0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
    }
    ctx.stroke();
  });
  // 参考到时
  const arrRef = smp.arrivals || {};
  ['P', 'S'].forEach((ph2) => {
    const idx = arrRef[ph2]; if (idx == null || idx < 0) return;
    const x = X(idx / sr); if (x < left - 1 || x > W - right + 1) return;
    ctx.save(); ctx.strokeStyle = ph2 === 'P' ? '#007C91' : '#BF5700'; ctx.setLineDash([4, 4]); ctx.lineWidth = 1.4;
    ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, H - bottom); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = ph2 === 'P' ? '#00677A' : '#A34B00'; ctx.font = '700 12px ' + fam;
    const txt = `${ph2} 参考 ${(idx / sr).toFixed(2)} s`; const tw = ctx.measureText(txt).width;
    ctx.fillText(txt, Math.min(x + 4, W - right - tw), top + 11); ctx.restore();
  });
  // 概率曲线
  const nb = feat.probs.P.length; const py = (v) => yp + ph - Math.max(0, Math.min(1, v)) * ph;
  const curve = (arr, color, lw, dash) => {
    ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.setLineDash(dash || []);
    ctx.beginPath();
    for (let k = 0; k < nb; k++) {
      const t = k / (nb - 1) * ((n - 1) / sr); if (t < t0 - 0.2 || t > t1 + 0.2) continue;
      const x = X(t), y = py(arr[k]);
      if (k === 0 || t < t0 - 0.2) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke(); ctx.restore();
  };
  if (feat.probs.D) curve(feat.probs.D, 'rgba(117,82,184,.55)', 1.1, null);
  if (feat.probs.N) curve(feat.probs.N, 'rgba(117,82,184,.45)', 1.1, null);
  if (S.compare && featOther) {
    curve(featOther.probs.P, 'rgba(0,124,145,.45)', 1.2, [3, 3]);
    curve(featOther.probs.S, 'rgba(191,87,0,.45)', 1.2, [3, 3]);
  }
  curve(feat.probs.P, '#007C91', 2); curve(feat.probs.S, '#BF5700', 2);
  // 阈值线
  const yThr = py(S.thr);
  ctx.save(); ctx.strokeStyle = '#A7B6C6'; ctx.setLineDash([5, 4]); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(left, yThr); ctx.lineTo(W - right, yThr); ctx.stroke();
  ctx.setLineDash([]); ctx.fillStyle = '#50647A'; ctx.font = '11px ' + fam; ctx.fillText(S.thr.toFixed(2), 8, yThr + 4);
  ctx.restore();
  // 峰值
  ['P', 'S'].forEach((ph2) => {
    const pk = feat.peaks[ph2]; if (!pk) return;
    const t = pk.idx / sr; if (t < t0 || t > t1) return;
    const x = X(t), y = py(pk.value); const on = pk.value >= S.thr;
    ctx.beginPath(); ctx.arc(x, y, on ? 3.8 : 2.4, 0, Math.PI * 2);
    ctx.fillStyle = on ? (ph2 === 'P' ? '#007C91' : '#BF5700') : '#C7D3DF'; ctx.fill();
    if (on) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.4; ctx.stroke(); ctx.fillStyle = ph2 === 'P' ? '#00677A' : '#A34B00'; ctx.font = '700 11px ' + fam; ctx.fillText(`${ph2} ${pk.value.toFixed(2)}`, Math.min(x + 5, W - right - 44), Math.max(y - 6, yp + 10)); }
  });
  // 悬停十字线
  const hov = opts.header ? null : S.waveHover;
  if (hov && hov.x >= left && hov.x <= left + plotW) {
    ctx.save(); ctx.strokeStyle = 'rgba(23,40,59,.35)'; ctx.lineWidth = 1; ctx.setLineDash([2, 3]);
    ctx.beginPath(); ctx.moveTo(hov.x, top); ctx.lineTo(hov.x, H - bottom); ctx.stroke();
    if (hov.y != null) { ctx.beginPath(); ctx.moveTo(left, hov.y); ctx.lineTo(W - right, hov.y); ctx.stroke(); }
    ctx.restore();
  }
  ctx.restore();
  ctx.__geom = { left, right, top, bottom, plotW, plotH, t0, t1, yp, ph, wl, gap, n };
}

function renderWave() {
  const wrap = $('.wave-canvas-wrap'); const cv = $('#waveCanvas'); if (!wrap || !cv) return;
  const dpr = window.devicePixelRatio || 1;
  const W = wrap.clientWidth - 16, H = wrap.clientHeight - 10;
  if (W < 60 || H < 50) return;
  cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  cv.style.width = W + 'px'; cv.style.height = H + 'px';
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  S.waveGeom = null;
  drawWave(ctx, W, H);
  S.waveGeom = ctx.__geom; S.waveSize = [W, H];
  const s = sampleNow(); const smp = s[S.model]; const a = smp.arrivals || {};
  const fs = S.waveView ? ` · 视图 ${S.waveView[0].toFixed(1)}–${S.waveView[1].toFixed(1)} s` : '';
  $('#waveSub').textContent = `${s.station} · ${s.id} · ${(smp.wave[0].length / 100).toFixed(2)} s · ${smp.channels.join('')} · P ${a.P >= 0 ? (a.P / 100).toFixed(2) + ' s' : '—'} / S ${a.S >= 0 ? (a.S / 100).toFixed(2) + ' s' : '—'}${fs}`;
}
function waveProbeAt(t) {
  const model = S.model, sid = S.sampleId; const s = S.sampleMap[sid]; const smp = s[model];
  const feat = S.feat[model].weights[S.weight].samples[sid]; const n = smp.wave[0].length;
  const idx = Math.max(0, Math.min(n - 1, Math.round(t * 100)));
  const nb = feat.probs.P.length; const k = Math.max(0, Math.min(nb - 1, Math.round(idx / (n - 1) * (nb - 1))));
  const a = smp.arrivals || {};
  return { idx, t: idx / 100, amp: smp.wave.map((w) => w[idx]), p: feat.probs.P[k], s: feat.probs.S[k], d: feat.probs.D ? feat.probs.D[k] : null,
    refP: a.P >= 0 ? a.P / 100 : null, refS: a.S >= 0 ? a.S / 100 : null, channels: smp.channels };
}
function waveTipHtml(pr) {
  const off = (r, t) => (r == null ? '—' : (t - r >= 0 ? '+' : '') + (t - r).toFixed(2) + ' s');
  const amp = pr.channels.map((c, i) => `${c} ${pr.amp[i].toFixed(2)}`).join(' · ');
  return `<b>t ${pr.t.toFixed(2)} s · 采样 ${pr.idx}</b><br>${esc(amp)}<br>P ${pr.p.toFixed(3)} · S ${pr.s.toFixed(3)}${pr.d != null ? ' · D ' + pr.d.toFixed(3) : ''}<br>P 参考 ${pr.refP != null ? pr.refP.toFixed(2) + ' s（' + off(pr.refP, pr.t) + '）' : '—'}<br>S 参考 ${pr.refS != null ? pr.refS.toFixed(2) + ' s（' + off(pr.refS, pr.t) + '）' : '—'}`;
}

/* ---------------- 渲染主流程（探索页） ---------------- */
function renderExplore() {
  renderTop(); renderLeft(); renderCanvas(); renderInspector(); renderWave();
  setTimeout(() => { layoutEdges(); fitView(); renderWave(); }, 40);
}
function renderAll() { renderExplore(); if (S.tab === 'train') renderTrain(); if (S.tab === 'threshold') renderThreshold(); if (S.tab === 'env') renderEnv(); if (S.tab === 'accept') renderAccept(); }

/* ---------------- 页签与顶栏交互 ---------------- */
function switchTab(tab) {
  S.tab = tab;
  $$('#tabbar .tab').forEach((t) => t.classList.toggle('on', t.dataset.tab === tab));
  ['explore', 'train', 'threshold', 'env', 'accept', 'attr'].forEach((k) => { const el = $('#view-' + k); if (el) el.hidden = k !== tab; });
  if (tab === 'attr' && typeof attrOnTab === 'function') attrOnTab();
  if (tab === 'explore') requestAnimationFrame(() => { layoutEdges(); renderWave(); });
  if (tab === 'train') { renderTrain(); }
  if (tab === 'threshold') renderThreshold();
  if (tab === 'env') { renderEnv(); refreshEnv(); }
  if (tab === 'accept') renderAccept();
}
function toggleFocus(force) {
  const on = force == null ? !S.focus : force;
  S.focus = on; document.body.classList.toggle('focus', on); $('#focusBar').hidden = !on;
  $('#focusSub').textContent = on ? `${MODEL_INFO[S.model].name} · ${WEIGHTS[S.model][S.weight].name} · ${S.sampleId}` : '';
  setTimeout(() => { layoutEdges(); fitView(); renderWave(); }, 60);
}
function setupGlobalUI() {
  $('#modelSelect').addEventListener('change', (e) => {
    if (typeof selectModel === 'function') { selectModel(e.target.value).catch((err) => toast('模型切换失败：' + err.message, 'err')); return; }
    S.model = e.target.value; S.weight = 'candidate'; S.waveView = null;
    const d = DEFAULT_SEL[S.model]; S.sel = { kind: 'leaf', block: d.block, leaf: d.leaf }; S.expanded = new Set();
    renderExplore(); setTimeout(() => { layoutEdges(); fitView(); renderWave(); }, 40);
  });
  $('#weightSelect').addEventListener('change', (e) => { S.weight = e.target.value; S.waveView = null; renderExplore(); setTimeout(fitView, 30); });
  $$('#tabbar .tab').forEach((t) => t.addEventListener('click', () => switchTab(t.dataset.tab)));
  const menu = $('#exportMenu');
  $('#btnMenu').addEventListener('click', (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; $('#btnMenu').setAttribute('aria-expanded', String(!menu.hidden)); });
  document.addEventListener('click', (e) => { if (!menu.hidden && !e.target.closest('.menu-wrap')) { menu.hidden = true; $('#btnMenu').setAttribute('aria-expanded', 'false'); } });
  $$('#exportMenu button').forEach((b) => b.addEventListener('click', () => { menu.hidden = true; doExport(b.dataset.export); }));
  $('#btnFocus').addEventListener('click', () => toggleFocus(true));
  $('#btnExitFocus').addEventListener('click', () => toggleFocus(false));
  $('#thrRange').addEventListener('input', (e) => { S.thr = Number(e.target.value); $('#thrVal').textContent = S.thr.toFixed(2); renderWave(); });
  $('#cmpToggle').addEventListener('change', (e) => { S.compare = e.target.checked; renderWave(); });
  $('#btnWaveReset').addEventListener('click', () => { S.waveView = null; renderWave(); });
  $('#btnCollapse').addEventListener('click', () => { S.expanded = new Set(); renderCanvas(); setTimeout(() => { layoutEdges(); fitView(); }, 30); });
  $('#btnExpand').addEventListener('click', () => { if (S.sel.block) S.expanded.add(S.sel.block); renderCanvas(); setTimeout(() => { layoutEdges(); fitView(); }, 30); });
  $('#zoomIn').addEventListener('click', () => zoomAt(1.18));
  $('#zoomOut').addEventListener('click', () => zoomAt(1 / 1.18));
  $('#btnFit').addEventListener('click', fitView);
  $('#searchInput').addEventListener('keydown', (e) => { if (e.key === 'Enter') locateFromSearch(e.target.value.trim().toLowerCase()); });
  $('#btnReparse').addEventListener('click', () => triggerJob('reparse', '重新解析模型结构（sjg 实机）'));
  $('#btnImport').addEventListener('click', () => $('#fileImport').click());
  $('#fileImport').addEventListener('change', (e) => {
    const f = e.target.files && e.target.files[0];
    if (f && typeof uploadWeightFile === 'function') uploadWeightFile(f);
    e.target.value = '';
  });
  $('#btnRetry').addEventListener('click', () => location.reload());
  $('#btnErrClose').addEventListener('click', () => { $('#errorBox').hidden = true; });
  $('#jobHide').addEventListener('click', () => { $('#jobBar').hidden = true; });
  const cm = $('#confirmClose'); if (cm) cm.addEventListener('click', () => { $('#confirmModal').hidden = true; });
  // 画布缩放/平移
  const wrap = $('#canvasWrap');
  wrap.addEventListener('wheel', (e) => { e.preventDefault(); zoomAt(e.deltaY < 0 ? 1.08 : 1 / 1.08, e.clientX, e.clientY); }, { passive: false });
  let drag = null;
  wrap.addEventListener('pointerdown', (e) => { if (e.target.closest('.block')) return; drag = { x: e.clientX, y: e.clientY, vx: S.view.x, vy: S.view.y, id: e.pointerId }; wrap.setPointerCapture(e.pointerId); wrap.style.cursor = 'grabbing'; });
  wrap.addEventListener('pointermove', (e) => { if (!drag || e.pointerId !== drag.id) return; S.view.x = drag.vx + (e.clientX - drag.x); S.view.y = drag.vy + (e.clientY - drag.y); applyView(); });
  const endDrag = () => { drag = null; wrap.style.cursor = ''; };
  wrap.addEventListener('pointerup', endDrag); wrap.addEventListener('pointercancel', endDrag);
  // 分隔条
  const split = $('#splitter'), ex = $('#exploreGrid');
  split.addEventListener('pointerdown', (e) => {
    e.preventDefault(); split.setPointerCapture(e.pointerId); split.classList.add('drag');
    const startY = e.clientY, startH = parseFloat(getComputedStyle(ex).getPropertyValue('--wave-h')) || 300;
    const move = (ev) => {
      const total = ex.clientHeight; const h = Math.max(150, Math.min(total - 220, startH + (startY - ev.clientY)));
      ex.style.setProperty('--wave-h', h + 'px');
      layoutEdges(); renderWave();
    };
    const up = () => { split.classList.remove('drag'); ex.dataset.userWave = '1'; window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', up);
  });
  // 波形交互
  const cv = $('#waveCanvas');
  let wdrag = null;
  const localXY = (ev) => { const r = cv.getBoundingClientRect(); const W = S.waveSize ? S.waveSize[0] : r.width, H = S.waveSize ? S.waveSize[1] : r.height; return { x: (ev.clientX - r.left) * W / r.width, y: (ev.clientY - r.top) * H / r.height }; };
  cv.addEventListener('mousemove', (ev) => {
    const g = S.waveGeom; if (!g) return; const p = localXY(ev);
    const t = g.t0 + (p.x - g.left) / g.plotW * (g.t1 - g.t0);
    S.waveHover = { x: p.x, y: p.y, t };
    if (wdrag) { wdrag.x1 = p.x; S.waveHover = null; }
    renderWave(); redrawHoverOverlay();
    if (!wdrag && p.x >= g.left && p.x <= g.left + g.plotW) {
      const pr = waveProbeAt(Math.max(g.t0, Math.min(g.t1, t)));
      const tip = $('#waveTip'); tip.hidden = false; tip.innerHTML = waveTipHtml(pr);
      const wrapR = $('.wave-canvas-wrap').getBoundingClientRect(); const cvR = cv.getBoundingClientRect();
      let tx = ev.clientX - wrapR.left + 14, ty = ev.clientY - wrapR.top - 10;
      const tw = tip.offsetWidth, th = tip.offsetHeight;
      if (tx + tw > wrapR.width - 6) tx = ev.clientX - wrapR.left - tw - 14;
      if (ty + th > wrapR.height - 4) ty = ev.clientY - wrapR.top - th - 8;
      if (ty < 2) ty = 2;
      tip.style.left = tx + 'px'; tip.style.top = ty + 'px';
    } else { $('#waveTip').hidden = true; }
  });
  cv.addEventListener('mouseleave', () => { S.waveHover = null; $('#waveTip').hidden = true; if (!wdrag) renderWave(); else redrawHoverOverlay(); });
  cv.addEventListener('mousedown', (ev) => { const g = S.waveGeom; const p = localXY(ev); if (p.x < g.left || p.x > g.left + g.plotW) return; wdrag = { x0: p.x, x1: p.x }; S.dragSel = wdrag; });
  window.addEventListener('mouseup', () => {
    if (wdrag && S.waveGeom) {
      const g = S.waveGeom; const a = Math.min(wdrag.x0, wdrag.x1), b = Math.max(wdrag.x0, wdrag.x1);
      S.dragSel = null;
      if (b - a > 6) {
        const ta = g.t0 + (a - g.left) / g.plotW * (g.t1 - g.t0), tb = g.t0 + (b - g.left) / g.plotW * (g.t1 - g.t0);
        if (tb - ta > 0.15) { S.waveView = [ta, tb]; toast(`已放大到 ${ta.toFixed(2)}–${tb.toFixed(2)} s（双击复位）`); }
      }
      wdrag = null; renderWave();
    }
  });
  cv.addEventListener('dblclick', () => { S.waveView = null; renderWave(); });
  cv.addEventListener('wheel', (ev) => {
    ev.preventDefault(); const g = S.waveGeom; if (!g) return;
    const p = localXY(ev); const t = g.t0 + Math.max(0, Math.min(1, (p.x - g.left) / g.plotW)) * (g.t1 - g.t0);
    const f = ev.deltaY < 0 ? 0.82 : 1.22; const span = (g.t1 - g.t0) * f;
    let a = t - (t - g.t0) * f, b = a + span; const tMax = (S.waveGeom ? (S.sampleMap[S.sampleId][S.model].wave[0].length - 1) / 100 : 60);
    if (a < 0) { b -= a; a = 0; } if (b > tMax) { a -= (b - tMax); b = tMax; }
    if (b - a < 0.2) return;
    S.waveView = Math.max(0, a) >= tMax - 61 ? null : [Math.max(0, a), b];
    S.waveHover = null; $('#waveTip').hidden = true; renderWave();
  }, { passive: false });
  cv.addEventListener('keydown', (ev) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(ev.key)) return; ev.preventDefault();
    const g = S.waveGeom; if (!g) return; const stepT = (ev.shiftKey ? 10 : 1) / 100;
    let t = S.waveHover ? S.waveHover.t : g.t0; t = Math.max(g.t0, Math.min(g.t1, t + (ev.key === 'ArrowRight' ? stepT : -stepT)));
    const x = g.left + (t - g.t0) / (g.t1 - g.t0) * g.plotW;
    S.waveHover = { x, y: null, t }; renderWave(); redrawHoverOverlay(); $('#waveTip').hidden = true;
  });
  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { if (S.dragSel) { S.dragSel = null; return; } if (S.focus) { toggleFocus(false); return; } S.sel = { kind: 'block', block: arch().blocks[0].id, leaf: null }; renderCanvas(); renderInspector(); }
  });
  window.addEventListener('resize', () => { clearTimeout(S._rz); S._rz = setTimeout(() => { applyDefaultWaveH(); layoutEdges(); renderWave(); }, 120); });
}
function redrawHoverOverlay() {
  const cv = $('#waveCanvas'); if (!cv || !S.waveSize) return;
  // 重绘整幅（含十字线与拖拽框）
  const dpr = window.devicePixelRatio || 1; const ctx = cv.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0); drawWave(ctx, S.waveSize[0], S.waveSize[1]);
  if (S.dragSel) {
    const g = S.waveGeom; if (!g) return;
    const a = Math.min(S.dragSel.x0, S.dragSel.x1), b = Math.max(S.dragSel.x0, S.dragSel.x1);
    ctx.fillStyle = 'rgba(36,85,195,.12)'; ctx.fillRect(a, g.top, b - a, g.plotH);
    ctx.strokeStyle = 'rgba(36,85,195,.6)'; ctx.strokeRect(a, g.top, b - a, g.plotH);
  }
}
function locateFromSearch(q) {
  if (!q) return; const A = arch();
  let hitBlock = null, hitLeaf = null;
  for (const b of A.blocks) {
    if ((b.label || '').toLowerCase().includes(q) || (b.id || '').toLowerCase().includes(q)) { hitBlock = b; hitLeaf = (b.childLeaves || [])[0] || null; break; }
    for (const ln of (b.childLeaves || [])) if (ln.toLowerCase().includes(q)) { hitBlock = b; hitLeaf = ln; break; }
    if (hitBlock) break;
  }
  if (!hitBlock) { toast('没有匹配的层：' + q, 'err'); return; }
  S.expanded.add(hitBlock.id);
  S.sel = hitLeaf ? { kind: 'leaf', block: hitBlock.id, leaf: hitLeaf } : { kind: 'block', block: hitBlock.id, leaf: null };
  renderCanvas(); renderInspector();
  $$('.block').forEach((el) => el.classList.toggle('hit', el.dataset.block === hitBlock.id));
  requestAnimationFrame(() => {
    layoutEdges();
    const node = hitLeaf ? $(`[data-leaf="${CSS.escape(hitLeaf)}"]`) : $(`[data-block="${hitBlock.id}"]`);
    if (node) {
      const wrap = $('#canvasWrap').getBoundingClientRect(), r = node.getBoundingClientRect();
      S.view.x += (wrap.left + wrap.width * 0.45) - (r.left + r.width / 2);
      S.view.y += (wrap.top + wrap.height * 0.4) - (r.top + r.height / 2);
      applyView();
    }
    toast('已定位：' + (hitLeaf || hitBlock.label));
  });
}


/* ================= 作业（环境/重解析） ================= */
async function triggerJob(type, label) {
  try {
    const r = await api('/api/jobs/' + type, { method: 'POST', body: {} });
    $('#jobBar').hidden = false; $('#jobText').textContent = label + ' · 启动…'; $('#jobBarFill').style.width = '5%';
    toast(label + ' 已开始', 'ok');
    pollJob(r.jobId, label);
  } catch (e) { toast(label + ' 失败：' + e.message, 'err'); }
}
async function pollJob(jobId, label) {
  clearTimeout(S.jobTimer);
  const tick = async () => {
    try {
      const j = await api('/api/jobs/' + jobId);
      const steps = j.steps || [];
      $('#jobBar').hidden = false;
      $('#jobText').textContent = `${label} · ${j.state}` + (steps.length ? ' · ' + steps[steps.length - 1].msg : '');
      $('#jobBarFill').style.width = j.state === 'done' ? '100%' : j.state === 'failed' ? '100%' : Math.min(90, 10 + steps.length * 8) + '%';
      if (j.state === 'done' || j.state === 'failed') {
        if (S.envDetail === jobId) S.envDetail = null;
        toast(label + (j.state === 'done' ? ' 完成' : ' 失败：' + (j.error || '')), j.state === 'done' ? 'ok' : 'err');
        S.lastEnvJob = j;
        if (j.state === 'done' && ['reparse', 'envcheck', 'installtest', 'fetchweight'].includes(j.type)) {
          if (j.type === 'reparse') { await reloadData(); } else { await loadEnv(); }
          if (S.tab === 'env') renderEnv(); else if (S.sub === 'config') renderTrain();
        }
        return;
      }
      S.jobTimer = setTimeout(tick, 900);
    } catch (e) {
      $('#jobText').textContent = label + ' · 连接中断，稍后重试…';
      S.jobTimer = setTimeout(tick, 2000);
    }
  };
  tick();
}
async function reloadData() {
  try {
    const files = ['manifest.json', 'samples.json', 'arch_phasenet.json', 'arch_eqtransformer.json', 'features_phasenet.json', 'features_eqtransformer.json', 'thresholds.json'];
    for (const f of files) {
      try { S[f.replace('.json', '').replace('-', '_')] = await fetchJson('data/' + f); } catch (e) { /* keep old */ }
    }
    S.manifest = await fetchJson('data/manifest.json');
    S.samples = S.samples.samples ? S.samples.samples : (S.samples && S.samples.samples) || S.samples;
    renderExplore(); if (S.tab === 'threshold') renderThreshold();
  } catch (e) { toast('刷新数据失败：' + e.message, 'err'); }
}

/* ================= 训练中心 ================= */
function renderTrain() {
  $$('.subtab').forEach((t) => t.classList.toggle('on', t.dataset.sub === S.sub));
  const st = $('#trainStack');
  if (S.sub === 'config') { renderTrainConfig(st); return; }
  if (S.sub === 'monitor') { renderTrainMonitor(st); return; }
  renderTrainHistory(st);
}
function fieldHtml(id, label, type, val, opts) {
  if (opts) return `<label class="field"><span>${label}</span><select data-cfg="${id}">${opts.map((o) => `<option value="${o[0]}" ${String(o[0]) === String(val) ? 'selected' : ''}>${esc(o[1])}</option>`).join('')}</select></label>`;
  return `<label class="field"><span>${label}</span><input data-cfg="${id}" type="${type}" value="${esc(val)}" ${type === 'number' ? 'step="any"' : ''}></label>`;
}
function renderTrainConfig(st) {
  const c = S.train.cfg; const A = arch();
  const freezeBlocks = A.blocks.filter((b) => !b.virtual && b.params > 0);
  st.innerHTML = `
  <div class="panel">
    <div class="panel-head"><div class="panel-title">训练配置</div><span class="tag hist">真实科研入口：sjg · offfix_train.py（EQT）</span><span class="panel-sub">微型模式仅用于管线联调（合成数据，不读科研数据）</span></div>
    <div class="panel-body">
      <div class="grid2">
        <div>
          <div class="sec-title">模型与数据</div>
          <div class="field-row">
            ${fieldHtml('model', '模型', 'select', c.model, [['eqtransformer', 'EQTransformer'], ['phasenet', 'PhaseNet']])}
            ${fieldHtml('weight', '起始权重', 'select', c.weight, [['original', '原版 original'], ['candidate', '候选 candidate']])}
            ${fieldHtml('dataset', '数据集', 'select', c.dataset, [['official_clean_days', 'official_clean_days.npz（训练 5348 / 开发 650）']])}
            ${fieldHtml('device', '设备', 'select', c.device, [['sjg-l20', 'sjg L20（真实）'], ['cpu', '本机 CPU（微型）']])}
            ${fieldHtml('mode', '运行模式', 'select', c.mode, [['micro', '微型联调（本机隔离）'], ['real', '真实科研（sjg，需显式确认）']])}
            ${fieldHtml('scenario', '微型场景', 'select', c.scenario, [['normal', '正常运行'], ['fail', '故障注入（step 12 失败）'], ['cancel', '等待取消（运行中手动取消）']])}
          </div>
          <div class="sec-title">训练策略</div>
          <div class="field-row">
            ${fieldHtml('epochs', '轮数 epochs', 'number', c.epochs)}
            ${fieldHtml('batch', 'batch', 'number', c.batch)}
            ${fieldHtml('lr', '学习率 lr', 'number', c.lr)}
            ${fieldHtml('seed', '随机种子 seed', 'number', c.seed)}
            ${fieldHtml('steps', '微型步数 steps', 'number', c.steps)}
            ${fieldHtml('threads', 'CPU 线程 threads', 'number', c.threads)}
            ${fieldHtml('pos_w', 'pos_w（正标签权重）', 'number', c.pos_w)}
            ${fieldHtml('det_w', 'det_w（检测项权重）', 'number', c.det_w)}
            ${fieldHtml('label', '标签', 'select', c.label, [['gaussian', 'gaussian (σ=10)'], ['triangle', 'triangle']])}
          </div>
        </div>
        <div>
          <div class="sec-title">冻结 / 解冻（冻结权重，不冻结 BN）</div>
          <div class="hint" style="margin-bottom:6px">点击模块切换；只读预检会给出可训练参数比例与命令草案。冻结项写入 run 配置与预检结果。</div>
          <div class="freeze-list" id="freezeList">
            ${freezeBlocks.map((b) => `<label class="${c.freeze.includes(b.id) ? 'on' : ''}" data-frz="${b.id}"><input type="checkbox" ${c.freeze.includes(b.id) ? 'checked' : ''}>${esc(b.label)} <span class="chip">${fmtInt(b.params)}</span></label>`).join('')}
          </div>
          <div class="sec-title">预检与提交</div>
          <div class="row-actions">
            <button class="btn primary" id="btnPreflight">只读预检</button>
            <button class="btn" id="btnSaveTpl">保存模板</button>
            <button class="btn" id="btnLoadTpl">恢复模板</button>
            <button class="btn" id="btnResetCfg">恢复默认值</button>
            <button class="btn" id="btnExportCfg">导出配置 JSON</button>
          </div>
          <div class="row-actions">
            <button class="btn primary" id="btnSubmitMicro">提交微型训练</button>
            <button class="btn" id="btnSubmitReal" disabled title="正式科研训练本轮未启用：先预检并二次确认">提交正式训练（sjg）</button>
          </div>
          <div id="pfResult" style="margin-top:10px"></div>
        </div>
      </div>
    </div>
  </div>`;
  $$('#trainStack [data-cfg]').forEach((el) => el.addEventListener('change', () => {
    const k = el.dataset.cfg; let v = el.value;
    if (['epochs', 'batch', 'seed', 'threads', 'steps'].includes(k)) v = parseInt(v, 10) || 0;
    if (['lr', 'pos_w', 'det_w'].includes(k)) v = parseFloat(v) || 0;
    S.train.cfg[k] = v; S.train.preflight = null; $('#pfResult').innerHTML = '';
  }));
  $$('#freezeList label').forEach((lab) => lab.querySelector('input').addEventListener('change', () => {
    const id = lab.dataset.frz; const f = new Set(S.train.cfg.freeze);
    if (lab.querySelector('input').checked) f.add(id); else f.delete(id);
    S.train.cfg.freeze = Array.from(f); lab.classList.toggle('on', lab.querySelector('input').checked);
  }));
  $('#btnPreflight').addEventListener('click', doPreflight);
  $('#btnSaveTpl').addEventListener('click', () => { localStorage.setItem('wb.template', JSON.stringify(S.train.cfg)); toast('模板已保存到浏览器本地', 'ok'); });
  $('#btnLoadTpl').addEventListener('click', () => { const t = localStorage.getItem('wb.template'); if (!t) { toast('还没有保存的模板', 'err'); return; } S.train.cfg = Object.assign({}, TRAIN_DEFAULT, JSON.parse(t)); renderTrain(); toast('已载入模板', 'ok'); });
  $('#btnResetCfg').addEventListener('click', () => { S.train.cfg = Object.assign({}, TRAIN_DEFAULT); S.train.preflight = null; renderTrain(); });
  $('#btnExportCfg').addEventListener('click', () => { download('train_config_' + S.model + '.json', new Blob([JSON.stringify(S.train.cfg, null, 1)], { type: 'application/json' })); });
  $('#btnSubmitMicro').addEventListener('click', () => submitRun('micro'));
  $('#btnSubmitReal').addEventListener('click', () => submitRun('real'));
  if (S.train.preflight) showPreflight(S.train.preflight);
}
async function doPreflight() {
  try {
    const cfg = Object.assign({}, S.train.cfg);
    const res = await api('/api/train/preflight', { method: 'POST', body: cfg });
    S.train.preflight = res; showPreflight(res);
    if (res.ok) toast('预检通过', 'ok'); else toast('预检未通过：' + (res.errors[0] || ''), 'err');
  } catch (e) { toast('预检失败：' + e.message, 'err'); }
}
function showPreflight(res) {
  const box = $('#pfResult'); if (!box) return;
  box.innerHTML = `<div class="verdict ${res.ok ? 'ok' : ''}"><span style="flex:none;font-weight:700">${res.ok ? '预检通过' : '预检未通过'}</span><span>${res.ok ? '可提交微型训练；正式训练需显式确认，本轮未启用。' : esc((res.errors || []).join('；'))}</span></div>
    <div class="info-grid" style="margin-top:8px">
      <div class="stat"><div class="k">可训练参数比例（冻结后）</div><div class="v">${res.trainable && res.trainable.ratio != null ? (res.trainable.ratio * 100).toFixed(2) + '%' : '—'}</div></div>
      <div class="stat"><div class="k">冻结模块 / 参数量</div><div class="v">${(res.config && res.config.freeze.length) || 0} 个 · ${res.trainable ? fmtInt(res.trainable.frozen) : '—'}</div></div>
      <div class="stat"><div class="k">当前模型权重摘要</div><div class="v" style="font-size:11px">${esc(((res.weights || {})[res.config ? res.config.model : ''] || {})[res.config ? res.config.weight : ''] || '—').slice(0, 16)}…</div></div>
      <div class="stat"><div class="k">数据摘要</div><div class="v">${esc((res.dataSha256 || '').slice(0, 12))}…</div></div>
    </div>
    ${res.checks && res.checks.length ? `<ul class="hint" style="margin:8px 0 0 16px;padding:0">${res.checks.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    ${res.warnings && res.warnings.length ? `<ul class="hint" style="margin:6px 0 0 16px;padding:0;color:var(--warn)">${res.warnings.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    <div class="sec-title">实际命令草案</div><div class="cmd">${esc(res.command || '')}</div>`;
}
function setTrainMeta(t) { $('#trainMeta').textContent = t || ''; }
async function submitRun(mode) {
  try {
    const cfg = Object.assign({}, S.train.cfg, { mode });
    if (mode === 'real') cfg.confirm = 'SUBMIT-REAL';
    const res = await api('/api/train/submit', { method: 'POST', body: cfg });
    if (res.ok) {
      toast('已创建运行 ' + res.runId, 'ok');
      S.curRun = res.runId; S.runSeq = 0; S.runData = null; S.runState = 'running'; S.runLines = []; S._runLinesFor = null;
      sessionStorage.setItem('wb.run', res.runId);
      S.sub = 'monitor'; renderTrain(); startPolling();
    } else {
      toast('提交未通过：' + ((res.errors && res.errors[0]) || '未知原因'), 'err');
      if (res.preflight) S.train.preflight = res.preflight;
      if (S.sub === 'config') showPreflight(res.preflight || { ok: false, errors: res.errors || [] });
      if (res.command) { const box = $('#pfResult'); if (box) box.insertAdjacentHTML('beforeend', `<div class="sec-title">命令草案</div><div class="cmd">${esc(res.command)}</div>`); }
    }
  } catch (e) { toast('提交失败：' + e.message, 'err'); }
}
function renderTrainMonitor(st) {
  if (!S.curRun) {
    st.innerHTML = `<div class="panel"><div class="panel-head"><div class="panel-title">实时监控</div></div><div class="panel-body"><div class="empty">还没有运行中的任务。到“配置”页提交一次微型训练，或选择“历史”查看 run1 回放。</div></div></div>`;
    setTrainMeta(''); return;
  }
  st.innerHTML = `
    <div class="panel">
      <div class="panel-head"><div class="panel-title">实时监控</div><span class="run-state st-${S.runState || 'queued'}" id="runStateBadge">${esc(S.runState || 'queued')}</span>
        <span class="panel-sub mono">${esc(S.curRun)}</span>
        <span class="panel-sub" id="runUpdated"></span>
        <div class="spacer"></div>
        <button class="btn small" id="btnRunReconnect">重连</button>
        <button class="btn small" id="btnRunCancel">取消</button>
      </div>
      <div class="panel-body">
        <div class="progress" id="runProgress"><i style="width:0%"></i></div>
        <div id="runError" class="hint" style="color:var(--bad);margin-top:6px"></div>
        <div class="info-grid" style="margin-top:10px" id="runStats"></div>
        <div class="grid2" style="margin-top:10px">
          <div class="chart-box"><div class="hint">训练损失 / 验证损失（逐 step 实测）</div><div id="runLossChart"></div></div>
          <div class="chart-box"><div class="hint">验证指标（每 5 步，合成数据）</div><div id="runValChart"></div></div>
        </div>
        <div class="sec-title">运行日志（最近 20 行，增量更新）</div>
        <div class="log" id="runLog"></div>
      </div>
    </div>`;
  $('#btnRunCancel').addEventListener('click', cancelRun);
  $('#btnRunReconnect').addEventListener('click', () => { pollRunOnce(true); });
  paintMonitor();
}
function paintMonitor() {
  if (S.sub !== 'monitor' || !S.curRun) return;
  const d = S.runData; if (!d) return;
  const m = d.metrics || {}; const job = d.job || {}; const stt = m.state || job.state || S.runState || 'queued';
  const badge = $('#runStateBadge'); if (!badge) return;
  badge.className = 'run-state st-' + stt; badge.textContent = stt;
  $('#runUpdated').textContent = '更新 ' + (m.updatedAt || '—') + ' · 轮询 ' + nowStr();
  const total = m.totalSteps || job.steps || S.train.cfg.steps || 1;
  const step = m.step || 0;
  $('#runProgress').firstElementChild.style.width = Math.round(100 * Math.min(1, step / total)) + '%';
  $('#runError').textContent = stt === 'failed' ? ('失败：' + (m.error || job.error || '未知错误')) : '';
  const val = m.val || {};
  let last = {}; try { last = JSON.parse((S.runLines || [])[S.runLines.length - 1] || '{}'); } catch (e) {}
  const gradShow = m.gradNorm != null ? m.gradNorm : last.gradNorm;
  const tputShow = m.throughput != null ? m.throughput : last.throughput;
  $('#runStats').innerHTML = `
    <div class="stat"><div class="k">step / 总步数</div><div class="v">${step} / ${total}</div></div>
    <div class="stat"><div class="k">训练损失</div><div class="v">${fmtNum(m.loss, 5)}</div></div>
    <div class="stat"><div class="k">学习率</div><div class="v">${m.lr != null ? Number(m.lr).toExponential(2) : '—'}</div></div>
    <div class="stat"><div class="k">梯度范数</div><div class="v">${fmtNum(gradShow, 4)}</div></div>
    <div class="stat"><div class="k">吞吐（窗/秒）</div><div class="v">${fmtNum(tputShow, 1)}</div></div>
    <div class="stat"><div class="k">已耗时 / 预计剩余（s）</div><div class="v">${fmtNum(m.elapsed, 1)} / ${fmtNum(m.eta, 1)}</div></div>
    <div class="stat"><div class="k">验证 P / S 命中（合成）</div><div class="v">${val.P ? val.P[0] + '/' + val.P[1] : '—'} · ${val.S ? val.S[0] + '/' + val.S[1] : '—'}</div></div>
    <div class="stat"><div class="k">验证背景超阈（合成）</div><div class="v">${val.bg ? val.bg[0] + '/' + val.bg[1] : '—'}</div></div>`;
  const lines = (S.runLines || []).slice(-160);
  const lossSeries = lines.map((l) => { try { const j = JSON.parse(l); return j.loss; } catch (e) { return null; } }).filter((v) => v != null);
  const valPoints = lines.map((l) => { try { return JSON.parse(l); } catch (e) { return null; } }).filter((j) => j && j.val);
  if (lossSeries.length >= 2) $('#runLossChart').innerHTML = smallLineChart([{ name: 'loss', color: '#2455C3', data: lossSeries }], { w: 420, h: 130 });
  else if (lossSeries.length === 1) $('#runLossChart').innerHTML = `<div class="hint">已记录 1 个点（单点不发散走势）：loss ${fmtNum(lossSeries[0], 4)}</div>`;
  else $('#runLossChart').innerHTML = '<div class="hint">暂无数据</div>';
  if (valPoints.length) {
    const p = valPoints.map((j) => j.val.P ? j.val.P[0] / Math.max(1, j.val.P[1]) : 0);
    const s = valPoints.map((j) => j.val.S ? j.val.S[0] / Math.max(1, j.val.S[1]) : 0);
    const bg = valPoints.map((j) => j.val.bg ? j.val.bg[0] / Math.max(1, j.val.bg[1]) : 0);
    $('#runValChart').innerHTML = smallLineChart([{ name: 'P', color: '#007C91', data: p }, { name: 'S', color: '#BF5700', data: s }, { name: '背景超阈', color: '#7552B8', data: bg }], { w: 420, h: 130, max: 1 });
  } else $('#runValChart').innerHTML = '<div class="hint">暂无验证点（每 5 步一次）</div>';
  const lg = $('#runLog'); if (lg) { lg.textContent = lines.join('\n') || '（暂无日志）'; lg.scrollTop = lg.scrollHeight; }
}
async function pollRunOnce(force) {
  if (!S.curRun) return;
  const rid = S.curRun;
  try {
    const r = await api('/api/runs/' + rid + '?since=' + S.runSeq);
    if (rid !== S.curRun) return;
    S.runData = r;
    if (r.id !== S._runLinesFor) { S._runLinesFor = r.id; S.runLines = []; }
    if (r.seq < S.runSeq) { S.runSeq = r.seq; S.runLines = []; }
    if (r.lines && r.lines.length) S.runLines.push(...r.lines);
    S.runSeq = r.seq;
    S.runState = (r.metrics && r.metrics.state) || (r.job && r.job.state) || 'running';
    paintMonitor();
    if (['completed', 'failed', 'cancelled'].includes(S.runState)) { clearTimeout(S.runTimer); S.runTimer = null; refreshRuns(); if (S.runState === 'completed') toast('运行完成 · ' + rid, 'ok'); }
  } catch (e) {
    S.runState = 'disconnected'; paintMonitor();
    if (force) toast('重连失败：' + e.message, 'err');
  }
}
function startPolling() {
  clearTimeout(S.runTimer);
  const tick = async () => { await pollRunOnce(); if (S.curRun && !['completed', 'failed', 'cancelled'].includes(S.runState)) S.runTimer = setTimeout(tick, 700); };
  tick();
}
async function cancelRun() {
  if (!S.curRun) return;
  try { const r = await api('/api/runs/' + S.curRun + '/cancel', { method: 'POST', body: {} }); toast(r.message || '已发送取消', 'ok'); setTimeout(() => pollRunOnce(true), 600); }
  catch (e) { toast('取消失败：' + e.message, 'err'); }
}
async function refreshRuns() { try { const r = await api('/api/runs'); S.runs = r.runs || []; S.history = r.history || []; } catch (e) { /* keep */ } }
function renderTrainHistory(st) {
  const rows = S.runs.map((r) => ({ id: r.id, mode: r.mode, state: r.state, createdAt: r.createdAt, steps: r.steps, total: r.totalSteps, kind: 'micro' }));
  st.innerHTML = `<div class="panel"><div class="panel-head"><div class="panel-title">历史记录</div><span class="panel-tag"></span><span class="panel-sub">run1 为历史回放（旧证据）；run-* 为本轮微型联调</span></div><div class="panel-body">
    ${rows.length ? `<table class="tbl"><thead><tr><th>运行 ID</th><th>类型</th><th>状态</th><th class="num">step</th><th>创建时间</th><th></th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td class="mono">${esc(r.id)}</td><td>${r.kind === 'micro' ? '微型联调' : esc(r.mode)}</td><td><span class="run-state st-${esc(r.state)}">${esc(r.state)}</span></td><td class="num">${r.steps || 0}/${r.total || '—'}</td><td>${esc(r.createdAt || '')}</td><td><button class="btn small" data-open="${esc(r.id)}">查看</button></td></tr>`).join('')}
    </tbody></table>` : '<div class="empty">还没有本轮运行记录。</div>'}
    <div class="sec-title">历史 run1（本轮未重训，仅回放既有证据）</div>
    <div class="info-grid">
      <div class="stat"><div class="k">运行目录</div><div class="v" style="font-size:11px">transfer_bench_20261230/run1</div></div>
      <div class="stat"><div class="k">优化步数</div><div class="v">${fmtInt(S.metrics.optimizer_steps)}</div></div>
      <div class="stat"><div class="k">开发损失（基线 → 轮1）</div><div class="v">${S.metrics.baseline.loss} → ${(S.metrics.history[0].validation || {}).loss}</div></div>
      <div class="stat"><div class="k">来源时间</div><div class="v" style="font-size:11px">2026-12-30 01:13 · sjg-node01</div></div>
    </div>
    <div class="hint" style="margin-top:8px">逐轮日志与验证指标见验收报告页；本轮升级没有追加任何科研训练。</div>
  </div></div>`;
  $$('#trainStack [data-open]').forEach((b) => b.addEventListener('click', () => { S.curRun = b.dataset.open; S.runSeq = 0; S.runData = null; S.runState = null; S.runLines = []; S._runLinesFor = null; S.sub = 'monitor'; renderTrain(); startPolling(); }));
  setTrainMeta('micro 联调 ' + S.runs.length + ' 次');
}
function smallLineChart(series, opts) {
  const w = opts.w || 420, h = opts.h || 130, L = 44, R = 42, T = 14, B = 20;
  const n = Math.max(1, ...series.map((s) => s.data.length));
  let mx = opts.max || 0; series.forEach((s) => s.data.forEach((v) => { if (v > mx) mx = v; }));
  if (mx <= 0) mx = 1;
  const X = (i) => L + (n <= 1 ? 0 : i / (n - 1)) * (w - L - R);
  const Y = (v) => h - B - (v / mx) * (h - T - B);
  let out = `<svg viewBox="0 0 ${w} ${h}" width="100%">`;
  [0, 0.5, 1].forEach((f) => { const y = Y(mx * f); out += `<line x1="${L}" y1="${y}" x2="${w - R}" y2="${y}" stroke="#E7EDF4"/><text x="4" y="${y + 4}" font-size="11" fill="#66788C">${(mx * f).toFixed(2)}</text>`; });
  series.forEach((s) => {
    if (!s.data.length) return;
    out += `<polyline fill="none" stroke="${s.color}" stroke-width="1.8" points="${s.data.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(' ')}"/>`;
    if (s.data.length === 1) out += `<circle cx="${X(0)}" cy="${Y(s.data[0])}" r="3" fill="${s.color}"/>`;
  });
  out += `<text x="${w - R}" y="${h - 4}" text-anchor="end" font-size="11" fill="#66788C">${esc(series.map((s) => s.name).join(' · '))}</text></svg>`;
  return out;
}

/* ================= 阈值分析 ================= */
function thrStats(weight, thrP, thrS, tol) {
  const d = S.thresholds, W = d.weights[weight], rows = d.rows;
  let hp = 0, np = 0, hs = 0, ns = 0, bg = 0, nbg = 0, ep = 0, es = 0, offp = 0, offs = 0;
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i];
    if (r.P >= 0) { np++; const ok = W.P_prob[i] >= thrP && Math.abs(W.P_pos[i] - r.P) <= tol; if (ok) { hp++; ep += Math.abs(W.P_pos[i] - r.P); } if (Math.abs(W.P_pos[i] - r.P) <= 20) offp++; }
    if (r.S >= 0) { ns++; const ok = W.S_prob[i] >= thrS && Math.abs(W.S_pos[i] - r.S) <= tol; if (ok) { hs++; es += Math.abs(W.S_pos[i] - r.S); } if (Math.abs(W.S_pos[i] - r.S) <= 20) offs++; }
    if (r.P < 0 && r.S < 0) { nbg++; if (W.P_prob[i] >= thrP || W.S_prob[i] >= thrS) bg++; }
  }
  return { P: { hits: hp, n: np, rate: np ? hp / np : null, err: hp ? ep / hp : null }, S: { hits: hs, n: ns, rate: ns ? hs / ns : null, err: hs ? es / hs : null },
    bg: { hits: bg, n: nbg, rate: nbg ? bg / nbg : null }, offix: { P: [offp, np], S: [offs, ns] } };
}
function thrCurve(weight, tol) {
  const thrs = []; for (let t = 0.05; t <= 0.951; t += 0.05) thrs.push(Math.round(t * 100) / 100);
  const P = [], S1 = [], bg = [];
  thrs.forEach((t) => { const s = thrStats(weight, t, t, tol); P.push(s.P.rate); S1.push(s.S.rate); bg.push(s.bg.rate); });
  return { thrs, P, S: S1, bg };
}
function renderThreshold() {
  if (!S.thresholds) { $('#thrStack').innerHTML = '<div class="panel"><div class="empty">缺少 thresholds.json（请重新解析）</div></div>'; return; }
  const cfg = S.thrCfg; const d = S.thresholds;
  const cur = thrStats(cfg.weight, cfg.thrP, cfg.thrS, cfg.tol);
  const curve = thrCurve(cfg.weight, cfg.tol);
  const curveOther = thrCurve(cfg.weight === 'candidate' ? 'original' : 'candidate', cfg.tol);
  const b30 = thrStats('original', 0.30, 0.30, 50), c30 = thrStats('candidate', 0.30, 0.30, 50);
  const b50 = thrStats('original', 0.50, 0.50, 50), c50 = thrStats('candidate', 0.50, 0.50, 50);
  const offB = thrStats('original', 0, 0, 20).offix, offC = thrStats('candidate', 0, 0, 20).offix;
  const rows30 = [['P 命中', b30.P, c30.P], ['S 命中', b30.S, c30.S], ['背景超阈', b30.bg, c30.bg]];
  const rows50 = [['P 命中', b50.P, c50.P], ['S 命中', c50.S ? b50.S : b50.S, c50.S], ['背景超阈', b50.bg, c50.bg]];
  const reg = [
    ['阈值 0.30 · 原版 P', b30.P.hits + '/' + b30.P.n, '329/423'], ['阈值 0.30 · 原版 S', b30.S.hits + '/' + b30.S.n, '245/359'], ['阈值 0.30 · 原版背景', b30.bg.hits + '/' + b30.bg.n, '0/182'],
    ['阈值 0.30 · 候选 P', c30.P.hits + '/' + c30.P.n, '396/423'], ['阈值 0.30 · 候选 S', c30.S.hits + '/' + c30.S.n, '343/359'], ['阈值 0.30 · 候选背景', c30.bg.hits + '/' + c30.bg.n, '6/182'],
    ['阈值 0.50 · 原版 P', b50.P.hits + '/' + b50.P.n, '277/423'], ['阈值 0.50 · 原版 S', b50.S.hits + '/' + b50.S.n, '183/359'], ['阈值 0.50 · 原版背景', b50.bg.hits + '/' + b50.bg.n, '0/182'],
    ['阈值 0.50 · 候选 P', c50.P.hits + '/' + c50.P.n, '396/423'], ['阈值 0.50 · 候选 S', c50.S.hits + '/' + c50.S.n, '343/359'], ['阈值 0.50 · 候选背景', c50.bg.hits + '/' + c50.bg.n, '3/182'],
    ['offix 20 点 · 原版 P', offB.P[0] + '/' + offB.P[1], '341/423'], ['offix 20 点 · 原版 S', offB.S[0] + '/' + offB.S[1], '256/359'], ['offix 20 点 · 候选 P', offC.P[0] + '/' + offC.P[1], '345/423'], ['offix 20 点 · 候选 S', offC.S[0] + '/' + offC.S[1], '270/359'],
  ].map(([k, v, exp]) => ({ k, v, exp, ok: v === exp }));

  // 建议：在背景超阈率上限内最大化 P/S 平均命中率
  const cap = 0.02; let best = null; const cands = [];
  for (let t = 0.05; t <= 0.951; t += 0.01) {
    const s = thrStats(cfg.weight, t, t, cfg.tol);
    if (s.bg.rate != null && s.bg.rate <= cap && s.P.rate != null && s.S.rate != null) {
      const avg = (s.P.rate + s.S.rate) / 2;
      cands.push({ t: Math.round(t * 100) / 100, avg, bg: s.bg.rate, s });
    }
  }
  cands.sort((a, b) => b.avg - a.avg || a.bg - b.bg || a.t - b.t);
  best = cands[0] || null;

  $('#thrStack').innerHTML = `
  <div class="panel">
    <div class="panel-head"><div class="panel-title">智能阈值分析</div><span class="tag real">开发集逐窗峰值 · ${cfg.model || 'eqtransformer'} · ${d.rows.length} 窗</span><span class="panel-sub">口径：峰值概率 ≥ 阈值 且 |argmax − 参考| ≤ 容差；背景窗任一相达阈值计 1 次</span></div>
    <div class="panel-body">
      <div class="inline-ctl" style="margin-bottom:8px">
        <span class="pill-toggle" id="thrMode"><button data-m="joint" class="${cfg.mode === 'joint' ? 'on' : ''}">P/S 联动阈值</button><button data-m="indep" class="${cfg.mode === 'indep' ? 'on' : ''}">独立阈值</button></span>
        <label>P 阈值 <input id="thrP" type="range" min="0.05" max="0.95" step="0.01" value="${cfg.thrP}"><input id="thrPN" type="number" min="0.05" max="0.95" step="0.01" value="${cfg.thrP}"><span class="val" id="thrPV">${cfg.thrP.toFixed(2)}</span></label>
        ${cfg.mode === 'indep' ? `<label>S 阈值 <input id="thrS" type="range" min="0.05" max="0.95" step="0.01" value="${cfg.thrS}"><input id="thrSN" type="number" min="0.05" max="0.95" step="0.01" value="${cfg.thrS}"><span class="val" id="thrSV">${cfg.thrS.toFixed(2)}</span></label>` : ''}
        <label>容差 <select id="thrTol">${[20, 30, 50, 80, 100].map((t) => `<option value="${t}" ${t === cfg.tol ? 'selected' : ''}>${t} 点（${(t / 100).toFixed(2)} s）</option>`).join('')}</select></label>
        <span class="pill-toggle" id="thrWeight"><button data-w="original" class="${cfg.weight === 'original' ? 'on' : ''}">原版</button><button data-w="candidate" class="${cfg.weight === 'candidate' ? 'on' : ''}">候选</button></span>
        <button class="btn small" id="thrDefault">恢复默认 0.30 / 50</button>
        <button class="btn small" id="thrPin">固定当前方案</button>
      </div>
      <div class="thr-curve">
        <div class="chart-box"><div class="hint">阈值 → P/S 命中率（全开发集，容差 ${cfg.tol} 点）· 当前权重 ${cfg.weight === 'candidate' ? '候选' : '原版'}</div>${thrMainChart(curve, curveOther, cfg)}
          <div class="chart-cap"><span>P / S 命中率</span><span>虚线=另一权重 · 竖线=当前阈值</span></div></div>
        <div class="chart-box"><div class="hint">背景窗超阈比例（独立对齐，不共用纵轴）</div>${thrBgChart(curve, curveOther, cfg)}
          <div class="chart-cap"><span>背景超阈 / 182</span><span>当前：${cur.bg.hits}/${cur.bg.n} = ${pct(cur.bg.rate, 2)}</span></div></div>
      </div>
      <table class="tbl" style="margin-top:10px"><thead><tr><th>当前阈值下的开发集指标</th><th class="num">P 命中</th><th class="num">S 命中</th><th class="num">背景超阈</th><th class="num">P 平均误差（命中集）</th><th class="num">S 平均误差（命中集）</th></tr></thead>
        <tbody><tr><td>${cfg.weight === 'candidate' ? '候选' : '原版'} · 阈值 P=${cfg.thrP.toFixed(2)}${cfg.mode === 'indep' ? ' / S=' + cfg.thrS.toFixed(2) : ''} · 容差 ${cfg.tol} 点</td>
          <td class="num">${cur.P.hits}/${cur.P.n}（${pct(cur.P.rate, 2)}）</td><td class="num">${cur.S.hits}/${cur.S.n}（${pct(cur.S.rate, 2)}）</td><td class="num">${cur.bg.hits}/${cur.bg.n}（${pct(cur.bg.rate, 2)}）</td>
          <td class="num">${cur.P.err != null ? cur.P.err.toFixed(2) + ' 点' : '—'}</td><td class="num">${cur.S.err != null ? cur.S.err.toFixed(2) + ' 点' : '—'}</td></tr></tbody></table>
      <div class="hint" style="margin-top:6px">平均误差只统计命中集合；分母为有标签窗数（P 423 / S 359）或背景窗数 182。开发集背景超阈比例 ≠ 连续波形每日误拾。</div>
    </div>
  </div>

  <div class="grid2">
    <div class="panel"><div class="panel-head"><div class="panel-title">0.30 / 0.50 两档对照（容差 50 点）</div><span class="tag sim">回归断言</span></div><div class="panel-body">
      <table class="tbl"><thead><tr><th>阈值</th><th>指标</th><th class="num">原版</th><th class="num">候选</th><th class="num">百分点差</th></tr></thead><tbody>
        ${[['0.30', b30, c30], ['0.50', b50, c50]].map(([t, b, c]) => `
          <tr><td class="mono" rowspan="3">${t}</td><td>P 命中</td><td class="num">${b.P.hits}/${b.P.n}（${pct(b.P.rate, 2)}）</td><td class="num">${c.P.hits}/${c.P.n}（${pct(c.P.rate, 2)}）</td><td class="num">${((c.P.rate - b.P.rate) * 100).toFixed(2)} pp</td></tr>
          <tr><td>S 命中</td><td class="num">${b.S.hits}/${b.S.n}（${pct(b.S.rate, 2)}）</td><td class="num">${c.S.hits}/${c.S.n}（${pct(c.S.rate, 2)}）</td><td class="num">${((c.S.rate - b.S.rate) * 100).toFixed(2)} pp</td></tr>
          <tr><td>背景超阈</td><td class="num">${b.bg.hits}/${b.bg.n}（${pct(b.bg.rate, 2)}）</td><td class="num">${c.bg.hits}/${c.bg.n}（${pct(c.bg.rate, 2)}）</td><td class="num">${((c.bg.rate - b.bg.rate) * 100).toFixed(2)} pp</td></tr>`).join('')}
      </tbody></table>
      <div class="verdict" style="margin-top:8px"><span style="flex:none;font-weight:700">选型结论</span><span>保留基线，候选待独立盲测。阈值 0.30 时候选背景超阈 6/182 而原版 0/182；命中率提升不改变「背景超阈上升」的保留规则。</span></div>
    </div></div>
    <div class="panel"><div class="panel-head"><div class="panel-title">offix 20 点口径（argmax 命中，无概率门槛）</div></div><div class="panel-body">
      <table class="tbl"><thead><tr><th>阶段</th><th class="num">P</th><th class="num">S</th></tr></thead><tbody>
        <tr><td>原版</td><td class="num">${offB.P[0]}/${offB.P[1]}（${pct(offB.P[0] / offB.P[1], 2)}）</td><td class="num">${offB.S[0]}/${offB.S[1]}（${pct(offB.S[0] / offB.S[1], 2)}）</td></tr>
        <tr><td>候选</td><td class="num">${offC.P[0]}/${offC.P[1]}（${pct(offC.P[0] / offC.P[1], 2)}）</td><td class="num">${offC.S[0]}/${offC.S[1]}（${pct(offC.S[0] / offC.S[1], 2)}）</td></tr>
      </tbody></table>
      <div class="hint" style="margin-top:6px">与独立评估（阈值+容差 50）区分：该口径不加概率门槛，两者都属于开发集。</div>
      <div class="sec-title">建议：背景超阈率 ≤ ${(cap * 100).toFixed(0)}% 内最大化 P/S 平均命中率（当前权重）</div>
      ${best ? `<div class="verdict ok" style="margin-bottom:6px"><span style="flex:none;font-weight:700">阈值 ${best.t.toFixed(2)}</span><span>P/S 平均命中 ${pct(best.avg, 2)}，背景 ${best.s.bg.hits}/${best.s.bg.n}（${pct(best.bg, 2)}）；并列规则：先平均命中率高，再背景率低，再阈值大。</span></div>
        <table class="tbl"><thead><tr><th>阈值</th><th class="num">P 命中</th><th class="num">S 命中</th><th class="num">平均</th><th class="num">背景率</th></tr></thead><tbody>
        ${cands.slice(0, 4).map((c) => `<tr><td class="mono">${c.t.toFixed(2)}</td><td class="num">${c.s.P.hits}/${c.s.P.n}</td><td class="num">${c.s.S.hits}/${c.s.S.n}</td><td class="num">${pct(c.avg, 2)}</td><td class="num">${pct(c.bg, 2)}</td></tr>`).join('')}</tbody></table>` : '<div class="verdict">无可行解：当前容差下不存在满足背景率上限的阈值。</div>'}
      <div class="hint" style="margin-top:6px">仅供开发集探索，禁止自动应用到生产。</div>
    </div></div>
  </div>

  <div class="grid2">
    <div class="panel"><div class="panel-head"><div class="panel-title">回归核对（由 thresholds.json 现算）</div><span class="tag ${reg.every((r) => r.ok) ? 'pass' : 'fail'}">${reg.every((r) => r.ok) ? '全部一致' : '存在偏差'}</span></div><div class="panel-body">
      <table class="tbl"><thead><tr><th>断言</th><th>现算</th><th>期望</th><th>判定</th></tr></thead><tbody>
      ${reg.map((r) => `<tr><td>${esc(r.k)}</td><td class="num">${esc(r.v)}</td><td class="num">${esc(r.exp)}</td><td>${r.ok ? '<span class="tag pass">一致</span>' : '<span class="tag fail">偏差</span>'}</td></tr>`).join('')}
      </tbody></table>
      <div class="hint" style="margin-top:6px">边界：阈值相等按 ≥ 计；无标签（-1）不进分母；背景窗两相同时超阈只计 1 次。</div>
    </div></div>
    <div class="panel"><div class="panel-head"><div class="panel-title">案例列表 · ${cfg.weight === 'candidate' ? '候选' : '原版'} @ P=${cfg.thrP.toFixed(2)}${cfg.mode === 'indep' ? ' / S=' + cfg.thrS.toFixed(2) : ''}</div><span class="panel-sub">点击行 → 若已缓存波形则跳转模型探索</span></div><div class="panel-body" style="max-height:340px;overflow:auto">
      ${thrCases(cfg)}
    </div></div>
  </div>`;

  // 事件绑定
  $$('#thrMode button').forEach((b) => b.addEventListener('click', () => { S.thrCfg.mode = b.dataset.m; if (b.dataset.m === 'joint') S.thrCfg.thrS = S.thrCfg.thrP; renderThreshold(); }));
  $$('#thrWeight button').forEach((b) => b.addEventListener('click', () => { S.thrCfg.weight = b.dataset.w; renderThreshold(); }));
  const setP = (v) => { v = Math.max(0.05, Math.min(0.95, Number(v) || 0.3)); S.thrCfg.thrP = v; if (S.thrCfg.mode === 'joint') S.thrCfg.thrS = v; renderThreshold(); };
  const pR = $('#thrP'), pN = $('#thrPN');
  if (pR) pR.addEventListener('input', () => { $('#thrPV').textContent = Number(pR.value).toFixed(2); $('#thrPN').value = pR.value; });
  if (pR) pR.addEventListener('change', () => setP(pR.value));
  if (pN) pN.addEventListener('change', () => setP(pN.value));
  const sR = $('#thrS'), sN = $('#thrSN');
  if (sR) sR.addEventListener('change', () => { S.thrCfg.thrS = Math.max(0.05, Math.min(0.95, Number(sR.value))); renderThreshold(); });
  if (sN) sN.addEventListener('change', () => { S.thrCfg.thrS = Math.max(0.05, Math.min(0.95, Number(sN.value))); renderThreshold(); });
  $('#thrTol').addEventListener('change', (e) => { S.thrCfg.tol = Number(e.target.value); renderThreshold(); });
  $('#thrDefault').addEventListener('click', () => { S.thrCfg = { mode: 'joint', thrP: 0.3, thrS: 0.3, tol: 50, weight: S.thrCfg.weight, model: 'eqtransformer' }; renderThreshold(); });
  $('#thrPin').addEventListener('click', () => { S.thr = S.thrCfg.thrP; const r = $('#thrRange'); if (r) { r.value = S.thr; $('#thrVal').textContent = S.thr.toFixed(2); } renderWave(); toast('当前阈值方案已固定到模型探索页', 'ok'); });
  $$('#thrStack tr.click').forEach((tr) => tr.addEventListener('click', () => jumpToCase(tr.dataset.idx)));
  // 画布游标点击
  $$('#thrStack .thr-hit').forEach((el) => el.addEventListener('click', () => {}));
  setTrainMeta('');
}
function thrMainChart(c, o, cfg) {
  const w = 560, h = 190, L = 46, R = 12, T = 14, B = 30;
  const xs = (t) => L + (t - 0.05) / 0.9 * (w - L - R), ys = (v) => h - B - v * (h - T - B);
  let out = `<svg viewBox="0 0 ${w} ${h}" width="100%">`;
  [0, 0.25, 0.5, 0.75, 1].forEach((f) => { const y = ys(f); out += `<line x1="${L}" y1="${y}" x2="${w - R}" y2="${y}" stroke="#E7EDF4"/><text x="6" y="${y + 4}" font-size="11" fill="#66788C">${(f * 100).toFixed(0)}%</text>`; });
  [0.1, 0.3, 0.5, 0.7, 0.9].forEach((t) => { out += `<text x="${xs(t)}" y="${h - 8}" font-size="11" fill="#66788C" text-anchor="middle">${t.toFixed(1)}</text>`; });
  const path = (data) => data.map((v, i) => `${xs(c.thrs[i]).toFixed(1)},${ys(v == null ? 0 : v).toFixed(1)}`).join(' ');
  out += `<polyline fill="none" stroke="#C4D0DD" stroke-width="1.2" stroke-dasharray="3 3" points="${path(o.P)}"/><polyline fill="none" stroke="#E0C3A8" stroke-width="1.2" stroke-dasharray="3 3" points="${path(o.S)}"/>`;
  out += `<polyline fill="none" stroke="#007C91" stroke-width="2" points="${path(c.P)}"/><polyline fill="none" stroke="#BF5700" stroke-width="2" points="${path(c.S)}"/>`;
  out += `<line x1="${xs(cfg.thrP)}" y1="${T}" x2="${xs(cfg.thrP)}" y2="${h - B}" stroke="#2455C3" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  if (cfg.mode === 'indep') out += `<line x1="${xs(cfg.thrS)}" y1="${T}" x2="${xs(cfg.thrS)}" y2="${h - B}" stroke="#2455C3" stroke-width="1.2" stroke-dasharray="2 4"/>`;
  out += `</svg>`;
  return out;
}
function thrBgChart(c, o, cfg) {
  const w = 560, h = 190, L = 46, R = 12, T = 14, B = 30;
  const xs = (t) => L + (t - 0.05) / 0.9 * (w - L - R), ys = (v) => h - B - v * (h - T - B);
  let out = `<svg viewBox="0 0 ${w} ${h}" width="100%">`;
  [0, 0.25, 0.5, 0.75, 1].forEach((f) => { const y = ys(f); out += `<line x1="${L}" y1="${y}" x2="${w - R}" y2="${y}" stroke="#E7EDF4"/><text x="6" y="${y + 4}" font-size="11" fill="#66788C">${(f * 100).toFixed(0)}%</text>`; });
  [0.1, 0.3, 0.5, 0.7, 0.9].forEach((t) => { out += `<text x="${xs(t)}" y="${h - 8}" font-size="11" fill="#66788C" text-anchor="middle">${t.toFixed(1)}</text>`; });
  const path = (data) => data.map((v, i) => `${xs(c.thrs[i]).toFixed(1)},${ys(v == null ? 0 : v).toFixed(1)}`).join(' ');
  out += `<polyline fill="none" stroke="#B9C6D4" stroke-width="1.2" stroke-dasharray="3 3" points="${path(o.bg)}"/>`;
  out += `<polyline fill="none" stroke="#7552B8" stroke-width="2" points="${path(c.bg)}"/>`;
  out += `<line x1="${xs(cfg.mode === 'indep' ? Math.max(cfg.thrP, cfg.thrS) : cfg.thrP)}" y1="${T}" x2="${xs(cfg.mode === 'indep' ? Math.max(cfg.thrP, cfg.thrS) : cfg.thrP)}" y2="${h - B}" stroke="#2455C3" stroke-width="1.2" stroke-dasharray="4 3"/>`;
  out += `</svg>`;
  return out;
}
function thrCases(cfg) {
  const d = S.thresholds, W = d.weights[cfg.weight], rows = d.rows; const items = [];
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i];
    if (r.P < 0 && r.S < 0) {
      const p = W.P_prob[i], s = W.S_prob[i];
      if (p >= cfg.thrP || s >= cfg.thrS) items.push({ i, r, kind: '背景超阈', why: `P ${p.toFixed(3)} / S ${s.toFixed(3)}`, order: 0 });
      continue;
    }
    ['P', 'S'].forEach((ph) => {
      const ref = r[ph]; if (ref < 0) return;
      const prob = W[ph + '_prob'][i], pos = W[ph + '_pos'][i]; const ok = prob >= (ph === 'P' ? cfg.thrP : cfg.thrS) && Math.abs(pos - ref) <= cfg.tol;
      if (!ok) items.push({ i, r, kind: `${ph} 漏拾`, why: `峰值 ${prob.toFixed(3)} @ ${(pos / 100).toFixed(2)} s，参考 ${(ref / 100).toFixed(2)} s`, order: 1 });
      else if (Math.abs(pos - ref) > Math.min(25, cfg.tol)) items.push({ i, r, kind: `${ph} 偏差较大`, why: `Δ ${(Math.abs(pos - ref) / 100).toFixed(2)} s（峰值 ${prob.toFixed(3)}）`, order: 2 });
    });
  }
  items.sort((a, b) => a.order - b.order || b.i - a.i);
  const rowsHtml = items.slice(0, 40).map((c) => `<tr class="click" data-idx="${c.r.idx}"><td class="mono">${esc(c.r.station)} · ${c.r.idx}</td><td>${esc(c.kind)}</td><td class="wrap">${esc(c.why)}</td></tr>`).join('');
  return items.length ? `<table class="tbl"><thead><tr><th>样本（台站 · 窗）</th><th>判定</th><th>依据</th></tr></thead><tbody>${rowsHtml}</tbody></table>` : '<div class="empty">当前阈值下没有漏拾 / 背景超阈 / 大偏差记录。</div>';
}
function jumpToCase(idx) {
  const i = Number(idx);
  const s = S.samples.find((x) => Number((x.id.match(/-(\d+)$/) || [])[1]) === i);
  if (s) { S.sampleId = s.id; S.tab = 'explore'; switchTab('explore'); renderExplore(); toast('已跳转到样本 ' + s.id, 'ok'); }
  else toast('该窗波形未预载：仅 4 个示例窗带波形。窗口索引 ' + i + ' 可在 sjg 按需提取（已记录）。', 'err');
}

/* ================= 环境管理 ================= */
async function refreshEnv() {
  try { await loadEnv(); renderEnv(); } catch (e) { /* keep snapshot */ }
}
async function loadEnv() { try { S.env = await api('/api/env'); } catch (e) { /* keep */ } }
function envCard(title, rows) {
  return `<div class="env-card"><h4>${title}</h4><dl class="env-kv">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl></div>`;
}
function renderEnv() {
  const e = S.env; const stack = $('#envStack');
  if (!e || !e.local) { stack.innerHTML = `<div class="panel"><div class="panel-head"><div class="panel-title">环境管理</div></div><div class="panel-body"><div class="empty">尚无环境快照。点击“一键检查”。</div><div class="row-actions"><button class="btn primary" id="envCheck">一键检查</button></div></div></div>`; $('#envCheck').addEventListener('click', () => triggerJob('envcheck', '环境检查')); return; }
  const L = e.local, J = e.sjg || {};
  const pkgs = Object.entries(L.packages || {}).map(([k, v]) => `${k} ${v == null ? '缺失' : v}`).join(' · ');
  stack.innerHTML = `
  <div class="panel"><div class="panel-head"><div class="panel-title">环境与模型管理</div><span class="tag real">环境快照 ${esc(e.checkedAt || '')}</span><span class="panel-sub">只读探测；不输出凭据/令牌/环境变量</span>
    <div class="spacer"></div><button class="btn small" id="envCheck">一键检查</button><button class="btn small" id="envInstall">依赖安装测试</button><button class="btn small" id="envFetch">获取官方权重</button><button class="btn small" id="envExport">导出环境清单</button></div>
    <div class="panel-body"><div class="grid3">
      ${envCard('本机工作台', [['Python', esc(L.python)], ['解释器', esc((L.executable || '').replace(/.*[\\/]/, '…'))], ['平台', esc((L.platform || '').slice(0, 40))], ['依赖', esc(pkgs)], ['磁盘', `${L.disk ? L.disk.freeGB + ' GB 可用 / ' + L.disk.totalGB + ' GB' : '—'}`], ['检测时间', esc(e.checkedAt || '')]])}
      ${envCard('sjg 计算环境', [['主机', esc(J.host || 'sjg-node01')], ['Python', esc(J.python || '—')], ['torch / CUDA', `${esc(J.torch || '—')} / ${J.cuda ? '可用 ' + esc(J.cudaVersion || '') : '不可用'}`], ['GPU', esc(J.device || '—')], ['seisbench', esc(J.seisbench || '—')], ['env 目录', esc(J.envdir || '—')], ['状态', J.error ? ('<span style="color:var(--bad)">' + esc(J.error) + '</span>') : '连接正常']])}
      ${envCard('模型缓存（sjg）', (J.cacheFiles || []).slice(0, 8).map((f) => [esc(f.path.split('/').slice(-2).join('/')), esc(fmtInt(f.bytes)) + ' B']).concat([['说明', '官方缓存 v3 · 只读；摘要见模型探索']]).slice(0, 8))}
    </div></div></div>
  <div class="grid2">
    <div class="panel"><div class="panel-head"><div class="panel-title">最近一次作业结果</div></div><div class="panel-body" id="envJobResult">${S.lastEnvJob ? `<div class="tag ${S.lastEnvJob.state === 'done' ? 'pass' : 'fail'}">${esc(S.lastEnvJob.type)} · ${esc(S.lastEnvJob.state)}</div><pre class="job-log" style="margin-top:6px">${esc((S.lastEnvJob.steps || []).map((x) => x.t + '  ' + x.msg).join('\n'))}</pre>${S.lastEnvJob.result ? `<div class="cmd" style="margin-top:6px">${esc(JSON.stringify(S.lastEnvJob.result, null, 1).slice(0, 1600))}</div>` : ''}` : '<div class="hint">点击上方按钮执行：环境检查 / 依赖安装测试（隔离 venv）/ 官方权重获取（隔离空缓存）。</div>'}</div></div>
    <div class="panel"><div class="panel-head"><div class="panel-title">说明</div></div><div class="panel-body">
      <ul class="hint" style="margin:0;padding-left:16px;line-height:1.9">
        <li>本机工作台只用标准库；模型加载与训练在 sjg 既有的 <span class="mono">/public/songyc/envs/eqt</span> 环境执行。</li>
        <li>依赖安装测试只在项目内 <span class="mono">V2/state/venv-test</span> 安装小包（tabulate），不动系统环境。</li>
        <li>官方权重获取先写 <span class="mono">.part</span>，校验 sha256 后原子替换；第二次命中缓存不发网络请求。</li>
        <li>网络不可达时记录真实错误；离线缓存恢复与在线下载分开报告。</li>
      </ul></div></div>
  </div>`;
  $('#envCheck').addEventListener('click', () => triggerJob('envcheck', '环境检查'));
  $('#envInstall').addEventListener('click', () => triggerJob('installtest', '依赖安装测试'));
  $('#envFetch').addEventListener('click', () => triggerJob('fetchweight', '官方权重获取'));
  $('#envExport').addEventListener('click', () => download('env_manifest.json', new Blob([JSON.stringify(S.env, null, 1)], { type: 'application/json' })));
}
async function showJobResult(type) {
  const box = $('#envJobResult'); if (!box) return;
  try {
    const r = await api('/api/state/' + type);
  } catch (e) { /* fallthrough */ }
}

/* ================= 验收报告 ================= */
function renderAccept() {
  api('/api/acceptance').then((a) => {
    if (a && a.items) { S.accept = a; paintAccept(); }
  }).catch(() => { if (S.accept) paintAccept(); });
  if (S.accept) paintAccept();
}
function paintAccept() {
  const a = S.accept; const stack = $('#acceptStack');
  const levels = [
    ['角色加载', a.levels.role_load, a.levels.role_load.startsWith('通过') ? 'ok' : 'mute'],
    ['逻辑验收 S1–S7', a.levels.logic, a.logic_pass ? 'ok' : 'bad'],
    ['实机训练 S8', a.levels.real_train, a.real_pass ? 'ok' : 'bad'],
    ['候选选型', a.levels.selection, a.levels.selection.startsWith('保留基线') || a.levels.selection.startsWith('仅候选') ? 'ok' : 'mute'],
  ];
  stack.innerHTML = `
  <div class="level-cards">${levels.map(([t, s, k]) => `<div class="level"><div class="t">${t}</div><div class="s"><i class="dot-${k}"></i>${esc(String(s).split('—')[0].split('（')[0].trim())}</div><div class="d">${esc(s)}</div></div>`).join('')}</div>
  <div class="panel"><div class="panel-head"><div class="panel-title">逐项验收表（01_Agent 验收单）</div><span class="tag sim">S1–S7 模拟</span><span class="tag real">S8 历史实测</span><div class="spacer"></div><button class="btn small" id="btnExportReport2">导出一页验收单 HTML</button></div>
    <div class="panel-body" style="padding-top:6px"><table class="tbl"><thead><tr><th>编号</th><th>验收输入</th><th>预期</th><th>实际</th><th>判定</th></tr></thead><tbody>
      ${a.items.map((it) => `<tr><td class="id mono">${esc(it.id)}<div style="margin-top:3px"><span class="tag ${it.kind === '模拟记录' ? 'sim' : 'real'}">${esc(it.kind)}</span></div></td>
        <td class="wrap"><b>${esc(it.name)}</b><div class="hint" style="margin-top:2px">${esc(it.input || '')}</div></td><td class="wrap">${esc(it.expected)}</td><td class="wrap">${esc(it.actual)}</td>
        <td>${it.pass ? '<span class="tag pass">通过</span>' : '<span class="tag fail">未通过</span>'}</td></tr>`).join('')}
    </tbody></table></div></div>
  <div class="panel"><div class="panel-head"><div class="panel-title">一页验收结论</div><span class="panel-sub">训练链路 / 开发集 / 选型分离判定</span></div><div class="panel-body"><div class="grid2">
    <div>
      <div class="sec-title">1 · 历史 run1（历史回放，未重训）</div>
      <p style="margin:0 0 8px">EQTransformer 1 轮 · 669 步 · 181.4 s · loss 0.4779 → 0.0752（offix 口径）· 249 个可训练张量中 198 个变化（376,935 元素）· BN 51 张量单列 · 梯度 11 组全部有限。</p>
      <div class="sec-title">2 · 开发集表现（独立评估）</div>
      <p style="margin:0 0 8px">阈值 0.30 / 容差 50：P 77.78%→93.62%（329→396 /423），S 68.25%→95.54%（245→343 /359），背景超阈 0/182→6/182；阈值 0.50：原版 P 277、S 183，候选 P 396、S 343，背景 0→3。</p>
      <div class="sec-title">3 · 选型与边界</div>
      <p style="margin:0 0 8px">背景超阈比例上升 → <b>保留基线</b>；无独立盲测，候选仅标记为候选。本轮升级未追加科研训练。</p>
    </div>
    <div>
      <div class="sec-title">证据路径（相对交付目录）</div>
      <div class="evidence">work/metrics.json · work/train.log · work/train_acceptance.json<br>web/data/acceptance.json · web/data/thresholds.json · web/data/arch_*.json · web/data/features_*.json<br>V2/ · 本轮升级记录、测试与截图</div>
      <div class="verdict ok" style="margin-top:12px"><span style="flex:none;font-weight:700">总判定</span><span>S1–S8 通过（历史证据）；本轮微型训练联调用于管线验证，不作为科研结果。</span></div>
    </div></div></div></div>`;
  const b = $('#btnExportReport2'); if (b) b.addEventListener('click', () => doExport('report'));
}

/* ================= 导出 ================= */
function doExport(kind) {
  if (kind === 'arch') exportArch();
  else if (kind === 'wave') exportWave();
  else if (kind === 'thr') exportThrCsv();
  else if (kind === 'report') exportReport();
}
function exportArch() {
  const saved = new Set(S.expanded); S.expanded = new Set(); renderCanvas();
  requestAnimationFrame(() => {
    layoutEdges();
    const c = $('#canvas'); const W = c.scrollWidth, H = c.scrollHeight;
    let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" font-family="Microsoft YaHei, Segoe UI, sans-serif">`;
    s += `<style>.edge{fill:none;stroke:#9FB0C4;stroke-width:1.5}.edge.skip{stroke:#B37A00;stroke-dasharray:5 4}.flow-arrow{fill:#9FB0C4}.skip-arrow{fill:#B37A00}</style>`;
    s += `<rect width="${W}" height="${H}" fill="#FBFCFE"/><g>${$('#edgeLayer').innerHTML}</g>`;
    $$('.block', c).forEach((b) => {
      const x = b.offsetLeft, y = b.offsetTop, w = b.offsetWidth, h = b.offsetHeight;
      const name = b.querySelector('.blk-name span').textContent.trim();
      const sub = b.querySelector('.blk-sub').textContent.trim();
      const chips = $$('.chip', b).map((n) => n.textContent.trim()).filter((t) => t !== '可训练').join(' · ');
      s += `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="10" fill="#fff" stroke="#DCE5ED"/>`;
      s += `<text x="${x + 10}" y="${y + 21}" font-size="13" font-weight="700" fill="#17283B">${escXml(name)}</text>`;
      s += `<text x="${x + 10}" y="${y + 38}" font-size="11" fill="#50647A">${escXml(sub)}</text>`;
      s += `<text x="${x + 10}" y="${y + h - 9}" font-size="10.5" fill="#66788C">${escXml(chips)}</text>`;
    });
    s += `</svg>`;
    download(`架构_${S.model}_${S.weight}.svg`, new Blob([s], { type: 'image/svg+xml' }));
    S.expanded = saved; renderCanvas();
    toast('架构图已导出（SVG）', 'ok');
  });
}
function exportWave() {
  const off = document.createElement('canvas');
  const dpr = 2, W = 1600, H = 540; off.width = W * dpr; off.height = H * dpr;
  const ctx = off.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawWave(ctx, W, H, { header: true });
  off.toBlob((blob) => { download(`波形_${S.model}_${S.weight}_${S.sampleId}.png`, blob); toast('波形图已导出（PNG）', 'ok'); }, 'image/png');
}
function exportThrCsv() {
  const d = S.thresholds; const rows = d.rows; const out = ['weight,threshold,tol,P_hits,P_n,P_rate,S_hits,S_n,S_rate,bg_exceed,bg_n,bg_rate'];
  const thrs = []; for (let t = 0.05; t <= 0.951; t += 0.05) thrs.push(Math.round(t * 100) / 100);
  ['original', 'candidate'].forEach((w) => thrs.forEach((t) => {
    const s = thrStats(w, t, t, S.thrCfg.tol);
    out.push([w, t.toFixed(2), S.thrCfg.tol, s.P.hits, s.P.n, (s.P.rate == null ? '' : s.P.rate.toFixed(4)), s.S.hits, s.S.n, (s.S.rate == null ? '' : s.S.rate.toFixed(4)), s.bg.hits, s.bg.n, (s.bg.rate == null ? '' : s.bg.rate.toFixed(4))].join(','));
  }));
  out.push('# model=eqtransformer; dataset=official_clean_days.npz dev 650; hit=peak_prob>=threshold and |argmax-ref|<=tol; bg counted once if P or S exceeds; generated=' + new Date().toISOString());
  download('阈值分析_' + S.model + '_tol' + S.thrCfg.tol + '.csv', new Blob(['\ufeff' + out.join('\n')], { type: 'text/csv;charset=utf-8' }));
  toast('阈值分析已导出（CSV）', 'ok');
}
function exportReport() {
  const a = S.accept, acc = S.acc, m = S.metrics;
  if (!a) { toast('验收数据未载入', 'err'); return; }
  const b30 = thrStats('original', 0.3, 0.3, 50), c30 = thrStats('candidate', 0.3, 0.3, 50);
  const b50 = thrStats('original', 0.5, 0.5, 50), c50 = thrStats('candidate', 0.5, 0.5, 50);
  const rows = a.items.map((it) => `<tr><td>${esc(it.id)}</td><td>${esc(it.kind)}</td><td>${esc(it.name)}</td><td>${esc(it.input || '')}</td><td>${esc(it.expected)}</td><td>${esc(it.actual)}</td><td>${it.pass ? '通过' : '未通过'}</td></tr>`).join('');
  const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>泸定震相迁移 · 一页验收单</title>
<style>body{font-family:"Microsoft YaHei",Segoe UI,sans-serif;color:#17283B;max-width:1100px;margin:30px auto;padding:0 20px;font-size:13px;line-height:1.6}
h1{font-size:20px} h2{font-size:14px;margin-top:20px;border-left:4px solid #2455C3;padding-left:8px}
table{border-collapse:collapse;width:100%;margin-top:8px;font-size:12px} td,th{border:1px solid #DCE5ED;padding:5px 7px;vertical-align:top;text-align:left} th{background:#F4F7FA}
.mono{font-family:Consolas,monospace}.muted{color:#50647A}</style></head><body>
<h1>泸定震相迁移训练 · 一页验收单（V2 升级版）</h1>
<p class="muted">生成 ${new Date().toLocaleString('zh-CN')} · 数据 official_clean_days.npz（训练 ${acc.dataset.train} / 开发 ${acc.dataset.dev}，跨组重叠 ${acc.dataset.overlap_groups}）· 模型 PhaseNet / EQTransformer 结构由 sjg 实机 forward hook 导出</p>
<h2>1 · 历史实机短训（EQTransformer，1 轮）</h2>
<p>逐轮：基线损失 ${m.baseline.loss}，轮 1 开发损失 ${m.history[0].validation.loss}；优化步数 ${m.optimizer_steps}；参数变化 ${acc.param_diff.changed}/${acc.param_diff.changed + acc.param_diff.unchanged} 张量、${acc.param_diff.changed_params}/${acc.param_diff.total_params} 元素；BN 统计量 ${acc.param_diff.bn_changed} 个张量单列；非 BN max|Δ| ${acc.param_diff.max_abs}。</p>
<h2>2 · 开发集阈值计数（本单按 thresholds.json 实时计算，容差 50 点）</h2>
<table><tr><th>阈值</th><th>指标</th><th>原版</th><th>候选</th><th>百分点差</th></tr>
<tr><td rowspan="3">0.30</td><td>P 命中</td><td>${b30.P.hits}/${b30.P.n}（${pct(b30.P.rate, 2)}）</td><td>${c30.P.hits}/${c30.P.n}（${pct(c30.P.rate, 2)}）</td><td>${((c30.P.rate - b30.P.rate) * 100).toFixed(2)} pp</td></tr>
<tr><td>S 命中</td><td>${b30.S.hits}/${b30.S.n}（${pct(b30.S.rate, 2)}）</td><td>${c30.S.hits}/${c30.S.n}（${pct(c30.S.rate, 2)}）</td><td>${((c30.S.rate - b30.S.rate) * 100).toFixed(2)} pp</td></tr>
<tr><td>背景超阈</td><td>${b30.bg.hits}/${b30.bg.n}（${pct(b30.bg.rate, 2)}）</td><td>${c30.bg.hits}/${c30.bg.n}（${pct(c30.bg.rate, 2)}）</td><td>${((c30.bg.rate - b30.bg.rate) * 100).toFixed(2)} pp</td></tr>
<tr><td rowspan="3">0.50</td><td>P 命中</td><td>${b50.P.hits}/${b50.P.n}（${pct(b50.P.rate, 2)}）</td><td>${c50.P.hits}/${c50.P.n}（${pct(c50.P.rate, 2)}）</td><td>${((c50.P.rate - b50.P.rate) * 100).toFixed(2)} pp</td></tr>
<tr><td>S 命中</td><td>${b50.S.hits}/${b50.S.n}（${pct(b50.S.rate, 2)}）</td><td>${c50.S.hits}/${c50.S.n}（${pct(c50.S.rate, 2)}）</td><td>${((c50.S.rate - b50.S.rate) * 100).toFixed(2)} pp</td></tr>
<tr><td>背景超阈</td><td>${b50.bg.hits}/${b50.bg.n}（${pct(b50.bg.rate, 2)}）</td><td>${c50.bg.hits}/${c50.bg.n}（${pct(c50.bg.rate, 2)}）</td><td>${((c50.bg.rate - b50.bg.rate) * 100).toFixed(2)} pp</td></tr></table>
<p><b>选型：保留基线；候选待独立盲测，不替换生产权重。</b></p>
<h2>3 · 逐项验收</h2><table><tr><th>编号</th><th>性质</th><th>验收输入</th><th>输入</th><th>预期</th><th>实际</th><th>判定</th></tr>${rows}</table>
<h2>4 · 证据路径</h2><p class="mono">V2/ · v2 升级记录与测试；work/metrics.json · work/train.log · work/train_acceptance.json · web/data/thresholds.json · web/data/acceptance.json · screenshots/</p>
<p class="muted">S1–S7 为隔离模拟记录；S8 为历史实测（run1，2026-12-30）。本轮升级仅做微型训练联调（合成数据），不计入科研结果。</p></body></html>`;
  download('泸定震相迁移_一页验收单_V2.html', new Blob([html], { type: 'text/html;charset=utf-8' }));
  toast('一页验收单已导出（HTML）', 'ok');
}

/* ================= 启动 ================= */
function applyDefaultWaveH() {
  const ex = $('#exploreGrid'); if (!ex || ex.dataset.userWave) return;
  ex.style.setProperty('--wave-h', Math.round(Math.min(380, Math.max(200, window.innerHeight * 0.30))) + 'px');
}
function initUI() {
  applyDefaultWaveH();
  setupGlobalUI();
  try {
    const saved = sessionStorage.getItem('wb.run');
    if (saved) { S.curRun = saved; S.sub = 'monitor'; S.runSeq = 0; S.runLines = []; startPolling(); }
  } catch (e) {}
  $$('.subtab').forEach((t) => t.addEventListener('click', () => { S.sub = t.dataset.sub; renderTrain(); }));
  renderExplore();
  healthTick(); setInterval(healthTick, 8000);
}
document.addEventListener('DOMContentLoaded', async () => {
  try {
    await loadAll();
    initUI();
    renderAll();
    if (typeof initV3 === 'function') { try { await initV3(); } catch (err) { console.error('initV3', err); } }
    setInterval(() => { if (S.tab === 'explore' && S.healthOk) renderWave(); }, 1e9);
  } catch (err) {
    $('#loading').style.display = 'none';
    $('#errorBox').hidden = false;
    $('#errorMsg').textContent = '未能读取工作台数据。请确认已运行 sync_from_server.ps1 并在项目目录启动 server.py。';
    $('#errorDetail').textContent = String(err && err.stack || err);
  }
});
