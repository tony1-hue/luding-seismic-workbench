'use strict';
/* 泸定 · 震相工作台 V2.1 补丁层：
   - 导入权重（模型解析 → 自动架构图 + 特征 → 切换模型）
   - 650 开发窗按需读取（缓存/预取/取消过期请求）
   - 正式训练（sjg 真实提交、确认弹窗、摘要绑定、幂等、监控/取消/恢复）
   沿用 app.js 的全局函数与状态（本文件在 app.js 之后加载，同名函数声明覆盖）。
*/

Object.assign(S, {
  family: 'eqtransformer', imports: [], winIndex: {}, winCache: new Map(), winI: null, win: null,
  winToken: 0, winErr: null, winLoading: false, winReqCount: 0, winCacheHits: 0, sampleByRow: {},
  sampleFilter: { q: '', kind: 'all', station: '', sort: 'default' },
  confirmCtx: null, importJob: null, gpuInfo: null, gpuAt: 0,
});

/* ---------------- 通用 ---------------- */
function b64len(b64) { return Math.floor(b64.length * 3 / 4) - (b64.slice(-2) === '==' ? 2 : (b64.slice(-1) === '=' ? 1 : 0)); }
function sampleRowOf(s) { const m = String(s.id || '').match(/-(\d+)$/); return m ? Number(m[1]) : null; }
function sampleByRowMap2() { return S._byRow || (S._byRow = Object.fromEntries((S.samples || []).map((s) => [sampleRowOf(s), s]))); }
function b64ToBytes(b64) { const bin = atob(b64); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }
function b64ToInt8(b64) { const u = b64ToBytes(b64); const f = new Float32Array(u.length); for (let i = 0; i < u.length; i++) { const v = u[i] > 127 ? u[i] - 256 : u[i]; f[i] = v; } return f; }
function b64ToUnit(b64) { const u = b64ToBytes(b64); const f = new Float32Array(u.length); for (let i = 0; i < u.length; i++) f[i] = u[i] / 255; return f; }
function curImport() { return (S.imports || []).find((x) => x.id === S.model) || null; }
function modelLabel() { const imp = curImport(); return imp ? (imp.name + ' · 导入') : MODEL_INFO[S.model].name; }
function weightLabel(w) {
  const imp = curImport();
  if (imp) return w === 'imported' ? '导入权重' : '原版 original';
  return (WEIGHTS[imp ? imp.model : S.model][w] || { name: w }).name;
}
function curWeightKeyForWindow() { return (S.weight === 'original' || S.weight === 'candidate') ? S.weight : null; }
function leafDeltaFrom(feat) {
  const map = {}; const ld = (feat.paramDelta && feat.paramDelta.leafDelta) || {};
  Object.entries(ld).forEach(([k, v]) => {
    const leaf = k.includes('.') ? k.slice(0, k.lastIndexOf('.')) : k;
    const isBn = /running_|num_batches_tracked/.test(k);
    const e = map[leaf] || (map[leaf] = { max: 0, l2: 0, changed: false, bnMax: 0 });
    if (isBn) e.bnMax = Math.max(e.bnMax, v.max || 0);
    else { e.max = Math.max(e.max, v.max || 0); e.l2 += (v.l2 || 0) * (v.l2 || 0); e.changed = e.changed || !!v.changed; }
  });
  return map;
}
function modelMetaNow() {
  const imp = curImport(); const A = arch();
  if (imp) {
    return { kind: 'imported', family: imp.model, name: imp.name, desc: '导入权重 · ' + MODEL_INFO[imp.model].name,
      inputShape: A.inputShape, channels: A.channels, totalParams: imp.params, leafCount: imp.leaves,
      weights: ['original', 'imported'],
      fileOf: (w) => (w === 'imported' ? { sha256: imp.sha256, bytes: imp.bytes } : { sha256: 'seisbench original', bytes: 0 }) };
  }
  const m = S.manifest.models.find((x) => x.id === S.model);
  return { kind: 'base', family: S.model, name: m.name, desc: MODEL_INFO[S.model].desc, inputShape: m.inputShape,
    channels: m.channels, totalParams: m.weights.original.totalParams, leafCount: m.weights.original.leafCount,
    weights: ['original', 'candidate'], fileOf: (w) => m.weights[w].file };
}


/* 形状/激活回退：当前窗不是 4 个预载样本时，形状回退到同权重的任一预载样本 */
function _featSampleFallback() {
  const cur = featS(); if (cur) return cur;
  try { const ws = featW().samples; const k = Object.keys(ws)[0]; return k ? ws[k] : null; } catch (e) { return null; }
}
function leafShapes(name) { return (((_featSampleFallback() || {}).leaf_shapes || {})[name]) || {}; }
function blockShapes(b) {
  const sf = _featSampleFallback(); const ls = (sf && sf.leaf_shapes) || {};
  if (!b.childLeaves || !b.childLeaves.length) return { in: arch().inputShape, out: arch().inputShape };
  const f = b.childLeaves[0], l = b.childLeaves[b.childLeaves.length - 1];
  return { in: (ls[f] || {}).in, out: (ls[l] || {}).out };
}

/* ---------------- 模型切换（含导入模型） ---------------- */
async function selectModel(id) {
  let fam;
  if (id === 'phasenet' || id === 'eqtransformer') { fam = id; S.weight = 'candidate'; }
  else {
    const imp = S.imports.find((x) => x.id === id);
    if (!imp) { toast('未知模型：' + id, 'err'); return; }
    fam = imp.model;
    if (!S.arch[id] || !S.feat[id]) {
      toast('读取导入模型 ' + imp.name + ' 的架构与特征…');
      try {
        const [a, f] = await Promise.all([fetchJson('data/' + imp.archFile), fetchJson('data/' + imp.featuresFile)]);
        S.arch[id] = a; S.feat[id] = f;
      } catch (e) { toast('导入模型数据读取失败：' + e.message, 'err'); return; }
    }
    S.weight = 'imported';
  }
  S.family = fam; S.model = id;
  S.leafDelta[S.model] = S.leafDelta[S.model] || leafDeltaFrom(S.feat[S.model]);
  const d = DEFAULT_SEL[fam] || DEFAULT_SEL.eqtransformer;
  S.sel = { kind: 'leaf', block: d.block, leaf: d.leaf }; S.expanded = new Set(); S.waveView = null;
  try { await ensureWinIndex(fam); } catch (e) { /* ignore */ }
  S.win = null;
  renderExplore();
  if (S.winI == null) await openWin(firstWindowFor(fam)); else await openWin(S.winI);
  setTimeout(() => { layoutEdges(); fitView(); renderWave(); }, 60);
}

async function refreshImports(selectId) {
  try { const r = await api('/api/imports'); S.imports = r.imports || []; } catch (e) { /* keep */ }
  renderTop();
  if (selectId) await selectModel(selectId);
}

function renderTop() {
  const ms = $('#modelSelect'); ms.innerHTML = '';
  ['eqtransformer', 'phasenet'].forEach((m) => {
    const o = $el('option'); o.value = m; o.textContent = MODEL_INFO[m].name;
    if (m === S.model) o.selected = true; ms.appendChild(o);
  });
  (S.imports || []).forEach((imp) => {
    const o = $el('option'); o.value = imp.id;
    o.textContent = '导入 ' + MODEL_INFO[imp.model].name + ' · ' + imp.name;
    if (imp.id === S.model) o.selected = true; ms.appendChild(o);
  });
  const ws = $('#weightSelect'); ws.innerHTML = '';
  const meta = modelMetaNow();
  meta.weights.forEach((w) => {
    const o = $el('option'); o.value = w;
    const info = curImport() ? { name: weightLabel(w), desc: w === 'imported' ? ('sha ' + (curImport().sha256 || '').slice(0, 8)) : 'SeisBench original' } : WEIGHTS[S.model][w];
    o.textContent = info.name + ' · ' + info.desc;
    if (w === S.weight) o.selected = true; ws.appendChild(o);
  });
  const ds = S.manifest.dataset;
  $('#tabMeta').textContent = `official_clean_days · 训练 ${fmtInt(ds.train)} / 开发 ${fmtInt(ds.dev)} 窗 · 导出 ${(S.manifest.generatedAt || '').slice(0, 16).replace('T', ' ')}`;
}

/* ---------------- 左栏：模型树 + 650 窗样本 ---------------- */
function renderLeft() {
  const tree = $('#modelTree'); const meta = modelMetaNow();
  let html = `<div class="tree-model" title="${esc(S.model)}">${esc(meta.name)}</div><div class="tree-desc">${esc(meta.desc)}</div>
    <dl class="kv">
      <dt>输入</dt><dd>${shapeStr(meta.inputShape)} · 100 Hz</dd>
      <dt>通道</dt><dd>${meta.channels.join(' ')}</dd>
      <dt>参数量</dt><dd>${fmtInt(meta.totalParams)}</dd>
      <dt>叶子层</dt><dd>${meta.leafCount} 个</dd>
    </dl>
    <div class="tree-sub">权重</div>`;
  meta.weights.forEach((w) => {
    const f = meta.fileOf(w); const nm = w === 'imported' ? '导入权重' : (w === 'candidate' ? (curImport() ? '原版 original' : WEIGHTS[S.family][w].name) : '原版 original');
    const ds = curImport() ? (w === 'imported' ? ('可信上传 · ' + (f.sha256 || '').slice(0, 12) + '…') : 'SeisBench original（对照基线）') : WEIGHTS[S.family][w].desc;
    html += `<label class="wopt ${w === S.weight ? 'on' : ''}"><input type="radio" name="w" value="${w}" ${w === S.weight ? 'checked' : ''}>
      <div style="min-width:0"><div class="nm">${esc(nm)} <span class="chip param">${fmtInt(meta.totalParams)}</span></div>
      <div class="ds">${esc(ds)}</div><div class="sha">${esc((f.sha256 || '').slice(0, 16))}${f.bytes ? '… · ' + fmtInt(f.bytes) + ' B' : ''}</div></div></label>`;
  });
  const curImp = curImport();
  if (curImp && curImp.archFile) {
    const a = S.arch[S.model];
    html += `<div class="tree-sub">导入信息（真实加载）</div><dl class="kv">
      <dt>权重 sha</dt><dd>${esc(curImp.sha256.slice(0, 16))}…</dd>
      <dt>来源</dt><dd>${esc(curImp.source)} · ${esc(curImp.createdAt)}</dd>
      <dt>前向</dt><dd>OK · 概率与原版最大差 ${fmtNum(curImp.probMaxDiffVsOriginal, 3)}</dd>
      <dt>变化张量</dt><dd>${fmtInt(curImp.changedTensors)} 个（共 ${fmtInt(curImp.params)} 参数）</dd>
      <dt>架构图</dt><dd>${a && a.leaves ? Object.keys(a.leaves).length + ' 叶 · ' + (a.q || '') : '已生成'}</dd>
    </dl>`;
  }
  if (S.importInfo) html += `<div id="importInfo" style="margin-top:10px;font-size:11.5px;color:${S.importInfo.ok ? 'var(--ok)' : 'var(--warn)'}">最近导入：${esc(S.importInfo.file || '')}（${esc(S.importInfo.format || '未知格式')}）<br>${esc(S.importInfo.message || '')}</div>`;
  tree.innerHTML = html;
  $('#modelCount').textContent = S.model === 'phasenet' ? 'PN' : (S.model === 'eqtransformer' ? 'EQT' : '导入');
  $$('#modelTree input[name=w]').forEach((r) => r.addEventListener('change', () => { S.weight = r.value; S.waveView = null; renderExplore(); renderWave(); }));

  renderSamplePanel();
}

