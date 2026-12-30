# -*- coding: utf-8 -*-
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
# ---------- app_attr.js: 字体提升 + 边距 ----------
p = base + r'\web\app_attr.js'
s = io.open(p, encoding='utf-8').read()
pairs = [
    ("'9px Consolas,monospace'", "'11px Consolas,monospace'"),
    ("'9px \"Microsoft YaHei\",sans-serif'", "'11px \"Microsoft YaHei\",sans-serif'"),
    ("'10px Consolas,monospace'", "'12px Consolas,monospace'"),
    ("'10px \"Microsoft YaHei\",sans-serif'", "'12px \"Microsoft YaHei\",sans-serif'"),
    ("'11px Consolas,monospace'", "'12px Consolas,monospace'"),
    ("'11px \"Microsoft YaHei\",sans-serif'", "'12.5px \"Microsoft YaHei\",sans-serif'"),
    ("'11.5px \"Microsoft YaHei\",sans-serif'", "'13px \"Microsoft YaHei\",sans-serif'"),
    ("'10.5px Consolas,monospace'", "'12px Consolas,monospace'"),
]
for a, b in pairs:
    s = s.replace(a, b)
# 主图边距适配 12px 刻度
s = s.replace("const L = x + 62, R = panel.type === 'heat' ? x + w - 62 : x + w - 12, T = y + 20, B = y + h - 24;",
              "const L = x + 70, R = panel.type === 'heat' ? x + w - 64 : x + w - 12, T = y + 22, B = y + h - 28;")
s = s.replace("ctx.fillText(ttl, x + 6, y + 13);", "ctx.fillText(ttl, x + 6, y + 15);")
s = s.replace("ctx.fillText(it.name, lx, y + 13);", "ctx.fillText(it.name, lx, y + 15);")
s = s.replace("ctx.moveTo(lx, y + 9); ctx.lineTo(lx + 10, y + 9); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;",
              "ctx.moveTo(lx, y + 11); ctx.lineTo(lx + 10, y + 11); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;")
s = s.replace("A.legendHits.push({ x0: lx - 2, x1: lx + 12 + tw + 4, y0: y + 2, y1: y + 16, key: it.key });",
              "A.legendHits.push({ x0: lx - 2, x1: lx + 12 + tw + 4, y0: y + 2, y1: y + 18, key: it.key });")
s = s.replace("ctx.fillText(fmtTick(tv), L - 4, yy + 3); });\n  niceTicks(xdom[0], xdom[1], 5).forEach((tv) => { const xx = X(tv); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'center'; ctx.fillText(fmtTick(tv), xx, B + 11); });",
              "ctx.fillText(fmtTick(tv), L - 5, yy + 4); });\n  niceTicks(xdom[0], xdom[1], 5).forEach((tv) => { const xx = X(tv); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'center'; ctx.fillText(fmtTick(tv), xx, B + 14); });")
s = s.replace("ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), R - 118, B + 20);",
              "ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), R - 140, B + 25);")
s = s.replace("ctx.translate(x + 11, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.font = '12px \"Microsoft YaHei\",sans-serif'; ctx.fillStyle = AC.faint; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();",
              "ctx.translate(x + 13, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.font = '12px \"Microsoft YaHei\",sans-serif'; ctx.fillStyle = AC.faint; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();")
# 热图刻度位置适应边距（B_last+14 / +24）
s = s.replace("for (let c = 0; c < cols; c += xStep) ctx.fillText(fmtTick(Number(xs[c])), L + (c + 0.5) * cellW, B_last(T, ph) + 11);",
              "for (let c = 0; c < cols; c += xStep) ctx.fillText(fmtTick(Number(xs[c])), L + (c + 0.5) * cellW, B_last(T, ph) + 14);")
s = s.replace("ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), L + pw - 130, B_last(T, ph) + 22);",
              "ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), L + pw - 150, B_last(T, ph) + 26);")
# 散点/柱状图 x 轴标签位置
s = s.replace("ctx.fillText(fmtTick(tv), xx, T + ph + 11); });", "ctx.fillText(fmtTick(tv), xx, T + ph + 14); });")
s = s.replace("ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), L + pw - 80, T + ph + 21);",
              "ctx.fillText((panel.xLabel || '') + (panel.xUnit ? ' (' + panel.xUnit + ')' : ''), L + pw - 100, T + ph + 26);")
