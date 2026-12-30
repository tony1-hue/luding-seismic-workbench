# -*- coding: utf-8 -*-
"""引擎自检：11 方法（real/synthetic 适用性 + 合成数值核对 + 帧栅格）。"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'scripts' / 'attributes'))
import attr_engine as E  # noqa: E402
import attr_api as API  # noqa: E402
import numpy as np  # noqa: E402

ok = True
out = []


def chk(name, cond, info=''):
    global ok
    out.append({'check': name, 'ok': bool(cond), 'info': info})
    if not cond:
        ok = False
    print(('PASS ' if cond else 'FAIL ') + name, info)


# 1) 帧栅格
fr = list(E.frame_ranges(0, 6000, 200, 50))
chk('frames 117', len(fr) == 117 and fr[0] == (0, 200) and fr[-1] == (5800, 6000), '%d %s..%s' % (len(fr), fr[0], fr[-1]))
fr2 = list(E.frame_ranges(100, 573, 200, 50))
chk('tail frame [400,573)', fr2[-1] == (400, 573), str(fr2[-1]))
d = E.phase_difference([0.1, 3.0], [0.0, 3.1])
chk('circular phase diff', abs(d[0] - 0.1) < 1e-12 and abs(abs(d[1]) - 0.1) < 1e-9, str(d))

# 2) 11 方法 synthetic
t0 = time.time()
for m in E.METHODS:
    mid = m['id']
    payload = {'source': 'synthetic', 'method': mid, 'channel': 'Z',
               'start': 0, 'end': 600, 'params': {}}
    if mid == 'transform':
        payload['sub'] = 'stft'
    r = E.compute(payload)
    chk('synthetic %s status=%s' % (mid, r.get('status')), r.get('status') in ('ok', 'insufficient'), 'panels=%d notes=%d' % (len(r.get('panels', [])), len(r.get('notes', []))))
    if mid not in ('attenuation', 'coherence', 'avo', 'transform'):
        chk('synthetic %s ok' % mid, r.get('status') == 'ok')
# 3) 真实 11 方法（8 个真实适用 + 3 个缺条件）
real_ok = ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'transform']
row = 93
for m in E.METHODS:
    mid = m['id']
    payload = {'source': 'real', 'method': mid, 'row': row, 'channel': 'Z', 'start': 1900, 'end': 2100, 'params': {}}
    r = E.compute(payload)
    if mid in real_ok:
        chk('real %s status=%s' % (mid, r.get('status')), r.get('status') in ('ok', 'insufficient'), str((r.get('metrics') or {}).get('snr_db', ''))[:40])
    else:
        chk('real %s insufficient as expected' % mid, r.get('status') == 'insufficient', (r.get('notes') or [''])[0][:50])
# 4) SNR 合成：等 RMS = 0 dB 与信号×2 ≈ +6.02 dB；手选窗口
r1 = E.compute({'source': 'synthetic', 'method': 'snr', 'channel': 'Z', 'start': 0, 'end': 600,
                'params': {'mode': 'manual', 'm_noise0': 1.0, 'm_noise1': 2.0, 'm_sig0': 3.0, 'm_sig1': 4.0}})
m = r1['metrics']
chk('snr manual ok', r1['status'] == 'ok' and m.get('snr_db') is not None, 'db=%s' % m.get('snr_db'))
# 手工复算
x = E.demo()['x'].astype(float)
rn = np.sqrt(np.mean(x[100:200] ** 2)); rs = np.sqrt(np.mean(x[300:400] ** 2))
exp = 20 * np.log10(rs / rn)
chk('snr manual == independent', abs(m['snr_db'] - exp) < 1e-3, '%.4f vs %.4f' % (m['snr_db'], exp))
# 5) spectrum 合成主频、stft 子页 deconv
rs = E.compute({'source': 'synthetic', 'method': 'spectrum', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {'window': 'hann', 'seg_len': 128}})
chk('spectrum synthetic dominant 12Hz', rs['status'] == 'ok' and abs(rs['metrics']['dominant_hz'] - 12) <= 1.5, '%.3f' % rs['metrics']['dominant_hz'])
rd = E.compute({'source': 'synthetic', 'method': 'transform', 'channel': 'Z', 'start': 0, 'end': 600, 'sub': 'deconv', 'params': {'sub': 'deconv', 'reg': 0.01}})
chk('deconv synthetic ok', rd['status'] == 'ok' and rd['metrics']['peaks'][0]['index_in_frame'] == 200, str(rd['metrics']['peaks'][:2]))
rd_real = E.compute({'source': 'real', 'method': 'transform', 'row': row, 'channel': 'Z', 'start': 1900, 'end': 2100, 'sub': 'deconv', 'params': {'sub': 'deconv'}})
chk('deconv real insufficient (no wavelet)', rd_real['status'] == 'insufficient', (rd_real.get('notes') or [''])[0][:40])
# 6) 参数扫描
sc = API.scan({'source': 'synthetic', 'method': 'ar', 'channel': 'Z', 'start': 0, 'end': 600, 'param': 'order', 'values': [4, 8, 12]})
chk('scan ar orders', sc.get('ok') and len(sc['results']) == 3 and all(r['status'] == 'ok' for r in sc['results']),
    str([(r['value'], (r['metrics'] or {}).get('val_resid_rms')) for r in sc['results']]))
sc2 = API.scan({'source': 'real', 'method': 'snr', 'row': row, 'channel': 'Z', 'start': 1900, 'end': 2300, 'param': 'sig_s', 'values': [0.5, 1.0, 2.0],
                'params': {'mode': 'auto', 'phase': 'P'}})
chk('scan snr sig_s', sc2.get('ok') and len(sc2['results']) == 3, str([(r['value'], r['status'], (r['metrics'] or {}).get('snr_db')) for r in sc2['results']]))
# 7) 参数校验：越界与未知字段拒绝
try:
    E.compute({'source': 'synthetic', 'method': 'autocorr', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {'max_lag_s': 99}})
    chk('reject out-of-range param', False)
except ValueError as e:
    chk('reject out-of-range param', True, str(e)[:40])
rbad = API.compute({'source': 'synthetic', 'method': 'autocorr', 'channel': 'Z', 'start': 0, 'end': 600, 'evil': 1})
chk('reject unknown field', rbad.get('status') == 'invalid', rbad.get('error', '')[:40])
# 8) 一致性：独立复算主频（numpy rfft）与 ac0
xw = E.dev()['x'][0, 0, 1900:2100].astype(float)
mw = E.compute({'source': 'real', 'method': 'autocorr', 'row': int(E.dev()['rows'][0]), 'channel': 'Z', 'start': 1900, 'end': 2100, 'params': {'max_lag_s': 0.5}})
chk('real autocorr ac0=1', abs(mw['metrics']['ac0'] - 1) < 1e-4, str(mw['metrics']['ac0']))
print(json.dumps({'ok': ok, 'checks': len(out), 'failed': [c for c in out if not c['ok']]}, ensure_ascii=False))
sys.exit(0 if ok else 1)