function ensureWinIndexSync() { return S.winIndex[S.family]; }
async function ensureWinIndex(family) {
  if (!S.winIndex[family]) S.winIndex[family] = await fetchJson('data/windows/' + family + '/index.json');
  return S.winIndex[family];
}
function firstWindowFor(family) {
  const idx = S.winIndex[family];
  if (!idx) return 0;
  const s0 = S.samples && S.samples[0];
  if (s0) { const row = sampleRowOf(s0); const e = idx.windows.find((w) => w.idx === row); if (e) return e.i; }
  return 0;
}
function winFiltered() {
  const idx = S.winIndex[S.family]; if (!idx) return [];
  const f = S.sampleFilter; const q = (f.q || '').trim().toLowerCase();
  let arr = idx.windows.slice();
  if (f.kind !== 'all') arr = arr.filter((w) => w.kind === f.kind);
  if (f.station) arr = arr.filter((w) => w.station === f.station);
  if (q) arr = arr.filter((w) => (String(w.station) + ' ' + String(w.event) + ' ' + w.idx + ' #' + (w.i + 1)).toLowerCase().includes(q));
  const pk = (w, ph) => { const c = (w.peaks || {}).candidate || (w.peaks || {}).original || {}; return c[ph] ? c[ph][1] : -1; };
  const errP = (w) => { const c = (w.peaks || {}).candidate || {}; const pk2 = c.P; if (!pk2 || w.P < 0) return -1; return Math.abs(pk2[0] - w.P); };
  if (f.sort === 'p-desc') arr.sort((a, b) => pk(b, 'P') - pk(a, 'P'));
  else if (f.sort === 's-desc') arr.sort((a, b) => pk(b, 'S') - pk(a, 'S'));
  else if (f.sort === 'err-desc') arr.sort((a, b) => errP(b) - errP(a));
  else if (f.sort === 'bg-first') arr.sort((a, b) => (b.bg ? 1 : 0) - (a.bg ? 1 : 0));
  return arr;
}

