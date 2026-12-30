import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert a in s, 'MISSING '+a[:90]
    s=s.replace(a,b,1)
rep("""async function attrInit() {
  if (A.init) return;
  const meta = await api('/api/attr/meta');""",
"""async function attrInit() {
  if (A.init) return;
  attachAttrEvents();
  const meta = await api('/api/attr/meta');""")
rep("""    const sub = A.mid === 'transform' && A.params.sub ? ' · ' + (A.params.sub === 'stft' ? 'STFT' : '反褶积') : '';
    return `<button class="am-item ${m.id === A.mid ? 'on' : ''}" data-mid="${m.id}">""",
"""    const sub = m.id === 'transform' && A.mid === 'transform' && A.params.sub ? ' · ' + (A.params.sub === 'stft' ? 'STFT' : '反褶积') : '';
    return `<button class="am-item ${m.id === A.mid ? 'on' : ''}" data-mid="${m.id}">""")
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\scripts\attributes\attr_engine.py'; s=io.open(p,encoding='utf-8').read()
a="""    if m['frames'] == 'single':
        return {'mode': 'single', 'width': length, 'step': length, 'total': 1, 'length': length}"""
b="""    if m['frames'] == 'single' or (mid == 'transform' and params.get('sub') == 'deconv'):
        return {'mode': 'single', 'width': length, 'step': length, 'total': 1, 'length': length}"""
assert a in s; s=s.replace(a,b,1)
io.open(p,'w',encoding='utf-8').write(s)
print('fix3 ok')
