# -*- coding: utf-8 -*-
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
        raise SystemExit('function not found: ' + name)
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

# ---------- drawAttrWave: SNR bands (draggable preview + geometry) ----------
old_band = """  // SNR：信号窗/噪声窗高亮
  const ov = A.res && A.mode !== undefined ? A.res.wave_overlay : null;
  if (ov && ov.noise && ov.signal) {
    const sh = H - T - B;
    [[ov.noise, 'rgba(120,132,150,.16)', '噪声窗'], [ov.signal, 'rgba(0,124,145,.18)', '信号窗 ' + (ov.label || '')]].forEach(([win, fill, lab]) => {
      const xa = Math.max(L, X(win[0] * fs)), xb = Math.min(W - R, X(win[1] * fs));
      if (xb > xa) { ctx.fillStyle = fill; ctx.fillRect(xa, T - 2, xb - xa, sh + 4); ctx.strokeStyle = 'rgba(23,40,59,.35)'; ctx.setLineDash([3, 2]); ctx.strokeRect(xa, T - 2, xb - xa, sh + 4); ctx.setLineDash([]); ctx.fillStyle = AC.ink2; ctx.font = '10px "Microsoft YaHei",sans-serif'; ctx.fillText(lab, xa + 2, T + 11); }
    });
  }"""
new_band = """  // SNR：信号窗/噪声窗高亮（可拖边；拖动时按手选参数实时预览）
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
        ctx.fillStyle = AC.ink2; ctx.font = '10px "Microsoft YaHei",sans-serif'; ctx.fillText(lab, xa + 2, T + 11);
        ctx.fillStyle = 'rgba(23,40,59,.55)'; ctx.fillRect(xa - 2, T - 2, 4, sh + 4); ctx.fillRect(xb - 2, T - 2, 4, sh + 4);
      }
    });
    A.snrBandGeom = geoms;
  }"""
rep(old_band, new_band)

# ---------- drawPanel ----------
replace_func('drawPanel', r'''function drawPanel(ctx, rect, panel, refPanel, mode) {
  const { x, y, w, h } = rect;
  ctx.save();
  ctx.fillStyle = '#fff'; ctx.fillRect(x, y, w, h);
  const L = x + 62, R = panel.type === 'heat' ? x + w - 62 : x + w - 12, T = y + 20, B = y + h - 24;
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
  let legendW = 0; ctx.font = '10px "Microsoft YaHei",sans-serif';
  lg.forEach((it) => { legendW += ctx.measureText(it.name).width + 24; });
  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif';
  const tmax = Math.max(40, (R - L) - legendW - 10); let ttl = title;
  while (ttl.length > 8 && ctx.measureText(ttl).width > tmax) ttl = ttl.slice(0, -2);
  if (ttl !== title) ttl += '…';
  ctx.fillText(ttl, x + 6, y + 13);
  let lx = R;
  for (let i = lg.length - 1; i >= 0; i--) {
    const it = lg[i]; ctx.font = '10px "Microsoft YaHei",sans-serif'; const tw = ctx.measureText(it.name).width;
    lx -= tw;
    ctx.globalAlpha = it.off ? 0.35 : 1; ctx.fillStyle = it.color; ctx.fillText(it.name, lx, y + 13);
    lx -= 14; ctx.strokeStyle = it.color; ctx.lineWidth = 2; ctx.setLineDash(it.dash ? [3, 2] : []); ctx.beginPath(); ctx.moveTo(lx, y + 9); ctx.lineTo(lx + 10, y + 9); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    if (it.key) A.legendHits.push({ x0: lx - 2, x1: lx + 12 + tw + 4, y0: y + 2, y1: y + 16, key: it.key });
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
  niceTicks(ylo, yhi, 4).forEach((tv) => { const yy = Y(tv); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(R, yy); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '10px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText(fmtTick(tv), L - 4, yy + 3); });
  niceTicks(xdom[0], xdom[1], 5).forEach((tv) => { const xx = X(tv); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '10px Consolas,monospace'; ctx.textAlign = 'center'; ctx.fillText(fmtTick(tv), xx, B + 11); });
  ctx.textAlign = 'left'; ctx.fillStyle = AC.faint; ctx.font = '10px "Microsoft YaHei",sans-serif';
  ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), R - 118, B + 20);
  ctx.save(); ctx.translate(x + 11, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.font = '10px "Microsoft YaHei",sans-serif'; ctx.fillStyle = AC.faint; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();
  ctx.strokeStyle = AC.line; ctx.beginPath(); ctx.moveTo(L, B); ctx.lineTo(R, B); ctx.moveTo(L, T); ctx.lineTo(L, B); ctx.stroke();
  (panel.bands || []).forEach((bd) => { const xa = X(bd.x0), xb = X(bd.x1); ctx.fillStyle = 'rgba(0,124,145,.08)'; ctx.fillRect(xa, T, xb - xa, ph); ctx.strokeStyle = 'rgba(0,124,145,.35)'; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(xa, T); ctx.lineTo(xa, B); ctx.moveTo(xb, T); ctx.lineTo(xb, B); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = AC.p; ctx.font = '10px "Microsoft YaHei",sans-serif'; if (bd.label) ctx.fillText(bd.label, Math.min(xa + 3, R - 80), T + 12); });
  if (panel.zeroLine && ylo < 0 && yhi > 0) { ctx.strokeStyle = '#B9C6D4'; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(L, Y(0)); ctx.lineTo(R, Y(0)); ctx.stroke(); ctx.setLineDash([]); }
  (panel.hlines || []).forEach((hh) => { const yy = Y(hh.y); ctx.strokeStyle = '#9FB0C4'; ctx.setLineDash([5, 4]); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(R, yy); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = AC.ink2; ctx.font = '10px "Microsoft YaHei",sans-serif'; ctx.fillText(hh.label || '', L + 4, yy - 3); });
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
      ctx.fillStyle = c; ctx.font = '10px "Microsoft YaHei",sans-serif'; const tw = ctx.measureText(mk.label).width;
      const lx2 = Math.min(Math.max(L + 2, xx + 3), R - tw - 2);
      if (Math.abs(lx2 - lastLx) < 70 && Math.abs(T + 22 - lastLy) < 2) mrow = (mrow + 1) % 3;
      const ly = T + 22 + mrow * 12; lastLx = lx2; lastLy = ly;
      if (ly < B - 2) ctx.fillText(mk.label, lx2, ly);
    }
  });
  if (A.res && A.res.panels) A.lineGeoms.push({ panelId: panel.id, L, T, pw, ph, xdom, ylo, yhi, xs, ser, refSer: overlayRef ? refSer : null, refX: overlayRef ? refX : null, diffMode, extra, mode });
  ctx.restore();
}''')

