# -*- coding: utf-8 -*-
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'

# ---------- app_attr.js: 参数面板通道对比表 ----------
p = base + r'\web\app_attr.js'
s = io.open(p, encoding='utf-8').read()
a = "  const notes = (A.res && A.res.notes) || [];\n  const q = (A.res && A.res.quality) || {};\n  box.innerHTML = `"
b = """  const notes = (A.res && A.res.notes) || [];
  const q = (A.res && A.res.quality) || {};
  // 通道对比（同方法/同帧/同参数，绝对时间对齐）
  let cmpHtml = '';
  const cmpList = (A.cmpCh || []).filter((c) => c !== A.channel && A.cmpRes && A.cmpRes[c]);
  if (cmpList.length) {
    const cols = [A.channel, ...cmpList];
    const keyset = [];
    const CK = ['rms', 'peak_abs', 'energy', 'dominant_hz', 'peak_amp', 'valid_ratio', 'median_inst_hz', 'snr_db', 'rms_signal', 'rms_noise', 'power_ratio', 'half_lag_s', 'fwhm_s', 'fit_resid_rms', 'val_resid_rms', 'max_pole', 'slope', 'q', 'coh_center', 'intercept', 'gradient', 'win_samples', 'df_hz', 'df_welch_hz', 'psd_integral', 'recon_err_rms'];
    cols.forEach((ch) => { const mm = ch === A.channel ? metrics : ((A.cmpRes[ch] && A.cmpRes[ch].metrics) || {}); CK.forEach((k) => { if (mm[k] !== undefined && mm[k] !== null && !keyset.includes(k)) keyset.push(k); }); });
    const stRow = cols.map((ch) => { const rr = ch === A.channel ? A.res : A.cmpRes[ch]; return `<td class="num">${esc((rr && rr.status) || '—')}${rr && rr.cache ? ' / ' + esc(rr.cache) : ''}</td>`; }).join('');
    cmpHtml = `<div class="ap-sect">通道对比（同方法 / 同帧 / 同参数，按绝对时间对齐）</div><table class="tbl ap-metrics"><thead><tr><th>指标</th>${cols.map((ch) => `<th class="num">${esc(ch)}${ch === A.channel ? '（当前）' : ''}</th>`).join('')}</tr></thead><tbody><tr><td>status</td>${stRow}</tr>${keyset.map((k) => `<tr><td>${esc(k)}</td>${cols.map((ch) => { const mm = ch === A.channel ? metrics : ((A.cmpRes[ch] && A.cmpRes[ch].metrics) || {}); return `<td class="num">${esc(fmt(mm[k]))}</td>`; }).join('')}</tr>`).join('')}</tbody></table>`;
  }
  box.innerHTML = `"""
assert a in s
s = s.replace(a, b, 1)
a2 = "    <div class=\"ap-sect\">质量与说明</div>"
b2 = "    ${cmpHtml}\n    <div class=\"ap-sect\">质量与说明</div>"
assert a2 in s
s = s.replace(a2, b2, 1)
io.open(p, 'w', encoding='utf-8').write(s)
print('app_attr cmp table ok')

# ---------- index.html ----------
p = base + r'\web\index.html'
s = io.open(p, encoding='utf-8').read()
if 'attrCopyLink' not in s:
    a = '''              <span class="attr-chlabel">通道</span><span id="attrChannelBtns" class="src-btns"><button class="btn small" data-ch="Z">Z</button><button class="btn small" data-ch="N">N</button><button class="btn small" data-ch="E">E</button></span>'''
    b = a + '''
              <span class="attr-chlabel">对比通道</span><span id="attrCmpChBtns" class="src-btns" title="叠加其它通道（同方法/同窗/同参数，绝对时间对齐）"><button class="btn small" data-ch="Z">Z</button><button class="btn small" data-ch="N">N</button><button class="btn small" data-ch="E">E</button></span>
              <button class="btn small" id="attrCopyLink" title="复制可恢复当前状态的链接（来源/行/通道/方法/方法参数/帧/参考帧/对比方式）">复制链接</button>'''
    assert a in s
    s = s.replace(a, b, 1)
    a2 = '<div class="attr-main panel"><canvas id="attrChart"></canvas></div>'
    b2 = '<div class="attr-main panel"><canvas id="attrChart"></canvas><div id="attrChartTip" class="chart-tip" hidden></div></div>'
    assert a2 in s
    s = s.replace(a2, b2, 1)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('index.html attr toolbar/tip ok')
else:
    print('index.html already has attrCopyLink')

# ---------- style.css ----------
p = base + r'\web\style.css'
s = io.open(p, encoding='utf-8').read()
if '.chart-tip' not in s:
    s += r'''
/* 地震属性页（v2.3 补充） */
.chart-tip{position:absolute;pointer-events:none;background:rgba(23,40,59,.93);color:#fff;font-size:11px;line-height:1.5;padding:5px 8px;border-radius:6px;white-space:pre;z-index:6;max-width:340px;box-shadow:0 4px 14px rgba(16,32,64,.25)}
.fb-custom{display:inline-flex;align-items:center;gap:3px;font-size:11.5px;color:var(--ink2);white-space:nowrap}
.fb-custom input{width:46px;border:1px solid var(--line);border-radius:5px;padding:1px 3px;font-size:11px;font-family:var(--mono)}
.attr-vtools{flex-wrap:wrap;row-gap:3px}
.attr-main{overflow:hidden}
'''
    io.open(p, 'w', encoding='utf-8').write(s)
    print('style.css v2.3 appended')
print('part3 done')
