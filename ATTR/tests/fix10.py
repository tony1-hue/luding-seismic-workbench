import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
a="""    const cd = (ser[0].data || []).map((v, i) => (v == null || refSer[0].data[i] == null) ? null : v - refSer[0].data[i]);"""
b="""    const isCirc = !!panel.circular || panel.id === 'phase';
    const cd = (ser[0].data || []).map((v, i) => {
      if (v == null || refSer[0].data[i] == null) return null;
      const d = v - refSer[0].data[i];
      return isCirc ? Math.atan2(Math.sin(d), Math.cos(d)) : d;
    });"""
assert a in s; s=s.replace(a,b,1)
a2="""    ctx.fillStyle = AC.d; ctx.font = '700 10px Consolas,monospace'; ctx.fillText('差值与零中心双色（蓝+ / 橙−）', L + 4, T + 10);"""
b2="""    ctx.fillStyle = AC.d; ctx.font = '700 10px Consolas,monospace'; ctx.fillText(isCirc ? '圆周差 atan2(sin Δ, cos Δ)，零中心双色' : '差值与零中心双色（蓝+ / 橙−）', L + 4, T + 10);"""
assert a2 in s; s=s.replace(a2,b2,1)
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\scripts\attributes\attr_engine.py'; s=io.open(p,encoding='utf-8').read()
a3="""'series': [{'name': '相位', 'color': 'd', 'data': arr_json(ph_m, 6)}], 'circular': p['phase_mode'] == 'wrapped', 'marks': []},"""
b3="""'series': [{'name': '相位', 'color': 'd', 'data': arr_json(ph_m, 6)}], 'circular': True, 'marks': []},"""
assert a3 in s; s=s.replace(a3,b3,1)
io.open(p,'w',encoding='utf-8').write(s)
print('fix10 ok')
