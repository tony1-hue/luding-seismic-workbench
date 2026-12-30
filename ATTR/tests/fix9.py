import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\web\style.css'; s=io.open(p,encoding='utf-8').read()
a="""@media (max-width:1320px){
  .attr-wrap{--attr-left:186px;grid-template-columns:var(--attr-left) 0 minmax(0,1fr) 0 0}
  .attr-vsplit{display:none}"""
b="""@media (max-width:1320px){
  .attr-wrap{--attr-left:186px;grid-template-columns:var(--attr-left) 0 minmax(0,1fr)}
  .attr-left{grid-column:1}
  .attr-center{grid-column:3}
  .attr-vsplit{display:none}"""
assert a in s; s=s.replace(a,b,1)
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert a in s, 'MISSING '+a[:80]
    s=s.replace(a,b,1)
rep("""  if (panel.type === 'line' && panel.series) {
    panel.series.forEach((ss) => lg.push([ss.name, acolor(ss.color), !!ss.dash]));
    if (mode === 'overlay' && refPanel && refPanel.series) lg.push(['参考', AC.ref, true]);
    if (mode === 'diff') lg.push(['差值', AC.d, false]);
  }""",
"""  if (panel.type === 'line' && panel.series) {
    if (mode === 'diff' && refPanel && refPanel.series) lg.push(['差值 当前−参考', AC.d, false]);
    else {
      panel.series.forEach((ss) => lg.push([ss.name, acolor(ss.color), !!ss.dash]));
      if (mode === 'overlay' && refPanel && refPanel.series) lg.push(['参考', AC.ref, true]);
    }
  }""")
rep("  const L = x + 52, R = panel.type === 'heat' ? x + w - 62 : x + w - 12, T = y + 20, B = y + h - 24;",
    "  const L = x + 62, R = panel.type === 'heat' ? x + w - 62 : x + w - 12, T = y + 20, B = y + h - 24;")
io.open(p,'w',encoding='utf-8').write(s)
print('fix9 ok')
