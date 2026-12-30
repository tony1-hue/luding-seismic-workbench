import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
a="  niceTicks(ylo, yhi, 4).forEach((tv) => { const yy = Y(tv); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(R, yy); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText(fmtTick(tv), L - 5, yy + 4); });\n  niceTicks(xdom[0], xdom[1], 5).forEach"
b="  niceTicks(ylo, yhi, ph < 90 ? 2 : (ph < 150 ? 3 : 4)).forEach((tv) => { const yy = Y(tv); ctx.beginPath(); ctx.moveTo(L, yy); ctx.lineTo(R, yy); ctx.stroke(); ctx.fillStyle = AC.faint; ctx.font = '12px Consolas,monospace'; ctx.textAlign = 'right'; ctx.fillText(fmtTick(tv), L - 5, yy + 4); });\n  niceTicks(xdom[0], xdom[1], 5).forEach"
assert a in s; s=s.replace(a,b,1)
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\web\style.css'; s=io.open(p,encoding='utf-8').read()
s=s.replace(".fb-custom{display:inline-flex;align-items:center;gap:3px;font-size:11.5px;color:var(--ink2);white-space:nowrap}",
            ".fb-custom{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--ink2);white-space:nowrap;margin:0 4px}")
s=s.replace(".fb-custom input{width:46px;", ".fb-custom input{width:52px;")
s=s.replace(".attr-chlabel{font-size:11.5px;color:var(--muted)}", ".attr-chlabel{font-size:12px;color:var(--muted)}")
io.open(p,'w',encoding='utf-8').write(s)
print('fix15 ok')