function renderSamplePanel() {
  const sl = $('#sampleList'); if (!sl) return;
  const idx = S.winIndex[S.family];
  if (!idx) { sl.innerHTML = '<div class="hint">窗口索引未加载</div>'; return; }
  const f = S.sampleFilter;
  const stations = Array.from(new Set(idx.windows.map((w) => w.station).filter(Boolean))).sort();
  const scroll = sl.scrollTop;
  const prev = f._prev || [];
  const list = winFiltered();
  const selEl = S.winI != null ? list.find((w) => w.i === S.winI) : null;
  sl.innerHTML = `
    <div class="win-ctl">
      <input id="winSearch" class="win-search" type="search" placeholder="搜索台站 / 事件 / 源行号 / #序号" value="${esc(f.q)}" aria-label="搜索窗口">
      <div class="win-row">
        <select id="winKind" aria-label="类别">
          <option value="all" ${f.kind === 'all' ? 'selected' : ''}>全部 ${idx.n}</option>
          <option value="both" ${f.kind === 'both' ? 'selected' : ''}>双相</option>
          <option value="p_only" ${f.kind === 'p_only' ? 'selected' : ''}>仅 P</option>
          <option value="s_only" ${f.kind === 's_only' ? 'selected' : ''}>仅 S</option>
          <option value="bg" ${f.kind === 'bg' ? 'selected' : ''}>背景</option>
        </select>
        <select id="winSta" aria-label="台站"><option value="">全部台站</option>${stations.map((s) => `<option value="${esc(s)}" ${f.station === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      </div>
      <div class="win-row">
        <select id="winSort" aria-label="排序">
          <option value="default" ${f.sort === 'default' ? 'selected' : ''}>默认顺序</option>
          <option value="p-desc" ${f.sort === 'p-desc' ? 'selected' : ''}>P 峰值↓</option>
          <option value="s-desc" ${f.sort === 's-desc' ? 'selected' : ''}>S 峰值↓</option>
          <option value="err-desc" ${f.sort === 'err-desc' ? 'selected' : ''}>P 偏差↓</option>
          <option value="bg-first" ${f.sort === 'bg-first' ? 'selected' : ''}>背景优先</option>
        </select>
        <span class="win-nav"><button class="btn small" id="winPrev" title="上一窗（←）">‹</button><span class="win-pos">${S.winI != null ? (S.winI + 1) + '/' + idx.n : '—'}</span><button class="btn small" id="winNext" title="下一窗（→）">›</button></span>
      </div>
      <div class="win-meta">筛选 ${list.length} / ${idx.n} 窗 · 数据窗口 ${esc(idx.generatedAt || '').slice(0, 16)} · ${idx.channels} ${idx.len} 点 @${idx.sr} Hz${S.winErr ? ' · <span style="color:var(--bad)">加载失败：' + esc(S.winErr.slice(0, 60)) + '</span>' : ''}</div>
    </div>
    <div class="win-list" id="winList">${list.map((w) => winItemHtml(w)).join('')}</div>`;
  const listEl = $('#winList'); if (listEl) listEl.scrollTop = scroll;
  const bind = (el, ev, fn) => { const n = $(el); if (n) n.addEventListener(ev, fn); };
  bind('#winSearch', 'input', (e) => { f.q = e.target.value; refreshListKeepFocus(); });
  bind('#winKind', 'change', (e) => { f.kind = e.target.value; renderSamplePanel(); });
  bind('#winSta', 'change', (e) => { f.station = e.target.value; renderSamplePanel(); });
  bind('#winSort', 'change', (e) => { f.sort = e.target.value; renderSamplePanel(); });
  bind('#winPrev', 'click', () => stepWindow(-1));
  bind('#winNext', 'click', () => stepWindow(1));
  $$('#winList .sample-item').forEach((b) => b.addEventListener('click', () => openWin(Number(b.dataset.i))));
  const cur = $('#winList .sample-item.on'); if (cur && f._scrollToSel) { cur.scrollIntoView({ block: 'nearest' }); f._scrollToSel = false; }
  $('#sampleCount').textContent = idx.n + ' 窗';
}
function winItemHtml(w) {
  const kl = KIND_LABEL[w.kind === 'both' ? 'event_both' : w.kind === 'p_only' ? 'event_p_only' : w.kind === 's_only' ? 'event_s_only' : 'background'] || [w.kind, ''];
  const c = (w.peaks || {}).candidate || (w.peaks || {}).original || {};
  const pp = c.P ? c.P[1].toFixed(2) : '—'; const sp = c.S ? c.S[1].toFixed(2) : '—';
  return `<button class="sample-item${w.i === S.winI ? ' on' : ''}" data-i="${w.i}">
    <div class="sample-top"><span class="sample-sta">${esc(w.station || '?')}</span><span class="sample-kind ${kl[1]}">${kl[0]}</span><span class="win-idx">#${w.i + 1} · 源 ${w.idx}</span></div>
    <div class="sample-meta">${esc(w.event || '')} · P 峰 ${pp} / S 峰 ${sp}</div>
    <div class="sample-meta">P ${w.P >= 0 ? (w.P / 100).toFixed(2) + ' s' : '—'} · S ${w.S >= 0 ? (w.S / 100).toFixed(2) + ' s' : '—'}${w.bg ? ' · 背景窗' : ''}</div></button>`;
}
function refreshListKeepFocus() {
  const inp = $('#winSearch'); const pos = inp ? inp.selectionStart : 0;
  renderSamplePanel();
  const inp2 = $('#winSearch'); if (inp2) { inp2.focus(); try { inp2.setSelectionRange(pos, pos); } catch (e) { /* */ } }
}
function stepWindow(d) {
  const idx = S.winIndex[S.family]; if (!idx) return;
  const list = winFiltered(); if (!list.length) return;
  if (S.winI == null) { openWin(list[0].i); return; }
  let k = list.findIndex((w) => w.i === S.winI);
  if (k < 0) { // 当前窗不在筛选内 → 取相邻
    let best = list[0]; for (const w of list) { if (w.i >= S.winI) { best = w; break; } }
    openWin(best.i); return;
  }
  k = Math.max(0, Math.min(list.length - 1, k + d));
  openWin(list[k].i);
}

/* ---------------- 按需窗口加载（缓存 + 预取 + 过期丢弃） ---------------- */
async function loadWinData(family, i) {
  const key = family + ':' + i;
  if (S.winCache.has(key)) {
    const w = S.winCache.get(key); S.winCache.delete(key); S.winCache.set(key, w);
    S.winCacheHits++; return { win: w, cached: true };
  }
  S.winReqCount++;
  const w = await fetchJson('data/windows/' + family + '/' + i + '.json');
  S.winCache.set(key, w);
  while (S.winCache.size > 16) { const k0 = S.winCache.keys().next().value; S.winCache.delete(k0); }
  return { win: w, cached: false };
}
function prefetchWin(family, i) {
  const idx = S.winIndex[family]; if (!idx || i < 0 || i >= idx.n) return;
  const key = family + ':' + i; if (S.winCache.has(key)) return;
  loadWinData(family, i).then(() => { if (S.winI === i && S.family === family) { /* 当前窗若被预取缓存，不重绘 */ } }).catch(() => { });
}
async function openWin(i) {
  const fam = S.family; const idx = await ensureWinIndex(fam);
  i = Math.max(0, Math.min(idx.n - 1, Number(i) || 0));
  const tok = ++S.winToken;
  S.winI = i; S.winLoading = true; S.winErr = null; S.waveHover = null;
  if (S.winI !== i) S.waveView = null;
  if (S.waveView && S.winI !== i) S.waveView = null;
  renderSamplePanel();
  try {
    const r = await loadWinData(fam, i);
    if (tok !== S.winToken) return;      // 过期响应丢弃（快速切换）
    S.win = r.win; S.winCached = r.cached; S.winLoading = false;
    const row = r.win.idx;
    S.sampleId = (sampleByRowMap2()[row] || {}).id || null;
    S.winT0 = performance.now() - 0;
    renderWave(); renderInspector(); renderBreadcrumb();
    setTimeout(() => { prefetchWin(fam, i + 1); prefetchWin(fam, i - 1); }, 80);
  } catch (e) {
    if (tok !== S.winToken) return;
    S.winLoading = false; S.winErr = String(e && e.message || e); S.win = null;
    renderSamplePanel(); renderWave();
    toast('窗口加载失败：' + S.winErr, 'err');
  }
}

/* ---------------- 波形数据（窗口 + 当前权重概率） ---------------- */
function waveDataNow() {
  if (!S.win) return null;
  const fam = S.family; const w = S.win;
  const chs = fam === 'phasenet' ? ['E', 'N', 'Z'] : ['Z', 'N', 'E'];
  const waves = w.wave.map((s, ci) => {
    const raw = b64ToInt8(s); const scale = w.scale[ci] || 1;
    const f = new Float32Array(raw.length);
    for (let k = 0; k < raw.length; k++) f[k] = raw[k] / 127 * scale;
    return f;
  });
  return { family: fam, channels: chs, len: waves[0].length, sr: 100, wave: waves, P: w.P, S: w.S, bg: w.bg, i: w.i, idx: w.idx,
    peaks: w.peaks || {}, probsB64: w.probs || {} };
}
function curProbs() {
  const fam = S.family; const key = (S.weight === 'original' || S.weight === 'candidate') ? S.weight : null;
  const w = S.win;
  if (w && key && w.probs && w.probs[key]) {
    const pb = w.probs[key]; const out = {}; Object.keys(pb).forEach((k) => { out[k] = b64ToUnit(pb[k]); });
    const pk = (w.peaks || {})[key] || {};
    return { probs: out, peaks: pk, source: 'window·' + key, other: w.probs[S.weight === 'candidate' ? 'original' : 'candidate'], otherPeaks: (w.peaks || {})[S.weight === 'candidate' ? 'original' : 'candidate'] };
  }
  // 导入权重：使用预载 4 窗的特征概率；其它窗没有逐窗概率
  if (S.sampleId && S.feat[S.model] && S.feat[S.model].weights[S.weight]) {
    const fs = S.feat[S.model].weights[S.weight].samples[S.sampleId];
    if (fs) {
      const pk = {};
      Object.keys(fs.peaks || {}).forEach((k) => { pk[k] = [fs.peaks[k].idx, fs.peaks[k].value]; });
      return { probs: fs.probs, peaks: pk, source: 'features·' + S.sampleId, other: null, otherPeaks: null };
    }
  }
  return null;
}
function displayWave() {
  const d = waveDataNow(); if (!d) return null;
  const [t0, t1] = waveRange(d.len);
  return { d, t0, t1 };
}

function drawWave(ctx, W, H, opts) {
  opts = opts || {};
  const d = S.sampleId !== undefined || S.win ? waveDataNow() : null;
  if (!d) { ctx.save(); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H); ctx.fillStyle = '#66788C'; ctx.font = '13px "Microsoft YaHei",sans-serif'; ctx.fillText('当前窗数据未加载（选择左侧窗口或等待加载完成）', 20, 30); ctx.restore(); return; }
  const fam = getComputedStyle(document.body).fontFamily;
  const n = d.len, sr = 100; const cur = curProbs();
  const s = sampleByRowMap2()[d.idx] || {};
  ctx.save(); ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, W, H);
  const left = 54, right = 16, top = opts.header ? 58 : 10, bottom = 28;
  const [t0, t1] = opts.header ? [0, (n - 1) / sr] : waveRange(n);
  const plotW = W - left - right, plotH = H - top - bottom;
  const gap = H < 190 ? 5 : 8;
  const wl = Math.max(8, Math.min(34, Math.floor((plotH - Math.max(30, plotH * 0.32) - 3 * gap - 8) / 3)));
  const yp = top + 3 * (wl + gap) + 4;
  const ph = Math.max(24, H - bottom - yp);
  const X = (t) => left + (t - t0) / Math.max(1e-6, t1 - t0) * plotW;
  const refP = d.P, refS = d.S;

  if (opts.header) {
    ctx.fillStyle = '#17283B'; ctx.font = '700 13px ' + fam;
    ctx.fillText(`泸定 · 震相工作台 — ${modelLabel()} · ${weightLabel(S.weight)}`, 16, 20);
    ctx.fillStyle = '#50647A'; ctx.font = '12px ' + fam;
    const sub = `窗 #${d.i + 1} · 源行 ${d.idx} · ${s.station || ''} · ${(n / sr).toFixed(2)} s / ${n} 点 · 100 Hz · ${d.channels.join('')} · P 参考 ${refP >= 0 ? (refP / sr).toFixed(2) + ' s' : '—'} · S 参考 ${refS >= 0 ? (refS / sr).toFixed(2) + ' s' : '—'} · 阈值 ${S.thr.toFixed(2)}`;
    ctx.fillText(sub, 16, 37);
    ctx.fillStyle = '#66788C'; ctx.font = '11px ' + fam;
    ctx.fillText(`数据：sjg 真实前向（int8 量化波形 + ${cur ? cur.source : '无概率'}），生成 ${(S.winIndex[S.family] || {}).generatedAt || ''}`, 16, 51);
    ctx.textAlign = 'right'; ctx.font = '12px ' + fam;
    let x = W - 16; [['S', '#BF5700'], ['P', '#007C91'], ['D', '#7552B8'], ['另一权重·虚线', '#8A9AAF']].forEach(([t, c]) => { ctx.fillStyle = c; ctx.fillText(t, x, 20); x -= ctx.measureText(t).width + 14; });
    ctx.textAlign = 'left';
  }
  ctx.strokeStyle = '#EDF2F7'; ctx.lineWidth = 1; ctx.font = '12px ' + fam; ctx.fillStyle = '#66788C';
  const span = t1 - t0; const step = span > 40 ? 10 : span > 18 ? 5 : span > 6 ? 2 : span > 2 ? 0.5 : 0.1;
  for (let t = Math.ceil(t0 / step) * step; t <= t1 + 1e-6; t += step) {
    const x = X(t); ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, H - bottom); ctx.stroke();
    ctx.fillText(t.toFixed(step < 1 ? 1 : 0) + ' s', x - 8, H - 9);
  }
  const cols = { E: '#007C91', N: '#50647A', Z: '#17283B' };
  d.channels.forEach((ch, ci) => {
    const y0 = top + ci * (wl + gap);
    ctx.strokeStyle = '#F3F6FA'; ctx.beginPath(); ctx.moveTo(left, y0 + wl + gap / 2); ctx.lineTo(W - right, y0 + wl + gap / 2); ctx.stroke();
    ctx.fillStyle = '#50647A'; ctx.font = '12px ' + fam; ctx.fillText(ch, 10, y0 + wl / 2 + 4);
  });
  ctx.fillStyle = '#50647A'; ctx.font = '11px ' + fam; ctx.fillText('概率', 12, yp - 4);
  ctx.fillText('1.0', 36, yp + 10); ctx.fillText('0.0', 36, yp + ph - 1);
  // 波形（保峰降采样；放大到每像素 ≤1.5 点时用原始点）
  d.channels.forEach((ch, ci) => {
    const arr = d.wave[ci]; let mx = 0; for (let i = 0; i < n; i++) mx = Math.max(mx, Math.abs(arr[i])); mx = mx || 1;
    const y0 = top + ci * (wl + gap), mid = y0 + wl / 2, amp = wl / 2 - 2;
    ctx.beginPath(); ctx.strokeStyle = cols[ch] || '#334155'; ctx.lineWidth = 1.1;
    const i0 = Math.max(0, Math.floor(t0 * sr)), i1 = Math.min(n - 1, Math.ceil(t1 * sr));
    const perPx = (i1 - i0) / Math.max(1, plotW);
    if (perPx > 1.5) {
      for (let px = 0; px < plotW; px++) {
        const a = i0 + Math.floor(px * perPx), b = Math.min(i1, Math.floor((px + 1) * perPx) + 1);
        let mn = arr[a], mxv = arr[a];
        for (let k = a + 1; k < b; k++) { if (arr[k] < mn) mn = arr[k]; if (arr[k] > mxv) mxv = arr[k]; }
        ctx.moveTo(left + px, mid - (mxv / mx) * amp); ctx.lineTo(left + px, mid - (mn / mx) * amp);
      }
    } else {
      for (let i = i0; i <= i1; i++) { const x = left + (i / sr - t0) / Math.max(1e-6, t1 - t0) * plotW, y = mid - (arr[i] / mx) * amp; if (i === i0) ctx.moveTo(x, y); else ctx.lineTo(x, y); }
    }
    ctx.stroke();
  });
  // 参考到时
  [['P', refP], ['S', refS]].forEach(([ph2, idx]) => {
    if (idx == null || idx < 0) return;
    const x = X(idx / sr); if (x < left - 1 || x > W - right + 1) return;
    ctx.save(); ctx.strokeStyle = ph2 === 'P' ? '#007C91' : '#BF5700'; ctx.setLineDash([4, 4]); ctx.lineWidth = 1.4;
    ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, H - bottom); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = ph2 === 'P' ? '#00677A' : '#A34B00'; ctx.font = '700 12px ' + fam;
    const txt = `${ph2} 参考 ${(idx / sr).toFixed(2)} s`; const tw = ctx.measureText(txt).width;
    ctx.fillText(txt, Math.min(x + 4, W - right - tw), top + 11); ctx.restore();
  });
  // 概率曲线
  const py = (v) => yp + ph - Math.max(0, Math.min(1, v)) * ph;
  const curve = (arr, color, lw, dash) => {
    if (!arr || !arr.length) return;
    ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.setLineDash(dash || []);
    ctx.beginPath(); const nb = arr.length;
    for (let k = 0; k < nb; k++) {
      const t = k / Math.max(1, nb - 1) * ((n - 1) / sr); if (t < t0 - 0.2 || t > t1 + 0.2) continue;
      const x = X(t), y = py(arr[k]);
      if (k === 0 || t < t0 - 0.2) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    }
    ctx.stroke(); ctx.restore();
  };
  if (cur) {
    if (cur.probs.D) curve(cur.probs.D, 'rgba(117,82,184,.55)', 1.1, null);
    if (cur.probs.N) curve(cur.probs.N, 'rgba(117,82,184,.45)', 1.1, null);
    if (S.compare && cur.other) {
      const o = cur.other; const dec = (b64) => b64ToUnit(b64);
      if (o.P) curve(dec(o.P), 'rgba(0,124,145,.45)', 1.2, [3, 3]);
      if (o.S) curve(dec(o.S), 'rgba(191,87,0,.45)', 1.2, [3, 3]);
    }
    curve(cur.probs.P, '#007C91', 2); curve(cur.probs.S, '#BF5700', 2);
  }
  const yThr = py(S.thr);
  ctx.save(); ctx.strokeStyle = '#A7B6C6'; ctx.setLineDash([5, 4]); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(left, yThr); ctx.lineTo(W - right, yThr); ctx.stroke();
  ctx.setLineDash([]); ctx.fillStyle = '#50647A'; ctx.font = '11px ' + fam; ctx.fillText(S.thr.toFixed(2), 8, yThr + 4); ctx.restore();
  // 峰值标记
  if (cur && cur.peaks) {
    [['P', '#007C91', '#00677A'], ['S', '#BF5700', '#A34B00']].forEach(([ph2, cOn, cTxt]) => {
      const pk = cur.peaks[ph2]; if (!pk) return;
      const pos = pk[0], val = pk[1]; const t = pos / sr; if (t < t0 || t > t1) return;
      const x = X(t), y = py(val); const on = val >= S.thr;
      ctx.beginPath(); ctx.arc(x, y, on ? 3.8 : 2.4, 0, Math.PI * 2); ctx.fillStyle = on ? cOn : '#C7D3DF'; ctx.fill();
      if (on) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.4; ctx.stroke(); ctx.fillStyle = cTxt; ctx.font = '700 11px ' + fam; ctx.fillText(`${ph2} ${val.toFixed(2)}`, Math.min(x + 5, W - right - 44), Math.max(y - 6, yp + 10)); }
    });
  }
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
function waveRange(n) {
  const tMax = (n - 1) / 100;
  if (!S.waveView) return [0, tMax];
  return [Math.max(0, S.waveView[0]), Math.min(tMax, S.waveView[1])];
}
function renderWave() {
  const wrap = $('.wave-canvas-wrap'); const cv = $('#waveCanvas'); if (!wrap || !cv) return;
  const dpr = window.devicePixelRatio || 1;
  const W = wrap.clientWidth - 16, H = wrap.clientHeight - 10;
  if (W < 60 || H < 50) return;
  cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
  cv.style.width = W + 'px'; cv.style.height = H + 'px';
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  S.waveGeom = null; drawWave(ctx, W, H); S.waveGeom = ctx.__geom; S.waveSize = [W, H];
  const idx = S.winIndex[S.family]; const w = S.win;
  const sub = $('#waveSub'); if (!sub) return;
  if (S.winErr) { sub.textContent = `#${S.winI + 1} 加载失败：${S.winErr} · 可重试或切换窗口`; return; }
  if (!w) { sub.textContent = S.winLoading ? '正在读取当前窗数据…' : '未选择窗口'; return; }
  const fsi = S.sampleFilter; const list = winFiltered(); const pos = list.findIndex((x) => x.i === w.i);
  const a = { P: w.P, S: w.S }; const chs = S.family === 'phasenet' ? 'ENZ' : 'ZNE';
  const view = S.waveView ? ` · 视图 ${S.waveView[0].toFixed(1)}–${S.waveView[1].toFixed(1)} s` : '';
  const cur = curProbs();
  let cacheTxt = S.winCached ? '命中缓存' : '新读取 sjg 窗数据';
  sub.textContent = `#${w.i + 1}${pos >= 0 ? ' · 筛选序 ' + (pos + 1) : ''} · 源行 ${w.idx} · ${w.bg ? '背景窗' : '事件窗'} · ${(b64len(w.wave[0]) / 100).toFixed(2)} s · ${chs} · P ${a.P >= 0 ? (a.P / 100).toFixed(2) + ' s' : '—'} / S ${a.S >= 0 ? (a.S / 100).toFixed(2) + ' s' : '—'}${view} · ${cacheTxt}${cur ? '' : ' · 当前权重无逐窗概率'}`;
}
function waveProbeAt(t) {
  const d = waveDataNow(); if (!d) return null;
  const idx = Math.max(0, Math.min(d.len - 1, Math.round(t * 100)));
  const cur = curProbs();
  let p = null, s = null, dd = null;
  if (cur && cur.probs.P) {
    const nb = cur.probs.P.length; const k = Math.max(0, Math.min(nb - 1, Math.round(idx / (d.len - 1) * (nb - 1))));
    p = cur.probs.P[k]; s = cur.probs.S ? cur.probs.S[k] : null; dd = cur.probs.D ? cur.probs.D[k] : (cur.probs.N ? cur.probs.N[k] : null);
  }
  const yAmp = d.wave.map((w) => w[idx]);
  return { idx, t: idx / 100, amp: yAmp, p, s, d: dd, refP: d.P >= 0 ? d.P / 100 : null, refS: d.S >= 0 ? d.S / 100 : null, channels: d.channels };
}
function waveTipHtml(pr) {
  const off = (r, t) => (r == null ? '—' : (t - r >= 0 ? '+' : '') + (t - r).toFixed(2) + ' s');
  const amp = pr.channels.map((c, i) => `${c} ${pr.amp[i].toFixed(2)}`).join(' · ');
  const pp = pr.p != null ? pr.p.toFixed(3) : '—', ss = pr.s != null ? pr.s.toFixed(3) : '—';
  return `<b>t ${pr.t.toFixed(2)} s · 采样 ${pr.idx}</b><br>${esc(amp)}<br>P ${pp} · S ${ss}${pr.d != null ? ' · D ' + pr.d.toFixed(3) : ''}<br>P 参考 ${pr.refP != null ? pr.refP.toFixed(2) + ' s（' + off(pr.refP, pr.t) + '）' : '—'}<br>S 参考 ${pr.refS != null ? pr.refS.toFixed(2) + ' s（' + off(pr.refS, pr.t) + '）' : '—'}`;
}