s = s.replace("ctx.fillText(fmtTick(xlo), L, T + ph + 11); ctx.fillText(fmtTick(xhi), L + pw, T + ph + 11);",
              "ctx.fillText(fmtTick(xlo), L, T + ph + 14); ctx.fillText(fmtTick(xhi), L + pw, T + ph + 14);")
s = s.replace("ctx.fillText((panel.xLabel || ''), L + pw - 90, T + ph + 21);", "ctx.fillText((panel.xLabel || ''), L + pw - 110, T + ph + 26);")
io.open(p, 'w', encoding='utf-8').write(s)
print('app_attr fonts/margins updated')

# ---------- style.css ----------
p = base + r'\web\style.css'
s = io.open(p, encoding='utf-8').read()
reps = [
    ("body.attr-focus .top,body.attr-focus .tabbar,body.attr-focus .attr-left,body.attr-focus .attr-vsplit,body.attr-focus .attr-head{display:none}",
     "body.attr-focus .top,body.attr-focus .tabbar,body.attr-focus .attr-left,body.attr-focus .attr-vsplit{display:none}"),
    (".attr-head{display:flex;align-items:center;gap:4px 10px;flex-wrap:wrap;overflow:hidden;white-space:normal;font-size:11.5px;color:var(--ink2);padding:0 2px;max-height:42px;line-height:1.35}",
     ".attr-head{display:flex;align-items:center;gap:4px 10px;flex-wrap:wrap;overflow:hidden;white-space:normal;font-size:13px;color:var(--ink2);padding:0 2px;max-height:46px;line-height:1.4}"),
    (".ap-desc{font-size:10.5px;color:var(--muted);line-height:1.4}", ".ap-desc{font-size:11.5px;color:var(--muted);line-height:1.45}"),
    (".ap-metrics td,.ap-metrics th{font-size:11px;padding:3px 4px}", ".ap-metrics td,.ap-metrics th{font-size:12px;padding:3px 4px}"),
    (".ap-sect{font-size:11px;font-weight:700;color:var(--faint);", ".ap-sect{font-size:12px;font-weight:700;color:var(--faint);"),
    (".ap-lab{font-size:12px;font-weight:600;color:var(--ink)}", ".ap-lab{font-size:13px;font-weight:600;color:var(--ink)}"),
    (".am-item{display:flex;align-items:center;gap:6px;text-align:left;border:1px solid var(--line);border-radius:7px;background:#fff;padding:4px 6px;font-size:12px}",
     ".am-item{display:flex;align-items:center;gap:6px;text-align:left;border:1px solid var(--line);border-radius:7px;background:#fff;padding:4px 6px;font-size:12.5px}"),
    (".as-item:hover{border-color:var(--primary);background:var(--primary-soft)}\n.as-item .as-meta{display:block;color:var(--muted);font-size:10.5px;font-family:var(--mono)}",
     ".as-item:hover{border-color:var(--primary);background:var(--primary-soft)}\n.as-item .as-meta{display:block;color:var(--muted);font-size:12px;font-family:var(--mono)}"),
    (".fb-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--ink2)}",
     ".fb-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px;color:var(--ink2)}"),
    (".ap-notes{font-size:11px;line-height:1.55}", ".ap-notes{font-size:12px;line-height:1.6}"),
    (".as-wrap{margin-top:5px;max-height:210px;overflow:auto;", ".as-wrap{margin-top:5px;max-height:230px;overflow:auto;"),
    (".attr-left{grid-column:1}", ".attr-left{grid-column:1}"),
]
for a, b in reps:
    if a in s:
        s = s.replace(a, b, 1)
# 左栏在窄屏略宽些以容纳 12px 文本
s = s.replace(".attr-wrap{--attr-left:186px;grid-template-columns:var(--attr-left) 0 minmax(0,1fr)}",
              ".attr-wrap{--attr-left:200px;grid-template-columns:var(--attr-left) 0 minmax(0,1fr)}")
s = s.replace(".attr-wrap{--attr-left:212px;--attr-right:300px;", ".attr-wrap{--attr-left:220px;--attr-right:308px;")
io.open(p, 'w', encoding='utf-8').write(s)
print('style fonts/focus updated')
