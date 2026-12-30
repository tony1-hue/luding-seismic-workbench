# -*- coding: utf-8 -*-
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'

# ---------- attr_api meta: 数据来源 sha 与镜像 sha 分开 ----------
p = base + r'\scripts\attributes\attr_api.py'
s = io.open(p, encoding='utf-8').read()
a = """            'dataset': {'name': 'official_clean_days.npz (dev only)', 'sha256': v['devSha'], 'fs': E.FS, 'winSamples': E.WIN,
                        'sr': 100, 'channels': ['Z', 'N', 'E'], 'nWindows': 650, 'nComponentRecords': 1950,
                        'note': '仅授权开发集 650 窗（sjg 只读镜像，float32）；原始 5998 窗数据留在 sjg'},"""
b = """            'dataset': {'name': 'official_clean_days.npz (dev only)', 'sha256': (E.dev()['meta'] or {}).get('sourceSha256', ''),
                        'devMirrorSha': v['devSha'], 'fs': E.FS, 'winSamples': E.WIN,
                        'sr': 100, 'channels': ['Z', 'N', 'E'], 'nWindows': 650, 'nComponentRecords': 1950,
                        'source': (E.dev()['meta'] or {}).get('source', ''),
                        'note': '仅授权开发集 650 窗（sjg 只读镜像，float32）；原始 5998 窗数据留在 sjg'},"""
