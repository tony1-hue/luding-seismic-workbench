# -*- coding: utf-8 -*-
import io

p = r'F:\dsh-lab\workspace\outputs\seismic-transfer\web\app_attr.js'
s = io.open(p, encoding='utf-8').read()


def rep(a, b):
    global s
    assert a in s, 'MISSING: ' + a[:100]
    s = s.replace(a, b, 1)


# 1) 拖动 SNR 窗边：参数名映射（noise→m_noise*, signal→m_sig*）
rep("""      const s = Math.max(0, Math.min(g.Lsamp, pxToSample(g, p.x)));
      const t = Math.round(s / g.fs * 100) / 100;
      A.params['m_' + A.dragBand.key + (A.dragBand.edge === '0' ? '0' : '1')] = t;""",
    """      const s = Math.max(0, Math.min(g.Lsamp, pxToSample(g, p.x)));
      const t = Math.round(s / g.fs * 100) / 100;
      const pfx = A.dragBand.key === 'noise' ? 'm_noise' : 'm_sig';
      A.params[pfx + (A.dragBand.edge === '0' ? '0' : '1')] = t;""")

# 2) attrCompute 入口：参数按 schema 重新净化（丢弃未知键、夹紧范围），并回写
rep("""async function attrCompute(reason) {
  const token = ++A.token;
  if (A.ctrl) { try { A.ctrl.abort(); } catch (e) { } }
  A.ctrl = new AbortController();
  A.loading = true; A.error = null; drawAttrStatus();
  const payload = { source: A.source, method: A.mid, channel: A.channel, start: A.start, end: A.end, params: Object.assign({}, A.params) };""",
    """async function attrCompute(reason) {
  const token = ++A.token;
  if (A.ctrl) { try { A.ctrl.abort(); } catch (e) { } }
  A.ctrl = new AbortController();
  A.loading = true; A.error = null; drawAttrStatus();
  A.params = attrSanitizeParams(A.mid, A.params);
  const payload = { source: A.source, method: A.mid, channel: A.channel, start: A.start, end: A.end, params: Object.assign({}, A.params) };""")

# 3) 恢复默认：用 schema 重建参数对象（清掉未知键）
rep("""async function attrResetParams(all) {
  const m = methodMeta(A.mid);
  if (all) { m.params.forEach((p) => { A.params[p.key] = p.default; }); }
  else { /* restore to defaults for this method */ m.params.forEach((p) => { A.params[p.key] = p.default; }); }
  toast('参数已恢复默认');
  await attrCompute('reset'); drawAllAttr();
}""",
    """async function attrResetParams(all) {
  A.params = attrSanitizeParams(A.mid, {});
  toast('参数已恢复默认');
  await attrCompute('reset'); drawAllAttr();
}""")
io.open(p, 'w', encoding='utf-8').write(s)
print('p4 ok')
