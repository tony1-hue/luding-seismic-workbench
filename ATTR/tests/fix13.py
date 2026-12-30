import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\web\app_attr.js'
s=io.open(p,encoding='utf-8').read()
add='''
/* 同页 hash 变化（已打开页面切到另一个 #attr= 链接）时重新应用状态 */
window.addEventListener('hashchange', () => {
  if (!A.init) return;
  const st = attrParseHash(); if (!st) return;
  if (st.s) A.source = st.s === 's' ? 'synthetic' : 'real';
  if (st.row && A.rowMap[st.row]) A.row = Number(st.row);
  if (['Z','N','E'].includes(st.ch)) A.channel = st.ch;
  if (st.m && methodMeta(st.m)) A.mid = st.m;
  A.params = attrSanitizeParams(A.mid, st.p || {});
  A.compare = ['overlay', 'diff', 'side'].includes(st.cmp) ? st.cmp : 'overlay';
  A.cmpCh = Array.isArray(st.cmpch) ? st.cmpch.filter((c) => ['Z','N','E'].includes(c)) : [];
  A.customGrid = null; A.grid = null; A.cmpRes = null;
  attrStopScanPlay(); attrTogglePlay(false);
  attrRecomputeFrames().then(async () => {
    A.frameIdx = Math.max(0, Math.min(A.frames.length - 1, Number(st.f) || 0));
    const f = A.frames[A.frameIdx]; A.start = f[0]; A.end = f[1];
    A.refLock = (st.lock && Array.isArray(st.lock.frame)) ? { frame: st.lock.frame.slice(), frameIdx: Number(st.lock.f) || 0, res: null, snapshotKey: null, snapshot: null } : null;
    await attrCompute('hash'); drawAllAttr();
  });
});
'''
if 'hashchange' not in s:
    s = s.rstrip() + '\n' + add
    io.open(p,'w',encoding='utf-8').write(s)
    print('hashchange added')