assert a in s; s = s.replace(a, b, 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('api meta ok')

# ---------- app_attr.js 绘图改进 ----------
p = base + r'\web\app_attr.js'
s = io.open(p, encoding='utf-8').read()


def rep(a, b, optional=False):
    global s
    if a not in s:
        if optional:
            print('SKIP', a[:60]); return
        raise SystemExit('MISSING: ' + a[:100])
    s = s.replace(a, b, 1)


# 1) 合成实验说明文本
rep("    : `合成实验 v1（seed=42 · 12 Hz Ricker · P=200/S=400）· 可运行全部 11 种方法<br>合成结果单独标注，不混入真实样本结论`;",
    "    : `合成实验 synthetic-v2（seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 网格含已知错位界面行 4–5 · t≥350 +5 点）· 可运行全部 11 种方法<br>合成结果单独标注，不混入真实样本结论`;")

# 2) mirror x 轴对称
rep("  const xdom = [Math.min(...xs.filter((v) => v != null)), Math.max(...xs.filter((v) => v != null))];\n  if (panel.xMin !== undefined) xdom[0] = panel.xMin; if (panel.xMax !== undefined) xdom[1] = panel.xMax;",
    "  const xdom = [Math.min(...xs.filter((v) => v != null)), Math.max(...xs.filter((v) => v != null))];\n  if (panel.mirror) xdom[0] = -xdom[1];\n  if (panel.xMin !== undefined) xdom[0] = panel.xMin; if (panel.xMax !== undefined) xdom[1] = panel.xMax;")

# 3) 面板内 series 图例（标题右侧）
rep("""  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif'; ctx.fillStyle = AC.ink;
  const title = (panel.title || panel.id || '') + (mode === 'diff' ? ' · [差值 当前−参考]' : '');
  ctx.fillText(title.length > 78 ? title.slice(0, 78) + '…' : title, x + 6, y + 13);
  const L = x + 52, R = panel.type === 'heat' ? x + w - 62 : x + w - 12, T = y + 20, B = y + h - 24;
  const pw = R - L, ph = B - T; if (pw < 30 || ph < 16) { ctx.restore(); return; }""",
"""  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif'; ctx.fillStyle = AC.ink;
  const title = (panel.title || panel.id || '') + (mode === 'diff' ? ' · [差值 当前−参考]' : '');
  const L = x + 52, R = panel.type === 'heat' ? x + w - 62 : x + w - 12, T = y + 20, B = y + h - 24;
  const pw = R - L, ph = B - T; if (pw < 30 || ph < 16) { ctx.restore(); return; }
  // 面板内系列图例（顶部右侧）
  const lg = [];
  if (panel.type === 'line' && panel.series) {
    panel.series.forEach((ss) => lg.push([ss.name, acolor(ss.color), !!ss.dash]));
    if (mode === 'overlay' && refPanel && refPanel.series) lg.push(['参考', AC.ref, true]);
    if (mode === 'diff') lg.push(['差值', AC.d, false]);
  }
  let legendW = 0; ctx.font = '10px "Microsoft YaHei",sans-serif';
  lg.forEach(([nm]) => { legendW += ctx.measureText(nm).width + 16; });
  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif';
  let tmax = Math.max(40, (R - L) - legendW - 10); let ttl = title; while (ttl.length > 8 && ctx.measureText(ttl).width > tmax) ttl = ttl.slice(0, -2); if (ttl !== title) ttl += '…';
  ctx.fillText(ttl, x + 6, y + 13);
  if (lg.length) {
    let lx = R; ctx.font = '10px "Microsoft YaHei",sans-serif';
    for (let i = lg.length - 1; i >= 0; i--) {
      const [nm, c, dash] = lg[i]; const tw = ctx.measureText(nm).width; lx -= tw; ctx.fillStyle = c; ctx.fillText(nm, lx, y + 13); lx -= 14;
      ctx.strokeStyle = c; ctx.lineWidth = 2; ctx.setLineDash(dash ? [3, 2] : []); ctx.beginPath(); ctx.moveTo(lx, y + 9); ctx.lineTo(lx + 10, y + 9); ctx.stroke(); ctx.setLineDash([]); lx -= 8;
    }
  }
  ctx.font = '700 11.5px "Microsoft YaHei",sans-serif';""")

# 4) heat 面板：AVO gather 用发散（±对称）色标；相干方形占比
rep("""  const isDb = panel.id === 'stft';
  const useCoh = !isDb;
  let refZ = (mode === 'diff' && refPanel && refPanel.z && refPanel.z.length === rows && refPanel.z[0] && refPanel.z[0].length === cols) ? refPanel.z : null;""",
"""  const isDb = panel.id === 'stft';
  const isSlice = panel.id === 'slice';
  const useCoh = isSlice;
  const div = !isDb && !isSlice;   // 其他热图（AVO 道集）：带符号幅度，发散色标
  let refZ = (mode === 'diff' && refPanel && refPanel.z && refPanel.z.length === rows && refPanel.z[0] && refPanel.z[0].length === cols) ? refPanel.z : null;""")
rep("""    if (useCoh) {
      const t = (v - lo) / (hi - lo);
      if (refZ) { col = v >= 0 ? 'rgba(36,85,195,' + (0.15 + 0.75 * Math.min(1, Math.abs(t))) + ')' : 'rgba(191,87,0,' + (0.15 + 0.75 * Math.min(1, Math.abs(t))) + ')'; } else col = cmapCoherence(t);
    } else col = dbColor(v, lo, hi);""",
"""    if (useCoh) {
      const t = (v - lo) / (hi - lo);
      if (refZ) { col = v >= 0 ? 'rgba(36,85,195,' + (0.15 + 0.75 * Math.min(1, Math.abs(t))) + ')' : 'rgba(191,87,0,' + (0.15 + 0.75 * Math.min(1, Math.abs(t))) + ')'; } else col = cmapCoherence(t);
    } else if (div) {
      const m = Math.max(Math.abs(lo), Math.abs(hi), 1e-9); const t = Math.max(-1, Math.min(1, v / m));
      col = t >= 0 ? 'rgb(' + Math.round(245 - 209 * t) + ',' + Math.round(247 - 162 * t) + ',' + Math.round(250 - 55 * t) + ')' : 'rgb(' + Math.round(245 + 10 * (-t)) + ',' + Math.round(247 - 160 * (-t)) + ',' + Math.round(250 - 250 * (-t)) + ')';
    } else col = dbColor(v, lo, hi);""")
rep("""  for (let i = 0; i < 50; i++) { const t = i / 49; ctx.fillStyle = useCoh ? cmapCoherence(t) : dbColor(lo + (hi - lo) * t, lo, hi); ctx.fillRect(cbx, T + cbh - (i + 1) * (cbh / 50), cbw, cbh / 50 + 0.6); }""",
"""  for (let i = 0; i < 50; i++) {
    const t = i / 49; let cc;
    if (useCoh) cc = cmapCoherence(t);
    else if (div) { const v = lo + (hi - lo) * t; const m = Math.max(Math.abs(lo), Math.abs(hi), 1e-9); const u = Math.max(-1, Math.min(1, v / m)); cc = u >= 0 ? 'rgb(' + Math.round(245 - 209 * u) + ',' + Math.round(247 - 162 * u) + ',' + Math.round(250 - 55 * u) + ')' : 'rgb(' + Math.round(245 + 10 * (-u)) + ',' + Math.round(247 - 160 * (-u)) + ',' + Math.round(250 - 250 * (-u)) + ')'; }
    else cc = dbColor(lo + (hi - lo) * t, lo, hi);
    ctx.fillStyle = cc; ctx.fillRect(cbx, T + cbh - (i + 1) * (cbh / 50), cbw, cbh / 50 + 0.6);
  }""")

# 5) 相干方形：slice 面板用近方形区域（保持 7×7 等比例，剩余给色标）
rep("""  const cellW = pw / Math.max(1, cols), cellH = ph / Math.max(1, rows);""",
"""  let cellW = pw / Math.max(1, cols), cellH = ph / Math.max(1, rows);
  if (isSlice) { const side = Math.min(pw * 0.62, ph); cellW = side / cols; cellH = side / rows; }""")

# 6) 波形上叠加 SNR 信号/噪声窗
rep("""  // P/S 与采样网格
  const picks = (wv && wv.picks) || {};""",
"""  // SNR：信号窗/噪声窗高亮
  const ov = A.res && A.mode !== undefined ? A.res.wave_overlay : null;
  if (ov && ov.noise && ov.signal) {
    const sh = H - T - B;
    [[ov.noise, 'rgba(120,132,150,.16)', '噪声窗'], [ov.signal, 'rgba(0,124,145,.18)', '信号窗 ' + (ov.label || '')]].forEach(([win, fill, lab]) => {
      const xa = Math.max(L, X(win[0] * fs)), xb = Math.min(W - R, X(win[1] * fs));
      if (xb > xa) { ctx.fillStyle = fill; ctx.fillRect(xa, T - 2, xb - xa, sh + 4); ctx.strokeStyle = 'rgba(23,40,59,.35)'; ctx.setLineDash([3, 2]); ctx.strokeRect(xa, T - 2, xb - xa, sh + 4); ctx.setLineDash([]); ctx.fillStyle = AC.ink2; ctx.font = '10px "Microsoft YaHei",sans-serif'; ctx.fillText(lab, xa + 2, T + 11); }
    });
  }
  // P/S 与采样网格
  const picks = (wv && wv.picks) || {};""")

# 7) 面板权重（AR 四联图 / 相干三联）
rep("""  const weights = panels.map((p) => (p.type === 'heat' || p.type === 'gather') ? 1.25 : (p.type === 'bars' || p.type === 'scatter' || p.id === 'seg' ? 0.82 : 1));""",
"""  let weights;
  if (panels.length >= 4) weights = panels.map((p, i) => i === 0 ? 1.1 : 0.85);
  else weights = panels.map((p) => (p.type === 'heat' || p.type === 'gather') ? (p.id === 'slice' ? 1.1 : 1.2) : (p.type === 'bars' || p.type === 'scatter' || p.id === 'seg' ? 0.85 : 1));""")
io.open(p, 'w', encoding='utf-8').write(s)
print('app_attr drawing ok')