/* ---------------- 阈值页案例 → 定位窗口 ---------------- */
async function jumpToCase(rowIdx) {
  const want = Number(rowIdx);
  try {
    const idx = await ensureWinIndex(S.family);
    const e = idx.windows.find((w) => w.idx === want);
    if (!e) { toast('该窗不在当前模型的开发集索引中（行 ' + want + '）', 'err'); return; }
    S.tab = 'explore'; switchTab('explore');
    await openWin(e.i);
    S.sampleFilter._scrollToSel = true; renderSamplePanel();
    toast(`已定位到窗口 #${e.i + 1}（源行 ${want}）`, 'ok');
  } catch (err) { toast('定位失败：' + err.message, 'err'); }
}

/* ---------------- 导入权重 UI（上传 → 解析作业 → 切换） ---------------- */
async function uploadWeightFile(file) {
  if (!file) return;
  if (file.size > 64 * 1024 * 1024) { toast('文件超过 64MB 上限', 'err'); return; }
  const arch = (S.train.cfg && S.train.cfg.model) || S.family;
  showImportProgress('上传 ' + file.name + '（' + (file.size / 1024).toFixed(0) + ' KB）…', 5);
  try {
    const buf = await file.arrayBuffer();
    showImportProgress('已上传，识别格式…', 15);
    const r = await fetch('/api/models/import', { method: 'POST', headers: { 'X-Workbench-Request': 'v2', 'X-Filename': file.name, 'X-Arch': arch }, body: buf });
    const j = await r.json();
    S.importInfo = j; renderLeft();
    if (!j.ok) { toast('未识别：' + (j.message || j.error || ''), 'err'); showImportProgress(null); return; }
    toast(j.message, 'ok');
    if (!j.jobId) { showImportProgress(null); return; }
    // 轮询解析作业
    const t0 = Date.now();
    const tick = async () => {
      try {
        const job = await api('/api/jobs/' + j.jobId);
        const steps = job.steps || [];
        const p = job.state === 'done' ? 100 : job.state === 'failed' ? 100 : Math.min(92, 20 + steps.length * 12 + (Date.now() - t0) / 1000);
        showImportProgress(`sjg 解析（${job.state}）· ${steps.length ? steps[steps.length - 1].msg : ''}`, p, job.state === 'failed');
        if (job.state === 'done') {
          await refreshImports(j.importId);
          S.importInfo = Object.assign({}, j, { ok: true, message: '导入完成并已切换到导入模型：' + ((job.result || {}).params || '') + ' 参数' });
          renderLeft();
          showImportProgress(null);
          toast('导入完成并切换：' + file.name, 'ok');
          return;
        }
        if (job.state === 'failed') {
          S.importInfo = Object.assign({}, j, { ok: false, message: '解析失败：' + (job.error || '') });
          renderLeft(); toast('导入解析失败：' + (job.error || ''), 'err'); showImportProgress(null);
          return;
        }
        setTimeout(tick, 1200);
      } catch (e) { setTimeout(tick, 2000); }
    };
    tick();
  } catch (e) { toast('导入失败：' + e.message, 'err'); showImportProgress(null); }
}
function showImportProgress(text, pct, fail) {
  const box = $('#importProgress'); if (!box) return;
  if (text == null) { box.hidden = true; box.innerHTML = ''; return; }
  box.hidden = false;
  box.innerHTML = `<span>${esc(text)}</span><div class="bar" style="flex:1;min-width:80px"><i style="width:${Math.round(pct || 0)}%;${fail ? 'background:#B42323' : ''}"></i></div>`;
}

