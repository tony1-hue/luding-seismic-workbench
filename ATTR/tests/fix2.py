import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\web\app_attr.js'
s=io.open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert a in s, 'MISSING '+a[:80]
    s=s.replace(a,b,1)
# 1) mark labels stagger
rep("""  (panel.marks || []).forEach((mk) => {
    if (mk.x === undefined || mk.x === null) return; if (mk.x < xdom[0] || mk.x > xdom[1]) return;
    const xx = X(mk.x); const c = acolor(mk.color || 'p'); ctx.strokeStyle = c; ctx.globalAlpha = .75; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    if (mk.label) { ctx.fillStyle = c; ctx.font = '10px "Microsoft YaHei",sans-serif'; const tw = ctx.measureText(mk.label).width; const lx = Math.min(Math.max(L + 2, xx + 3), R - tw - 2); ctx.fillText(mk.label, lx, T + 22); }
  });""",
"""  let mrow = 0; let lastLx = -999, lastLy = -999;
  (panel.marks || []).forEach((mk) => {
    if (mk.x === undefined || mk.x === null) return; if (mk.x < xdom[0] || mk.x > xdom[1]) return;
    const xx = X(mk.x); const c = acolor(mk.color || 'p'); ctx.strokeStyle = c; ctx.globalAlpha = .75; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(xx, T); ctx.lineTo(xx, B); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    if (mk.label) {
      ctx.fillStyle = c; ctx.font = '10px "Microsoft YaHei",sans-serif'; const tw = ctx.measureText(mk.label).width;
      const lx = Math.min(Math.max(L + 2, xx + 3), R - tw - 2);
      if (Math.abs(lx - lastLx) < 70 && Math.abs(T + 22 - lastLy) < 2) mrow = (mrow + 1) % 3;
      const ly = T + 22 + mrow * 12; lastLx = lx; lastLy = ly;
      if (ly < B - 2) ctx.fillText(mk.label, lx, ly);
    }
  });""")
# 2) y-axis label position
rep("ctx.save(); ctx.translate(x + 10, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();\n  ctx.strokeStyle = AC.line;",
    "ctx.save(); ctx.translate(x + 11, T + ph / 2); ctx.rotate(-Math.PI / 2); ctx.textAlign = 'center'; ctx.font = '10px \"Microsoft YaHei\",sans-serif'; ctx.fillStyle = AC.faint; ctx.fillText(panel.yLabel || '', 0, 0); ctx.restore();\n  ctx.strokeStyle = AC.line;")
# 3) amplitude text in wave -> right aligned top
rep("    if (ci === 0) { ctx.fillStyle = AC.faint; ctx.font = '10px Consolas,monospace'; ctx.fillText('+' + mx.toExponential(1), 6, y0 + 10); ctx.fillText('-' + mx.toExponential(1), 6, y0 + laneH - 22); }",
    "    if (ci === 0) { ctx.fillStyle = AC.faint; ctx.font = '10px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText('±' + mx.toExponential(1), W - R - 4, y0 + 11); ctx.textAlign = 'left'; }")
io.open(p,'w',encoding='utf-8').write(s)
print('fix ok')
