import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\web\app_attr.js'
s=io.open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert a in s, 'MISSING '+a[:80]
    s=s.replace(a,b,1)
rep("""  if (!silent) {
    await attrRecomputeFrames();
    // 尽量保持当前时间位置（按比例）；若参考帧锁定，保持锁定帧
    const keep = A._keepStart;
    await attrCompute('method'); drawAllAttr();
  }""",
"""  if (!silent) {
    await attrRecomputeFrames();
    const k = attrPickFrame(mid);
    if (k >= 0) { A.frameIdx = k; const f = A.frames[k]; A.start = f[0]; A.end = f[1]; }
    await attrCompute('method'); drawAllAttr();
  }""")
rep("""async function attrSelectMethod(mid, silent) {""",
"""function attrPickFrame(mid) {
  if (A.source !== 'real') {
    const w0 = A.rowMap[A.row];
    if (mid === 'snr') {
      const P = 200, S = 400, pick = (A.params.phase === 'S' ? S : P);
      const sig = Math.round((A.params.sig_s || 1) * 100), noise = Math.round((A.params.noise_s || 1) * 100), gap = Math.round((A.params.gap_s || 0.2) * 100);
      for (let k = 0; k < A.frames.length; k++) { const f = A.frames[k]; if (f[0] <= pick - gap - noise && f[1] >= pick + sig) return k; }
      return attrFrameContaining(pick);
    }
    if (mid === 'coherence') return attrFrameContaining(330);
    return -1;
  }
  const w = A.rowMap[A.row]; if (!w) return -1;
  if (mid === 'snr') {
    const pick = A.params.phase === 'S' ? w.S : w.P;
    if (pick == null || pick < 0) return -1;
    const sig = Math.round((A.params.sig_s || 1) * 100), noise = Math.round((A.params.noise_s || 1) * 100), gap = Math.round((A.params.gap_s || 0.2) * 100);
    for (let k = 0; k < A.frames.length; k++) { const f = A.frames[k]; if (f[0] <= pick - gap - noise && f[1] >= pick + sig) return k; }
    return attrFrameContaining(pick);
  }
  const pick = w.P >= 0 ? w.P : (w.S >= 0 ? w.S : null);
  return pick != null ? attrFrameContaining(pick) : -1;
}
async function attrSelectMethod(mid, silent) {""")
io.open(p,'w',encoding='utf-8').write(s)
print('fix5 ok')