/* ---------------- 训练配置（正式/验收/微型） ---------------- */
function trainModelArch(modelId, weight) {
  const key = modelId;
  return S.arch[key] || S.arch[modelId] || null;
}
function renderTrainConfig(st) {
  const c = S.train.cfg; const A = trainModelArch(c.model, c.weight);
  const freezeBlocks = A ? A.blocks.filter((b) => !b.virtual && b.params > 0) : [];
  const isReal = c.mode === 'real';
  st.innerHTML = `
  <div class="panel">
    <div class="panel-head"><div class="panel-title">训练配置</div>
      <span class="tag ${isReal ? 'real' : 'hist'}" id="modeTag">${isReal ? (c.accept ? '任务类型：实机联调验收（≤2 步，隔离小样本）' : '任务类型：正式 sjg 训练') : '任务类型：本机微型联调（合成数据）'}</span>
      <span class="panel-sub" id="cfgSummary">${isReal ? '设备 sjg L20 · 数据 official_clean_days.npz（就地读取） · 输出 ' + (c.accept ? 'accept_runs/' : 'train_runs/') + '<run_id>' : '合成数据 · 隔离目录 V2/state/runs'}</span></div>
    <div class="panel-body">
      <div class="grid2">
        <div>
          <div class="sec-title">模型与数据</div>
          <div class="field-row">
            ${fieldHtml('model', '模型', 'select', c.model, [['eqtransformer', 'EQTransformer'], ['phasenet', 'PhaseNet']])}
            ${fieldHtml('weight', '起始权重', 'select', c.weight, [['original', '原版 original'], ['candidate', '候选 candidate（run1 / PN v1）']])}
            ${fieldHtml('dataset', '数据集', 'select', c.dataset, [['official_clean_days', 'official_clean_days.npz（训练 5348 / 开发 650）']])}
            ${fieldHtml('device', '设备', 'select', c.device, [['sjg-l20', 'sjg L20（GPU）'], ['cpu', '本机 CPU（微型）']])}
            ${fieldHtml('mode', '运行模式', 'select', c.mode, [['micro', '微型联调（本机隔离，合成数据）'], ['real', '真实训练（sjg）']])}
            ${isReal ? fieldHtml('gpu', 'GPU 编号', 'select', String(c.gpu), [['-1', '自动选择空闲卡'], ['0', 'GPU0'], ['1', 'GPU1'], ['2', 'GPU2'], ['3', 'GPU3'], ['4', 'GPU4'], ['5', 'GPU5']]) : fieldHtml('scenario', '微型场景', 'select', c.scenario, [['normal', '正常运行'], ['fail', '故障注入（step 12 失败）'], ['cancel', '等待取消']])}
          </div>
          <div class="sec-title">训练策略</div>
          <div class="field-row">
            ${fieldHtml('epochs', '轮数 epochs', 'number', c.epochs)}
            ${fieldHtml('batch', 'batch', 'number', c.batch)}
            ${fieldHtml('lr', '学习率 lr', 'number', c.lr)}
            ${fieldHtml('seed', '随机种子 seed', 'number', c.seed)}
            ${isReal ? fieldHtml('bn_policy', 'BN 策略', 'select', c.bn_policy, [['update', 'update（BN 运行统计随训练更新）'], ['freeze', 'freeze（冻结 BN running stats）']]) : fieldHtml('steps', '微型步数 steps', 'number', c.steps)}
            ${fieldHtml('threads', 'CPU 线程 threads', 'number', c.threads)}
            ${fieldHtml('pos_w', 'pos_w（正标签权重，EQT）', 'number', c.pos_w)}
            ${fieldHtml('det_w', 'det_w（检测项权重，EQT）', 'number', c.det_w)}
            ${fieldHtml('label', '标签', 'select', c.label, [['gaussian', 'gaussian (σ=10)'], ['triangle', 'triangle']])}
          </div>
          ${isReal ? `<label class="chk-line"><input type="checkbox" id="cfgAccept" ${c.accept ? 'checked' : ''}> <b>实机联调验收模式</b>：服务端硬限制 ≤2 个优化步、16 训练窗 / 32 验证窗，输出到 accept_runs/，仅用于验收，不作为科研结果</label>` : ''}
        </div>
        <div>
          <div class="sec-title">冻结 / 解冻（${esc(c.model)} 真实模块 · 只读列表来自 forward hook）</div>
          <div class="freeze-list" id="freezeList">
            ${freezeBlocks.map((b) => `<label class="${c.freeze.includes(b.id) ? 'on' : ''}" data-frz="${b.id}"><input type="checkbox" ${c.freeze.includes(b.id) ? 'checked' : ''}>${esc(b.label)} <span class="chip">${fmtInt(b.params)}</span></label>`).join('')}
          </div>
          <div class="hint" style="margin-top:6px">冻结写入执行器：requires_grad=False + 模块 eval（BN 统计不更新）；可训练参数 = 总数 − 冻结块参数。</div>
          <div class="sec-title">预检与提交</div>
          <div class="row-actions">
            <button class="btn primary" id="btnPreflight">只读预检</button>
            <button class="btn" id="btnSaveTpl">保存模板</button>
            <button class="btn" id="btnLoadTpl">恢复模板</button>
            <button class="btn" id="btnResetCfg">恢复默认值</button>
            <button class="btn" id="btnExportCfg">导出配置 JSON</button>
          </div>
          <div class="row-actions">
            <button class="btn" id="btnSubmitMicro">提交微型训练</button>
            <button class="btn primary" id="btnSubmitReal">提交${isReal && c.accept ? '实机验收训练' : '正式训练'}（sjg）</button>
          </div>
          <div class="hint" style="margin-top:4px">正式/验收提交会弹出配置摘要，需勾选确认；确认绑定本次预检摘要（digest），改字段后必须重新预检。</div>
          <div id="pfResult" style="margin-top:10px"></div>
        </div>
      </div>
    </div>
  </div>`;
  $$('#trainStack [data-cfg]').forEach((el) => el.addEventListener('change', () => {
    const k = el.dataset.cfg; let v = el.value;
    if (['epochs', 'batch', 'seed', 'threads', 'steps', 'gpu'].includes(k)) v = parseInt(v, 10);
    if (['lr', 'pos_w', 'det_w'].includes(k)) v = parseFloat(v) || 0;
    S.train.cfg[k] = v; S.train.preflight = null;
    if (k === 'mode') {
      if (v === 'real') { S.train.cfg.accept = true; S.train.cfg.device = 'sjg-l20'; } else { S.train.cfg.accept = false; S.train.cfg.device = 'cpu'; }
      renderTrain(); return;
    }
    if (k === 'accept') { /* handled below */ }
    renderPfClear();
  }));
  const acc = $('#cfgAccept');
  if (acc) acc.addEventListener('change', () => { S.train.cfg.accept = acc.checked; S.train.preflight = null; renderTrain(); });
  $$('#freezeList label').forEach((lab) => lab.querySelector('input').addEventListener('change', () => {
    const id = lab.dataset.frz; const f = new Set(S.train.cfg.freeze);
    if (lab.querySelector('input').checked) f.add(id); else f.delete(id);
    S.train.cfg.freeze = Array.from(f); lab.classList.toggle('on', lab.querySelector('input').checked); S.train.preflight = null; renderPfClear();
  }));
  $('#btnPreflight').addEventListener('click', doPreflight);
  $('#btnSaveTpl').addEventListener('click', () => { localStorage.setItem('wb.template.v3', JSON.stringify(S.train.cfg)); toast('模板已保存到浏览器本地', 'ok'); });
  $('#btnLoadTpl').addEventListener('click', () => { const t = localStorage.getItem('wb.template.v3'); if (!t) { toast('还没有保存的模板', 'err'); return; } S.train.cfg = Object.assign({}, TRAIN_DEFAULT, JSON.parse(t)); S.train.preflight = null; renderTrain(); toast('已载入模板', 'ok'); });
  $('#btnResetCfg').addEventListener('click', () => { S.train.cfg = Object.assign({}, TRAIN_DEFAULT); S.train.preflight = null; renderTrain(); });
  $('#btnExportCfg').addEventListener('click', () => download('train_config_' + S.train.cfg.model + '_v3.json', new Blob([JSON.stringify(S.train.cfg, null, 1)], { type: 'application/json' })));
  $('#btnSubmitMicro').addEventListener('click', () => submitRun('micro'));
  $('#btnSubmitReal').addEventListener('click', () => submitRun('real'));
  if (S.train.preflight) showPreflight(S.train.preflight);
}
function renderPfClear() { const b = $('#pfResult'); if (b) b.innerHTML = '<div class="hint">配置已修改 → 上一次预检失效，请重新“只读预检”。</div>'; }

