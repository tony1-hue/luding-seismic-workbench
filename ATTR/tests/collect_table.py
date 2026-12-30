# -*- coding: utf-8 -*-
"""生成 11 项验收表所需数据（真实默认帧 / 参数变化 / 合成验证）。"""
import json
import sys
from pathlib import Path

ROOT = Path(r'F:\dsh-lab\workspace\outputs\seismic-transfer')
sys.path.insert(0, str(ROOT / 'scripts' / 'attributes'))
import attr_engine as E  # noqa: E402
import attr_api as API  # noqa: E402

out = {'real': {}, 'synth': {}, 'param': {}}


def comp(source, method, row=None, start=0, end=None, params=None, sub=None):
    p = {'source': source, 'method': method, 'channel': 'Z', 'start': start, 'end': end if end is not None else (600 if source == 'synthetic' else 2000), 'params': params or {}}
    if source == 'real':
        p['row'] = row
    if sub:
        p['sub'] = sub
        p['params']['sub'] = sub
    r = API.compute(p)
    return r


R = 93
# 真实：方法与帧
for m, st, en in [('autocorr', 1850, 2050), ('spectrum', 1850, 2050), ('amplitude', 1850, 2050), ('complex', 1850, 2050),
                  ('snr', 1700, 2100), ('resolution', 1850, 2050), ('ar', 1750, 2050), ('transform', 1650, 2050),
                  ('attenuation', 1850, 2050), ('coherence', 1850, 1866), ('avo', 0, 6000)]:
    r = comp('real', m, R, st, en)
    out['real'][m] = {'frame': [st, en], 'status': r.get('status'), 'metrics': r.get('metrics'), 'notes': (r.get('notes') or [])[:2], 'panels': len(r.get('panels', []))}
r = comp('real', 'transform', R, 1650, 2050, sub='deconv')
out['real']['deconv'] = {'frame': [1650, 2050], 'status': r.get('status'), 'notes': (r.get('notes') or [])[:2]}

# 合成：11 方法默认
for m in ['autocorr', 'spectrum', 'amplitude', 'complex', 'snr', 'resolution', 'ar', 'attenuation', 'coherence', 'avo']:
    r = comp('synthetic', m, None, 0, 600)
    out['synth'][m] = {'status': r.get('status'), 'metrics': {k: r['metrics'].get(k) for k in ('ac0', 'half_lag_s', 'fwhm_s', 'dominant_hz', 'rms', 'peak_to_peak', 'energy', 'valid_ratio', 'median_inst_hz', 'snr_db', 'order', 'fit_resid_rms', 'val_resid_rms', 'max_pole', 'q', 'r2', 'n_valid', 'coh_center', 'coh_mean', 'intercept', 'gradient', 'n_used') if k in r.get('metrics', {})}}
r = comp('synthetic', 'transform', None, 0, 600, sub='stft'); out['synth']['stft'] = {'status': r.get('status'), 'dominant_hz': r['metrics'].get('dominant_hz'), 'n_time': r['metrics'].get('n_time'), 'df_hz': r['metrics'].get('df_hz')}
r = comp('synthetic', 'transform', None, 0, 600, sub='deconv'); out['synth']['deconv'] = {'status': r.get('status'), 'frame': [r['frame']['start'], r['frame']['end']], 'peaks': r['metrics'].get('peaks', [])[:2], 'recon_err_rms': r['metrics'].get('recon_err_rms')}
r = comp('synthetic', 'coherence', None, 380, 401, {'il': 5, 'xl': 5}); out['synth']['coherence_il5'] = {'coh_center': r['metrics'].get('coh_center'), 'center_sample': r['metrics'].get('center_sample')}
r = comp('synthetic', 'coherence', None, 380, 401, {'il': 3, 'xl': 3}); out['synth']['coherence_il3'] = {'coh_center': r['metrics'].get('coh_center')}

# 参数变化对照（真实 row93）
def pm(name, method, base, params, sub=None, start=None, end=None, source='real'):
    r0 = comp(source, method, R if source == 'real' else None, base.get('start', 0), base.get('end'), base.get('params', {}), sub)
    r1 = comp(source, method, R if source == 'real' else None, start or base.get('start', 0), end or base.get('end'), params, sub)
    keys = base.get('keys', [])
    out['param'][name] = {'base': {k: r0.get('metrics', {}).get(k) for k in keys}, 'changed': {k: r1.get('metrics', {}).get(k) for k in keys},
                          'status0': r0.get('status'), 'status1': r1.get('status'), 'params0': r0.get('params'), 'params1': r1.get('params')}


