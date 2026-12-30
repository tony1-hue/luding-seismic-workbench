# -*- coding: utf-8 -*-
"""边界与异常输入自检（01 §五.2）：短窗、零能量/空道、边界到时、奇偶窗长、无标签、非有限参数、无几何、无子波。"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(r'F:\dsh-lab\workspace\outputs\seismic-transfer')
sys.path.insert(0, str(ROOT / 'scripts' / 'attributes'))
import attr_api as API  # noqa: E402
import attr_engine as E  # noqa: E402

out = {'ok': True, 'checks': []}


def chk(name, cond, info=''):
    out['checks'].append({'name': name, 'ok': bool(cond), 'info': str(info)[:260]})
    if not cond:
        out['ok'] = False
    print(('PASS ' if cond else 'FAIL ') + name, str(info)[:180])


def comp(**kw):
    return API.compute(kw)


# 1) 短窗
r = comp(source='synthetic', method='complex', channel='Z', start=0, end=40, params={})
chk('short frame complex (40<64) -> failed with reason', r['status'] == 'failed' and '64' in (r.get('error') or ''), r.get('error'))
r = comp(source='synthetic', method='spectrum', channel='Z', start=0, end=10, params={})
chk('short frame spectrum (10<16) -> failed with reason', r['status'] == 'failed' and '16' in (r.get('error') or ''), r.get('error'))
r = comp(source='synthetic', method='autocorr', channel='Z', start=0, end=30, params={})
chk('short frame autocorr (30<64) -> failed with reason', r['status'] == 'failed' and '64' in (r.get('error') or ''), r.get('error'))
r = comp(source='real', method='snr', row=93, channel='Z', start=1950, end=2050, params={})
chk('short frame snr -> insufficient (windows not both inside)', r['status'] == 'insufficient', (r.get('notes') or [''])[0][:80])

# 2) 零能量/空道（row 1523 DFU N 为常量道）
r = comp(source='real', method='autocorr', row=1523, channel='N', start=1000, end=1200, params={})
chk('zero-energy channel autocorr -> insufficient with reason', r['status'] == 'insufficient' and any('零能量' in n or '常量' in n for n in r['notes']), (r['notes'] or [''])[0][:70])
r = comp(source='real', method='amplitude', row=1523, channel='N', start=1000, end=1200, params={})
chk('zero-energy channel amplitude rms=0, peak=0 (not fabricated)', r['status'] == 'ok' and r['metrics']['rms'] == 0.0 and r['metrics']['peak_abs'] == 0.0, r['metrics'].get('rms'))
r = comp(source='real', method='complex', row=1523, channel='N', start=1000, end=1200, params={})
chk('zero-energy channel complex -> insufficient or 0 valid (no NaN JSON)', r['status'] == 'insufficient' or (r.get('metrics', {}).get('valid_ratio') == 0), r.get('status'))
txt = json.dumps(r, ensure_ascii=False, allow_nan=False)
chk('JSON has no NaN/Infinity', 'NaN' not in txt and 'Infinity' not in txt)

# 3) 边界到时（GZA row 91: P=20? 使用窗口开头即到时/尾段）
w = API.windows()['windows']
g = [x for x in w if x['P'] >= 0 and x['P'] < 60]
bg = [x for x in w if x['kind'] == 'background']
chk('background list non-empty for no-label tests', len(bg) == 182, len(bg))
b0 = bg[0]['row']
r = comp(source='real', method='snr', row=b0, channel='Z', start=0, end=400, params={'phase': 'P'})
chk('no P label (background) -> insufficient with reason', r['status'] == 'insufficient' and '无 P 相参考到时' in (r.get('notes') or [''])[-1], (r.get('notes') or [''])[-1][:60])
if g:
    row = g[0]['row']; p = g[0]['P']
    r = comp(source='real', method='snr', row=row, channel='Z', start=max(0, p - 20), end=min(6000, p + 260), params={'phase': 'P'})
    chk('pick near window start -> insufficient reason (noise window out of frame/data)', r['status'] in ('insufficient', 'ok'), {'row': row, 'P': p, 'status': r['status'], 'notes': (r.get('notes') or [''])[:1]})

# 4) 奇偶窗长（频谱）
r_e = comp(source='synthetic', method='spectrum', channel='Z', start=0, end=128, params={'window': 'hann'})
r_o = comp(source='synthetic', method='spectrum', channel='Z', start=0, end=127, params={'window': 'hann'})
chk('even/odd window lengths both ok; df differs (fs/n)', r_e['status'] == 'ok' and r_o['status'] == 'ok' and abs(r_e['metrics']['df_spec_hz'] - 100 / 128) < 1e-3 and abs(r_o['metrics']['df_spec_hz'] - 100 / 127) < 1e-3,
    {'even': r_e['metrics']['df_spec_hz'], 'odd': r_o['metrics']['df_spec_hz']})
# 奇偶窗长（STFT win 奇数）
r = comp(source='synthetic', method='transform', channel='Z', start=0, end=400, sub='stft', params={'win': 33, 'step': 8, 'fft_len': 64})
chk('STFT odd window (33) accepted & df=fs/nfft', r['status'] == 'ok' and abs(r['metrics']['df_hz'] - 100 / 64) < 1e-6, r.get('status'))

# 5) 非有限参数 / 越界
for bad in [float('nan'), float('inf'), -1, 999]:
    r = comp(source='synthetic', method='autocorr', channel='Z', start=0, end=600, params={'max_lag_s': bad})
    chk('invalid param %r rejected (invalid)' % bad, r['status'] == 'invalid' and r.get('error'), r.get('error'))

# 6) 无空间几何 / 无子波 / 无角度
r = comp(source='real', method='coherence', row=93, channel='Z', start=1900, end=2000, params={})
chk('real coherence -> insufficient (no spatial geometry)', r['status'] == 'insufficient', (r.get('notes') or [''])[0][:50])
r = comp(source='real', method='transform', row=93, channel='Z', start=1900, end=2000, sub='deconv', params={'sub': 'deconv'})
chk('real deconv -> insufficient (no approved wavelet)', r['status'] == 'insufficient', (r.get('notes') or [''])[0][:50])
r = comp(source='real', method='avo', row=93, channel='Z', start=0, end=6000, params={})
chk('real AVO -> insufficient (no angle gather)', r['status'] == 'insufficient', (r.get('notes') or [''])[0][:50])

# 7) 版本校验（可选字段）
r = comp(source='real', method='autocorr', row=93, channel='Z', start=1850, end=2050, params={}, dataId='dev', dataVersion='1fa2e0f5feaa4457', algorithmVersion='attr-1.2.0')
chk('matching dataId/dataVersion/algorithmVersion accepted', r['status'] == 'ok', r.get('status'))
r = comp(source='real', method='autocorr', row=93, channel='Z', start=1850, end=2050, params={}, dataVersion='deadbeef')
chk('mismatched dataVersion -> stale', r['status'] == 'stale', r.get('error'))
r = comp(source='real', method='autocorr', row=93, channel='Z', start=1850, end=2050, params={}, algorithmVersion='attr-0.1.0')
chk('mismatched algorithmVersion -> stale', r['status'] == 'stale', r.get('error'))

# 8) 帧栅格边界
fr = list(E.frame_ranges(0, 60, 200, 50))
chk('width>length frame -> single clipped frame [0,60)', fr == [(0, 60)], fr)
try:
    list(E.frame_ranges(10, 10, 5, 1)); bad = False
except ValueError:
    bad = True
chk('invalid frame range rejected', bad)

(ROOT / 'ATTR' / 'logs' / 'edge_cases.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({'ok': out['ok'], 'checks': len(out['checks']), 'failed': [c['name'] for c in out['checks'] if not c['ok']]}, ensure_ascii=False))
sys.exit(0 if out['ok'] else 1)

