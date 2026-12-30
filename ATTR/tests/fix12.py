import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\web\app_attr.js'
s=io.open(p,encoding='utf-8').read()
add='''
/* 深链自动打开：URL 带 #attr= 时自动切到「地震属性」页并恢复状态 */
(function attrAutoOpenFromHash() {
  if (typeof window === 'undefined') return;
  let tries = 0;
  const timer = setInterval(() => {
    tries++;
    try {
      if (/#attr=|&attr=/.test(location.hash) && !A.init) {
        const btn = document.querySelector('#tabbar .tab[data-tab="attr"]');
        if (btn) btn.click();
      }
      if (A.init || tries > 40) clearInterval(timer);
    } catch (e) { if (tries > 40) clearInterval(timer); }
  }, 300);
})();
'''
if 'attrAutoOpenFromHash' not in s:
    s = s.rstrip() + '\n' + add
    io.open(p,'w',encoding='utf-8').write(s)
    print('auto-open added')
else:
    print('auto-open exists')