function showPreflight(res) {
  const box = $('#pfResult'); if (!box) return;
  const r = res.remote || {};
  const gp = r.gpuPick;
  box.innerHTML = `<div class="verdict ${res.ok ? 'ok' : ''}"><span style="flex:none;font-weight:700">${res.ok ? '预检通过' : '预检未通过'}</span><span>${res.ok ? (res.mode === 'real' ? (res.config && res.config.accept ? '可提交实机验收联调（≤2 步）；确认弹窗将绑定本预检摘要。' : '可提交正式科研训练（需在弹窗明确确认）；确认绑定本预检摘要。') : '可提交微型训练。') : esc((res.errors || []).join('；'))}</span></div>
    <div class="info-grid" style="margin-top:8px">
      <div class="stat"><div class="k">可训练参数比例（冻结后）</div><div class="v">${res.trainable && res.trainable.ratio != null ? (res.trainable.ratio * 100).toFixed(2) + '%' : '—'}</div></div>
      <div class="stat"><div class="k">冻结模块 / 参数量</div><div class="v">${(res.config && res.config.freeze.length) || 0} 个 · ${res.trainable ? fmtInt(res.trainable.frozen) : '—'}</div></div>
      <div class="stat"><div class="k">预检摘要 digest</div><div class="v" style="font-size:11px">${esc((res.digest || '').slice(0, 16))}…</div></div>
      <div class="stat"><div class="k">${res.mode === 'real' ? '预选 GPU' : '微型模式'}</div><div class="v" style="font-size:11px">${res.mode === 'real' && gp ? 'GPU' + gp.index + ' ' + gp.name + ' · ' + gp.usedMB + 'MB' : '本机 CPU 合成数据'}</div></div>
    </div>
    ${r.data ? `<div class="hint" style="margin-top:6px">数据：sha ${(r.data.sha256 || '').slice(0, 12)}… · 形状 ${JSON.stringify(r.data.shape)} · 训练 ${r.data.trainCount} / 开发 ${r.data.devCount} · 分组泄漏 ${r.data.groupOverlap}（站点重叠 ${r.data.stationOverlap}）</div>` : ''}
    ${r.gpus ? `<div class="hint">GPU 列表：${r.gpus.map((g) => `#${g.index} ${g.usedMB}/${g.totalMB}MB util ${g.utilPct}%`).join(' · ')}</div>` : ''}
    ${res.warnings && res.warnings.length ? `<ul class="hint" style="margin:6px 0 0 16px;padding:0;color:var(--warn)">${res.warnings.map((c) => `<li>${esc(c)}</li>`).join('')}</ul>` : ''}
    <ul class="hint" style="margin:6px 0 0 16px;padding:0">${(res.checks || []).map((c) => `<li>${esc(c)}</li>`).join('')}</ul>
    <div class="sec-title">实际命令预览</div><div class="cmd">${esc(res.command || '')}</div>`;
}
async function doPreflight() {
  try {
    const cfg = Object.assign({}, S.train.cfg);
    delete cfg.preflightDigest; delete cfg.idemKey; delete cfg.confirm;
    toast(cfg.mode === 'real' ? '正在 sjg 上做只读预检…' : '预检中…');
    const res = await api('/api/train/preflight', { method: 'POST', body: cfg });
    S.train.preflight = res; showPreflight(res);
    if (res.ok) toast('预检通过', 'ok'); else toast('预检未通过：' + (res.errors[0] || ''), 'err');
    return res;
  } catch (e) { toast('预检失败：' + e.message, 'err'); return null; }
}

async function submitRun(kind) {
  if (kind === 'micro') {
    try {
      const cfg = Object.assign({}, S.train.cfg, { mode: 'micro', accept: false, confirm: '' });
      const res = await api('/api/train/submit', { method: 'POST', body: cfg });
      if (res.ok) {
        toast('已创建微型运行 ' + res.runId, 'ok');
        S.curRun = res.runId; S.runSeq = 0; S.runData = null; S.runState = 'running'; S.runLines = []; S._runLinesFor = null;
        sessionStorage.setItem('wb.run', res.runId);
        S.sub = 'monitor'; renderTrain(); startPolling();
      } else toast('提交未通过：' + ((res.errors && res.errors[0]) || '未知原因'), 'err');
    } catch (e) { toast('提交失败：' + e.message, 'err'); }
    return;
  }
  await requestRealConfirm();
}

async function requestRealConfirm() {
  const cfg = Object.assign({}, S.train.cfg, { mode: 'real' });
  if (!cfg.accept && cfg.confirm) cfg.confirm = '';
  delete cfg.preflightDigest; delete cfg.idemKey; delete cfg.confirm;
  S.train.cfg.mode = 'real';
  const pf = await doPreflight();
  if (!pf || !pf.ok) { if (pf) { S.train.preflight = pf; if (S.sub === 'config') showPreflight(pf); } return; }
  const c = pf.config || cfg;
  const rows = [
    ['任务类型', c.accept ? '实机联调验收（≤2 优化步，16 训练窗/32 验证窗，隔离目录 accept_runs/）' : '正式科研训练（整轮，train_runs/，由本人确认提交）'],
    ['模型 / 起始权重', (c.model === 'phasenet' ? 'PhaseNet' : 'EQTransformer') + ' · ' + (c.weight === 'candidate' ? '候选 candidate' : '原版 original')],
    ['数据集', c.dataset + '（训练 5348 / 开发 650，就地读取 sjg）'],
    ['轮次 / batch / lr / 种子', `${c.epochs} / ${c.batch} / ${c.lr} / ${c.seed}`],
    ['冻结模块', (c.freeze || []).length ? c.freeze.join(', ') : '无（全部可训练）'],
    ['BN 策略', c.bn_policy === 'freeze' ? 'freeze（冻结 BN running stats）' : 'update（BN 统计随训练更新）'],
    ['设备', c.gpu >= 0 ? ('GPU' + c.gpu + '（sjg L20）') : ('自动选空闲 GPU · 预选 ' + ((pf.remote && pf.remote.gpuPick) ? 'GPU' + pf.remote.gpuPick.index : '—'))],
    ['输出目录', 'sjg:' + REMOTE_LABEL().replace('sjg:', '') + '/' + (c.accept ? 'accept_runs' : 'train_runs') + '/<run_id>'],
    ['参数摘要', `${c.pos_w} pos_w / ${c.det_w} det_w / ${c.label} 标签 / 可训练 ${pf.trainable && pf.trainable.ratio != null ? (pf.trainable.ratio * 100).toFixed(2) + '%' : '—'}`],
    ['预检摘要 digest', (pf.digest || '').slice(0, 24) + '…'],
  ];
  const modal = $('#confirmModal');
  modal.hidden = false;
  $('#confirmBody').innerHTML = `<div class="hint" style="margin-bottom:6px">请核对以下字段；修改任何配置字段后摘要失效，必须重新预检。</div>
    <table class="tbl"><tbody>${rows.map(([k, v]) => `<tr><td style="color:var(--muted);white-space:nowrap">${esc(k)}</td><td>${esc(String(v))}</td></tr>`).join('')}</tbody></table>
    <div class="sec-title">命令</div><div class="cmd" style="max-height:120px">${esc(pf.command || '')}</div>
    <label class="chk-line" style="margin-top:10px"><input type="checkbox" id="confirmChk"> 我已核对以上配置，确认提交（服务端将校验 confirm、预检摘要与幂等键）</label>
    <div class="row-actions"><button class="btn primary" id="confirmGo" disabled>确认提交</button><button class="btn" id="confirmCancel">取消</button></div>`;
  const go = $('#confirmGo');
  $('#confirmChk').addEventListener('change', (e) => { go.disabled = !e.target.checked; });
  $('#confirmCancel').addEventListener('click', () => { modal.hidden = true; });
  go.addEventListener('click', async () => {
    if (!($('#confirmChk') || {}).checked) return;
    go.disabled = true; go.textContent = '提交中…';
    const idemKey = 'wb-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10);
    const body = Object.assign({}, S.train.cfg, { mode: 'real', confirm: 'SUBMIT-REAL', preflightDigest: pf.digest, idemKey });
    try {
      const res = await api('/api/train/submit', { method: 'POST', body });
      if (res.ok) {
        modal.hidden = true;
        toast((res.reused ? '幂等命中，复用运行 ' : '已提交运行 ') + res.runId, 'ok');
        S.curRun = res.runId; S.runSeq = 0; S.runData = null; S.runState = 'running'; S.runLines = []; S._runLinesFor = null;
        sessionStorage.setItem('wb.run', res.runId);
        S.sub = 'monitor'; renderTrain(); startPolling();
      } else {
        toast('提交被拒绝：' + (res.code || '') + ' ' + ((res.errors && res.errors[0]) || ''), 'err');
        go.disabled = false; go.textContent = '确认提交';
        if (res.code === 'PREFLIGHT_MISMATCH' || res.code === 'PREFLIGHT_FAILED') { modal.hidden = true; await doPreflight(); }
      }
    } catch (e) { toast('提交失败：' + e.message, 'err'); go.disabled = false; go.textContent = '确认提交'; }
  });
}
function REMOTE_LABEL() { return 'sjg:transfer_bench_20261230'; }