# ---------- drawGatherPanel ----------
replace_func('drawGatherPanel', r'''function drawGatherPanel(ctx, panel, refPanel, mode, L, T, pw, ph) {
  const traces = panel.traces || []; if (!traces.length) { ctx.restore(); return; }
  const nt = traces.length; const n = traces[0].length; const laneH = ph / nt;
  let mx = 1e-9; traces.forEach((tr) => tr.forEach((v) => { if (v !== null && v !== undefined) mx = Math.max(mx, Math.abs(v)); }));
  const ex = panel.excludedIdx || [];
  if (panel.pickIndex != null) {
    const px = L + (panel.pickIndex / Math.max(1, n - 1)) * pw;
    ctx.strokeStyle = AC.s; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(px, T); ctx.lineTo(px, T + ph); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = AC.s; ctx.font = '10px "Microsoft YaHei",sans-serif'; ctx.fillText(panel.pickLabel || ('取样点 ' + panel.pickIndex), Math.min(px + 4, L + pw - 100), T + 11);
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
    ctx.fillStyle = isEx ? '#A9B6C6' : (hi ? AC.blue : AC.ink2); ctx.font = '10px Consolas,monospace';
    ctx.fillText((panel.labels && panel.labels[ti]) || ('#' + (ti + 1)), L - 40, mid + 3);
  });
  ctx.fillStyle = AC.faint; ctx.font = '10px "Microsoft YaHei",sans-serif';
  const xs = panel.x || []; const xs0 = xs.length ? xs[0] : 0, xs1 = xs.length ? xs[xs.length - 1] : 1;
  ctx.fillText('t ' + fmtTick(xs0) + '–' + fmtTick(xs1) + ' s · 统一幅度 ±' + mx.toPrecision(3) + (ex.length ? ' · 灰=剔除/范围外' : ''), L + 4, T + ph + 13);
  ctx.restore();
}''')

# ---------- drawAttrChart ----------
replace_func('drawAttrChart', r'''function drawAttrChart() {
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
  ctx.font = '10px "Microsoft YaHei",sans-serif';
  let lx = 8; const ly = H - 3;
  const legend = [];
  if (A.refLock) { legend.push(['当前', AC.blue, false]); legend.push(['参考（虚线）', AC.ref, true]); } else legend.push(['当前', AC.blue, false]);
  if (A.cmpRes) Object.keys(A.cmpRes).forEach((ch) => { if (ch !== A.channel) legend.push([ch + ' 通道', CHCOL[ch] || '#0E7A5F', false]); });
  if (A.axisFix) legend.push(['固定坐标', AC.ink2, false]);
  legend.forEach(([t, c, dash]) => { ctx.strokeStyle = c; ctx.lineWidth = 2; ctx.setLineDash(dash ? [4, 3] : []); ctx.beginPath(); ctx.moveTo(lx, ly - 3); ctx.lineTo(lx + 18, ly - 3); ctx.stroke(); ctx.setLineDash([]); ctx.fillStyle = AC.ink2; ctx.fillText(t, lx + 22, ly); lx += 30 + ctx.measureText(t).width; });
}''')

