'use strict';
/* 地震属性分析页（11 方法 · 多帧 · 参考帧锁定 · 参数扫描 · 对比/差值 · 导出）
   依赖 app.js 的全局工具（$、$$、$el、esc、fmtNum、toast、api、download、S 等）；本文件加载后由 switchTab('attr') 调用 attrOnTab()。 */

const A = {
  meta: null, methods: [], mid: 'autocorr', source: 'real', row: 93, channel: 'Z',
  params: {}, start: 0, end: 200, frameIdx: 0, frames: [], grid: null,
  res: null, refLock: null, compare: 'overlay', playing: false, timer: null, speed: 2, loop: false,
  loading: false, error: null, token: 0, ctrl: null, calcMs: 0,
  scan: null, scanParam: '', scanVals: '', scanMetric: 'snr_db',
  windows: null, rowMap: {}, idx: null, winList: [],
  waveZoom: null, hover: null, dragBox: null, selTau: null, frameSel: null,
  search: { q: '', channel: '', phase: '', kind: '', max_db: '', verdict: '', res: null },
  init: false, lastWave: null, panelGeom: [], reqCount: 0, cacheHits: 0, cacheMiss: 0, log: [],
  cmpCh: [], cmpRes: null, hidSeries: new Set(), axisFix: false, _axis: null, customGrid: null,
  dragBand: null, dragBandMoved: false, snrBandGeom: null, chartHover: null, legendHits: [], lineGeoms: [],
  scanPlaying: false, scanTimer: null, _restore: null,
};
const AC = { blue: '#2455C3', p: '#007C91', s: '#BF5700', d: '#7552B8', muted: '#8A9AAF', ref: '#3D4A5C', grid: '#E7EDF4', ink: '#17283B', ink2: '#50647A', faint: '#8A9AAF', line: '#DCE5ED' };
const SCAN_METRIC = { autocorr: 'half_lag_s', spectrum: 'dominant_hz', amplitude: 'rms', complex: 'valid_ratio', snr: 'snr_db', resolution: 'fwhm_s', ar: 'val_resid_rms', attenuation: 'q_raw', coherence: 'coh_mean', avo: 'gradient', transform: 'df_hz' };
const SCAN_METRIC_LABEL = { half_lag_s: '半高延迟 (s)', dominant_hz: '主频 (Hz)', rms: 'RMS', valid_ratio: '有效比例', snr_db: 'SNR (dB)', fwhm_s: 'FWHM (s)', val_resid_rms: '验证残差 RMS', q_raw: 'Q', coh_mean: '平均相干', gradient: '梯度 B', df_hz: 'Δf (Hz)' };
const KIND_SHORT = { event: '事件窗', background: '背景窗', unknown: '未知' };
const CHCOL = { Z: '#2455C3', N: '#0E7A5F', E: '#B4671A' };

function acolor(t) { return AC[t] || t || AC.blue; }
function methodMeta(id) { return (A.methods || []).find((m) => m.id === id) || null; }

/* ---------------- 初始化 ---------------- */
async function attrInit() {
  if (A.init) return;
  attachAttrEvents();
  const meta = await api('/api/attr/meta');
  A.meta = meta; A.methods = meta.methods || [];
  try { const r = await api('/api/attr/windows'); A.windows = r.windows || []; A.winList = A.windows; A.idx = r.index; A.rowMap = Object.fromEntries(A.windows.map((w) => [w.row, w])); } catch (e) { A.windows = []; }
  const st0 = attrParseHash();
  const def = A.rowMap[93] || A.windows.find((w) => w.P >= 0 && w.S >= 0) || A.windows[0] || { row: 93 };
  A.mid = 'autocorr';
  if (st0) {
    A.source = st0.s === 's' ? 'synthetic' : 'real';
    A.row = (st0.row && A.rowMap[st0.row]) ? Number(st0.row) : def.row;
    if (st0.row && !A.rowMap[st0.row]) toast('深链样本 row ' + st0.row + ' 不在当前数据版本（650 开发窗索引），已回退到 row ' + def.row, 'err');
    A.channel = ['Z', 'N', 'E'].includes(st0.ch) ? st0.ch : 'Z';
    if (st0.m && methodMeta(st0.m)) A.mid = st0.m;
    A.params = attrSanitizeParams(A.mid, st0.p || {});
    A.compare = ['overlay', 'diff', 'side'].includes(st0.cmp) ? st0.cmp : 'overlay';
    A.cmpCh = Array.isArray(st0.cmpch) ? st0.cmpch.filter((c) => ['Z', 'N', 'E'].includes(c)) : [];
    A.axisFix = !!st0.ax;
    A._restore = st0;
  } else {
    A.source = 'real'; A.row = def.row; A.channel = 'Z';
    A.params = attrSanitizeParams('autocorr', {});
  }
  A.grid = null; A.frames = [];
  await attrRecomputeFrames();
  let k = 0;
  if (st0 && st0.f != null) k = Math.max(0, Math.min(A.frames.length - 1, Number(st0.f) || 0));
  else k = A.source === 'real' ? attrPickFrame(A.mid) : 0;
  if (k < 0) k = 0;
  A.frameIdx = k; const f = A.frames[k] || [0, A.grid.length]; A.start = f[0]; A.end = f[1];
  A.init = true;
  await attrCompute('init');
  if (st0 && st0.lock && Array.isArray(st0.lock.frame)) {
    A.refLock = { frame: st0.lock.frame.slice(), frameIdx: Number(st0.lock.f) || 0, res: null, snapshotKey: null, snapshot: null };
    await attrCompute('restore-ref');
  }
  drawAllAttr();
}
function attrOnTab() {
  if (!A.init) { attrInit().catch((e) => { toast('属性页初始化失败：' + e.message, 'err'); }); }
  else { drawAllAttr(); }
}

/* ---------------- 帧栅格（与后端 frame_ranges 一致：左闭右开，尾帧可短） ---------------- */
function attrRanges(start, end, width, step) {
  const out = []; let left = start;
  while (left < end) { const right = Math.min(left + width, end); out.push([left, right]); if (right === end) break; left += step; }
  return out;
}
function attrApplyMethodFrames(mid) {
  const m = methodMeta(mid); const L = A.source === 'real' ? 6000 : 600;
  let grid;
  if (A.res && A.res.frames && A.res.frames.mode) grid = A.res.frames;
  else if (m.frames === 'single') grid = { mode: 'single', width: L, step: L, total: 1, length: L };
  else if (mid === 'coherence') grid = { mode: 'time', width: Math.round(Number(A.params.width) || 21), step: 5, total: 0, length: 600 };
  else grid = { mode: 'time', width: Math.round(m.frame.width * 100), step: Math.round(m.frame.step * 100), total: 0, length: L };
  A.grid = grid;
  A.frames = grid.mode === 'single' ? [[0, grid.length]] : attrRanges(0, grid.length, grid.width, grid.step);
  A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, A.frameIdx));
}
function attrSetFrame(k, opts) {
  opts = opts || {};
  if (!A.frames.length) return;
  k = Math.max(0, Math.min(A.frames.length - 1, k));
  A.frameIdx = k;
  const f = A.frames[k]; A.start = f[0]; A.end = f[1];
  if (opts.noCompute) return;
  return attrCompute('frame');
}
function attrFrameContaining(sample) {
  for (let i = 0; i < A.frames.length; i++) { const f = A.frames[i]; if (sample >= f[0] && sample < f[1]) return i; }
  return 0;
}