/* ---------------- 监控（微型 + 真实） ---------------- */
function renderTrainMonitor(st) {
  if (!S.curRun) {
    st.innerHTML = `<div class="panel"><div class="panel-head"><div class="panel-title">实时监控</div></div><div class="panel-body"><div class="empty">还没有运行中的任务。在“配置”提交微型训练或真实/验收训练，或在“历史”查看既有运行。</div></div></div>`;
    setTrainMeta(''); return;
  }
  st.innerHTML = `
    <div class="panel">
      <div class="panel-head"><div class="panel-title">实时监控</div><span class="run-state st-${S.runState || 'queued'}" id="runStateBadge">${esc(S.runState || 'queued')}</span>
        <span class="panel-sub mono">${esc(S.curRun)}</span>
        <span class="panel-sub" id="runUpdated"></span>
        <div class="spacer"></div>
        <button class="btn small" id="btnRunLog">下载日志</button>
        <button class="btn small" id="btnRunWeights">查看权重</button>
        <button class="btn small" id="btnRunReconnect">重连</button>
        <button class="btn small" id="btnRunCancel">取消</button>
      </div>
      <div class="panel-body">
        <div class="progress" id="runProgress"><i style="width:0%"></i></div>
        <div id="runError" class="hint" style="color:var(--bad);margin-top:6px"></div>
        <div id="runInfo" class="hint" style="margin-top:4px"></div>
        <div class="info-grid" style="margin-top:10px" id="runStats"></div>
        <div class="grid2" style="margin-top:10px">
          <div class="chart-box"><div class="hint" id="runLossTitle">训练损失（逐 step 实测）</div><div id="runLossChart"></div></div>
          <div class="chart-box"><div class="hint" id="runValTitle">验证指标</div><div id="runValChart"></div></div>
        </div>
        <div class="sec-title">运行日志（增量更新）</div>
        <div class="log" id="runLog"></div>
      </div>
    </div>`;
  $('#btnRunCancel').addEventListener('click', cancelRun);
  $('#btnRunReconnect').addEventListener('click', () => { pollRunOnce(true); });
  $('#btnRunLog').addEventListener('click', () => window.open('/api/runs/' + encodeURIComponent(S.curRun) + '/log', '_blank'));
  $('#btnRunWeights').addEventListener('click', () => showWeights());
  paintMonitor();
}
async function showWeights() {
  try {
    const r = await api('/api/runs/' + S.curRun + '/weights');
    const files = (r.files || []).map((f) => `${f.file}（${f.bytes != null ? (f.bytes / 1024).toFixed(0) + ' KB' : '?'}，${f.mtime || ''}）`).join('；');
    const box = $('#runValChart');
    if (box) box.insertAdjacentHTML('beforeend', `<div class="hint" style="margin-top:6px">权重产物（${esc(r.remoteDir || '')}）：${files ? esc(files) : '暂无 .pt 文件'}</div>`);
    toast(files ? '权重产物已列出' : '远端尚无 .pt 文件', files ? 'ok' : 'err');
  } catch (e) { toast('查看权重失败：' + e.message, 'err'); }
}
function paintMonitor() {
  if (S.sub !== 'monitor' || !S.curRun) return;
  const d = S.runData; if (!d) return;
  const job = d.job || {}; const m = d.metrics || {};
  const isReal = job.mode === 'real';
  const stt = m.state || job.state || S.runState || 'queued';
  const badge = $('#runStateBadge'); if (!badge) return;
  badge.className = 'run-state st-' + stt; badge.textContent = stt;
  $('#runUpdated').textContent = '更新 ' + (m.updatedAt || job.remote && job.remote.launchedAt || '—') + ' · 轮询 ' + nowStr();
  const total = m.totalSteps || job.totalSteps || (isReal ? null : (job.config && job.config.steps) || 1);
  const step = m.step || 0;
  $('#runProgress').firstElementChild.style.width = (total ? Math.round(100 * Math.min(1, step / total)) : (stt === 'running' ? 12 : 0)) + '%';
  $('#runError').textContent = stt === 'failed' ? ('失败：' + (m.error || job.error || '未知错误')) : '';
  const cfg = job.config || {};
  $('#runInfo').textContent = isReal
    ? `真实训练 · ${cfg.model === 'phasenet' ? 'PhaseNet' : 'EQTransformer'} · ${cfg.weight === 'candidate' ? '候选' : '原版'}起始 · ${cfg.accept ? '验收联调（≤2 步）' : '正式科研'} · 输出 ${((job.remote || {}).out || '')} · 入口 sha ${(job.entry || '').slice(0, 12)}`
    : `本机微型联调 · 合成数据 · 输出 V2/state/runs/${S.curRun}`;
  let last = {}; try { last = JSON.parse((S.runLines || [])[S.runLines.length - 1] || '{}'); } catch (e) { }
  const gradShow = m.gradNorm != null ? m.gradNorm : last.gradNorm;
  const tputShow = m.throughput != null ? m.throughput : last.throughput;
  const gpu = m.gpu || (last.gpuIndex != null ? { index: last.gpuIndex, usedMB: last.vramMB, utilPct: last.utilPct } : null);
  const val = m.val || null;
  const pd = m.paramDiff || null;
  if (isReal) {
    $('#runStats').innerHTML = `
      <div class="stat"><div class="k">epoch / step / total</div><div class="v">${m.epoch || last.epoch || 0} · ${step} / ${total != null ? total : '—'}</div></div>
      <div class="stat"><div class="k">训练损失</div><div class="v">${fmtNum(m.loss != null ? m.loss : last.loss, 5)}</div></div>
      <div class="stat"><div class="k">学习率</div><div class="v">${m.lr != null ? Number(m.lr).toExponential(2) : (cfg.lr != null ? Number(cfg.lr).toExponential(2) : '—')}</div></div>
      <div class="stat"><div class="k">梯度范数（clip 前）</div><div class="v">${fmtNum(gradShow, 4)}</div></div>
      <div class="stat"><div class="k">GPU</div><div class="v" style="font-size:11.5px">${gpu ? ('GPU' + gpu.index + ' · ' + (gpu.name || 'L20') + ' · util ' + (gpu.utilPct != null ? gpu.utilPct + '%' : '—') + ' · ' + gpu.usedMB + ' MB') : '—'}</div></div>
      <div class="stat"><div class="k">吞吐（样本/秒）</div><div class="v">${fmtNum(tputShow, 2)}</div></div>
      <div class="stat"><div class="k">已耗时 / 预计剩余（s）</div><div class="v">${fmtNum(m.elapsed != null ? m.elapsed : last.elapsed, 1)} / ${fmtNum(m.eta != null ? m.eta : last.eta, 1)}</div></div>
      <div class="stat"><div class="k">验证（thr ${val ? val.thr : 0.3} / tol ${val ? val.tol : 50}）</div><div class="v" style="font-size:11.5px">${val ? `P ${val.P[0]}/${val.P[1]} · S ${val.S[0]}/${val.S[1]} · 背景 ${val.bg[0]}/${val.bg[1]}（${val.nVal} 窗${cfg.accept ? '，验收子集' : ''}）` : '暂无（完成时一次性验证）'}</div></div>`;
    $('#runLossTitle').textContent = '训练损失（逐 step 实测）';
    $('#runValTitle').textContent = '参数与冻结校验（结束）';
    const p = last;
    const dd = $('#runValChart');
    if (pd) {
      dd.innerHTML = `<table class="tbl"><tbody>
        <tr><td>可训练张量变化</td><td class="num">${pd.trainableChanged} / ${pd.trainableTotal}</td></tr>
        <tr><td>冻结张量变化</td><td class="num">${pd.frozenChanged} ${pd.frozenChanged === 0 ? '✓' : '✗'}</td></tr>
        <tr><td>BN running 统计变化</td><td class="num">${pd.bnChanged}</td></tr>
        <tr><td>最大参数变化</td><td class="num">${pd.maxAbs}</td></tr>
        <tr><td>冻结层哈希未变</td><td class="num">${m.frozenUnchanged ? '✓' : '✗'}</td></tr>
        <tr><td>验证损失</td><td class="num">${val ? fmtNum(val.loss, 6) : '—'}</td></tr>
        <tr><td>P / S 平均误差（命中集）</td><td class="num">${val ? fmtNum(val.meanErrP, 2) + ' / ' + fmtNum(val.meanErrS, 2) : '—'}</td></tr>
      </tbody></table>`;
    } else dd.innerHTML = '<div class="hint">暂无（训练完成后写入）</div>';
  } else {
    $('#runStats').innerHTML = `
      <div class="stat"><div class="k">step / 总步数</div><div class="v">${step} / ${total || '—'}</div></div>
      <div class="stat"><div class="k">训练损失</div><div class="v">${fmtNum(m.loss, 5)}</div></div>
      <div class="stat"><div class="k">学习率</div><div class="v">${m.lr != null ? Number(m.lr).toExponential(2) : '—'}</div></div>
      <div class="stat"><div class="k">梯度范数</div><div class="v">${fmtNum(gradShow, 4)}</div></div>
      <div class="stat"><div class="k">吞吐（窗/秒）</div><div class="v">${fmtNum(tputShow, 1)}</div></div>
      <div class="stat"><div class="k">已耗时 / 预计剩余（s）</div><div class="v">${fmtNum(m.elapsed, 1)} / ${fmtNum(m.eta, 1)}</div></div>
      <div class="stat"><div class="k">验证 P / S 命中（合成）</div><div class="v">${val && val.P ? val.P[0] + '/' + val.P[1] + ' · ' + val.S[0] + '/' + val.S[1] : '—'}</div></div>
      <div class="stat"><div class="k">验证背景超阈（合成）</div><div class="v">${val && val.bg ? val.bg[0] + '/' + val.bg[1] : '—'}</div></div>`;
    $('#runLossTitle').textContent = '训练损失（逐 step 实测）';
    $('#runValTitle').textContent = '验证指标（每 5 步，合成数据）';
    const lines = (S.runLines || []).slice(-200);
    const valPoints = lines.map((l) => { try { return JSON.parse(l); } catch (e) { return null; } }).filter((j) => j && j.val);
    if (valPoints.length) {
      const p = valPoints.map((j) => j.val.P ? j.val.P[0] / Math.max(1, j.val.P[1]) : 0);
      const s = valPoints.map((j) => j.val.S ? j.val.S[0] / Math.max(1, j.val.S[1]) : 0);
      const bg = valPoints.map((j) => j.val.bg ? j.val.bg[0] / Math.max(1, j.val.bg[1]) : 0);
      $('#runValChart').innerHTML = smallLineChart([{ name: 'P', color: '#007C91', data: p }, { name: 'S', color: '#BF5700', data: s }, { name: '背景超阈', color: '#7552B8', data: bg }], { w: 420, h: 130, max: 1 });
    } else $('#runValChart').innerHTML = '<div class="hint">暂无验证点（每 5 步一次）</div>';
  }
  const lines = (S.runLines || []).slice(-200);
  const lossSeries = lines.map((l) => { try { const j = JSON.parse(l); return j.loss; } catch (e) { return null; } }).filter((v) => v != null);
  if (lossSeries.length >= 2) $('#runLossChart').innerHTML = smallLineChart([{ name: 'loss', color: '#2455C3', data: lossSeries }], { w: 420, h: 130 });
  else if (lossSeries.length === 1) $('#runLossChart').innerHTML = `<div class="hint">已记录 1 个点（单点不发散走势）：loss ${fmtNum(lossSeries[0], 4)}</div>`;
  else $('#runLossChart').innerHTML = '<div class="hint">暂无数据（准备/排队中）</div>';
  const lg = $('#runLog'); if (lg) {
    const pretty = lines.map((l) => { try { const j = JSON.parse(l); return formatRunLine(j, isReal); } catch (e) { return l; } });
    lg.textContent = pretty.join('\n') || '（暂无日志）'; lg.scrollTop = lg.scrollHeight;
  }
}
function formatRunLine(j, isReal) {
  if (j.msg) return `${j.t || ''}  ${j.msg}` + (j.baseline ? `  baseline loss=${j.baseline.loss} P ${j.baseline.P[0]}/${j.baseline.P[1]} S ${j.baseline.S[0]}/${j.baseline.S[1]}` : '');
  if (!isReal) return JSON.stringify(j);
  return `${j.t || ''}  step ${j.step}/${j.totalSteps || '?'}  loss ${j.loss}  grad ${j.gradNorm}  gpu#${j.gpuIndex != null ? j.gpuIndex : '-'} ${j.vramMB != null ? j.vramMB + 'MB' : ''} ${j.utilPct != null ? 'util ' + j.utilPct + '%' : ''}  ${j.throughput} 样/s${j.val ? '  val P ' + j.val.P[0] + '/' + j.val.P[1] : ''}`;
}