pm('autocorr.max_lag_s', 'autocorr', {'start': 1850, 'end': 2050, 'params': {}, 'keys': ['half_lag_s', 'fwhm_s', 'ac0']}, {'max_lag_s': 0.5})
pm('spectrum.window', 'spectrum', {'start': 1850, 'end': 2050, 'params': {}, 'keys': ['dominant_hz', 'peak_amp', 'df_welch_hz']}, {'window': 'boxcar'})
pm('amplitude.win_s', 'amplitude', {'start': 1850, 'end': 2050, 'params': {}, 'keys': ['rms', 'peak_abs', 'energy', 'peak_to_peak']}, {'win_s': 1.0})
pm('complex.mask_thr', 'complex', {'start': 1850, 'end': 2050, 'params': {}, 'keys': ['valid_ratio', 'valid_samples', 'median_inst_hz', 'inst_out_of_band']}, {'mask_thr': 0.2})
pm('snr.sig_s', 'snr', {'start': 1700, 'end': 2100, 'params': {}, 'keys': ['snr_db', 'rms_signal', 'rms_noise', 'sig_window']}, {'sig_s': 0.5})
pm('snr.phase_S', 'snr', {'start': 3000, 'end': 3400, 'params': {'phase': 'P'}, 'keys': ['snr_db', 'phase', 'contaminated', 'sig_window']}, {'phase': 'S'})
pm('resolution.frac', 'resolution', {'start': 1850, 'end': 2050, 'params': {}, 'keys': ['half_lag_s', 'fwhm_s', 'frac']}, {'frac': 0.3})
pm('ar.order', 'ar', {'start': 1750, 'end': 2050, 'params': {}, 'keys': ['order', 'fit_resid_rms', 'val_resid_rms', 'max_pole', 'rank']}, {'order': 12})
pm('coherence.width', 'coherence', {'source': 'synthetic', 'start': 380, 'end': 401, 'params': {'il': 5, 'xl': 5}, 'keys': ['coh_center', 'width', 'n_time']}, {'width': 31}, source='synthetic')
pm('avo.exclude', 'avo', {'source': 'synthetic', 'start': 0, 'end': 600, 'params': {}, 'keys': ['intercept', 'gradient', 'n_used', 'excluded']}, {'exclude': 15}, source='synthetic')
pm('attenuation.band_hi', 'attenuation', {'source': 'synthetic', 'start': 0, 'end': 600, 'params': {}, 'keys': ['q', 'r2', 'n_valid', 'band']}, {'band_hi': 20}, source='synthetic')
pm('stft.win', 'transform', {'source': 'synthetic', 'start': 0, 'end': 400, 'params': {}, 'keys': ['win_samples', 'df_hz', 'n_time', 'dominant_hz']}, {'win': 64}, sub='stft', source='synthetic')
pm('deconv.reg', 'transform', {'source': 'synthetic', 'start': 0, 'end': 600, 'params': {}, 'keys': ['reg', 'recon_err_rms']}, {'reg': 0.001}, sub='deconv', source='synthetic')
# SNR 合成：等 RMS/×2 已在 acceptance_math。

(ROOT / 'ATTR' / 'logs' / 'acceptance_table.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('written')
for m, v in out['real'].items():
    print('REAL', m, v['status'], json.dumps({k: vv for k, vv in (v.get('metrics') or {}).items() if k in ('ac0', 'half_lag_s', 'fwhm_s', 'dominant_hz', 'peak_amp', 'df_welch_hz', 'rms', 'peak_abs', 'energy', 'valid_ratio', 'median_inst_hz', 'snr_db', 'rms_signal', 'rms_noise', 'sig_window', 'noise_window', 'order', 'val_resid_rms', 'fit_resid_rms', 'max_pole', 'win_samples', 'df_hz', 'n_time')}, ensure_ascii=False)[:230])
for m, v in out['synth'].items():
    print('SYN', m, v.get('status'), json.dumps({k: vv for k, vv in (v.get('metrics') or v).items() if k not in ('notes',)}, ensure_ascii=False)[:200])
for k, v in out['param'].items():
    print('PARAM', k, v['status0'], '->', v['status1'], 'base', json.dumps(v['base'], ensure_ascii=False)[:130], 'chg', json.dumps(v['changed'], ensure_ascii=False)[:130])
