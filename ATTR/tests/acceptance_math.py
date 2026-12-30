# -*- coding: utf-8 -*-
"""属性页数值验收：650 窗覆盖、抽样独立复算、合成已知量、回归计数。"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'scripts' / 'attributes'))
import attr_engine as E  # noqa: E402
import attr_api as API  # noqa: E402
import attributes as A0  # noqa: E402

# 自检使用独立缓存目录（避免与线上结果缓存混用）
E.CACHE = ROOT / 'ATTR' / 'cache_selftest'
E.CACHE.mkdir(parents=True, exist_ok=True)
for _f in E.CACHE.glob('*.json'):
    _f.unlink()

out = {'ok': True, 'checks': []}


def chk(name, cond, info=''):
    out['checks'].append({'name': name, 'ok': bool(cond), 'info': str(info)[:300]})
    if not cond:
        out['ok'] = False
    print(('PASS ' if cond else 'FAIL ') + name, str(info)[:160])


# 1) 650 窗/1950 分量覆盖
idx_rows = [json.loads(l) for l in open(ROOT / 'ATTR/store/index.jsonl', encoding='utf-8')]
rows = [r['row'] for r in idx_rows]
chk('650 windows unique rows', len(rows) == 650 and len(set(rows)) == 650, len(rows))
errs = [(r['row'], r['station'], ch) for r in idx_rows for ch, v in r['channels'].items() if 'error' in v]
okc = sum(1 for r in idx_rows for ch, v in r['channels'].items() if 'error' not in v)
chk('1950 records: 1949 ok, 1 failed', okc == 1949 and len(errs) == 1, {'ok': okc, 'errors': errs})
out['coverage'] = {'windows': 650, 'records': 1950, 'ok': okc, 'failed': errs,
                   'failed_message': [r['channels'][ch].get('error') for r in idx_rows if r['row'] == errs[0][0] for ch in [errs[0][2]]][0] if errs else ''}
# 窗口通道长度
d = E.dev(); x = d['x']
chk('dev shape 650x3x6000 finite', x.shape == (650, 3, 6000) and bool(np.isfinite(x[::37]).all()), str(x.shape))
# 2) 抽样 10 窗独立复算 RMS / 峰值（v.s. index）
th = json.loads((ROOT / 'web/data/thresholds.json').read_text(encoding='utf-8'))
r2i = {r['row']: r for r in idx_rows}
sample_rows = [91, 93, 177, 4178, 2434, 5501, 1523, 4979, 5228, 4180]  # 双相/单相/背景/漏拾/超阈/边界/常量道等
ok = 0; bad = []
for row in sample_rows:
    it = r2i.get(row)
    if not it:
        bad.append((row, 'not in index')); continue
    j = rows.index(row)
    for ci, ch in enumerate('ZNE'):
        seg = x[j, ci].astype(np.float64)
        rms = float(np.sqrt(np.mean(seg ** 2))); peak = float(np.max(np.abs(seg)))
        ref = it['channels'][ch]
        if 'error' in ref:
            if ref.get('error'):
                ok += 1; continue
        if abs(rms - ref['rms']) <= max(1e-2, abs(ref['rms']) * 0.02) and abs(peak - ref['peak']) <= 1e-3 * max(1, peak):
            ok += 1
        else:
            bad.append((row, ch, rms, ref['rms'], peak, ref['peak']))
chk('10 windows independent RMS/peak recompute', len(bad) == 0, {'checked_records': len(sample_rows) * 3, 'ok': ok, 'bad': bad[:3]})
# 3) 阈值回归（由 thresholds.json 现算；EQT candidate）
thr_rows = th['rows']; W = th['weights']


def reg(w, thr, tol=50.0):
    hp = np_ = hs = ns = bgx = bgn = 0
    P_pos, P_prob = W[w]['P_pos'], W[w]['P_prob']; S_pos, S_prob = W[w]['S_pos'], W[w]['S_prob']
    for i, r in enumerate(thr_rows):
        if r['P'] >= 0:
            np_ += 1
            if P_prob[i] >= thr and abs(P_pos[i] - r['P']) <= tol: hp += 1
        if r['S'] >= 0:
            ns += 1
            if S_prob[i] >= thr and abs(S_pos[i] - r['S']) <= tol: hs += 1
        if r['P'] < 0 and r['S'] < 0:
            bgn += 1
            if P_prob[i] >= thr or S_prob[i] >= thr: bgx += 1
    return [hp, np_, hs, ns, bgx, bgn]


r30c = reg('candidate', 0.3); r50c = reg('candidate', 0.5)
chk('regression candidate@0.30 = P396/423 S343/359 bg6/182', r30c == [396, 423, 343, 359, 6, 182], r30c)
chk('regression candidate@0.50 = P396/423 S343/359 bg3/182', r50c == [396, 423, 343, 359, 3, 182], r50c)
# 4) 合成已知量（独立公式）
dm = E.demo(); fs = 100
# 4a) 10 Hz 幅值 2 正弦：幅值谱峰值、瞬时频率、PSD 积分、0 dB SNR、STFT 频率
t = np.arange(1000) / fs; sine = 2 * np.sin(2 * np.pi * 10 * t)
E._STATE['_x3'] = None
rs = E.compute({'source': 'synthetic', 'method': 'spectrum', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
# 合成 demo x 非 10Hz：单独用 sine 复核振幅谱与 PSD
y = sine - sine.mean(); n = y.size
win = signal.windows.hann(n, sym=False); amp = np.abs(np.fft.rfft(y * win)) / win.sum(); amp[1:] *= 2
freq = np.fft.rfftfreq(n, 1 / fs)
chk('hann amplitude of 10Hz amp=2 sine ≈ 2', abs(amp[100] - 2) < 0.01, amp[100])
f, psd = signal.welch(y, fs, nperseg=min(256, n), noverlap=min(256, n) // 2, scaling='density')
chk('welch PSD integral ≈ 2', abs(np.sum(psd) * (f[1] - f[0]) - 2) < 0.02, float(np.sum(psd) * (f[1] - f[0])))
# 4b) 等 RMS SNR = 0 dB 与信号×2 → +6.0206 dB（使用 E.compute 的 manual 模式，构造合成 600 点）
rng = np.random.default_rng(1)
base = rng.normal(0, 1, 600)
E._STATE['demo']['x'] = np.concatenate([base[:100], base[100:200], base[200:300], base[300:400], base[400:600]]).astype(float)
E._STATE['demo']['picks'] = np.array([0, 0], dtype=np.int32)
r_eq = E.compute({'source': 'synthetic', 'method': 'snr', 'channel': 'Z', 'start': 0, 'end': 600,
                  'params': {'mode': 'manual', 'm_noise0': 1.0, 'm_noise1': 2.0, 'm_sig0': 1.0, 'm_sig1': 2.0}})
chk('equal-window SNR = 0 dB', abs(r_eq['metrics']['snr_db']) < 1e-6, r_eq['metrics']['snr_db'])
x2 = E._STATE['demo']['x'].copy(); x2[300:400] = x2[100:200] * 2
E._STATE['demo']['x'] = x2
r_plus = E.compute({'source': 'synthetic', 'method': 'snr', 'channel': 'Z', 'start': 0, 'end': 600,
                    'params': {'mode': 'manual', 'm_noise0': 1.0, 'm_noise1': 2.0, 'm_sig0': 3.0, 'm_sig1': 4.0}})
exp = 20 * np.log10(2.0)
chk('doubled signal → +6.0206 dB', abs(r_plus['metrics']['snr_db'] - exp) < 1e-3, (r_plus['metrics']['snr_db'], exp))
# 恢复 demo（重新加载 npz，清缓存状态）
E._STATE.pop('demo', None); E._STATE.pop('_x3', None)
# 4c) 合成 11 方法数值（Q=80 / AVO / 相干 / 反褶积峰 / 相干错位下降）
r_att = E.compute({'source': 'synthetic', 'method': 'attenuation', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
qm = r_att['metrics']
chk('synthetic attenuation (wave-extracted) Q≈80, theory Q=80, R²=1',
    abs(qm['q'] - qm['q_wave']) < 1e-9 and abs(qm['q_theory'] - 80) < 1e-6 and abs(qm['q_wave'] - 80) < 0.6 and abs(qm['r2'] - 1) < 1e-6,
    {'q_wave': qm['q_wave'], 'q_theory': qm['q_theory'], 'diff': qm['q_wave_minus_theory'], 'r2': qm['r2'], 'n': qm['n_valid']})
r_att2 = E.compute({'source': 'synthetic', 'method': 'attenuation', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {'src': 'theory'}})
chk('attenuation theory source returns Q=80 exactly', r_att2['status'] == 'ok' and abs(r_att2['metrics']['q'] - 80) < 1e-9, r_att2['metrics']['q'])
r_avo = E.compute({'source': 'synthetic', 'method': 'avo', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
chk('synthetic AVO intercept 0.2 gradient -0.1', abs(r_avo['metrics']['intercept'] - 0.2) < 1e-6 and abs(r_avo['metrics']['gradient'] + 0.1) < 1e-6, r_avo['metrics'])
r_avo2 = E.compute({'source': 'synthetic', 'method': 'avo', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {'ang_hi': 10}})
chk('AVO angle range 0-10° -> insufficient (needs >=4 angles/span>=10)', r_avo2['status'] == 'insufficient' and r_avo2['metrics']['n_used'] == 3, r_avo2['metrics'].get('angles_used'))
r_coh0 = E.compute({'source': 'synthetic', 'method': 'coherence', 'channel': 'Z', 'start': 380, 'end': 401, 'params': {'width': 21, 'il': 3, 'xl': 3}})
r_coh1 = E.compute({'source': 'synthetic', 'method': 'coherence', 'channel': 'Z', 'start': 380, 'end': 401, 'params': {'width': 21, 'il': 5, 'xl': 5}})
# 中心 il=3 邻域不含错位行 → ≈1；中心 il=5 邻域跨错位行 4–5，t≈390 → 低于 1
chk('coherence: coherent zone ≈1, misaligned zone lower', r_coh0['metrics']['coh_center'] > 0.999 and r_coh1['metrics']['coh_center'] < 0.99,
    {'coh0': r_coh0['metrics']['coh_center'], 'coh1': r_coh1['metrics']['coh_center']})
r_dec = E.compute({'source': 'synthetic', 'method': 'transform', 'channel': 'Z', 'start': 0, 'end': 600, 'sub': 'deconv', 'params': {'sub': 'deconv'}})
pks = [p['index_in_frame'] for p in r_dec['metrics']['peaks'][:2]]
chk('deconvolution peaks at 200 and 400', pks[:2] == [200, 400], r_dec['metrics']['peaks'][:3])
# 4d) 帧数 117 与尾帧
fr = list(E.frame_ranges(0, 6000, 200, 50))
chk('frames: 117, first [0,200), last [5800,6000)', len(fr) == 117 and fr[0] == (0, 200) and fr[-1] == (5800, 6000), [fr[0], fr[-1]])
fr2 = list(E.frame_ranges(100, 573, 200, 50))
chk('tail frame for [100,573) = [400,573)', fr2[-1] == (400, 573), fr2[-1])
# 4e) 原 verify.py 回归（直接调用）
import verify as V  # noqa: E402
try:
    V.verify(); chk('verify.py PASS (11 methods + invalid inputs + scan/search/frame)', True)
except Exception as e:  # noqa
    chk('verify.py PASS', False, str(e))
print(json.dumps({'ok': out['ok'], 'n_checks': len(out['checks']), 'failed': [c for c in out['checks'] if not c['ok']]}, ensure_ascii=False))
(ROOT / 'ATTR/logs/acceptance_math.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
sys.exit(0 if out['ok'] else 1)