# ---------- attachAttrChartEvents ----------
replace_func('attachAttrChartEvents', r'''function attachAttrChartEvents() {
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
}''')

# ---------- attrSelectMethod / attrOpenRow: reset customGrid/cmpRes/scanplay ----------
replace_func('attrSelectMethod', r'''async function attrSelectMethod(mid, silent) {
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
}''', 'async')

replace_func('attrOpenRow', r'''async function attrOpenRow(row) {
  row = Number(row); if (!A.rowMap[row]) { toast('行号不在开发集索引中：' + row, 'err'); return; }
  attrTogglePlay(false); attrStopScanPlay();
  A.source = 'real'; A.row = row; A.waveZoom = null; A.selTau = null; A.scan = null; A.cmpRes = null; A.customGrid = null;
  const w = A.rowMap[row];
  await attrRecomputeFrames();
  const pick = w.P >= 0 ? w.P : (w.S >= 0 ? w.S : null);
  A.frameIdx = pick != null ? attrFrameContaining(pick) : 0;
  const f = A.frames[A.frameIdx]; A.start = f[0]; A.end = f[1];
  await attrCompute('row'); drawAllAttr();
}''', 'async')

# ---------- attrRecomputeFrames ----------
replace_func('attrRecomputeFrames', r'''async function attrRecomputeFrames() {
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
}''', 'async')

# ---------- attrExport: CSV via server ----------
replace_func('attrExport', r'''async function attrExport(kind) {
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
}''', 'function')

# ---------- drawAllAttr ----------
replace_func('drawAllAttr', r'''function drawAllAttr() {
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
}''')

# ---------- attachAttrEvents: add copy link + cmp channel buttons ----------
rep("  // 导出\n  ['png', 'csv', 'html'].forEach((k) => { const b = $('#attrExp_' + k); if (b) b.addEventListener('click', () => attrExport(k)); });",
    "  // 导出\n  ['png', 'csv', 'html'].forEach((k) => { const b = $('#attrExp_' + k); if (b) b.addEventListener('click', () => attrExport(k)); });\n  // 复制当前状态链接（可恢复样本/方法/帧/参考帧/参数/对比）\n  const cl = $('#attrCopyLink'); if (cl) cl.addEventListener('click', attrCopyLink);\n  // 通道对比（同方法/同窗/同参数）\n  $$('#attrCmpChBtns button').forEach((b) => b.addEventListener('click', async () => {\n    const ch = b.dataset.ch;\n    if (ch === A.channel) { toast('当前通道已在图中；请选择其它通道做对比'); return; }\n    const i = A.cmpCh.indexOf(ch); if (i >= 0) A.cmpCh.splice(i, 1); else A.cmpCh.push(ch);\n    await attrComputeCmp(A.token); drawAllAttr();\n  }));")

# channel switch button handler: also recompute cmp handled inside attrCompute; clear old cmp display
rep("    if (b.dataset.ch === A.channel) return; attrTogglePlay(false); A.channel = b.dataset.ch; A.scan = null;\n    $$('#attrChannelBtns button').forEach((x) => x.classList.toggle('primary', x.dataset.ch === A.channel));\n    await attrCompute('channel'); drawAllAttr();",
    "    if (b.dataset.ch === A.channel) return; attrTogglePlay(false); A.channel = b.dataset.ch; A.scan = null; A.cmpRes = null;\n    $$('#attrChannelBtns button').forEach((x) => x.classList.toggle('primary', x.dataset.ch === A.channel));\n    await attrCompute('channel'); drawAllAttr();")

# source switch: reset customGrid/cmpRes/scanPlay
rep("      attrTogglePlay(false);\n      A.source = b.dataset.src; A.refLock = null; A.scan = null; A.waveZoom = null; A.waveZoom = null; A.selTau = null; A.frameIdx = 0;",
    "      attrTogglePlay(false); attrStopScanPlay();\n      A.source = b.dataset.src; A.refLock = null; A.scan = null; A.waveZoom = null; A.selTau = null; A.frameIdx = 0; A.customGrid = null; A.cmpRes = null; A.hidSeries.clear();")

io.open(p, 'w', encoding='utf-8').write(s)
print('part2 written, len', len(s))
