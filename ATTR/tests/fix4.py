import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\scripts\attributes\attr_engine.py'; s=io.open(p,encoding='utf-8').read()
s=s.replace("ALGO_VERSION = 'attr-1.0.0'","ALGO_VERSION = 'attr-1.1.0'")
a="'id': 'transform', 'name': '变换与反演', 'short': 'STFT/Deconv', 'group': '变换', 'frames': 'time',\n     'frame': {'width': 2.0, 'step': 0.5}, 'real': True, 'synthetic': True,"
b="'id': 'transform', 'name': '变换与反演', 'short': 'STFT/Deconv', 'group': '变换', 'frames': 'time',\n     'frame': {'width': 4.0, 'step': 0.5}, 'real': True, 'synthetic': True,"
assert a in s; s=s.replace(a,b,1)
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
a="""    if (res.frames && res.frames.mode) {
      const g = res.frames;
      if (!A.grid || g.mode !== A.grid.mode || g.width !== A.grid.width || g.step !== A.grid.step || g.length !== A.grid.length) {
        A.grid = g; A.frames = g.mode === 'single' ? [[0, g.length]] : attrRanges(0, g.length, g.width, g.step);
        A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, A.frameIdx));
        const f = A.frames[A.frameIdx]; A.start = f[0]; A.end = f[1];
      }
    }"""
b="""    if (res.frames && res.frames.mode) {
      const g = res.frames;
      let reframe = false;
      if (!A.grid || g.mode !== A.grid.mode || g.width !== A.grid.width || g.step !== A.grid.step || g.length !== A.grid.length) {
        A.grid = g; A.frames = g.mode === 'single' ? [[0, g.length]] : attrRanges(0, g.length, g.width, g.step);
        A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, A.frameIdx));
        const f = A.frames[A.frameIdx]; A.start = f[0]; A.end = f[1];
        if (g.mode === 'single' && (res.frame.start !== 0 || res.frame.end !== g.length)) reframe = true;
      }
      if (reframe) { await attrCompute('reframe'); return; }
    }"""
assert a in s; s=s.replace(a,b,1)
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\web\style.css'; s=io.open(p,encoding='utf-8').read()
s=s.replace("@media (max-width:1150px){\n  .attr-wrap{--attr-left:176px;", "@media (max-width:1320px){\n  .attr-wrap{--attr-left:186px;")
io.open(p,'w',encoding='utf-8').write(s)
print('fix4 ok')
