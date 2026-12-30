# -*- coding: utf-8 -*-
"""Batch2 前端补强：URL 状态/复制链接、主图悬停读数+图例显隐、固定坐标、通道对比、CSV 走服务端全分辨率、
   SNR 色带拖动、自定义帧宽/步长、参数扫描播放、AVO 摆动道集/取样点、相干高亮。"""
import io
import re

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p = base + r'\web\app_attr.js'
s = io.open(p, encoding='utf-8').read()

def replace_func(name, new_text, kind='function'):
    global s
    pat = ('\nfunction %s(' % name) if kind == 'function' else ('\nasync function %s(' % name)
    i = s.find(pat)
    if i < 0:
        i = s.find('\nA.%s = function' % name)
    if i < 0:
        if ('function %s(' % name) in s:
            i = s.index('\nfunction %s(' % name) if ('\nfunction %s(' % name) in s else s.index('function %s(' % name) - 1
            i = s.index('function %s(' % name)
        else:
            raise SystemExit('function not found: ' + name)
    else:
        i += 1
    m = re.search(r'\n(?:async function |function |A\.attrNeighbor|/\* -)', s[i + 10:])
    if not m:
        raise SystemExit('end not found: ' + name)
    j = i + 10 + m.start() + 1
    s = s[:i] + new_text.rstrip('\n') + '\n' + s[j:]
    print('replaced', name)

def rep(a, b, optional=False):
    global s
    if a not in s:
        if optional:
            print('SKIP pattern:', a[:70]); return
        raise SystemExit('MISSING: ' + a[:120])
    s = s.replace(a, b, 1)

# ---------- 状态字段 ----------
rep("  init: false, lastWave: null, panelGeom: [], reqCount: 0, cacheHits: 0, cacheMiss: 0, log: [],",
    "  init: false, lastWave: null, panelGeom: [], reqCount: 0, cacheHits: 0, cacheMiss: 0, log: [],\n"
    "  cmpCh: [], cmpRes: null, hidSeries: new Set(), axisFix: false, _axis: null, customGrid: null,\n"
    "  dragBand: null, dragBandMoved: false, snrBandGeom: null, chartHover: null, legendHits: [], lineGeoms: [],\n"
    "  scanPlaying: false, scanTimer: null, _restore: null,")
rep("const KIND_SHORT = { event: '事件窗', background: '背景窗', unknown: '未知' };",
    "const KIND_SHORT = { event: '事件窗', background: '背景窗', unknown: '未知' };\nconst CHCOL = { Z: '#2455C3', N: '#0E7A5F', E: '#B4671A' };")

# ---------- attrInit ----------
replace_func('attrInit', r'''async function attrInit() {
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
}''', 'async')

# ---------- attrCompute ----------
replace_func('attrCompute', r'''async function attrCompute(reason) {
  const token = ++A.token;
  if (A.ctrl) { try { A.ctrl.abort(); } catch (e) { } }
  A.ctrl = new AbortController();
  A.loading = true; A.error = null; drawAttrStatus();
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
''', 'async')

# ---------- attrEnsureRef stays; attrTogglePlay adds nothing ----------

# ---------- drawScanResult: add play button ----------
replace_func('drawScanResult', r'''function drawScanResult() {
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
}''')

# ---------- drawAttrFrameBar ----------
replace_func('drawAttrFrameBar', r'''function drawAttrFrameBar() {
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
}''')

# ---------- attachAttrWaveEvents ----------
replace_func('attachAttrWaveEvents', r'''function attachAttrWaveEvents() {
  const cv = $('#attrWave'); if (!cv || cv._bound) return; cv._bound = true;
  const local = (ev) => { const r = cv.getBoundingClientRect(); return { x: ev.clientX - r.left, y: ev.clientY - r.top }; };
  const pxToSample = (g, px) => g.z0 + (px - g.L) / (g.W - g.L - g.R) * (g.z1 - g.z0);
  cv.addEventListener('mousemove', (ev) => {
    const g = A.waveGeom; if (!g) return; const p = local(ev);
    if (A.dragBand) {   // 拖动 SNR 噪声/信号窗边界
      const s = Math.max(0, Math.min(g.Lsamp, pxToSample(g, p.x)));
      const t = Math.round(s / g.fs * 100) / 100;
      A.params['m_' + A.dragBand.key + (A.dragBand.edge === '0' ? '0' : '1')] = t;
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
}''')

io.open(p, 'w', encoding='utf-8').write(s)
print('part1 written, len', len(s))