/* ---------------- 计算（防乱序：token + AbortController；旧结果不覆盖新图） ---------------- */
async function attrCompute(reason) {
  const token = ++A.token;
  if (A.ctrl) { try { A.ctrl.abort(); } catch (e) { } }
  A.ctrl = new AbortController();
  A.loading = true; A.error = null; drawAttrStatus();
  A.params = attrSanitizeParams(A.mid, A.params);
  const payload = { source: A.source, method: A.mid, channel: A.channel, start: A.start, end: A.end, params: Object.assign({}, A.params) };
  if (A.source === 'real') payload.row = A.row;
  if (A.mid === 'transform') payload.sub = A.params.sub;
  const t0 = performance.now();
  try {
    const r = await fetch('/api/attr/compute', { method: 'POST', signal: A.ctrl.signal, headers: { 'X-Workbench-Request': 'v2', 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    const res = await r.json();
    if (token !== A.token) return;   // 过期响应丢弃
    A.calcMs = Math.round(performance.now() - t0);
    A.reqCount++;
    if (res.cache === 'hit') A.cacheHits++; else A.cacheMiss++;
    A.res = res; A.loading = false;
    if (res.frames && res.frames.mode) {
      const g = res.frames; let reframe = false;
      if (g.mode === 'single') {
        if (!A.grid || A.grid.mode !== 'single' || A.grid.length !== g.length) {
          A.grid = g; A.frames = [[0, g.length]]; A.frameIdx = 0; A.start = 0; A.end = g.length;
          if (res.frame.start !== 0 || res.frame.end !== g.length) reframe = true;
        }
      } else {
        const custom = !!A.customGrid && A.mid !== 'coherence';
        const changed = !A.grid || A.grid.mode !== 'time' || A.grid.length !== g.length || (!custom && (A.grid.width !== g.width || A.grid.step !== g.step));
        if (changed) {
          A.grid = g; A.frames = attrRanges(0, g.length, g.width, g.step);
          A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, A.frameIdx));
          const f = A.frames[A.frameIdx] || [0, g.length]; A.start = f[0]; A.end = f[1];
        }
      }
      if (reframe) { await attrCompute('reframe'); return; }
    }
    A.log.push({ t: new Date().toLocaleTimeString('zh-CN', { hour12: false }), reason: reason || '', mid: A.mid, frame: A.frameIdx, status: res.status, cache: res.cache, ms: A.calcMs });
    if (A.log.length > 40) A.log.shift();
    await attrEnsureRef(token);
    if (token !== A.token) return;
    await attrComputeCmp(token);
    if (token !== A.token) return;
    drawAllAttr();
  } catch (e) {
    if (e && e.name === 'AbortError') return;
    if (token !== A.token) return;
    A.loading = false; A.error = String(e.message || e); drawAttrStatus();
  }
}

/* -------- 通道对比（同方法/同窗/同参数，绝对时间对齐） -------- */
async function attrComputeCmp(token) {
  const chans = (A.cmpCh || []).filter((c) => c !== A.channel);
  if (!chans.length) { A.cmpRes = null; return; }
  const out = {};
  await Promise.all(chans.map(async (ch) => {
    const payload = { source: A.source, method: A.mid, channel: ch, start: A.start, end: A.end, params: Object.assign({}, A.params) };
    if (A.source === 'real') payload.row = A.row;
    if (A.mid === 'transform') payload.sub = A.params.sub;
    try {
      const r = await fetch('/api/attr/compute', { method: 'POST', headers: { 'X-Workbench-Request': 'v2', 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
      out[ch] = await r.json();
    } catch (e) { out[ch] = { ok: false, status: 'failed', error: String(e.message || e), panels: [], metrics: {} }; }
  }));
  if (token !== A.token) return;
  A.cmpRes = out;
}

/* -------- URL 状态（可分享/可恢复：来源/行/通道/方法/帧/参数/参考帧/对比/通道对比/固定坐标） -------- */
function attrSanitizeParams(mid, raw) {
  const m = methodMeta(mid); const out = {};
  if (!m) return out;
  raw = (raw && typeof raw === 'object') ? raw : {};
  m.params.forEach((p) => {
    let v = (p.key in raw) ? raw[p.key] : p.default;
    if (p.type === 'number') {
      v = Number(v); if (!isFinite(v)) v = p.default;
      v = Math.min(p.max, Math.max(p.min, v));
      if (['seg_len', 'fft_len', 'win', 'step', 'order', 'width', 'il', 'xl', 't0', 'dyn', 'exclude'].includes(p.key)) v = Math.round(v);
    } else if (p.type === 'enum') {
      if (!p.options.some((o) => o[0] === v)) v = p.default;
    } else v = !!v;
    out[p.key] = v;
  });
  if (mid === 'coherence' && Math.round(out.width) % 2 === 0) out.width = Math.round(out.width) + 1;
  return out;
}
function attrHashState() {
  const st = { s: A.source === 'synthetic' ? 's' : 'r', row: A.row, ch: A.channel, m: A.mid, f: A.frameIdx, p: A.params, cmp: A.compare };
  if (A.refLock) st.lock = { f: A.refLock.frameIdx, frame: A.refLock.frame };
  if (A.cmpCh.length) st.cmpch = A.cmpCh;
  if (A.axisFix) st.ax = 1;
  return st;
}
function attrStateUrl() {
  return location.origin + location.pathname + '#attr=' + encodeURIComponent(JSON.stringify(attrHashState()));
}
function attrUpdateHash() {
  try {
    const h = '#attr=' + encodeURIComponent(JSON.stringify(attrHashState()));
    if (location.hash !== h) history.replaceState(null, '', location.pathname + location.search + h);
  } catch (e) { }
}
function attrParseHash() {
  try { const m = /[#&]attr=([^&]+)/.exec(location.hash); if (!m) return null; return JSON.parse(decodeURIComponent(m[1])); } catch (e) { return null; }
}
function attrCopyLink() {
  const url = attrStateUrl();
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(() => toast('已复制当前状态链接（打开即恢复样本/方法/帧/参考帧/参数/对比）', 'ok')).catch(() => toast(url));
  } else toast(url);
}

/* -------- 参数扫描按序播放（B 参数对比：真实计算，非插值） -------- */
function attrStopScanPlay() {
  if (A.scanTimer) { clearInterval(A.scanTimer); A.scanTimer = null; }
  A.scanPlaying = false;
}
async function attrToggleScanPlay() {
  if (A.scanPlaying) { attrStopScanPlay(); drawScanResult(); return; }
  if (!A.scan || !A.scan.values.length) return;
  attrTogglePlay(false);
  A.scanPlaying = true; let i = 0;
  const tick = async () => {
    if (!A.scanPlaying) return;
    if (A.loading) return;
    if (i >= A.scan.values.length) { attrStopScanPlay(); drawScanResult(); return; }
    const v = A.scan.values[i++]; A.params[A.scan.param] = v;
    await attrCompute('scan-play'); drawAllAttr();
  };
  tick();
  A.scanTimer = setInterval(tick, 900);
  drawScanResult();
}
async function attrEnsureRef(token) {
  if (!A.refLock) return;
  const rf = A.refLock.frame;
  const snapshotKey = [A.source, A.mid, A.channel, A.row, rf.join('-'), JSON.stringify(A.params)].join('|');
  if (A.refLock.snapshotKey === snapshotKey && A.refLock.res) return;
  const payload = { source: A.source, method: A.mid, channel: A.channel, start: rf[0], end: rf[1], params: Object.assign({}, A.params) };
  if (A.source === 'real') payload.row = A.row;
  const r = await fetch('/api/attr/compute', { method: 'POST', headers: { 'X-Workbench-Request': 'v2', 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  const res = await r.json();
  if (token !== A.token) return;
  A.refLock.res = res;
  A.refLock.snapshotKey = snapshotKey;
  A.refLock.snapshot = { dataVersion: res.dataVersion, row: payload.row, channel: A.channel, window: rf.slice(), params: Object.assign({}, A.params), algorithmVersion: res.algorithmVersion, method: A.mid, source: A.source };
}

function attrToggleLock() {
  if (A.refLock) { A.refLock = null; toast('已解除参考帧锁定'); }
  else if (A.res) {
    A.refLock = { frame: [A.start, A.end], frameIdx: A.frameIdx, res: A.res, snapshotKey: null, snapshot: null };
    A.refLock.snapshotKey = [A.source, A.mid, A.channel, A.row, A.refLock.frame.join('-'), JSON.stringify(A.params)].join('|');
    A.refLock.snapshot = { dataVersion: A.res.dataVersion, row: A.source === 'real' ? A.row : null, channel: A.channel, window: [A.start, A.end], params: Object.assign({}, A.params), algorithmVersion: A.res.algorithmVersion, method: A.mid, source: A.source };
    toast('已锁定参考帧：帧 #' + (A.frameIdx + 1) + ' [' + A.start + ', ' + A.end + ')');
  }
  drawAllAttr();
}

/* ---------------- 播放控制 ---------------- */
function attrTogglePlay(force) {
  const on = force === undefined ? !A.playing : force;
  if (on && (!A.grid || A.grid.mode === 'single' || A.frames.length <= 1)) { toast('当前方法只有单帧（无时间序列），请用参数对比'); return; }
  A.playing = on;
  if (A.timer) { clearInterval(A.timer); A.timer = null; }
  if (on) {
    A.timer = setInterval(async () => {
      if (!A.playing || A.loading) return;          // 慢请求：等待，不堆积
      const next = A.frameIdx + 1;
      if (next >= A.frames.length) {
        if (A.loop) { A.frameIdx = 0; } else { attrTogglePlay(false); return; }
      }
      await attrTogglePauseSafe(next);
    }, Math.max(120, Math.round(1000 / A.speed)));
  }
  drawAttrFrameBar();
}
async function attrTogglePauseSafe(next) {
  if (A.loading) return;
  A.frameIdx = next; const f = A.frames[next]; A.start = f[0]; A.end = f[1];
  await attrCompute('play');
}

/* ---------------- 参数面板 ---------------- */
function attrParamHtml(p, v) {
  const id = 'ap_' + p.key;
  if (p.type === 'bool') {
    return `<div class="ap-row"><label class="ap-lab" for="${id}">${esc(p.label)}</label><div class="ap-ctl"><input type="checkbox" id="${id}" data-pk="${p.key}" data-pt="bool" ${v ? 'checked' : ''}></div><div class="ap-desc">${esc(p.desc || '')}</div></div>`;
  }
  if (p.type === 'enum') {
    return `<div class="ap-row"><label class="ap-lab" for="${id}">${esc(p.label)}</label><div class="ap-ctl"><select id="${id}" data-pk="${p.key}" data-pt="enum">${p.options.map((o) => `<option value="${o[0]}" ${String(o[0]) === String(v) ? 'selected' : ''}>${esc(o[1])}</option>`).join('')}</select></div><div class="ap-desc">${esc(p.desc || '')}</div></div>`;
  }
  return `<div class="ap-row"><label class="ap-lab" for="${id}">${esc(p.label)} <span class="ap-unit">${esc(p.unit || '')}</span></label>
    <div class="ap-ctl"><input type="range" id="${id}" data-pk="${p.key}" data-pt="range" min="${p.min}" max="${p.max}" step="${p.step}" value="${v}">
    <input type="number" data-pk="${p.key}" data-pt="num" min="${p.min}" max="${p.max}" step="${p.step}" value="${v}"></div>
    <div class="ap-desc">${esc(p.desc || '')} <span class="ap-range">[${p.min}, ${p.max}]</span></div></div>`;
}
function renderAttrParams() {
  const box = $('#attrParams'); if (!box) return;
  const m = methodMeta(A.mid); if (!m) { box.innerHTML = ''; return; }
  const metrics = (A.res && A.res.metrics) || {};
  const refM = (A.refLock && A.refLock.res && A.refLock.res.metrics) || null;
  const keysShow = ['n', 'ac0', 'half_lag_s', 'fwhm_s', 'dominant_hz', 'peak_amp', 'band_amp_energy', 'psd_integral', 'df_welch_hz', 'nyquist_hz', 'rms', 'peak_to_peak', 'energy', 'valid_ratio', 'median_inst_hz', 'snr_db', 'rms_signal', 'rms_noise', 'val_resid_rms', 'fit_resid_rms', 'max_pole', 'rank', 'q', 'r2', 'slope', 'coh_mean', 'coh_center', 'intercept', 'gradient', 'residual_rms', 'recon_err_rms', 'win_samples', 'step_samples', 'n_time', 't_sel', 'reg'];
  const fmt = (v) => (v === null || v === undefined) ? '—' : (typeof v === 'number' ? (Math.abs(v) >= 1000 || (Math.abs(v) < 1e-3 && v !== 0) ? v.toExponential(3) : String(+v.toFixed(4))) : String(v));
  let mhtml = keysShow.filter((k) => metrics[k] !== undefined).map((k) => {
    const cur = metrics[k]; const rv = refM ? refM[k] : undefined;
    let delta = '';
    if (refM && rv !== undefined && rv !== null && cur !== null && cur !== undefined && typeof cur === 'number' && typeof rv === 'number') {
      const dv = cur - rv; delta = `<span class="ap-delta">Δ ${dv >= 0 ? '+' : ''}${+dv.toFixed(4)}</span>`;
    }
    return `<tr><td>${esc(k)}</td><td class="num">${esc(fmt(cur))}</td>${refM ? `<td class="num">${esc(fmt(rv))}</td>` : ''}<td class="num">${delta}</td></tr>`;
  }).join('');
  const notes = (A.res && A.res.notes) || [];
  const q = (A.res && A.res.quality) || {};
  // 通道对比（同方法/同帧/同参数，绝对时间对齐）
  let cmpHtml = '';
  const cmpList = (A.cmpCh || []).filter((c) => c !== A.channel && A.cmpRes && A.cmpRes[c]);
  if (cmpList.length) {
    const cols = [A.channel, ...cmpList];
    const keyset = [];
    const CK = ['rms', 'peak_abs', 'energy', 'dominant_hz', 'peak_amp', 'valid_ratio', 'median_inst_hz', 'snr_db', 'rms_signal', 'rms_noise', 'power_ratio', 'half_lag_s', 'fwhm_s', 'fit_resid_rms', 'val_resid_rms', 'max_pole', 'slope', 'q', 'coh_center', 'intercept', 'gradient', 'win_samples', 'df_hz', 'df_welch_hz', 'psd_integral', 'recon_err_rms'];
    cols.forEach((ch) => { const mm = ch === A.channel ? metrics : ((A.cmpRes[ch] && A.cmpRes[ch].metrics) || {}); CK.forEach((k) => { if (mm[k] !== undefined && mm[k] !== null && !keyset.includes(k)) keyset.push(k); }); });
    const stRow = cols.map((ch) => { const rr = ch === A.channel ? A.res : A.cmpRes[ch]; return `<td class="num">${esc((rr && rr.status) || '—')}${rr && rr.cache ? ' / ' + esc(rr.cache) : ''}</td>`; }).join('');
    cmpHtml = `<div class="ap-sect">通道对比（同方法 / 同帧 / 同参数，按绝对时间对齐）</div><table class="tbl ap-metrics"><thead><tr><th>指标</th>${cols.map((ch) => `<th class="num">${esc(ch)}${ch === A.channel ? '（当前）' : ''}</th>`).join('')}</tr></thead><tbody><tr><td>status</td>${stRow}</tr>${keyset.map((k) => `<tr><td>${esc(k)}</td>${cols.map((ch) => { const mm = ch === A.channel ? metrics : ((A.cmpRes[ch] && A.cmpRes[ch].metrics) || {}); return `<td class="num">${esc(fmt(mm[k]))}</td>`; }).join('')}</tr>`).join('')}</tbody></table>`;
  }
  box.innerHTML = `
    <div class="ap-sect">参数（${esc(m.name)}）</div>
    <div class="ap-params">${m.params.map((p) => attrParamHtml(p, A.params[p.key] !== undefined ? A.params[p.key] : p.default)).join('')}</div>
    <div class="row-actions"><button class="btn small" id="apReset">恢复默认</button><button class="btn small" id="apAllDefault">全部默认</button><button class="btn small" id="apScanRun">参数扫描</button></div>
    <div class="ap-scanctl">
      <label>扫描参数 <select id="apScanParam">${(m.scan || []).map((k) => `<option value="${k}" ${k === (A.scanParam || (m.scan || [])[0]) ? 'selected' : ''}>${esc(((m.params.find((p) => p.key === k) || {}).label) || k)}</option>`).join('')}</select></label>
      <label>取值 <input id="apScanVals" value="${esc(A.scanVals || '')}" placeholder="留空=自动生成 3–5 个合法值"></label>
    </div>
    <div id="apScanResult"></div>
    <div class="ap-sect">当前指标 ${A.refLock ? '（当前 / 参考 / 变化）' : ''}</div>
    <table class="tbl ap-metrics"><thead><tr><th>指标</th><th class="num">当前</th>${A.refLock ? '<th class="num">参考</th>' : ''}<th class="num">变化</th></tr></thead><tbody>${mhtml || '<tr><td colspan="4" class="hint">暂无</td></tr>'}</tbody></table>
    ${cmpHtml}
    <div class="ap-sect">质量与说明</div>
    <div class="ap-notes">${notes.map((n) => `<div class="hint">· ${esc(n)}</div>`).join('') || '<div class="hint">—</div>'}
      ${A.res && A.res.status !== 'ok' ? `<div class="verdict" style="margin-top:6px">状态：${esc(A.res.status)}${A.res.error ? ' · ' + esc(A.res.error) : ''}</div>` : ''}
      ${A.res ? `<div class="hint" style="margin-top:4px">算法 ${esc(A.res.algorithmVersion)} · 数据 ${esc(A.res.dataVersion)} · 缓存 ${A.res.cache} · ${A.calcMs} ms</div>` : ''}
    </div>`;
  const bindP = (el) => {
    const pk = el.dataset.pk, pt = el.dataset.pt;
    const pdef = m.params.find((p) => p.key === pk); if (!pdef) return;
    if (pt === 'range' || pt === 'num') {
      const other = box.querySelector(`[data-pk="${pk}"][data-pt="${pt === 'range' ? 'num' : 'range'}"]`);
      el.addEventListener('input', () => { const v = Number(el.value); if (other) other.value = v; A.params[pk] = v; drawAttrStatus(); });
      el.addEventListener('change', () => {
        let v = Number(el.value); if (!isFinite(v)) v = pdef.default;
        v = Math.min(pdef.max, Math.max(pdef.min, v));
        if (pdef.key === 'width' && A.mid === 'coherence' && Math.round(v) % 2 === 0) v = v + 1;
        A.params[pk] = (pdef.key === 't_sel') ? v : v;
        A.params[pk] = v; attrAfterParamChange();
      });
    } else if (pt === 'bool') el.addEventListener('change', () => { A.params[pk] = el.checked; attrAfterParamChange(); });
    else if (pt === 'enum') el.addEventListener('change', () => { A.params[pk] = el.value; attrAfterParamChange(); });
  };
  box.querySelectorAll('[data-pk]').forEach(bindP);
  box.querySelector('#apReset').addEventListener('click', () => { attrResetParams(false); });
  box.querySelector('#apAllDefault').addEventListener('click', () => { attrResetParams(true); });
  box.querySelector('#apScanParam').addEventListener('change', (e) => { A.scanParam = e.target.value; });
  box.querySelector('#apScanRun').addEventListener('click', () => attrRunScan());
  if (A.scan) drawScanResult();
}
async function attrAfterParamChange() {
  // 参数变化 → 帧栅格可能改变（如 coherence.width）；重新计算
  await attrCompute('param');
  if (A.scan) { A.scan = null; }
  drawAllAttr();
}
async function attrResetParams(all) {
  A.params = attrSanitizeParams(A.mid, {});
  toast('参数已恢复默认');
  await attrCompute('reset'); drawAllAttr();
}
function scanDefaults() {
  const m = methodMeta(A.mid); const pk = A.scanParam || (m.scan || [])[0]; if (!pk) return null;
  const p = m.params.find((x) => x.key === pk);
  const def = A.params[pk] !== undefined ? A.params[pk] : p.default;
  let vals = [];
  if (p.type === 'enum') vals = p.options.map((o) => o[0]).slice(0, 7);
  else {
    const step = p.step || (p.max - p.min) / 10;
    const cand = [def - 2 * step, def - step, def, def + step, def + 2 * step].map((v) => Math.round(v * 1e4) / 1e4).filter((v) => v >= p.min && v <= p.max);
    vals = Array.from(new Set(cand));
    if (vals.length < 3) vals = [p.min, (p.min + p.max) / 2, p.max].map((v) => Math.round(v * 100) / 100);
    if (pk === 'order') vals = [Math.max(p.min, def - 4), Math.max(p.min, def - 2), def, Math.min(p.max, def + 2), Math.min(p.max, def + 4)];
    if (pk === 'width') vals = vals.map((v) => (Math.round(v) % 2 === 0 ? v + 1 : Math.round(v)));
  }
  return { param: pk, values: Array.from(new Set(vals)).slice(0, 7) };
}
async function attrRunScan() {
  const m = methodMeta(A.mid); if (!(m.scan || []).length) { toast('该方法的可扫描参数未定义', 'err'); return; }
  const pk = $('#apScanParam').value; A.scanParam = pk;
  const txt = ($('#apScanVals').value || '').trim();
  let values;
  if (txt) {
    values = txt.split(/[,，\s]+/).map((s) => Number(s)).filter((v) => isFinite(v));
    if (m.params.find((p) => p.key === pk).type === 'enum') values = txt.split(/[,，\s]+/).filter(Boolean);
  } else { const d = scanDefaults(); values = d ? d.values : []; }
  if (values.length < 2 || values.length > 7) { toast('扫描取值需 2–7 个', 'err'); return; }
  const payload = { source: A.source, method: A.mid, channel: A.channel, start: A.start, end: A.end, params: Object.assign({}, A.params), param: pk, values };
  if (A.source === 'real') payload.row = A.row;
  if (A.mid === 'transform') payload.sub = A.params.sub;
  try {
    toast('参数扫描：' + pk + ' = ' + values.join(', '));
    const r = await api('/api/attr/scan', { method: 'POST', body: payload });
    if (!r.ok) { toast('扫描失败：' + (r.error || ''), 'err'); return; }
    A.scan = { param: pk, values, results: r.results, metric: SCAN_METRIC[A.mid] || 'snr_db' };
    A.scanVals = values.join(',');
    drawScanResult();
  } catch (e) { toast('扫描失败：' + e.message, 'err'); }
}
function drawScanResult() {
  const box = $('#apScanResult'); if (!box) return;
  if (!A.scan) { box.innerHTML = ''; return; }
  const sc = A.scan; const metric = sc.metric;
  const label = (SCAN_METRIC_LABEL[metric] || metric);
  const rows = sc.results.map((r, i) => `<tr class="scan-row" data-i="${i}"><td class="mono">${esc(String(r.value))}</td><td>${esc(r.status)}</td><td class="num">${r.metrics && r.metrics[metric] !== undefined && r.metrics[metric] !== null ? (+Number(r.metrics[metric]).toFixed(4)) : '—'}</td><td>${Number(sc.values[i]) === Number(A.params[sc.param]) ? '<span class="tag run">当前</span>' : ''}</td></tr>`).join('');
  box.innerHTML = `<div class="ap-sect">参数扫描：${esc(sc.param)} → ${esc(label)}</div><canvas id="apScanCv" class="ap-scan-cv" height="120"></canvas>
    <table class="tbl ap-metrics"><thead><tr><th>${esc(sc.param)}</th><th>状态</th><th class="num">${esc(label)}</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    <div class="row-actions"><button class="btn small ${A.scanPlaying ? 'primary' : ''}" id="apScanPlay" title="按真实计算顺序逐个配置播放（非插值动画）">${A.scanPlaying ? '⏹ 停止播放' : '▶ 按序播放'}</button><button class="btn small" id="apScanBack">回到当前参数</button></div>`;
  box.querySelectorAll('.scan-row').forEach((tr) => tr.addEventListener('click', async () => {
    const i = Number(tr.dataset.i); const v = sc.values[i]; A.params[sc.param] = v; toast('采用扫描值 ' + sc.param + '=' + v); await attrCompute('scan-pick'); drawAllAttr();
  }));
  box.querySelector('#apScanPlay').addEventListener('click', () => attrToggleScanPlay());
  box.querySelector('#apScanBack').addEventListener('click', async () => { const d = scanDefaults(); if (d) { A.params[d.param] = methodMeta(A.mid).params.find((p) => p.key === d.param).default; await attrCompute('scan-back'); drawAllAttr(); } });
  drawScanCanvas();
}
function drawScanCanvas() {
  const cv = $('#apScanCv'); if (!cv || !A.scan) return;
  const dpr = window.devicePixelRatio || 1; const W = cv.clientWidth || 250, H = 120;
  cv.width = W * dpr; cv.height = H * dpr; const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const sc = A.scan; const ys = sc.results.map((r) => (r.metrics && r.metrics[sc.metric] !== undefined && r.metrics[sc.metric] !== null ? Number(r.metrics[sc.metric]) : NaN));
  const xs = sc.values.map((v) => Number(v));
  const pts = xs.map((x, i) => [x, ys[i]]).filter((p) => isFinite(p[1]));
  ctx.fillStyle = AC.ink2; ctx.font = '12.5px "Microsoft YaHei",sans-serif';
  if (pts.length < 2) { ctx.fillText('无足够数值点', 10, 20); return; }
  const xmin = Math.min(...pts.map((p) => p[0])), xmax = Math.max(...pts.map((p) => p[0]));
  let ymin = Math.min(...pts.map((p) => p[1])), ymax = Math.max(...pts.map((p) => p[1])); if (ymax - ymin < 1e-9) { ymax += 1; ymin -= 1; }
  const L = 46, R = 10, T = 14, B = 22;
  const X = (x) => L + (x - xmin) / Math.max(1e-9, xmax - xmin) * (W - L - R);
  const Y = (y) => H - B - (y - ymin) / (ymax - ymin) * (H - T - B);
  ctx.strokeStyle = AC.grid; ctx.beginPath(); ctx.moveTo(L, H - B); ctx.lineTo(W - R, H - B); ctx.stroke();
  ctx.fillStyle = AC.faint; ctx.fillText(ymax.toFixed(2), 4, T + 4); ctx.fillText(ymin.toFixed(2), 4, H - B - 2);
  ctx.fillText(String(xmin), L - 6, H - 6); ctx.fillText(String(xmax), W - R - 24, H - 6);
  ctx.strokeStyle = AC.blue; ctx.lineWidth = 1.6; ctx.beginPath();
  pts.forEach((p, i) => { if (i === 0) ctx.moveTo(X(p[0]), Y(p[1])); else ctx.lineTo(X(p[0]), Y(p[1])); });
  ctx.stroke();
  sc._pts = pts.map((p, i) => ({ x: X(p[0]), y: Y(p[1]), i, vx: p[0] }));
  pts.forEach((p, i) => {
    const cur = Number(sc.values[i]) === Number(A.params[sc.param]);
    ctx.beginPath(); ctx.arc(X(p[0]), Y(p[1]), cur ? 4.5 : 3, 0, Math.PI * 2); ctx.fillStyle = cur ? AC.s : AC.blue; ctx.fill();
  });
  cv.onclick = async (ev) => {
    const r = cv.getBoundingClientRect(); const x = ev.clientX - r.left, y = ev.clientY - r.top;
    let best = null, bd = 1e9; (sc._pts || []).forEach((p) => { const d = Math.hypot(p.x - x, p.y - y); if (d < bd) { bd = d; best = p; } });
    if (best && bd < 22) { A.params[sc.param] = sc.values[best.i]; toast('采用 ' + sc.param + '=' + sc.values[best.i]); await attrCompute('scan-pick'); drawAllAttr(); }
  };
}

/* ---------------- 状态与帧控制条 ---------------- */
function drawAttrStatus() {
  const el = $('#attrStatus'); if (!el) return;
  if (A.loading) el.innerHTML = '<span class="tag sim">计算中…（保持旧图与旧参数标注）</span>';
  else if (A.error) el.innerHTML = '<span class="tag fail">计算失败：' + esc(A.error) + '</span>';
  else el.innerHTML = `<span class="tag ${A.res && A.res.status === 'ok' ? 'pass' : 'sim'}">${A.res ? esc(A.res.status) : '—'}</span>`;
}
function drawAttrFrameBar() {
  const bar = $('#attrFrameBar'); if (!bar) return;
  const n = A.frames.length; const f = A.frames[A.frameIdx] || [0, 0];
  const single = A.grid && A.grid.mode === 'single';
  const pickInfo = (A.res && A.res.wave && A.res.wave.picks) || {};
  const t0 = f[0] / 100, t1 = f[1] / 100;
  const canCustom = !single && A.mid !== 'coherence' && A.mid !== 'attenuation' && A.mid !== 'avo';
  const cw = A.grid && A.grid.mode === 'time' ? (A.grid.width / 100).toFixed(2) : '';
  const cs = A.grid && A.grid.mode === 'time' ? (A.grid.step / 100).toFixed(2) : '';
  bar.innerHTML = `
    <div class="fb-row">
      <span class="fb-ctl">
        <button class="btn small" id="fbFirst" title="首帧">⏮</button>
        <button class="btn small" id="fbPrev" title="上一帧 (←)">◀</button>
        <button class="btn small primary" id="fbPlay" title="播放/暂停 (空格)">${A.playing ? '⏸ 暂停' : '▶ 播放'}</button>
        <button class="btn small" id="fbNext" title="下一帧 (→)">▶</button>
        <button class="btn small" id="fbLast" title="末帧">⏭</button>
      </span>
      <label class="fb-chk"><input type="checkbox" id="fbLoop" ${A.loop ? 'checked' : ''}> 循环</label>
      <label class="fb-chk">倍速 <select id="fbSpeed">${[1, 2, 4, 8].map((v) => `<option value="${v}" ${v === A.speed ? 'selected' : ''}>${v}×（${v} 帧/秒）</option>`).join('')}</select></label>
      <button class="btn small ${A.refLock ? 'primary' : ''}" id="fbLock" title="锁定参考帧">${A.refLock ? '🔒 参考帧已锁定 #' + (A.refLock.frameIdx + 1) : '🔓 锁定参考帧'}</button>
      <label class="fb-chk">对比 <select id="fbCompare">${[['overlay', '叠加'], ['diff', '差值'], ['side', '并排']].map((o) => `<option value="${o[0]}" ${o[1] === A.compare ? 'selected' : ''}>${o[1]}</option>`).join('')}</select></label>
      <button class="btn small ${A.axisFix ? 'primary' : ''}" id="fbAxis" title="播放/切帧时固定各面板纵轴（按方法+参数+样本记住首帧范围；再点关闭）">固定坐标</button>
      <button class="btn small" id="fbAxisReset" title="清空已固定范围，按当前帧重设">坐标复位</button>
      ${canCustom ? `<span class="fb-custom">帧窗 <input id="fbW" type="number" step="0.1" min="0.2" max="20" value="${cw}"> s 步 <input id="fbS" type="number" step="0.1" min="0.05" max="10" value="${cs}"> s
        <button class="btn small" id="fbApply" title="自定义时间帧宽/步长（吸收后从后端重算当前帧）">应用</button>${A.customGrid ? '<button class="btn small" id="fbDefault" title="恢复方法默认帧栅格">默认帧</button>' : ''}</span>` : ''}
      <span class="fb-pos">帧 <b class="mono">${A.frameIdx + 1}</b> / <b class="mono">${n}</b>${single ? '（单帧：参数对比）' : ''} · t <b class="mono">${t0.toFixed(2)}–${t1.toFixed(2)} s</b> · 采样 <b class="mono">[${f[0]}, ${f[1]})</b> · P/S ${pickInfo.P != null ? (pickInfo.P / 100).toFixed(2) : '—'}/${pickInfo.S != null ? (pickInfo.S / 100).toFixed(2) : '—'} s</span>
    </div>
    <div class="fb-slider"><input type="range" id="fbSlider" min="0" max="${Math.max(0, n - 1)}" step="1" value="${A.frameIdx}" ${single ? 'disabled' : ''} aria-label="时间帧"></div>`;
  const on = (id, ev, fn) => { const el = $('#' + id); if (el) el.addEventListener(ev, fn); };
  on('fbFirst', 'click', () => { attrTogglePlay(false); attrSetFrame(0); });
  on('fbPrev', 'click', () => { attrTogglePlay(false); attrSetFrame(A.frameIdx - 1); });
  on('fbNext', 'click', () => { attrTogglePlay(false); attrSetFrame(A.frameIdx + 1); });
  on('fbLast', 'click', () => { attrTogglePlay(false); attrSetFrame(A.frames.length - 1); });
  on('fbPlay', 'click', () => attrTogglePlay());
  on('fbLoop', 'change', (e) => { A.loop = e.target.checked; });
  on('fbSpeed', 'change', (e) => { A.speed = Number(e.target.value); if (A.playing) { attrTogglePlay(false); attrTogglePlay(true); } });
  on('fbLock', 'click', () => attrToggleLock());
  on('fbCompare', 'change', (e) => { A.compare = e.target.value; drawAllAttr(); });
  on('fbAxis', 'click', () => { A.axisFix = !A.axisFix; A._axis = null; toast(A.axisFix ? '已开启固定坐标（按方法+参数+样本记住各面板纵轴）' : '已关闭固定坐标'); drawAllAttr(); });
  on('fbAxisReset', 'click', () => { A._axis = null; drawAllAttr(); toast('已按当前帧重设坐标范围'); });
  on('fbSlider', 'input', (e) => { const k = Number(e.target.value); const ff = A.frames[k]; if (!ff) return; A.frameIdx = k; A.start = ff[0]; A.end = ff[1]; drawAttrStatus(); });
  on('fbSlider', 'change', (e) => { attrTogglePlay(false); attrSetFrame(Number(e.target.value)); });
  on('fbApply', 'click', async () => {
    let w = Math.round(Number(($('#fbW') || {}).value) * 100), st = Math.round(Number(($('#fbS') || {}).value) * 100);
    if (!isFinite(w) || !isFinite(st) || w < 20 || st < 1 || st > w || w > 2000) { toast('帧窗/步长非法：需 0.2≤窗≤20 s、0<步≤窗；采样点取整', 'err'); return; }
    attrTogglePlay(false); A.customGrid = { width: w, step: st };
    await attrRecomputeFrames();
    await attrCompute('custom-frame'); drawAllAttr();
  });
  on('fbDefault', 'click', async () => { attrTogglePlay(false); A.customGrid = null; await attrRecomputeFrames(); await attrCompute('default-frame'); drawAllAttr(); });
}
/* ---------------- 画布基础设施 ---------------- */
function fitCanvas(cv) {
  const dpr = window.devicePixelRatio || 1;
  const W = cv.clientWidth, H = cv.clientHeight;
  if (W < 10 || H < 10) return null;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, W, H };
}
function niceTicks(lo, hi, n) {
  if (!(isFinite(lo) && isFinite(hi)) || hi <= lo) return [lo];
  const span = hi - lo, step0 = span / Math.max(1, n);
  const mag = Math.pow(10, Math.floor(Math.log10(step0))); const norm = step0 / mag;
  const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
  const out = []; const start = Math.ceil(lo / step) * step;
  for (let v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
  return out;
}
function fmtTick(v) { const a = Math.abs(v); if (a === 0) return '0'; if (a >= 1000 || a < 0.01) return v.toExponential(1); return String(+v.toFixed(3)); }

/* ---------------- 波形画布（Z/N/E + 当前分量 + 帧/参考帧 + P/S + 十字线 + 框选缩放） ---------------- */
function drawAttrWave() {
  const cv = $('#attrWave'); if (!cv) return;
  const g = fitCanvas(cv); if (!g) return;
  const { ctx, W, H } = g;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H);
  const wv = A.res && A.res.wave; const w3 = A.res && A.res.wave3;
  const L = 52, R = 14, T = 24, B = 24;
  const fs = (wv && wv.fs) || 100; const Lsamp = (wv && wv.length) || (A.source === 'real' ? 6000 : 600);
  const zoom = A.waveZoom || [0, Lsamp]; const z0 = Math.max(0, zoom[0]), z1 = Math.min(Lsamp, zoom[1]);
  const px = (s) => L + (s - z0) / Math.max(1, z1 - z0) * (W - L - R);
  const X = (s) => px(s);
  ctx.font = '12.5px "Microsoft YaHei",sans-serif'; ctx.fillStyle = AC.ink2;
  ctx.fillText('原始输入 ' + (wv ? wv.channel + ' 通道 · ' + wv.unit : ''), L, 15);
  ctx.textAlign = 'right';
  ctx.fillText('总览 ' + (Lsamp / fs).toFixed(1) + ' s · 显示 ' + (z0 / fs).toFixed(2) + '–' + (z1 / fs).toFixed(2) + ' s · ' + (A.source === 'real' ? '真实开发窗' : '合成实验'), W - R, 15);
  ctx.textAlign = 'left';
  const chs = (w3 && w3.channels) || (wv ? [{ name: wv.channel, t: wv.t, min: wv.min, max: wv.max }] : []);
  const lanes = chs.length; const laneH = Math.max(14, (H - T - B - 26) / Math.max(1, lanes));
  const laneY = (i) => T + i * laneH + 2;
  // 当前帧与参考帧阴影
  if (A.res && wv) {
    const fy = T - 2, fh = H - T - B + 4;
    if (A.refLock) {
      const rf = A.refLock.frame; const xa = Math.max(L, X(rf[0])), xb = Math.min(W - R, X(rf[1]));
      if (xb > xa) { ctx.fillStyle = 'rgba(61,74,92,.14)'; ctx.fillRect(xa, fy, xb - xa, fh); ctx.strokeStyle = AC.ref; ctx.setLineDash([4, 3]); ctx.strokeRect(xa, fy, xb - xa, fh); ctx.setLineDash([]); }
    }
    const xa = Math.max(L, X(A.start)), xb = Math.min(W - R, X(A.end));
    if (xb > xa) { ctx.fillStyle = 'rgba(36,85,195,.10)'; ctx.fillRect(xa, fy, xb - xa, fh); ctx.strokeStyle = AC.blue; ctx.lineWidth = 1.2; ctx.strokeRect(xa, fy, xb - xa, fh); }
  }
  // 各通道 min/max 包络
  chs.forEach((c, ci) => {
    const y0 = laneY(ci), yl = y0 + laneH - 16, mid = y0 + (laneH - 16) / 2;
    const sel = c.name === A.channel;
    ctx.fillStyle = sel ? 'rgba(36,85,195,.05)' : 'transparent'; ctx.fillRect(L, y0, W - L - R, laneH - 16);
    ctx.strokeStyle = '#F1F5F9'; ctx.beginPath(); ctx.moveTo(L, mid); ctx.lineTo(W - R, mid); ctx.stroke();
    ctx.fillStyle = sel ? AC.blue : AC.ink2; ctx.font = (sel ? '700 ' : '') + '12.5px "Microsoft YaHei",sans-serif';
    ctx.fillText(c.name + (sel ? ' ●' : ''), 10, mid + 4);
    let mx = 1e-9; for (let i = 0; i < c.max.length; i++) { mx = Math.max(mx, Math.abs(c.max[i] || 0), Math.abs(c.min[i] || 0)); }
    const amp = (laneH - 22) / 2;
    // 可见桶：c.t 为桶中心（秒）
    ctx.strokeStyle = sel ? AC.blue : '#8A9AAF'; ctx.lineWidth = 1;
    for (let i = 0; i < c.t.length; i++) {
      const s = c.t[i] * fs; if (s < z0 - 30 || s > z1 + 30) continue;
      const x = X(s);
      const ya = mid - (c.max[i] / mx) * amp, yb = mid - (c.min[i] / mx) * amp;
      ctx.beginPath(); ctx.moveTo(x, ya); ctx.lineTo(x, Math.max(yb, ya + 0.8)); ctx.stroke();
    }
    if (ci === 0) { ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText('±' + mx.toExponential(1), W - R - 4, y0 + 11); ctx.textAlign = 'left'; }
  });
  // SNR：信号窗/噪声窗高亮（可拖边；拖动时按手选参数实时预览）
  let ov = (A.res && A.res.wave_overlay) || null;
  if (A.mid === 'snr' && A.dragBand) {
    const S0 = Math.round((A.params.m_sig0 || 0) * fs), S1 = Math.round((A.params.m_sig1 || 0) * fs);
    const N0 = Math.round((A.params.m_noise0 || 0) * fs), N1 = Math.round((A.params.m_noise1 || 0) * fs);
    ov = { noise: [N0 / fs, N1 / fs], signal: [S0 / fs, S1 / fs], label: '手选' };
  }
  A.snrBandGeom = null;
  if (ov && ov.noise && ov.signal) {
    const sh = H - T - B; const geoms = [];
    [[ov.noise, 'rgba(120,132,150,.16)', '噪声窗'], [ov.signal, 'rgba(0,124,145,.18)', '信号窗 ' + (ov.label || '')]].forEach(([win, fill, lab], ki) => {
      const xa = Math.max(L, X(win[0] * fs)), xb = Math.min(W - R, X(win[1] * fs));
      geoms.push({ key: ki === 0 ? 'noise' : 'signal', xa, xb });
      if (xb > xa) {
        ctx.fillStyle = fill; ctx.fillRect(xa, T - 2, xb - xa, sh + 4);
        ctx.strokeStyle = 'rgba(23,40,59,.35)'; ctx.setLineDash([3, 2]); ctx.strokeRect(xa, T - 2, xb - xa, sh + 4); ctx.setLineDash([]);
        ctx.fillStyle = AC.ink2; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillText(lab, xa + 2, T + 11);
        ctx.fillStyle = 'rgba(23,40,59,.55)'; ctx.fillRect(xa - 2, T - 2, 4, sh + 4); ctx.fillRect(xb - 2, T - 2, 4, sh + 4);
      }
    });
    A.snrBandGeom = geoms;
  }
  // P/S 与采样网格
  const picks = (wv && wv.picks) || {};
  [['P', picks.P, AC.p], ['S', picks.S, AC.s]].forEach(([nm, s, c]) => {
    if (s == null || s < 0) return; const x = X(s); if (x < L || x > W - R) return;
    ctx.strokeStyle = c; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(x, T - 4); ctx.lineTo(x, H - B + 6); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = c; ctx.font = '700 11px "Microsoft YaHei",sans-serif'; ctx.fillText(nm + ' ' + (s / fs).toFixed(2) + 's', Math.min(x + 3, W - 56), T + 8);
  });
  // 时间刻度
  const span = (z1 - z0) / fs; const stepT = span > 30 ? 10 : span > 12 ? 5 : span > 4 ? 2 : span > 1.5 ? 0.5 : 0.2;
  ctx.strokeStyle = '#EDF2F7'; ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace';
  for (let t = Math.ceil(z0 / fs / stepT) * stepT; t <= z1 / fs + 1e-9; t += stepT) {
    const x = X(t * fs); ctx.beginPath(); ctx.moveTo(x, T - 2); ctx.lineTo(x, H - B + 4); ctx.stroke();
    ctx.fillText(t.toFixed(stepT < 1 ? 1 : 0) + 's', x - 8, H - 8);
  }
  ctx.textAlign = 'right'; ctx.fillStyle = AC.faint; ctx.fillText('采样点 ' + Math.round(z0) + '–' + Math.round(z1), W - R, H - 8); ctx.textAlign = 'left';
  // 十字线
  if (A.hover && A.hover.x >= L && A.hover.x <= W - R) {
    ctx.strokeStyle = 'rgba(23,40,59,.35)'; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(A.hover.x, T - 2); ctx.lineTo(A.hover.x, H - B + 4); ctx.stroke(); ctx.setLineDash([]);
  }
  // 框选预览
  if (A.dragBox) {
    const xa = Math.min(A.dragBox.x0, A.dragBox.x1), xb = Math.max(A.dragBox.x0, A.dragBox.x1);
    ctx.fillStyle = 'rgba(36,85,195,.12)'; ctx.fillRect(xa, T - 2, xb - xa, H - T - B + 6);
    ctx.strokeStyle = 'rgba(36,85,195,.7)'; ctx.strokeRect(xa, T - 2, xb - xa, H - T - B + 6);
  }
  A.waveGeom = { L, R, T, B, W, H, z0, z1, fs, Lsamp };
  const tip = $('#attrWaveTip');
  if (tip) {
    if (A.hover && A.hover.tip) { tip.hidden = false; tip.innerHTML = A.hover.tip; tip.style.left = Math.min(W - 210, Math.max(4, A.hover.x + 10)) + 'px'; tip.style.top = '22px'; }
    else tip.hidden = true;
  }
}
function attachAttrWaveEvents() {
  const cv = $('#attrWave'); if (!cv || cv._bound) return; cv._bound = true;
  const local = (ev) => { const r = cv.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
  const pxToSample = (g, px) => g.z0 + (px - g.L) / (g.W - g.L - g.R) * (g.z1 - g.z0);
  cv.addEventListener('mousemove', (ev) => {
    const g = A.waveGeom; if (!g) return; const p = local(ev);
    if (A.dragBand) {   // 拖动 SNR 噪声/信号窗边界
      const s = Math.max(0, Math.min(g.Lsamp, pxToSample(g, p.x)));
      const t = Math.round(s / g.fs * 100) / 100;
      const pfx = A.dragBand.key === 'noise' ? 'm_noise' : 'm_sig';
      A.params[pfx + (A.dragBand.edge === '0' ? '0' : '1')] = t;
      A.dragBandMoved = true;
      A.hover = { x: p.x, y: p.y, tip: null };
      const tip = $('#attrWaveTip');
      if (tip) { tip.hidden = false; tip.innerHTML = `<b>拖动 ${A.dragBand.key === 'noise' ? '噪声窗' : '信号窗'}${A.dragBand.edge === '0' ? '起点' : '终点'}</b>：${t.toFixed(2)} s（采样 ${Math.round(s)}）<br>松开后以手选窗模式重新计算`; tip.style.left = Math.min(g.W - 230, Math.max(4, p.x + 10)) + 'px'; tip.style.top = '22px'; }
      drawAttrWave(); return;
    }
    if (p.x < g.L - 2 || p.x > g.W - g.R + 2) { A.hover = null; if (!A.dragBox) drawAttrWave(); return; }
    const s = g.z0 + (p.x - g.L) / (g.W - g.L - g.R) * (g.z1 - g.z0);
    const sI = Math.max(0, Math.min(g.Lsamp - 1, Math.round(s)));
    let ampTxt = '';
    const wv = A.res && A.res.wave;
    if (wv && wv.t && wv.t.length) {
      let bi = 0, bd = 1e9; for (let i = 0; i < wv.t.length; i++) { const d = Math.abs(wv.t[i] * g.fs - sI); if (d < bd) { bd = d; bi = i; } }
      ampTxt = `<br>Z/N/E 幅值范围 ${fmtNum(wv.min[bi], 3)} ~ ${fmtNum(wv.max[bi], 3)}（桶中心 ${(wv.t[bi]).toFixed(2)} s）`;
    }
    const picks = (wv && wv.picks) || {};
    const off = (r) => (r == null ? '—' : ((sI - r) / g.fs >= 0 ? '+' : '') + ((sI - r) / g.fs).toFixed(2) + ' s');
    A.hover = { x: p.x, y: p.y, s: sI, tip: `<b>采样 ${sI} · ${(sI / g.fs).toFixed(2)} s</b><br>P 参考 ${picks.P != null ? (picks.P / g.fs).toFixed(2) + ' s（' + off(picks.P) + '）' : '—'} · S 参考 ${picks.S != null ? (picks.S / g.fs).toFixed(2) + ' s（' + off(picks.S) + '）' : '—'}${ampTxt}` };
    if (A.dragBox) { A.dragBox.x1 = p.x; }
    drawAttrWave();
  });
  cv.addEventListener('mouseleave', () => { A.hover = null; if (!A.dragBox && !A.dragBand) drawAttrWave(); });
  cv.addEventListener('mousedown', (ev) => {
    const g = A.waveGeom; if (!g) return; const p = local(ev); if (p.x < g.L || p.x > g.W - g.R) return;
    if (A.mid === 'snr' && A.snrBandGeom && A.res && A.res.wave_overlay) {
      let best = null, bd = 8;
      A.snrBandGeom.forEach((bg) => { [['xa', '0'], ['xb', '1']].forEach(([kk, edge]) => { const d = Math.abs(p.x - bg[kk]); if (d < bd) { bd = d; best = { key: bg.key, edge }; } }); });
      if (best) {
        if (A.params.mode === 'auto') {
          A.params.m_noise0 = +(A.res.wave_overlay.noise[0]).toFixed(2); A.params.m_noise1 = +(A.res.wave_overlay.noise[1]).toFixed(2);
          A.params.m_sig0 = +(A.res.wave_overlay.signal[0]).toFixed(2); A.params.m_sig1 = +(A.res.wave_overlay.signal[1]).toFixed(2);
          A.params.mode = 'manual';
        }
        A.dragBand = best; A.dragBandMoved = false; A.dragBox = null; ev.preventDefault(); return;
      }
    }
    A.dragBand = null; A.dragBox = { x0: p.x, x1: p.x };
  });
  window.addEventListener('mouseup', () => {
    if (A.dragBand) {
      const moved = A.dragBandMoved; A.dragBand = null; A.dragBandMoved = false;
      if (moved) { toast('已拖动 SNR 窗边界：手选窗 ' + A.params.m_sig0 + '–' + A.params.m_sig1 + ' s / 噪声 ' + A.params.m_noise0 + '–' + A.params.m_noise1 + ' s，重算中…'); attrAfterParamChange(); }
      else drawAttrWave();
      return;
    }
    if (!A.dragBox || !A.waveGeom) return; const g = A.waveGeom; const a = Math.min(A.dragBox.x0, A.dragBox.x1), b = Math.max(A.dragBox.x0, A.dragBox.x1);
    A.dragBox = null;
    if (b - a > 8) {
      const s0 = pxToSample(g, a), s1 = pxToSample(g, b);
      A.waveZoom = [Math.max(0, Math.floor(s0)), Math.min(g.Lsamp, Math.ceil(s1))];
      toast('已缩放波形视图到采样 [' + A.waveZoom[0] + ', ' + A.waveZoom[1] + ')（双击复位）');
    }
    drawAttrWave();
  });
  cv.addEventListener('dblclick', () => { A.waveZoom = null; drawAttrWave(); });
  cv.addEventListener('wheel', (ev) => {
    ev.preventDefault(); const g = A.waveGeom; if (!g) return; const p = local(ev);
    const f = ev.deltaY < 0 ? 0.8 : 1.25; const cur = A.waveZoom || [0, g.Lsamp];
    const c = cur[0] + (p.x - g.L) / (g.W - g.L - g.R) * (cur[1] - cur[0]);
    let a = c - (c - cur[0]) * f, b = c + (cur[1] - c) * f;
    if (a < 0) { b -= a; a = 0; } if (b > g.Lsamp) { a -= (b - g.Lsamp); b = g.Lsamp; } if (b - a < 40) return;
    A.waveZoom = (b - a >= g.Lsamp - 1) ? null : [a, b]; drawAttrWave();
  }, { passive: false });
  cv.addEventListener('click', (ev) => {
    const g = A.waveGeom; if (!g || !A.frames.length) return; const p = local(ev); if (p.x < g.L || p.x > g.W - g.R) return;
    if (A.mid === 'snr' && A.snrBandGeom) { const near = A.snrBandGeom.some((bg) => Math.abs(p.x - bg.xa) < 8 || Math.abs(p.x - bg.xb) < 8); if (near) return; }
    const s = Math.round(g.z0 + (p.x - g.L) / (g.W - g.L - g.R) * (g.z1 - g.z0));
    const k = attrFrameContaining(s);
    if (A.grid && A.grid.mode === 'single') { toast('单帧方法：点击位置采样 ' + s); return; }
    attrTogglePlay(false); attrSetFrame(k);
  });
}
/* ---------------- 主分析图（支持多 panel、参考叠加/差值/并排、热图、散点、直方图、道集） ---------------- */
function cmapCoherence(t) { // 0..1 → 蓝-青-浅
  t = Math.max(0, Math.min(1, t));
  const stops = [[0, [27, 58, 107]], [0.35, [31, 122, 140]], [0.7, [95, 190, 200]], [1, [232, 244, 241]]];
  for (let i = 0; i < stops.length - 1; i++) {
    if (t >= stops[i][0] && t <= stops[i + 1][0]) {
      const u = (t - stops[i][0]) / (stops[i + 1][0] - stops[i][0]);
      const c = stops[i][1].map((v, k) => Math.round(v + (stops[i + 1][1][k] - v) * u));
      return 'rgb(' + c.join(',') + ')';
    }
  }
  return 'rgb(232,244,241)';
}
function cmapHeatDb(lo, hi) { // dB 低→高：深→青→黄
  const t = Math.max(0, Math.min(1, (hi === lo) ? 0 : 0)); return t;
}
function dbColor(v, lo, hi) {
  const t = Math.max(0, Math.min(1, (v - lo) / Math.max(1e-9, hi - lo)));
  const stops = [[0, [16, 32, 60]], [0.4, [24, 110, 130]], [0.75, [90, 190, 190]], [1, [255, 224, 130]]];
  for (let i = 0; i < stops.length - 1; i++) {
    if (t >= stops[i][0] && t <= stops[i + 1][0]) {
      const u = (t - stops[i][0]) / (stops[i + 1][0] - stops[i][0]);
      const c = stops[i][1].map((vv, k) => Math.round(vv + (stops[i + 1][1][k] - vv) * u));
      return 'rgb(' + c.join(',') + ')';
    }
  }
  return 'rgb(255,224,130)';
}
function seriesRange(arrays) {
  let lo = Infinity, hi = -Infinity;
  arrays.forEach((arr) => (arr || []).forEach((v) => { if (v !== null && v !== undefined && isFinite(v)) { if (v < lo) lo = v; if (v > hi) hi = v; } }));
  if (!isFinite(lo)) { lo = 0; hi = 1; }
  if (hi - lo < 1e-12) { hi = lo + 1; lo -= 1; }
  const pad = (hi - lo) * 0.08; return [lo - pad, hi + pad];
}
function drawPanel(ctx, rect, panel, refPanel, mode) {
  const { x, y, w, h } = rect;
  ctx.save();
  ctx.fillStyle = '#fff'; ctx.fillRect(x, y, w, h);
  const L = x + 70, R = panel.type === 'heat' ? x + w - 64 : x + w - 12, T = y + 22, B = y + h - 28;
  const pw = R - L, ph = B - T;
  const title = (panel.title || panel.id || '') + (mode === 'diff' ? ' · [差值 当前−参考]' : '');
  if (pw < 30 || ph < 16) { ctx.restore(); return; }
  const serAll = panel.series || [];
  const refSer = (refPanel && refPanel.series) || [];
  const isLine = panel.type === 'line';
  // 通道对比附加系列（同方法/同帧/同参数）
  const extra = [];
  if (isLine && A.cmpRes && mode !== 'diff') {
    Object.keys(A.cmpRes).forEach((ch) => {
      if (ch === A.channel) return;
      const rr = A.cmpRes[ch]; if (!rr || !rr.panels || !rr.panels.length) return;
      const rp = rr.panels.find((q) => q.id === panel.id);
      if (!rp || !rp.series || !rp.series.length) return;
      const s0 = rp.series[0]; if (!s0 || !s0.data) return;
      extra.push({ name: ch + ' 通道', color: CHCOL[ch] || '#0E7A5F', data: s0.data, xs: rp.x });
    });
  }
  // 面板内图例（可点击显隐；隐藏的系列淡显）
  const lg = [];
  if (isLine) {
    if (mode === 'diff' && refPanel && refPanel.series) lg.push({ name: '差值 当前−参考', color: AC.d, key: '', dash: false });
    else {
      serAll.forEach((ss) => { const k = panel.id + '|' + ss.name; lg.push({ name: ss.name, color: acolor(ss.color), key: k, dash: !!ss.dash, off: A.hidSeries.has(k) }); });
      if (mode === 'overlay' && refPanel && refPanel.series) lg.push({ name: '参考', color: AC.ref, key: '', dash: true });
      extra.forEach((e) => lg.push({ name: e.name, color: e.color, key: '', dash: false }));
    }
  }
  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif'; ctx.fillStyle = AC.ink;
  let legendW = 0; ctx.font = '12px "Microsoft YaHei",sans-serif';
  lg.forEach((it) => { legendW += ctx.measureText(it.name).width + 24; });
  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif';
  const tmax = Math.max(40, (R - L) - legendW - 10); let ttl = title;
  while (ttl.length > 8 && ctx.measureText(ttl).width > tmax) ttl = ttl.slice(0, -2);
  if (ttl !== title) ttl += '…';
  ctx.fillText(ttl, x + 6, y + 15);
  let lx = R;
  for (let i = lg.length - 1; i >= 0; i--) {
    const it = lg[i]; ctx.font = '12px "Microsoft YaHei",sans-serif'; const tw = ctx.measureText(it.name).width;
    lx -= tw;
    ctx.globalAlpha = it.off ? 0.35 : 1; ctx.fillStyle = it.color; ctx.fillText(it.name, lx, y + 15);
    lx -= 14; ctx.strokeStyle = it.color; ctx.lineWidth = 2; ctx.setLineDash(it.dash ? [3, 2] : []); ctx.beginPath(); ctx.moveTo(lx, y + 11); ctx.lineTo(lx + 10, y + 11); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    if (it.key) A.legendHits.push({ x0: lx - 2, x1: lx + 12 + tw + 4, y0: y + 2, y1: y + 18, key: it.key });
    lx -= 8;
  }
  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif';
  if (!isLine) {
    if (panel.type === 'heat') { drawHeatPanel(ctx, panel, refPanel, mode, L, T, pw, ph, x, y, w, h); return; }
    if (panel.type === 'gather') { drawGatherPanel(ctx, panel, refPanel, mode, L, T, pw, ph); return; }
    if (panel.type === 'scatter') { drawScatterPanel(ctx, panel, refPanel, mode, L, T, pw, ph, x, y, w, h); return; }
    if (panel.type === 'bars') { drawBarsPanel(ctx, panel, refPanel, mode, L, T, pw, ph, x, y, w, h); return; }
  }
  // ---- 折线面板 ----
  const ser = serAll.filter((ss) => !A.hidSeries.has(panel.id + '|' + ss.name));
  let xs = panel.x; if (!xs) { const n = Math.max(1, ...ser.map((ss) => (ss.data || []).length)); xs = Array.from({ length: n }, (_, i) => i); }
  const refX = refPanel ? refPanel.x : null;
  const xdom = [Math.min(...xs.filter((v) => v != null)), Math.max(...xs.filter((v) => v != null))];
  if (panel.mirror) xdom[0] = -xdom[1];
  if (panel.xMin !== undefined) xdom[0] = panel.xMin; if (panel.xMax !== undefined) xdom[1] = panel.xMax;
  let ysArr = ser.map((ss) => ss.data || []);
  const overlayRef = mode === 'overlay' && refSer.length > 0;
  const diffMode = mode === 'diff' && refSer.length > 0 && refX && refX.length === xs.length;
  if (overlayRef) ysArr = ysArr.concat(refSer.map((ss) => ss.data || []));
  extra.forEach((e) => ysArr.push(e.data));
  if (panel.mirror) ysArr = ysArr.concat(ysArr);
  if (panel.hlines) ysArr = ysArr.concat([panel.hlines.map((hh) => hh.y)]);
  let [ylo, yhi] = (panel.yMin !== undefined && panel.yMax !== undefined) ? [panel.yMin, panel.yMax] : seriesRange(ysArr);
  // 固定坐标：按 方法+参数+通道+来源+样本 记住首帧范围
  const axBase = A.mid + '|' + JSON.stringify(A.params) + '|' + A.channel + '|' + A.source + '|' + (A.row == null ? '' : A.row);
  if (A.axisFix) {
    if (!A._axis || A._axis.k !== axBase) A._axis = { k: axBase, d: {} };
    const ak = panel.id;
    if (A._axis.d[ak]) { ylo = A._axis.d[ak][0]; yhi = A._axis.d[ak][1]; } else A._axis.d[ak] = [ylo, yhi];
  }
  const X = (v) => L + (v - xdom[0]) / Math.max(1e-12, xdom[1] - xdom[0]) * pw;
  const Y = (v) => B - (v - ylo) / Math.max(1e-12, yhi - ylo) * ph;
  ctx.strokeStyle = AC.grid; ctx.lineWidth = 1;
  niceTicks(ylo, yhi, ph < 90 ? 2 : (ph < 150 ? 3 : 4)).forEach((tv) => { const yy = Y(tv); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(R, yy); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText(fmtTick(tv), L - 5, yy + 4); });
  niceTicks(xdom[0], xdom[1], 5).forEach((tv) => { const xx = X(tv); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'center'; ctx.fillText(fmtTick(tv), xx, B + 14); });
  ctx.textAlign = 'left'; ctx.fillStyle = AC.faint; ctx.font = '12px "Microsoft YaHei",sans-serif';
  ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), R - 140, B + 25);
  ctx.save(); ctx.translate(x + 13, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillStyle = AC.faint; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();
  ctx.strokeStyle = AC.line; ctx.beginPath(); ctx.moveTo(L, B); ctx.lineTo(R, B); ctx.moveTo(L, T); ctx.lineTo(L, B); ctx.stroke();
  (panel.bands || []).forEach((bd) => { const xa = X(bd.x0), xb = X(bd.x1); ctx.fillStyle = 'rgba(0,124,145,.08)'; ctx.fillRect(xa, T, xb - xa, ph); ctx.strokeStyle = 'rgba(0,124,145,.35)'; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(xa, T); ctx.lineTo(xa, B); ctx.moveTo(xb, T); ctx.lineTo(xb, B); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = AC.p; ctx.font = '12px "Microsoft YaHei",sans-serif'; if (bd.label) ctx.fillText(bd.label, Math.min(xa + 3, R - 80), T + 12); });
  if (panel.zeroLine && ylo < 0 && yhi > 0) { ctx.strokeStyle = '#B9C6D4'; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(L, Y(0)); ctx.lineTo(R, Y(0)); ctx.stroke(); ctx.setLineDash([]); }
  (panel.hlines || []).forEach((hh) => { const yy = Y(hh.y); ctx.strokeStyle = '#9FB0C4'; ctx.setLineDash([5, 4]); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(R, yy); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = AC.ink2; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillText(hh.label || '', L + 4, yy - 3); });
  const drawLine = (arr, color, dash, lw, xsArr) => {
    if (!arr) return; const xx = xsArr || xs; ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lw || 1.6; ctx.setLineDash(dash || []); ctx.beginPath(); let pen = false;
    const n = Math.min(arr.length, xx.length);
    for (let i = 0; i < n; i++) { const v = arr[i], xv = xx[i]; if (v === null || v === undefined || !isFinite(v) || xv === null || xv === undefined) { pen = false; continue; } const px2 = X(xv), py2 = Y(v); if (!pen) { ctx.moveTo(px2, py2); pen = true; } else ctx.lineTo(px2, py2); }
    ctx.stroke(); ctx.restore();
  };
  if (overlayRef) refSer.forEach((ss) => { const rx = (refPanel && refPanel.x && refPanel.x.length === (ss.data || []).length) ? refPanel.x : xs; drawLine(ss.data, AC.ref, [5, 4], 1.3, rx); });
  if (diffMode) {
    const isCirc = !!panel.circular || panel.id === 'phase';
    const cd = (ser[0].data || []).map((v, i) => {
      if (v == null || refSer[0].data[i] == null) return null;
      const d = v - refSer[0].data[i];
      return isCirc ? Math.atan2(Math.sin(d), Math.cos(d)) : d;
    });
    drawLine(cd, AC.d, [], 2.0, xs);
    const py0 = Y(0); ctx.save(); ctx.globalAlpha = 0.18;
    for (let i = 1; i < cd.length; i++) { const a = cd[i - 1], b = cd[i]; if (a == null || b == null) continue; const xa = X(xs[i - 1]), xb = X(xs[i]); ctx.fillStyle = (a + b) >= 0 ? AC.blue : AC.s; ctx.beginPath(); ctx.moveTo(xa, py0); ctx.lineTo(xb, py0); ctx.lineTo(xb, Y(b)); ctx.lineTo(xa, Y(a)); ctx.closePath(); ctx.fill(); }
    ctx.restore();
    ctx.fillStyle = AC.d; ctx.font = '700 10px Consolas,monospace'; ctx.fillText(isCirc ? '圆周差 atan2(sin Δ, cos Δ)，零中心双色' : '差值与零中心双色（蓝+ / 橙−）', L + 4, T + 10);
  } else {
    ser.forEach((ss) => drawLine(ss.data, acolor(ss.color), ss.dash ? [4, 3] : [], 1.8));
    extra.forEach((e) => drawLine(e.data, e.color, [], 1.2, (e.xs && e.xs.length === e.data.length) ? e.xs : xs));
  }
  if (panel.mirror) { ser.forEach((ss) => { const cd = (ss.data || []).map((v) => (v == null ? null : v)); const nx = xs.map((v) => -v).slice(1).reverse(); const nd = cd.slice(1).reverse(); drawLine(nd.concat(cd), acolor(ss.color), [4, 3], 1.2, nx.concat(xs)); }); }
  let mrow = 0; let lastLx = -999, lastLy = -999;
  (panel.marks || []).forEach((mk) => {
    if (mk.x === undefined || mk.x === null) return; if (mk.x < xdom[0] || mk.x > xdom[1]) return;
    const xx = X(mk.x); const c = acolor(mk.color || 'p'); ctx.strokeStyle = c; ctx.globalAlpha = .75; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    if (mk.label) {
      ctx.fillStyle = c; ctx.font = '12px "Microsoft YaHei",sans-serif'; const tw = ctx.measureText(mk.label).width;
      const lx2 = Math.min(Math.max(L + 2, xx + 3), R - tw - 2);
      if (Math.abs(lx2 - lastLx) < 70 && Math.abs(T + 22 - lastLy) < 2) mrow = (mrow + 1) % 3;
      const ly = T + 22 + mrow * 12; lastLx = lx2; lastLy = ly;
      if (ly < B - 2) ctx.fillText(mk.label, lx2, ly);
    }
  });
  if (A.res && A.res.panels) A.lineGeoms.push({ panelId: panel.id, L, T, pw, ph, xdom, ylo, yhi, xs, ser, refSer: overlayRef ? refSer : null, refX: overlayRef ? refX : null, diffMode, extra, mode });
  ctx.restore();
}
function drawHeatPanel(ctx, panel, refPanel, mode, L, T, pw, ph, x, y, w, h) {
  const z = panel.z || []; const rows = z.length, cols = rows ? z[0].length : 0; if (!rows || !cols) { ctx.restore(); return; }
  const cb = panel.colorbar || {};
  let lo = cb.min, hi = cb.max;
  if (lo === null || lo === undefined || hi === null || hi === undefined) {
    let a = Infinity, b = -Infinity; z.forEach((r) => r.forEach((v) => { if (v !== null && v !== undefined && isFinite(v)) { if (v < a) a = v; if (v > b) b = v; } }));
    if (!isFinite(a)) { a = 0; b = 1; } if (typeof lo === 'number') a = lo; if (typeof hi === 'number') b = hi; lo = a; hi = b; if (hi === lo) hi = lo + 1;
  }
  const isDb = panel.id === 'stft';
  const isSlice = panel.id === 'slice';
  const useCoh = isSlice;
  const div = !isDb && !isSlice;   // 其他热图（AVO 道集）：带符号幅度，发散色标
  let cellW = pw / Math.max(1, cols), cellH = ph / Math.max(1, rows);
  if (isSlice) { const side = Math.min(pw * 0.62, ph); cellW = side / cols; cellH = side / rows; }
  let refZ = (mode === 'diff' && refPanel && refPanel.z && refPanel.z.length === rows && refPanel.z[0] && refPanel.z[0].length === cols) ? refPanel.z : null;
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    let v = z[r][c];
    if (useCoh && v === null) { ctx.fillStyle = '#EEF2F7'; ctx.fillRect(L + c * cellW, T + r * cellH, cellW + 0.5, cellH + 0.5); continue; }
    if (v === null || v === undefined || !isFinite(v)) { ctx.fillStyle = '#F8FAFC'; ctx.fillRect(L + c * cellW, T + r * cellH, cellW + 0.5, cellH + 0.5); continue; }
    if (refZ) { const rv = refZ[r][c]; v = (rv === null || rv === undefined) ? v : v - rv; }
    let col;
    if (useCoh) {
      const t = (v - lo) / (hi - lo);
      if (refZ) { col = v >= 0 ? 'rgba(36,85,195,' + (0.15 + 0.75 * Math.min(1, Math.abs(t))) + ')' : 'rgba(191,87,0,' + (0.15 + 0.75 * Math.min(1, Math.abs(t))) + ')'; } else col = cmapCoherence(t);
    } else if (div) {
      const m = Math.max(Math.abs(lo), Math.abs(hi), 1e-9); const t = Math.max(-1, Math.min(1, v / m));
      col = t >= 0 ? 'rgb(' + Math.round(245 - 209 * t) + ',' + Math.round(247 - 162 * t) + ',' + Math.round(250 - 55 * t) + ')' : 'rgb(' + Math.round(245 + 10 * (-t)) + ',' + Math.round(247 - 160 * (-t)) + ',' + Math.round(250 - 250 * (-t)) + ')';
    } else col = dbColor(v, lo, hi);
    ctx.fillStyle = col; ctx.fillRect(L + c * cellW, T + r * cellH, cellW + 0.5, cellH + 0.5);
  }
  ctx.strokeStyle = AC.line; ctx.strokeRect(L, T, cols * cellW, rows * cellH);
  // y ticks
  ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right';
  const ys = panel.y || []; const yStep = Math.max(1, Math.round(rows / 4));
  for (let r = 0; r < rows; r += yStep) ctx.fillText(fmtTick(Number(ys[r])), L - 4, T + (r + 0.5) * cellH + 3);
  ctx.textAlign = 'center';
  const xs = panel.x || []; const xStep = Math.max(1, Math.round(cols / 5));
  for (let c = 0; c < cols; c += xStep) ctx.fillText(fmtTick(Number(xs[c])), L + (c + 0.5) * cellW, B_last(T, ph) + 14);
  ctx.textAlign = 'left'; ctx.fillStyle = AC.faint; ctx.font = '12px "Microsoft YaHei",sans-serif';
  ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), L + pw - 150, B_last(T, ph) + 26);
  const yl = panel.yLabel || ''; ctx.save(); ctx.translate(x + 9, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.fillText(yl, 0, 0); ctx.restore();
  // colorbar
  const cbx = L + cols * cellW + 12, cbh = ph, cbw = 10;
  for (let i = 0; i < 50; i++) {
    const t = i / 49; let cc;
    if (useCoh) cc = cmapCoherence(t);
    else if (div) { const v = lo + (hi - lo) * t; const m = Math.max(Math.abs(lo), Math.abs(hi), 1e-9); const u = Math.max(-1, Math.min(1, v / m)); cc = u >= 0 ? 'rgb(' + Math.round(245 - 209 * u) + ',' + Math.round(247 - 162 * u) + ',' + Math.round(250 - 55 * u) + ')' : 'rgb(' + Math.round(245 + 10 * (-u)) + ',' + Math.round(247 - 160 * (-u)) + ',' + Math.round(250 - 250 * (-u)) + ')'; }
    else cc = dbColor(lo + (hi - lo) * t, lo, hi);
    ctx.fillStyle = cc; ctx.fillRect(cbx, T + cbh - (i + 1) * (cbh / 50), cbw, cbh / 50 + 0.6);
  }
  ctx.strokeStyle = AC.line; ctx.strokeRect(cbx, T, cbw, cbh);
  ctx.fillStyle = AC.ink2; ctx.font = '12px Consolas,monospace'; ctx.fillText(fmtTick(hi), cbx + 13, T + 8); ctx.fillText(fmtTick(lo), cbx + 13, T + cbh);
  if (cb.label) { ctx.save(); ctx.translate(cbx + 28, T + cbh / 2); ctx.rotate(Math.PI / 2); ctx.textAlign = 'center'; ctx.fillStyle = AC.faint; ctx.font = '12.5px "Microsoft YaHei",sans-serif'; ctx.fillText(cb.label, 0, 0); ctx.restore(); }
  // marks (heat)
  (panel.marks || []).forEach((mk) => {
    if (mk.ix !== undefined) { ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.strokeRect(L + mk.ix * cellW + 1, T + (mk.iy || 0) * cellH + 1, cellW - 2, cellH - 2); ctx.strokeStyle = '#111'; ctx.lineWidth = 1; ctx.strokeRect(L + mk.ix * cellW + 1, T + (mk.iy || 0) * cellH + 1, cellW - 2, cellH - 2); }
    if (mk.tx !== undefined) { const xx = L + (mk.tx + 0.5) * cellW; ctx.strokeStyle = '#fff'; ctx.lineWidth = 1.6; ctx.setLineDash([3, 2]); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, T + ph); ctx.stroke(); ctx.setLineDash([]); ctx.lineWidth = 1; }
  });
  A.panelGeom.push({ id: panel.id, type: 'heat', L, T, pw, ph, rows, cols, panel });
  ctx.restore();
}
function B_last(T, ph) { return T + ph; }
function drawGatherPanel(ctx, panel, refPanel, mode, L, T, pw, ph) {
  const traces = panel.traces || []; if (!traces.length) { ctx.restore(); return; }
  const nt = traces.length; const n = traces[0].length; const laneH = ph / nt;
  let mx = 1e-9; traces.forEach((tr) => tr.forEach((v) => { if (v !== null && v !== undefined) mx = Math.max(mx, Math.abs(v)); }));
  const ex = panel.excludedIdx || [];
  if (panel.pickIndex != null) {
    const px = L + (panel.pickIndex / Math.max(1, n - 1)) * pw;
    ctx.strokeStyle = AC.s; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(px, T); ctx.lineTo(px, T + ph); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = AC.s; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillText(panel.pickLabel || ('取样点 ' + panel.pickIndex), Math.min(px + 4, L + pw - 100), T + 11);
  }
  traces.forEach((tr, ti) => {
    const mid = T + (ti + 0.5) * laneH; const amp = laneH * 0.44;
    ctx.strokeStyle = '#F1F5F9'; ctx.beginPath(); ctx.moveTo(L, mid); ctx.lineTo(L + pw, mid); ctx.stroke();
    const isEx = ex.indexOf(ti) >= 0;
    const hi = panel.highlight === ti;
    ctx.strokeStyle = isEx ? '#B7C2CF' : (hi ? AC.blue : AC.ink2); ctx.lineWidth = hi ? 1.5 : 1; ctx.beginPath(); let pen = false;
    for (let i = 0; i < n; i++) { const v = tr[i]; if (v === null || v === undefined || !isFinite(v)) { pen = false; continue; } const xx = L + (i / Math.max(1, n - 1)) * pw, yy = mid - (v / mx) * amp; if (!pen) { ctx.moveTo(xx, yy); pen = true; } else ctx.lineTo(xx, yy); }
    ctx.stroke();
    if (panel.pickIndex != null && panel.pickIndex >= 0 && panel.pickIndex < n && tr[panel.pickIndex] != null) {
      const v = tr[panel.pickIndex]; const xx = L + (panel.pickIndex / Math.max(1, n - 1)) * pw, yy = mid - (v / mx) * amp;
      ctx.fillStyle = isEx ? '#B7C2CF' : AC.s; ctx.beginPath(); ctx.arc(xx, yy, 2.6, 0, Math.PI * 2); ctx.fill();
    }
    ctx.fillStyle = isEx ? '#A9B6C6' : (hi ? AC.blue : AC.ink2); ctx.font = '12px Consolas,monospace';
    ctx.fillText((panel.labels && panel.labels[ti]) || ('#' + (ti + 1)), L - 40, mid + 3);
  });
  ctx.fillStyle = AC.faint; ctx.font = '12px "Microsoft YaHei",sans-serif';
  const xs = panel.x || []; const xs0 = xs.length ? xs[0] : 0, xs1 = xs.length ? xs[xs.length - 1] : 1;
  ctx.fillText('t ' + fmtTick(xs0) + '–' + fmtTick(xs1) + ' s · 统一幅度 ±' + mx.toPrecision(3) + (ex.length ? ' · 灰=剔除/范围外' : ''), L + 4, T + ph + 13);
  ctx.restore();
}
function drawScatterPanel(ctx, panel, refPanel, mode, L, T, pw, ph) {
  const ser = panel.series || []; const pts = []; ser.forEach((s) => (s.points || []).forEach((p) => { if (p && p[1] !== null && p[1] !== undefined && isFinite(p[0]) && isFinite(p[1])) pts.push({ x: p[0], y: p[1], c: acolor(s.color) }); }));
  let xlo, xhi, ylo, yhi;
  if (panel.unitCircle) { xlo = -1.25; xhi = 1.25; ylo = -1.25; yhi = 1.25; }
  else {
    const xsAll = pts.map((p) => p.x).concat(panel.fitLine ? panel.fitLine.x : []);
    const ysAll = pts.map((p) => p.y).concat(panel.fitLine ? panel.fitLine.y : []);
    if (panel.marks) panel.marks.forEach((m) => { if (typeof m.y === 'number') ysAll.push(m.y); });
    if (!xsAll.length) { ctx.restore(); return; }
    const xr = seriesRange([xsAll]), yr = seriesRange([ysAll]); xlo = xr[0]; xhi = xr[1]; ylo = yr[0]; yhi = yr[1];
  }
  const X = (v) => L + (v - xlo) / (xhi - xlo) * pw, Y = (v) => T + ph - (v - ylo) / (yhi - ylo) * ph;
  ctx.strokeStyle = AC.grid; ctx.lineWidth = 1;
  niceTicks(ylo, yhi, 4).forEach((tv) => { const yy = Y(tv); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(L + pw, yy); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText(fmtTick(tv), L - 4, yy + 3); });
  niceTicks(xlo, xhi, 5).forEach((tv) => { const xx = X(tv); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, T + ph); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.textAlign = 'center'; ctx.fillText(fmtTick(tv), xx, T + ph + 14); });
  ctx.textAlign = 'left'; ctx.strokeStyle = AC.line; ctx.beginPath(); ctx.moveTo(L, T + ph); ctx.lineTo(L + pw, T + ph); ctx.moveTo(L, T); ctx.lineTo(L, T + ph); ctx.stroke();
  ctx.fillStyle = AC.faint; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), L + pw - 100, T + ph + 26);
  ctx.save(); ctx.translate(L - 38, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();
  if (panel.unitCircle) {
    ctx.strokeStyle = '#9FB0C4'; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.arc(X(0), Y(0), Math.min(pw, ph) / 2 * (1 / 1.25), 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
    ctx.strokeStyle = '#E3EAF2'; ctx.beginPath(); ctx.moveTo(X(-1.25), Y(0)); ctx.lineTo(X(1.25), Y(0)); ctx.moveTo(X(0), Y(-1.25)); ctx.lineTo(X(0), Y(1.25)); ctx.stroke();
  }
  if (panel.fitLine) {
    const fx = panel.fitLine.x, fy = panel.fitLine.y; ctx.strokeStyle = AC.s; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(X(fx[0]), Y(fy[0])); ctx.lineTo(X(fx[1]), Y(fy[1])); ctx.stroke();
    if (refPanel && refPanel.fitLine) {
      const rx = refPanel.fitLine.x, ry = refPanel.fitLine.y; ctx.strokeStyle = AC.ref; ctx.lineWidth = 1.3; ctx.setLineDash([5, 4]); ctx.beginPath(); ctx.moveTo(X(rx[0]), Y(ry[0])); ctx.lineTo(X(rx[1]), Y(ry[1])); ctx.stroke(); ctx.setLineDash([]);
    }
  }
  pts.forEach((p) => { ctx.beginPath(); ctx.arc(X(p.x), Y(p.y), 3.4, 0, Math.PI * 2); ctx.fillStyle = p.c; ctx.globalAlpha = 0.85; ctx.fill(); ctx.globalAlpha = 1; });
  if (pts.length) {
    let xmin = pts[0].x, xmax = pts[0].x; pts.forEach((p) => { if (p.x < xmin) xmin = p.x; if (p.x > xmax) xmax = p.x; });
    let line = null; if (panel.fitLine) line = panel.fitLine;
    if (panel.series && panel.series.length && panel.x && panel.x.length && panel.x.length === (panel.series[0].points || []).length) {
      // not used (scatter x grid may differ)
    }
  }
  ctx.restore();
}
function drawBarsPanel(ctx, panel, refPanel, mode, L, T, pw, ph, x, y, w, h) {
  const xs = panel.x || [], ser = panel.series || []; const data = (ser[0] && ser[0].data) || [];
  const refData = refPanel && refPanel.series && refPanel.series[0] ? refPanel.series[0].data : null;
  const refX = refPanel ? refPanel.x : null;
  const allV = data.slice(); if (mode === 'overlay' && refData) allV.push(...refData);
  let lo = Math.min(0, ...allV.filter((v) => v !== null)), hi = Math.max(0, ...allV.filter((v) => v !== null));
  if (hi === lo) hi = lo + 1; hi *= 1.08; lo *= 1.08;
  const xlo = Math.min(...xs), xhi = Math.max(...xs); const pad = (xhi - xlo) * 0.04 || 0.5;
  const X = (v) => L + (v - (xlo - pad)) / ((xhi + pad) - (xlo - pad)) * pw, Y = (v) => T + ph - (v - lo) / (hi - lo) * ph;
  ctx.strokeStyle = AC.grid; niceTicks(lo, hi, 4).forEach((tv) => { const yy = Y(tv); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(L + pw, yy); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText(fmtTick(tv), L - 4, yy + 3); });
  const bw = Math.max(1.5, (xs.length > 1 ? (xs[1] - xs[0]) : 1) / ((xhi + 2 * pad - (xlo - 2 * pad)) || 1) * pw * 0.72);
  data.forEach((v, i) => { if (v === null || !isFinite(v)) return; const xx = X(xs[i]), yy = Y(v), y0 = Y(0); ctx.fillStyle = 'rgba(36,85,195,.75)'; ctx.fillRect(xx - bw / 2, Math.min(yy, y0), bw, Math.abs(y0 - yy)); });
  if (mode === 'overlay' && refData) {
    ctx.strokeStyle = AC.ref; ctx.lineWidth = 1.2; ctx.setLineDash([4, 3]);
    refData.forEach((v, i) => { if (v === null || !isFinite(v) || refX[i] === undefined) return; const xx = X(refX[i]), yy = Y(v), y0 = Y(0); ctx.strokeRect(xx - bw / 2, Math.min(yy, y0), bw, Math.abs(y0 - yy)); });
    ctx.setLineDash([]);
  }
  ctx.textAlign = 'center'; ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace';
  ctx.fillText(fmtTick(xlo), L, T + ph + 14); ctx.fillText(fmtTick(xhi), L + pw, T + ph + 14);
  ctx.textAlign = 'left'; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillText((panel.xLabel || ''), L + pw - 110, T + ph + 26);
  ctx.restore();
}

function drawAttrChart() {
  const cv = $('#attrChart'); if (!cv) return;
  const g = fitCanvas(cv); if (!g) return; const { ctx, W, H } = g;
  ctx.clearRect(0, 0, W, H); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H);
  A.panelGeom = []; A.legendHits = []; A.lineGeoms = [];
  const res = A.res;
  if (!res) { ctx.fillStyle = AC.ink2; ctx.font = '13px "Microsoft YaHei",sans-serif'; ctx.fillText(A.loading ? '正在计算…' : '暂无结果', 20, 30); return; }
  const panels = res.panels || [];
  const ref = (A.refLock && A.refLock.res && A.refLock.res.panels) || null;
  const mode = A.refLock ? A.compare : 'off';
  if (!panels.length) {
    ctx.fillStyle = AC.ink2; ctx.font = '13px "Microsoft YaHei",sans-serif';
    ctx.fillText('当前方法/输入没有可绘图结果（状态：' + (res.status || '—') + '）', 20, 30);
    (res.notes || []).forEach((n, i) => { ctx.fillStyle = AC.faint; ctx.font = '12px "Microsoft YaHei",sans-serif'; ctx.fillText('· ' + n.slice(0, 110), 20, 54 + i * 18); });
    return;
  }
  let weights;
  if (panels.length >= 4) weights = panels.map((p, i) => i === 0 ? 1.1 : 0.85);
  else weights = panels.map((p) => (p.type === 'heat' || p.type === 'gather') ? (p.id === 'slice' ? 1.1 : 1.2) : (p.type === 'bars' || p.type === 'scatter' || p.id === 'seg' ? 0.85 : 1));
  const totalW = weights.reduce((a, b) => a + b, 0); const gap = 6;
  const usable = H - 6 - gap * (panels.length - 1);
  if (mode === 'side' && ref) {
    const half = W / 2;
    ctx.fillStyle = AC.blue; ctx.font = '700 11px "Microsoft YaHei",sans-serif'; ctx.fillText('当前帧 #' + (A.frameIdx + 1) + ' [' + A.start + ', ' + A.end + ')', 8, 12);
    ctx.fillStyle = AC.ref; ctx.fillText('参考帧 #' + (A.refLock.frameIdx + 1) + ' [' + A.refLock.frame[0] + ', ' + A.refLock.frame[1] + ')', half + 8, 12);
    let yy = 16;
    const items = Math.max(panels.length, ref.length);
    for (let k = 0; k < items; k++) {
      const wgt = weights[k] || 1; const hh = Math.max(60, usable * wgt / totalW);
      if (yy + hh > H - 2) break;
      const curP = panels[k] || null, refP = ref[k] || null;
      if (curP) { const saved = A.lineGeoms; const saved2 = A.legendHits; A.lineGeoms = []; A.legendHits = []; drawPanel(ctx, { x: 2, y: yy, w: half - 6, h: hh }, curP, null, 'off'); A.lineGeoms = saved; A.legendHits = saved2; }
      if (refP) { const saved = A.lineGeoms; const saved2 = A.legendHits; A.lineGeoms = []; A.legendHits = []; drawPanel(ctx, { x: half + 2, y: yy, w: half - 6, h: hh }, refP, null, 'off'); A.lineGeoms = saved; A.legendHits = saved2; }
      yy += hh + gap;
    }
    ctx.strokeStyle = AC.line; ctx.beginPath(); ctx.moveTo(half, 18); ctx.lineTo(half, H - 4); ctx.stroke();
  } else {
    let yy = 4;
    panels.forEach((p, k) => {
      const wgt = weights[k]; const hh = Math.max(56, usable * wgt / totalW);
      const hReal = Math.min(hh, H - 4 - yy); if (hReal < 40) return;
      const refP = ref ? ref[k] : null;
      drawPanel(ctx, { x: 2, y: yy, w: W - 4, h: hReal }, p, refP, mode);
      yy += hh + gap;
    });
  }
  // 悬停十字线 + 系列取值点
  if (A.chartHover && A.chartHover.mode !== 'side') {
    const hov = A.chartHover;
    const lg = A.lineGeoms.find((q) => q.panelId === hov.panelId && hov.xval >= q.xdom[0] && hov.xval <= q.xdom[1]);
    if (lg) {
      const px = lg.L + (hov.xval - lg.xdom[0]) / Math.max(1e-12, lg.xdom[1] - lg.xdom[0]) * lg.pw;
      ctx.save(); ctx.strokeStyle = 'rgba(23,40,59,.45)'; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(px, lg.T); ctx.lineTo(px, lg.T + lg.ph); ctx.stroke(); ctx.setLineDash([]);
      const dot = (arr, col) => { if (!arr) return; const yv = arr[hov.idx]; if (yv === null || yv === undefined || !isFinite(yv)) return; const py = lg.T + lg.ph - (yv - lg.ylo) / Math.max(1e-12, lg.yhi - lg.ylo) * lg.ph; if (py < lg.T - 2 || py > lg.T + lg.ph + 2) return; ctx.fillStyle = col; ctx.beginPath(); ctx.arc(px, py, 3, 0, Math.PI * 2); ctx.fill(); };
      (lg.ser || []).forEach((s) => dot(s.data, acolor(s.color)));
      (lg.extra || []).forEach((e) => dot(e.data, e.color));
      if (lg.refSer) lg.refSer.forEach((s) => dot(s.data, AC.ref));
      ctx.restore();
    }
  }
  ctx.font = '12px "Microsoft YaHei",sans-serif';
  let lx = 8; const ly = H - 3;
  const legend = [];
  if (A.refLock) { legend.push(['当前', AC.blue, false]); legend.push(['参考（虚线）', AC.ref, true]); } else legend.push(['当前', AC.blue, false]);
  if (A.cmpRes) Object.keys(A.cmpRes).forEach((ch) => { if (ch !== A.channel) legend.push([ch + ' 通道', CHCOL[ch] || '#0E7A5F', false]); });
  if (A.axisFix) legend.push(['固定坐标', AC.ink2, false]);
  legend.forEach(([t, c, dash]) => { ctx.strokeStyle = c; ctx.lineWidth = 2; ctx.setLineDash(dash ? [4, 3] : []); ctx.beginPath(); ctx.moveTo(lx, ly - 3); ctx.lineTo(lx + 18, ly - 3); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = AC.ink2; ctx.fillText(t, lx + 22, ly); lx += 30 + ctx.measureText(t).width; });
}
/* ---------------- 交互：热图点击（STFT 定位 / 相干选点） ---------------- */
function attachAttrChartEvents() {
  const cv = $('#attrChart'); if (!cv || cv._bound) return; cv._bound = true;
  const local = (ev) => { const r = cv.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
  cv.addEventListener('mousemove', (ev) => {
    if (!A.res) return;
    const p = local(ev); const tip = $('#attrChartTip');
    let hit = null;
    for (const gg of (A.lineGeoms || [])) { if (p.x >= gg.L && p.x <= gg.L + gg.pw && p.y >= gg.T && p.y <= gg.T + gg.ph) { hit = gg; break; } }
    if (!hit) { A.chartHover = null; if (tip) tip.hidden = true; drawAttrChart(); return; }
    const xval = hit.xdom[0] + (p.x - hit.L) / hit.pw * (hit.xdom[1] - hit.xdom[0]);
    let bi = 0, bd = 1e18; hit.xs.forEach((xv, i) => { const d = Math.abs(xv - xval); if (d < bd) { bd = d; bi = i; } });
    const vis = (hit.ser || []).filter((s) => !A.hidSeries.has(hit.panelId + '|' + s.name));
    const rows = [];
    if (hit.diffMode) {
      const cur = hit.ser[0] && hit.ser[0].data ? hit.ser[0].data[bi] : null;
      const rf = hit.refSer && hit.refSer[0] && hit.refSer[0].data ? hit.refSer[0].data[bi] : null;
      vis.forEach((s) => { const v = s.data ? s.data[bi] : null; rows.push([s.name, v, acolor(s.color)]); });
      if (hit.refSer) hit.refSer.forEach((s) => { const v = s.data ? s.data[bi] : null; rows.push(['参考 ' + s.name, v, AC.ref]); });
      if (cur != null && rf != null) rows.push(['差值(当前−参考)', cur - rf, AC.d]);
    } else {
      vis.forEach((s) => { const v = s.data ? s.data[bi] : null; rows.push([s.name, v, acolor(s.color)]); });
      if (hit.refSer) hit.refSer.forEach((s) => { const v = s.data ? s.data[bi] : null; rows.push(['参考 ' + s.name, v, AC.ref]); });
      (hit.extra || []).forEach((e) => { const v = e.data ? e.data[bi] : null; rows.push([e.name, v, e.color]); });
    }
    const panel = (A.res.panels || []).find((q) => q.id === hit.panelId) || {};
    A.chartHover = { panelId: hit.panelId, xval: hit.xs[bi], idx: bi, px: p.x, py: p.y, mode: hit.mode };
    if (tip) {
      tip.hidden = false;
      tip.innerHTML = `<b>${esc(panel.title || hit.panelId || '')}</b><br>${esc(panel.xLabel || 'x')} = <b>${fmtNum(hit.xs[bi], 4)}</b>${panel.xUnit ? ' ' + esc(panel.xUnit) : ''}` +
        rows.map(([nmm, v, c]) => `<br><span style="color:${c}">■</span> ${esc(nmm)}：${v === null || v === undefined || !isFinite(v) ? '—' : fmtNum(v, 5)}`).join('');
      tip.style.left = Math.min(Math.max(6, p.x + 14), Math.max(20, cv.clientWidth - 250)) + 'px';
      tip.style.top = Math.min(Math.max(6, p.y + 10), Math.max(20, cv.clientHeight - 130)) + 'px';
    }
    drawAttrChart();
  });
  cv.addEventListener('mouseleave', () => { A.chartHover = null; const tip = $('#attrChartTip'); if (tip) tip.hidden = true; drawAttrChart(); });
  cv.addEventListener('click', async (ev) => {
    const p = local(ev);
    const lh = (A.legendHits || []).find((g) => p.x >= g.x0 && p.x <= g.x1 && p.y >= g.y0 && p.y <= g.y1);
    if (lh && lh.key) {
      if (A.hidSeries.has(lh.key)) A.hidSeries.delete(lh.key); else A.hidSeries.add(lh.key);
      toast((A.hidSeries.has(lh.key) ? '隐藏' : '显示') + '系列：' + lh.key.split('|')[1]);
      drawAttrChart(); return;
    }
    if (!A.res || !A.res.panels) return;
    const hit = (A.panelGeom || []).find((gg) => p.x >= gg.L && p.x <= gg.L + gg.pw && p.y >= gg.T && p.y <= gg.T + gg.ph);
    if (!hit || hit.type !== 'heat') return;
    const panel = hit.panel;
    if (hit.id === 'stft') {
      const col = Math.max(0, Math.min(hit.cols - 1, Math.floor((p.x - hit.L) / (hit.pw / Math.max(1, hit.cols)))));
      A.params.t_sel = +(col / Math.max(1, hit.cols - 1)).toFixed(4);
      toast('STFT 定位：列 ' + col + ' → t_sel=' + A.params.t_sel);
      await attrCompute('stft-click'); drawAllAttr();
    } else if (hit.id === 'slice') {
      const row = Math.max(0, Math.min(hit.rows - 1, Math.floor((p.y - hit.T) / (hit.ph / Math.max(1, hit.rows)))));
      const col = Math.max(0, Math.min(hit.cols - 1, Math.floor((p.x - hit.L) / (hit.pw / Math.max(1, hit.cols)))));
      A.params.il = row + 2; A.params.xl = col + 2;
      toast('相干空间中心（原 9×9 网格）：inline ' + (row + 2) + ' / crossline ' + (col + 2));
      await attrCompute('coh-click'); drawAllAttr();
    }
  });
}
/* ---------------- 头部信息 / 方法列表 / 检索 ---------------- */
function renderAttrHeader() {
  const el = $('#attrHead'); if (!el) return;
  const m = methodMeta(A.mid); const w = A.rowMap[A.row];
  const src = A.source === 'real' ? '真实数据（official_clean_days dev）' : '合成实验（独立标注，非真实样本）';
  el.innerHTML = `
    <span class="ah-item"><b>${esc(m ? m.name : '')}</b>${A.params.sub && A.mid === 'transform' ? ' · ' + (A.params.sub === 'stft' ? 'STFT 时频' : '反褶积') : ''}</span>
    <span class="ah-item">${A.source === 'real' ? ('样本 <b class="mono">#' + A.row + '</b> · ' + esc(w ? w.station : '?') + ' · ' + esc(w ? (KIND_SHORT[w.kind] || w.kind) : '') + ' · P/S ' + (w && w.P >= 0 ? (w.P / 100).toFixed(2) + ' s' : '—') + '/' + (w && w.S >= 0 ? (w.S / 100).toFixed(2) + ' s' : '—')) : '合成：<b>seed=42</b> · P=200/S=400'}</span>
    <span class="ah-item">通道 <b>${esc(A.channel)}</b> · fs <b>${A.source === 'real' ? 100 : 100} Hz</b> · ${A.source === 'real' ? '6000 点/60 s · ZNE' : (A.mid === 'coherence' ? '9×9×600 网格' : A.mid === 'avo' ? '7×600 角道集' : '600 点/6 s')}</span>
    <span class="ah-item">单位：${esc((A.res && A.res.meta && A.res.meta.unit) || '—')}</span>
    <span class="ah-item tag ${A.source === 'real' ? 'real' : 'sim'}">${esc(src)}</span>
    <span class="ah-item mono" style="font-size:10.5px;color:var(--faint)">数据 ${esc((A.res && A.res.dataVersion) || (A.meta && A.meta.dataVersion.devSha) || '')} · 算法 ${esc((A.res && A.res.algorithmVersion) || (A.meta && A.meta.algorithmVersion) || '')}</span>`;
}
function renderAttrMethods() {
  const box = $('#attrMethods'); if (!box) return;
  box.innerHTML = A.methods.map((m, i) => {
    const realOk = A.source === 'real' ? m.real : true;
    const badge = A.source === 'real' ? (m.real ? '<span class="tag pass">真实可用</span>' : '<span class="tag sim">真实缺条件</span>') : '<span class="tag hist">合成</span>';
    const sub = m.id === 'transform' && A.mid === 'transform' && A.params.sub ? ' · ' + (A.params.sub === 'stft' ? 'STFT' : '反褶积') : '';
    return `<button class="am-item ${m.id === A.mid ? 'on' : ''}" data-mid="${m.id}"><span class="am-no">${i + 1}</span><span class="am-name">${esc(m.name)}${sub}</span>${badge}</button>`;
  }).join('');
  box.querySelectorAll('.am-item').forEach((b) => b.addEventListener('click', () => attrSelectMethod(b.dataset.mid)));
  // transform 子页切换
  const subBox = $('#attrSubTabs');
  if (subBox) {
    if (A.mid === 'transform') {
      subBox.hidden = false;
      subBox.innerHTML = [['stft', 'STFT 时频'], ['deconv', '反褶积']].map(([k, t]) => `<button class="btn small ${A.params.sub === k ? 'primary' : ''}" data-sub="${k}">${t}</button>`).join('');
      subBox.querySelectorAll('button').forEach((b) => b.addEventListener('click', async () => { A.params.sub = b.dataset.sub; await attrCompute('sub'); drawAllAttr(); }));
    } else { subBox.hidden = true; subBox.innerHTML = ''; }
  }
}
function renderAttrSource() {
  const box = $('#attrSourceBtns'); if (!box) return;
  box.querySelectorAll('button').forEach((b) => {
    b.classList.toggle('primary', b.dataset.src === A.source);
    b.onclick = async () => {
      if (b.dataset.src === A.source) return;
      attrTogglePlay(false); attrStopScanPlay();
      A.source = b.dataset.src; A.refLock = null; A.scan = null; A.waveZoom = null; A.selTau = null; A.frameIdx = 0; A.customGrid = null; A.cmpRes = null; A.hidSeries.clear();
      if (A.source === 'synthetic') { A.row = 0; } else if (!A.rowMap[A.row]) { A.row = 93; }
      A.grid = null; A.frames = [];
      await attrCompute('source'); drawAllAttr();
    };
  });
  const info = $('#attrDatasetInfo');
  if (info) info.innerHTML = A.source === 'real'
    ? `开发集 <b>650</b> 窗 × 3 分量 = 1950 条记录 · ZNE · 100 Hz · 60 s/6000 点 · 窗口索引上限 650<br>数据版本 <span class="mono">${esc(A.meta.dataVersion.devSha)}</span> · 原始 5998 窗留在 sjg`
    : `合成实验 synthetic-v2（seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 网格含已知错位界面行 4–5 · t≥350 +5 点）· 可运行全部 11 种方法<br>合成结果单独标注，不混入真实样本结论`;
  const nav = $('#attrSampleNav');
  if (nav) {
    nav.style.display = A.source === 'real' ? '' : 'none';
    const w = A.rowMap[A.row];
    nav.innerHTML = `<button class="btn small" id="asPrev">‹ 上一窗</button><span class="as-pos mono">#${A.row} · ${esc(w ? w.station + ' · ' + (KIND_SHORT[w.kind] || w.kind) : '')}</span><button class="btn small" id="asNext">下一窗 ›</button>`;
    $('#asPrev').onclick = () => attrOpenRow(A.attrNeighbor(-1));
    $('#asNext').onclick = () => attrOpenRow(A.attrNeighbor(1));
  }
}
A.attrNeighbor = function (d) {
  const rows = A.winList.map((w) => w.row); const i = rows.indexOf(A.row); if (i < 0) return A.row;
  return rows[Math.max(0, Math.min(rows.length - 1, i + d))];
};
async function attrOpenRow(row) {
  row = Number(row); if (!A.rowMap[row]) { toast('行号不在开发集索引中：' + row, 'err'); return; }
  attrTogglePlay(false); attrStopScanPlay();
  A.source = 'real'; A.row = row; A.waveZoom = null; A.selTau = null; A.scan = null; A.cmpRes = null; A.customGrid = null;
  const w = A.rowMap[row];
  await attrRecomputeFrames();
  const pick = w.P >= 0 ? w.P : (w.S >= 0 ? w.S : null);
  A.frameIdx = pick != null ? attrFrameContaining(pick) : 0;
  const f = A.frames[A.frameIdx]; A.start = f[0]; A.end = f[1];
  await attrCompute('row'); drawAllAttr();
}
async function attrRecomputeFrames() {
  const m = methodMeta(A.mid); const L = A.source === 'real' ? 6000 : 600;
  let grid;
  if (m.frames === 'single' || (A.mid === 'transform' && A.params.sub === 'deconv')) grid = { mode: 'single', width: L, step: L, total: 1, length: L };
  else if (A.mid === 'coherence') grid = { mode: 'time', width: Math.round(Number(A.params.width) || 21), step: 5, total: 0, length: 600 };
  else {
    let w = Math.round(m.frame.width * 100), st = Math.round(m.frame.step * 100);
    if (A.customGrid && A.customGrid.width >= 10 && A.customGrid.step >= 1) { w = Math.round(A.customGrid.width); st = Math.round(A.customGrid.step); }
    if (st > w) st = w;
    grid = { mode: 'time', width: Math.max(1, Math.min(w, L)), step: Math.max(1, Math.min(st, w)), total: 0, length: L };
  }
  A.grid = grid;
  A.frames = grid.mode === 'single' ? [[0, grid.length]] : attrRanges(0, grid.length, grid.width, grid.step);
  A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, A.frameIdx));
  const f = A.frames[A.frameIdx] || [0, L]; A.start = f[0]; A.end = f[1];
}
function attrPickFrame(mid) {
  if (A.source !== 'real') {
    const w0 = A.rowMap[A.row];
    if (mid === 'snr') {
      const P = 200, S = 400, pick = (A.params.phase === 'S' ? S : P);
      const sig = Math.round((A.params.sig_s || 1) * 100), noise = Math.round((A.params.noise_s || 1) * 100), gap = Math.round((A.params.gap_s || 0.2) * 100);
      for (let k = 0; k < A.frames.length; k++) { const f = A.frames[k]; if (f[0] <= pick - gap - noise && f[1] >= pick + sig) return k; }
      return attrFrameContaining(pick);
    }
    if (mid === 'coherence') return attrFrameContaining(330);
    return -1;
  }
  const w = A.rowMap[A.row]; if (!w) return -1;
  if (mid === 'snr') {
    const pick = A.params.phase === 'S' ? w.S : w.P;
    if (pick == null || pick < 0) return -1;
    const sig = Math.round((A.params.sig_s || 1) * 100), noise = Math.round((A.params.noise_s || 1) * 100), gap = Math.round((A.params.gap_s || 0.2) * 100);
    for (let k = 0; k < A.frames.length; k++) { const f = A.frames[k]; if (f[0] <= pick - gap - noise && f[1] >= pick + sig) return k; }
    return attrFrameContaining(pick);
  }
  const pick = w.P >= 0 ? w.P : (w.S >= 0 ? w.S : null);
  return pick != null ? attrFrameContaining(pick) : -1;
}
async function attrSelectMethod(mid, silent) {
  attrTogglePlay(false);
  attrStopScanPlay();
  const m = methodMeta(mid); if (!m) return;
  A.mid = mid; A.scan = null; A.scanParam = ''; A.scanVals = '';
  A.params = Object.fromEntries(m.params.map((p) => [p.key, p.default]));
  A.grid = null; A.customGrid = null; A.cmpRes = null; A.hidSeries.clear(); A.axisFix = false; A._axis = null;
  if (!silent) {
    await attrRecomputeFrames();
    const k = attrPickFrame(mid);
    if (k >= 0) { A.frameIdx = k; const f = A.frames[k]; A.start = f[0]; A.end = f[1]; }
    await attrCompute('method'); drawAllAttr();
  }
}
function renderAttrSearch() {
  const box = $('#attrSearchRes'); if (!box) return;
  const r = A.search.res;
  if (!r) { box.innerHTML = '<div class="hint">输入中文请求或选择条件后点“检索”。</div>'; return; }
  const rows = (r.hits || []).map((h) => `<button class="as-item" data-row="${h.row}" data-ch="${h.channel}">
      <span class="as-top"><b class="mono">${h.row}</b> ${esc(h.station || '')} <span class="sample-kind ${h.kind === 'background' ? 'bg' : 'ev'}">${esc(KIND_SHORT[h.kind] || h.kind)}</span></span>
      <span class="as-meta">${h.channel} 分量 · ${esc(h.metrics.snr_phase)} SNR ${h.metrics.snr_db != null ? h.metrics.snr_db : '—'} dB · 主频 ${h.metrics.dominant_hz != null ? h.metrics.dominant_hz : '—'} Hz · 分辨 ${h.metrics.resolution_s != null ? h.metrics.resolution_s : '—'} s</span></button>`).join('');
  box.innerHTML = `<div class="hint">命中 <b>${r.total}</b> / 索引 ${r.indexed}（缺通道 ${r.missing_channel}）· 显示 ${r.returned} 条${r.notes && r.notes.length ? ' · 条件：' + esc(r.notes.join('；')) : ''}</div>
    <div class="as-list">${rows || '<div class="empty">零条命中</div>'}</div>
    ${r.total === 0 ? '<div class="hint">可放宽条件（去掉 max_db / verdict）再检索。</div>' : ''}`;
  box.querySelectorAll('.as-item').forEach((b) => b.addEventListener('click', async () => {
    A.channel = b.dataset.ch || A.channel; await attrOpenRow(b.dataset.row);
  }));
}
async function attrRunSearch() {
  const s = A.search;
  const filters = {};
  if (s.channel) filters.channel = s.channel; if (s.phase) filters.phase = s.phase;
  if (s.kind) filters.kind = s.kind; if (s.verdict) filters.verdict = s.verdict;
  if (s.max_db !== '' && isFinite(Number(s.max_db))) filters.max_db = Number(s.max_db);
  filters.limit = 30;
  try {
    const r = await api('/api/attr/search', { method: 'POST', body: { filters, q: s.q || '' } });
    if (!r.ok) { toast('检索失败：' + (r.error || ''), 'err'); return; }
    A.search.res = r; renderAttrSearch();
  } catch (e) { toast('检索失败：' + e.message, 'err'); }
}

/* ---------------- 导出 ---------------- */
function composeAttrExport() {
  // 输出：主图 PNG（含波形）+ CSV + HTML 报告
  const res = A.res; if (!res) { toast('暂无结果可导出', 'err'); return null; }
  const m = methodMeta(A.mid);
  const cv = $('#attrChart'), wv = $('#attrWave');
  const off = document.createElement('canvas'); const dpr = 2;
  const W = 1400, H1 = 300, H2 = Math.max(360, cv.height / (window.devicePixelRatio || 1));
  off.width = W * dpr; off.height = (H1 + 30 + H2 + 90) * dpr; const ctx = off.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, W, H1 + 30 + H2 + 90);
  ctx.fillStyle = '#17283B'; ctx.font = '700 14px "Microsoft YaHei",sans-serif';
  const w = A.rowMap[A.row];
  ctx.fillText('泸定地震属性 · ' + m.name + (A.mid === 'transform' ? (A.params.sub === 'stft' ? ' / STFT' : ' / 反褶积') : '') + ' · ' + (A.source === 'real' ? '真实数据 #' + A.row + ' ' + (w ? w.station : '') + ' ' + (w ? 'P/S ' + (w.P >= 0 ? (w.P / 100).toFixed(2) : '—') + '/' + (w.S >= 0 ? (w.S / 100).toFixed(2) + ' s' : '—') : '') : '合成实验（seed=42）'), 18, 22);
  ctx.fillStyle = '#50647A'; ctx.font = '12px Consolas,monospace';
  ctx.fillText('帧 [' + A.start + ', ' + A.end + ') = ' + (A.start / 100).toFixed(2) + '–' + (A.end / 100).toFixed(2) + ' s · 通道 ' + A.channel + ' · 数据 ' + res.dataVersion + ' · 算法 ' + res.algorithmVersion + ' · 参数 ' + JSON.stringify(A.params), 18, 40);
  ctx.drawImage(wv, 14, 50, W - 28, H1);
  ctx.drawImage(cv, 14, 50 + H1 + 16, W - 28, H2);
  ctx.fillStyle = '#50647A'; ctx.font = '12.5px "Microsoft YaHei",sans-serif';
  const notes = (res.notes || []).concat(A.refLock ? ['参考帧：[' + A.refLock.frame[0] + ', ' + A.refLock.frame[1] + ')，对比方式 ' + A.compare] : []);
  notes.slice(0, 4).forEach((n, i) => ctx.fillText('· ' + n.slice(0, 120), 18, 60 + H1 + 16 + H2 + 18 + i * 16));
  ctx.fillText('图上降采样：波形 min/max 保峰桶；曲线均值桶（≤700 点）；指标与 CSV 为全分辨率。', 18, 60 + H1 + 16 + H2 + 84);
  return off;
}
async function attrExport(kind) {
  const res = A.res; if (!res) { toast('暂无结果可导出', 'err'); return; }
  const m = methodMeta(A.mid); const tag = A.source === 'real' ? 'row' + A.row : 'synth';
  const base = `attr_${A.mid}${A.mid === 'transform' ? '_' + A.params.sub : ''}_${tag}_${A.channel}_f${A.frameIdx + 1}`;
  if (kind === 'png') {
    const off = composeAttrExport(); off.toBlob((b) => { download(base + '.png', b); toast('PNG 已导出（含原波形、结果、参数、帧、版本）', 'ok'); });
  } else if (kind === 'csv') {
    try {
      const payload = { source: A.source, method: A.mid, channel: A.channel, start: A.start, end: A.end, params: Object.assign({}, A.params) };
      if (A.source === 'real') payload.row = A.row;
      if (A.mid === 'transform') payload.sub = A.params.sub;
      const r = await api('/api/attr/csv', { method: 'POST', body: payload });
      if (r && r.ok && r.csv) {
        download(r.filename, new Blob(['\ufeff' + r.csv], { type: 'text/csv;charset=utf-8' }));
        toast('CSV 已导出（服务端全分辨率：原始波形逐采样 + 面板数组 + 指标 + 版本）', 'ok');
        return;
      }
      toast('服务端 CSV 失败，改用本地降采样 CSV：' + ((r && r.error) || ''), 'err');
    } catch (e) { toast('服务端 CSV 请求失败，改用本地降采样：' + e.message, 'err'); }
    const lines = ['# method=' + A.mid + ' source=' + A.source + ' row=' + (A.source === 'real' ? A.row : '') + ' channel=' + A.channel + ' frame=[' + A.start + ',' + A.end + ') params=' + JSON.stringify(A.params) + ' dataVersion=' + res.dataVersion + ' algo=' + res.algorithmVersion + ' (本地降采样回退：曲线为图上点)'];
    (res.panels || []).forEach((p) => {
      if (p.type === 'line' && p.x && (p.series || []).length) {
        lines.push('# panel=' + p.id + ' xLabel=' + (p.xLabel || '') + ' (' + (p.xUnit || '') + ')');
        const refP = A.refLock && A.refLock.res && A.refLock.res.panels ? A.refLock.res.panels.find((q) => q.id === p.id) : null;
        lines.push('x,' + p.series.map((s) => s.name).join(',') + (refP ? ',' + p.series.map((s) => s.name + '_ref').join(',') : ''));
        for (let i = 0; i < p.x.length; i++) {
          const row = [p.x[i]]; p.series.forEach((s) => row.push(s.data ? s.data[i] : ''));
          if (refP && refP.series) refP.series.forEach((s) => row.push(s.data ? s.data[i] : ''));
          lines.push(row.join(','));
        }
      } else if (p.type === 'bars' && p.series && p.x) {
        lines.push('# panel=' + p.id + ' xLabel=' + (p.xLabel || ''));
        lines.push('x,' + (p.series[0].name || 'value'));
        p.x.forEach((xv, i) => lines.push([xv, p.series[0].data[i]].join(',')));
      } else if ((p.type === 'scatter' || p.type === 'heat') && p.series) {
        lines.push('# panel=' + p.id + ' points'); lines.push('x,y');
        p.series.forEach((s) => (s.points || []).forEach((pt) => lines.push([pt[0], pt[1] === null ? '' : pt[1]].join(','))));
      }
    });
    lines.push('# metrics=' + JSON.stringify(res.metrics || {}).replace(/,/g, ';'));
    download(base + '.csv', new Blob(['\ufeff' + lines.join('\n')], { type: 'text/csv;charset=utf-8' }));
  } else if (kind === 'html') {
    const img = composeAttrExport().toDataURL('image/png');
    const mrows = Object.entries(res.metrics || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(typeof v === 'object' ? JSON.stringify(v) : v)}</td></tr>`).join('');
    const html = `<!doctype html><meta charset="utf-8"><title>地震属性报告 · ${esc(m.name)}</title>
<style>body{font-family:"Microsoft YaHei",sans-serif;margin:24px auto;max-width:1240px;padding:0 16px;color:#17283B;font-size:13px} h1{font-size:19px} table{border-collapse:collapse;width:100%} td,th{border:1px solid #DCE5ED;padding:4px 8px;text-align:left;font-size:12px} th{background:#F4F7FA} img{width:100%;border:1px solid #DCE5ED;border-radius:8px} code{font-family:Consolas,monospace}</style>
<h1>泸定地震属性分析报告 · ${esc(m.name)}${A.mid === 'transform' ? ' / ' + esc(A.params.sub) : ''}</h1>
<p>来源：${A.source === 'real' ? '真实开发集窗 #' + A.row + '（' + esc(A.rowMap[A.row] ? A.rowMap[A.row].station : '') + '）' : '合成实验（synthetic-v3，seed=42，非真实样本）'} · 通道 ${esc(A.channel)} · 帧 [${A.start}, ${A.end}) = ${(A.start / 100).toFixed(2)}–${(A.end / 100).toFixed(2)} s · 数据版本 <code>${esc(res.dataVersion)}</code> · 算法 <code>${esc(res.algorithmVersion)}</code></p>
<p>参数：<code>${esc(JSON.stringify(A.params))}</code>${A.refLock ? ' · 参考帧 [' + A.refLock.frame[0] + ', ' + A.refLock.frame[1] + ') · 对比 ' + A.compare : ''}${A.cmpCh.length ? ' · 通道对比 ' + esc(A.cmpCh.join(',')) : ''}</p>
<img src="${img}" alt="结果图">
<h2 style="font-size:14px">指标（全分辨率计算）</h2><table><tr><th>指标</th><th>值</th></tr>${mrows}</table>
<h2 style="font-size:14px">说明与质量提示</h2><ul>${(res.notes || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
<p style="color:#50647A">图上降采样：波形 min/max 保峰桶、曲线均值桶（≤700 点）；指标与「CSV 导出」中的原始波形逐采样/面板数组为全分辨率。帧格：宽 ${A.grid ? A.grid.width : ''} 点 / 步 ${A.grid ? A.grid.step : ''} 点 · 帧数 ${A.frames.length}${A.refLock ? ' · 参考状态=' + (A.refLock.res ? A.refLock.res.status : '') : ''}</p>`;
    download(base + '.html', new Blob([html], { type: 'text/html;charset=utf-8' }));
    toast('HTML 报告已导出（含图、参数、帧、指标、版本）', 'ok');
  }
}
/* ---------------- 主渲染 ---------------- */
function drawAllAttr() {
  if (!A.init) return;
  syncCmpBtns();
  renderAttrHeader(); renderAttrSource(); renderAttrMethods(); renderAttrParams(); renderAttrSearch();
  drawAttrStatus(); drawAttrFrameBar(); drawAttrWave(); drawAttrChart();
  if (A.scan) drawScanResult();
  attrUpdateHash();
}
function syncCmpBtns() {
  $$('#attrCmpChBtns button').forEach((b) => {
    const ch = b.dataset.ch;
    b.classList.toggle('primary', ch === A.channel || A.cmpCh.includes(ch));
    b.title = ch === A.channel ? '当前通道（自动包含）' : (A.cmpCh.includes(ch) ? '已加入对比，点击移除' : '加入同窗同参数对比');
  });
  $$('#attrChannelBtns button').forEach((b) => b.classList.toggle('primary', b.dataset.ch === A.channel));
}
function attachAttrEvents() {
  if (A._bound) return; A._bound = true;
  attachAttrWaveEvents(); attachAttrChartEvents();
  const bind = (id, ev, fn) => { const n = $(id); if (n) n.addEventListener(ev, fn); };
  // 源切换
  $('#attrSourceBtns') && $$('#attrSourceBtns button').forEach((b) => { b.dataset.bound = '1'; });
  // 通道
  $$('#attrChannelBtns button').forEach((b) => b.addEventListener('click', async () => {
    if (b.dataset.ch === A.channel) return; attrTogglePlay(false); A.channel = b.dataset.ch; A.scan = null; A.cmpRes = null;
    $$('#attrChannelBtns button').forEach((x) => x.classList.toggle('primary', x.dataset.ch === A.channel));
    await attrCompute('channel'); drawAllAttr();
  }));
  // 检索
  const sb = $('#attrSearchBtn'); if (sb) sb.addEventListener('click', () => {
    A.search.q = ($('#attrQ').value || '').trim(); A.search.channel = $('#attrFChannel').value; A.search.phase = $('#attrFPhase').value;
    A.search.kind = $('#attrFKind').value; A.search.verdict = $('#attrFVerdict').value; A.search.max_db = $('#attrFDb').value;
    A.winList = A.windows.slice();
    if (A.search.channel) A.winList = A.winList.filter((w) => true);
    attrRunSearch();
  });
  const rb = $('#attrQ'); if (rb) rb.addEventListener('keydown', (e) => { if (e.key === 'Enter') { const b = $('#attrSearchBtn'); if (b) b.click(); } });
  // 导出
  ['png', 'csv', 'html'].forEach((k) => { const b = $('#attrExp_' + k); if (b) b.addEventListener('click', () => attrExport(k)); });
  // 复制当前状态链接（可恢复样本/方法/帧/参考帧/参数/对比）
  const cl = $('#attrCopyLink'); if (cl) cl.addEventListener('click', attrCopyLink);
  // 通道对比（同方法/同窗/同参数）
  $$('#attrCmpChBtns button').forEach((b) => b.addEventListener('click', async () => {
    const ch = b.dataset.ch;
    if (ch === A.channel) { toast('当前通道已在图中；请选择其它通道做对比'); return; }
    const i = A.cmpCh.indexOf(ch); if (i >= 0) A.cmpCh.splice(i, 1); else A.cmpCh.push(ch);
    await attrComputeCmp(A.token); drawAllAttr();
  }));
  // 专注展示
  const fb = $('#attrFocus'); if (fb) fb.addEventListener('click', () => {
    const on = !document.body.classList.contains('attr-focus');
    document.body.classList.toggle('attr-focus', on);
    setTimeout(() => { drawAttrWave(); drawAttrChart(); }, 80);
  });
  // 窄屏参数抽屉
  const db = $('#attrDrawerBtn'); if (db) db.addEventListener('click', () => { const p = document.querySelector('.attr-right'); if (p) p.classList.toggle('open'); });
  // 分隔条（左/右宽度）
  $$('.attr-vsplit').forEach((sp) => {
    sp.addEventListener('pointerdown', (e) => {
      e.preventDefault(); const side = sp.dataset.side; const wrap = document.querySelector('.attr-wrap'); if (!wrap) return;
      const startX = e.clientX; const cur = parseFloat(getComputedStyle(wrap).getPropertyValue(side === 'left' ? '--attr-left' : '--attr-right')) || (side === 'left' ? 210 : 290);
      const move = (ev) => {
        let wpx = cur + (side === 'left' ? (ev.clientX - startX) : (startX - ev.clientX));
        wpx = Math.max(side === 'left' ? 170 : 230, Math.min(side === 'left' ? 340 : 420, wpx));
        wrap.style.setProperty(side === 'left' ? '--attr-left' : '--attr-right', wpx + 'px');
        drawAttrWave(); drawAttrChart();
      };
      const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); };
      window.addEventListener('pointermove', move); window.addEventListener('pointerup', up);
    });
  });
}
/* 键盘：←/→ 帧、空格播放、Esc 退出专注 */
window.addEventListener('keydown', (e) => {
  if (typeof S === 'undefined' || S.tab !== 'attr' || !A.init) return;
  const tag = (e.target && e.target.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
  if (e.key === 'ArrowLeft') { e.preventDefault(); attrTogglePlay(false); attrSetFrame(A.frameIdx - 1); }
  else if (e.key === 'ArrowRight') { e.preventDefault(); attrTogglePlay(false); attrSetFrame(A.frameIdx + 1); }
  else if (e.key === ' ') { e.preventDefault(); attrTogglePlay(); }
  else if (e.key === 'Escape' && document.body.classList.contains('attr-focus')) { document.body.classList.remove('attr-focus'); setTimeout(() => { drawAttrWave(); drawAttrChart(); }, 60); }
});

/* 深链自动打开：URL 带 #attr= 时自动切到「地震属性」页并恢复状态 */
(function attrAutoOpenFromHash() {
  if (typeof window === 'undefined') return;
  let tries = 0;
  const timer = setInterval(() => {
    tries++;
    try {
      if (/#attr=|&attr=/.test(location.hash) && !A.init) {
        const btn = document.querySelector('#tabbar .tab[data-tab="attr"]');
        if (btn) btn.click();
      }
      if (A.init || tries > 40) clearInterval(timer);
    } catch (e) { if (tries > 40) clearInterval(timer); }
  }, 300);
})();

/* 同页 hash 变化（已打开页面切到另一个 #attr= 链接）时重新应用状态 */
window.addEventListener('hashchange', () => {
  if (!A.init) return;
  const st = attrParseHash(); if (!st) return;
  if (st.s) A.source = st.s === 's' ? 'synthetic' : 'real';
  if (st.row && A.rowMap[st.row]) A.row = Number(st.row);
  if (['Z','N','E'].includes(st.ch)) A.channel = st.ch;
  if (st.m && methodMeta(st.m)) A.mid = st.m;
  A.params = attrSanitizeParams(A.mid, st.p || {});
  A.compare = ['overlay', 'diff', 'side'].includes(st.cmp) ? st.cmp : 'overlay';
  A.cmpCh = Array.isArray(st.cmpch) ? st.cmpch.filter((c) => ['Z','N','E'].includes(c)) : [];
  A.customGrid = null; A.grid = null; A.cmpRes = null;
  attrStopScanPlay(); attrTogglePlay(false);
  attrRecomputeFrames().then(async () => {
    A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, Number(st.f) || 0));
    const f = A.frames[A.frameIdx]; A.start = f[0]; A.end = f[1];
    A.refLock = (st.lock && Array.isArray(st.lock.frame)) ? { frame: st.lock.frame.slice(), frameIdx: Number(st.lock.f) || 0, res: null, snapshotKey: null, snapshot: null } : null;
    await attrCompute('hash'); drawAllAttr();
  });
});