/* ---------------- 环境页（含 GPU 遥测） ---------------- */
function renderEnv() {
  const e = S.env; const stack = $('#envStack');
  if (!e || !e.local) { stack.innerHTML = `<div class="panel"><div class="panel-head"><div class="panel-title">环境管理</div></div><div class="panel-body"><div class="empty">尚无环境快照。点击“一键检查”。</div><div class="row-actions"><button class="btn primary" id="envCheck">一键检查</button></div></div></div>`; $('#envCheck').addEventListener('click', () => triggerJob('envcheck', '环境检查')); return; }
  const L = e.local, J = e.sjg || {};
  const pkgs = Object.entries(L.packages || {}).map(([k, v]) => `${k} ${v == null ? '缺失' : v}`).join(' · ');
  const gpus = S.gpuInfo || [];
  stack.innerHTML = `
  <div class="panel"><div class="panel-head"><div class="panel-title">环境与模型管理</div><span class="tag real">环境快照 ${esc(e.checkedAt || '')}</span><span class="panel-sub">只读探测；不输出凭据/令牌/环境变量</span>
    <div class="spacer"></div><button class="btn small" id="envCheck">一键检查</button><button class="btn small" id="envInstall">依赖安装测试</button><button class="btn small" id="envFetch">获取官方权重</button><button class="btn small" id="envGpu">刷新 GPU</button><button class="btn small" id="envExport">导出环境清单</button></div>
    <div class="panel-body"><div class="grid3">
      ${envCard('本机工作台', [['Python', esc(L.python)], ['解释器', esc((L.executable || '').replace(/.*[\\/]/, '…'))], ['平台', esc((L.platform || '').slice(0, 40))], ['依赖', esc(pkgs)], ['磁盘', `${L.disk ? L.disk.freeGB + ' GB 可用 / ' + L.disk.totalGB + ' GB' : '—'}`], ['检测时间', esc(e.checkedAt || '')]])}
      ${envCard('sjg 计算环境', [['主机', esc(J.host || 'sjg-node01')], ['Python', esc(J.python || '—')], ['torch / CUDA', `${esc(J.torch || '—')} / ${J.cuda ? '可用 ' + esc(J.cudaVersion || '') : '不可用'}`], ['GPU', esc(J.device || '—')], ['seisbench', esc(J.seisbench || '—')], ['env 目录', esc(J.envdir || '—')], ['状态', J.error ? ('<span style="color:var(--bad)">' + esc(J.error) + '</span>') : '连接正常']])}
      ${envCard('模型缓存（sjg）', (J.cacheFiles || []).slice(0, 8).map((f) => [esc(f.path.split('/').slice(-2).join('/')), esc(fmtInt(f.bytes)) + ' B']).concat([['说明', '官方缓存 v3 · 只读；摘要见模型探索']]).slice(0, 8))}
    </div></div></div>
  <div class="panel"><div class="panel-head"><div class="panel-title">sjg GPU 遥测</div><span class="panel-sub">nvidia-smi · 每 5 s 缓存 · 预检与真实运行自动选择空闲卡</span><div class="spacer"></div><button class="btn small" id="envGpu2">刷新</button></div>
    <div class="panel-body"><table class="tbl"><thead><tr><th>GPU</th><th>型号</th><th class="num">显存已用 / 总</th><th class="num">利用率</th><th>状态</th></tr></thead><tbody>
      ${gpus.length ? gpus.map((g) => `<tr><td class="mono">#${g.index}</td><td>${esc(g.name)}</td><td class="num">${g.usedMB} / ${g.totalMB} MB</td><td class="num">${g.utilPct}%</td><td>${g.usedMB < 4000 && g.utilPct < 20 ? '<span class="tag pass">空闲</span>' : '<span class="tag sim">占用中</span>'}</td></tr>`).join('') : '<tr><td colspan="5" class="hint">正在读取 GPU 遥测…（点击刷新）</td></tr>'}
    </tbody></table></div></div>
  <div class="grid2">
    <div class="panel"><div class="panel-head"><div class="panel-title">最近一次作业结果</div></div><div class="panel-body" id="envJobResult">${S.lastEnvJob ? `<div class="tag ${S.lastEnvJob.state === 'done' ? 'pass' : 'fail'}">${esc(S.lastEnvJob.type)} · ${esc(S.lastEnvJob.state)}</div><pre class="job-log" style="margin-top:6px">${esc((S.lastEnvJob.steps || []).map((x) => x.t + '  ' + x.msg).join('\n'))}</pre>${S.lastEnvJob.result ? `<div class="cmd" style="margin-top:6px">${esc(JSON.stringify(S.lastEnvJob.result, null, 1).slice(0, 1600))}</div>` : ''}` : '<div class="hint">点击上方按钮执行：环境检查 / 依赖安装测试（隔离 venv）/ 官方权重获取（隔离空缓存）。</div>'}</div></div>
    <div class="panel"><div class="panel-head"><div class="panel-title">说明</div></div><div class="panel-body">
      <ul class="hint" style="margin:0;padding-left:16px;line-height:1.9">
        <li>本机工作台只用标准库；模型加载、训练与逐窗推理在 sjg 既有 <span class="mono">/public/songyc/envs/eqt</span> 环境执行。</li>
        <li>真实训练入口：<span class="mono">remote_train.py</span>（固定模板 + 结构化参数白名单）；运行目录 <span class="mono">train_runs/&lt;run_id&gt;</span>、<span class="mono">accept_runs/&lt;run_id&gt;</span>。</li>
        <li>官方权重下载：先写 .part → sha256 校验 → 原子替换；网络不可达时记录真实错误并回退 sjg 可信缓存。</li>
        <li>GPU 遥测只读 nvidia-smi；不展示凭据与环境变量。</li>
      </ul></div></div>
  </div>`;
  const bindEnv = (id, fn) => { const n = $(id); if (n) n.addEventListener('click', fn); };
  bindEnv('#envCheck', () => triggerJob('envcheck', '环境检查'));
  bindEnv('#envInstall', () => triggerJob('installtest', '依赖安装测试'));
  bindEnv('#envFetch', () => triggerJob('fetchweight', '官方权重获取'));
  bindEnv('#envGpu', refreshGpu); bindEnv('#envGpu2', refreshGpu);
  bindEnv('#envExport', () => download('env_manifest.json', new Blob([JSON.stringify(S.env, null, 1)], { type: 'application/json' })));
}
async function refreshGpu() {
  try { const r = await api('/api/gpu'); S.gpuInfo = r.gpus || []; S.gpuAt = Date.now(); if (S.tab === 'env') renderEnv(); } catch (e) { /* keep */ }
}

/* ---------------- 启动补丁 ---------------- */
async function initV3() {
  S.train.cfg = Object.assign({ accept: false, gpu: -1, bn_policy: 'update' }, S.train.cfg || {});
  if (S.train.cfg.mode === 'real' && S.train.cfg.device !== 'sjg-l20') S.train.cfg.device = 'sjg-l20';
  try { const r = await api('/api/imports'); S.imports = r.imports || []; } catch (e) { S.imports = []; }
  await ensureWinIndex('eqtransformer').catch(() => null);
  renderTop();
  const i0 = firstWindowFor('eqtransformer');
  await openWin(i0);
  refreshGpu();
}
async function bootV3() {
  await initV3();
  const el = document.querySelector('#loading'); if (el) el.style.display = 'none';
}

/* 键盘：←/→ 切窗（非输入态） */
window.addEventListener('keydown', (e) => {
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
  if (S.tab !== 'explore') return;
  if (e.key === 'ArrowLeft') { stepWindow(-1); }
  else if (e.key === 'ArrowRight') { stepWindow(1); }
});
