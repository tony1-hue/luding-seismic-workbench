import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\web\style.css'; s=io.open(p,encoding='utf-8').read()
s=s.replace(".attr-center{min-width:0;min-height:0;display:grid;grid-template-rows:30px minmax(110px,26%) 6px minmax(0,1fr) auto;gap:6px}",
            ".attr-center{min-width:0;min-height:0;display:grid;grid-template-rows:auto minmax(110px,26%) minmax(0,1fr) auto;gap:6px}")
s=s.replace(".attr-head{display:flex;align-items:center;gap:10px;flex-wrap:nowrap;overflow:hidden;white-space:nowrap;font-size:12px;color:var(--ink2);padding:0 2px}",
            ".attr-head{display:flex;align-items:center;gap:4px 10px;flex-wrap:wrap;overflow:hidden;white-space:normal;font-size:11.5px;color:var(--ink2);padding:0 2px;max-height:42px;line-height:1.35}")
s=s.replace("body.attr-focus .attr-center{grid-column:1 / 3;grid-template-rows:minmax(120px,22%) 6px minmax(0,1fr) auto}",
            "body.attr-focus .attr-center{grid-column:1 / 3;grid-template-rows:minmax(120px,22%) minmax(0,1fr) auto}")
s=s.replace("  .attr-center{grid-template-rows:28px minmax(96px,25%) 6px minmax(0,1fr) auto}",
            "  .attr-center{grid-template-rows:auto minmax(96px,25%) minmax(0,1fr) auto}")
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
a="  ctx.fillStyle = AC.faint; ctx.fillText('采样点 ' + Math.round(z0) + '–' + Math.round(z1), L + 4, H - 8);"
b="  ctx.textAlign = 'right'; ctx.fillStyle = AC.faint; ctx.fillText('采样点 ' + Math.round(z0) + '–' + Math.round(z1), W - R, H - 8); ctx.textAlign = 'left';"
assert a in s; s=s.replace(a,b)
io.open(p,'w',encoding='utf-8').write(s)
print('ok')
