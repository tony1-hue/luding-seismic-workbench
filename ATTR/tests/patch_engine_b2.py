# -*- coding: utf-8 -*-
"""Batch2 engine 补强：SNR 功率比；衰减近远波形+理论/波形两种谱源；AVO 摆动道集+角度范围+取样点高亮。
   ALGO_VERSION -> attr-1.2.0；set SNR 参数描述、AVO/衰减扫描参数。"""
import io
import re

p = r'F:\dsh-lab\workspace\outputs\seismic-transfer\scripts\attributes\attr_engine.py'
s = io.open(p, encoding='utf-8').read()
assert "ALGO_VERSION = 'attr-1.1.0'" in s or "ALGO_VERSION = 'attr-1.2.0'" in s
s = s.replace("ALGO_VERSION = 'attr-1.1.0'", "ALGO_VERSION = 'attr-1.2.0'")

# ---------------- SNR: power_ratio ----------------
a = """    m = {'n': L, 'frame': [start, end], 'phase': phase, 'sig_s': p['sig_s'], 'noise_s': p['noise_s'], 'gap_s': p['gap_s'],
         'snr_db': _num(db, 4) if status == 'ok' else None, 'mode': p['mode'], 'contaminated': contaminated,
         'sig_window': sig, 'noise_window': noise,
         'rms_signal': _num(info[1], 6) if info else None, 'rms_noise': _num(info[0], 6) if info else None}"""
b = """    m = {'n': L, 'frame': [start, end], 'phase': phase, 'sig_s': p['sig_s'], 'noise_s': p['noise_s'], 'gap_s': p['gap_s'],
         'snr_db': _num(db, 4) if status == 'ok' else None, 'mode': p['mode'], 'contaminated': contaminated,
         'sig_window': sig, 'noise_window': noise,
         'rms_signal': _num(info[1], 6) if info else None, 'rms_noise': _num(info[0], 6) if info else None,
         'power_ratio': _num((info[1] / info[0]) ** 2, 4) if (info and info[0] > 0) else None}"""
assert a in s
s = s.replace(a, b, 1)
a = """    notes = ['定义：SNR = 20·log10(RMS信号 / RMS噪声)，两窗分别按各自实际样本数求 RMS。',
             '信号窗=[到时, 到时+%.2f s)，噪声窗=[到时-%.2f s-%.2f s, 到时-%.2f s)。' % (p['sig_s'], p['gap_s'], p['noise_s'], p['gap_s'])]"""
b = """    notes = ['定义：SNR = 20·log10(RMS信号 / RMS噪声)，两窗分别按各自实际样本数求 RMS；功率比 = (RMSs/RMSn)²。',
             '信号窗=[到时, 到时+%.2f s)，噪声窗=[到时-%.2f s-%.2f s, 到时-%.2f s)。' % (p['sig_s'], p['gap_s'], p['noise_s'], p['gap_s'])]
    if manual:
        notes.append('手选固定窗口模式（不随帧移动）；当前手选：信号 [%.2f, %.2f) s / 噪声 [%.2f, %.2f) s。' % (p['m_sig0'], p['m_sig1'], p['m_noise0'], p['m_noise1']))"""
assert a in s
s = s.replace(a, b, 1)

# ---------------- AVO 参数 ----------------
a = """     'params': [_p('t0', '界面采样点', 200, 100, 500, 5, '采样点', '从道集该处取样', True),
                _e('sample_mode', '取样方法', 'point', [['point', '单点振幅'], ['rms3', '界面±2 点 RMS']], '', True),
                _p('exclude', '剔除角度(°)', -1, -1, 30, 1, '°', '-1 = 不剔除；可用扫描比较', True)],
     'scan': ['exclude']},"""
b = """     'params': [_p('t0', '界面采样点', 200, 100, 500, 5, '采样点', '从道集该处取样', True),
                _e('sample_mode', '取样方法', 'point', [['point', '单点振幅'], ['rms3', '界面±2 点 RMS']], '', True),
                _p('ang_lo', '角度范围下限', 0, 0, 30, 1, '°', '默认小角度 0–30°；超范围道不参与拟合', True),
                _p('ang_hi', '角度范围上限', 30, 5, 30, 1, '°', '', True),
                _p('exclude', '剔除角度(°)', -1, -1, 30, 1, '°', '-1 = 不剔除；可用扫描比较', True)],
     'scan': ['exclude', 'ang_lo', 'ang_hi']},"""
assert a in s
s = s.replace(a, b, 1)

# ---------------- 衰减参数：谱来源 ----------------
a = """     'params': [_p('band_lo', '频带下限', 5.0, 1.0, 20.0, 0.5, 'Hz', '参与拟合的频带', True),
                _p('band_hi', '频带上限', 30.0, 10.0, 48.0, 0.5, 'Hz', '', True),
                _p('delta_t', '传播时差 Δt', 0.5, 0.05, 2.0, 0.05, 's', '需独立依据', True),
                _p('r2_min', '拟合质量门槛', 0.8, 0.5, 0.99, 0.01, 'R²', '低于门槛不给有效 Q', True)],
     'scan': ['band_lo', 'band_hi', 'delta_t']},"""
b = """     'params': [_e('src', '谱对来源', 'wave', [['wave', '近/远道波形取谱（默认）'], ['theory', '理论谱对（合成解析）']], '合成实验同时保存理论与波形取谱，分别核对', True),
                _p('band_lo', '频带下限', 5.0, 1.0, 20.0, 0.5, 'Hz', '参与拟合的频带', True),
                _p('band_hi', '频带上限', 30.0, 10.0, 48.0, 0.5, 'Hz', '', True),
                _p('delta_t', '传播时差 Δt', 0.5, 0.05, 2.0, 0.05, 's', '需独立依据', True),
                _p('r2_min', '拟合质量门槛', 0.8, 0.5, 0.99, 0.01, 'R²', '低于门槛不给有效 Q', True)],
     'scan': ['band_lo', 'band_hi', 'delta_t', 'src']},"""
assert a in s
s = s.replace(a, b, 1)

# ---------------- 替换 _m_attenuation ----------------
i0 = s.index('def _m_attenuation(')
i1 = s.index('def _coh_matrix(')
new_att = '''def _m_attenuation(x_full, picks, start, end, p, meta):
    """合成实验：同时保留 近/远道时间波形、理论谱对与波形取谱两种谱源，分别拟合 Q 并报告偏差。"""
    dm = demo(); fs = meta['fs']
    f_th = dm['freq'].astype(float); near_th = dm['near'].astype(float); far_th = dm['far'].astype(float)
    lo, hi = p['band_lo'], p['band_hi']
    if lo > hi:
        lo, hi = hi, lo
    dt = p['delta_t']
    has_wave = ('near_wave' in dm) and ('far_wave' in dm)

    def fit_pair(f, near, far, label, extra=None):
        band = (f >= lo) & (f <= hi)
        valid = band & np.isfinite(f) & np.isfinite(near) & np.isfinite(far) & (f > 0) & (near > 0) & (far > 0)
        out = {'f': f, 'near': near, 'far': far, 'band': band, 'valid': valid, 'u': f[valid],
               'ratio': np.log(far[valid] / near[valid]), 'label': label}
        if extra:
            out.update(extra)
        if out['u'].size >= 8 and float(np.ptp(out['ratio'])) > 1e-12:
            slope, intercept = np.polyfit(out['u'], out['ratio'], 1)
            fitv = intercept + slope * out['u']
            r2 = float(1 - np.sum((out['ratio'] - fitv) ** 2) / np.sum((out['ratio'] - out['ratio'].mean()) ** 2))
            out.update({'slope': float(slope), 'intercept': float(intercept), 'r2': r2,
                        'q': float(-np.pi * dt / slope) if slope != 0 else None})
        return out

    th = fit_pair(f_th, near_th, far_th, '理论谱对')
    wave = None; wave_extra = {}
    wn = None; W = 200; near_c = 200; far_c = 250
    if has_wave:
        nw = dm['near_wave'].astype(float); fw = dm['far_wave'].astype(float)
        wn = signal.windows.hann(W, sym=False)
        seg_n = nw[near_c - W // 2: near_c + W // 2]; seg_f = fw[far_c - W // 2: far_c + W // 2]
        fw_ = np.fft.rfftfreq(W, 1.0 / fs)
        An = np.abs(np.fft.rfft((seg_n - seg_n.mean()) * wn)) / wn.sum() * 2
        Af = np.abs(np.fft.rfft((seg_f - seg_f.mean()) * wn)) / wn.sum() * 2
        An[0] /= 2; Af[0] /= 2
        wave = fit_pair(fw_, An, Af, '波形取谱', {'W': W, 'near_c': near_c, 'far_c': far_c})
        wave_extra = {'nw': nw, 'fw': fw, 'An': An, 'Af': Af}

    src = 'wave' if (wave is not None and p.get('src', 'wave') == 'wave') else 'theory'
    sel = wave if src == 'wave' else th
    panels = []
    if has_wave:
        t = np.arange(wave_extra['nw'].size) / fs
        panels.append({'type': 'line', 'id': 'waves', 'title': '近道/远道时间波形（合成，Δt=%.2f s；取谱窗 %d 点 Hann，中心 %d/%d 点）' % (dt, W, near_c, far_c),
                       'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度（合成，无量纲）',
                       'x': arr_json(t, 4),
                       'series': [{'name': '近道波形（中心 200）', 'color': 'blue', 'data': arr_json(wave_extra['nw'], 5)},
                                  {'name': '远道波形（延迟 Δt + 衰减）', 'color': 's', 'data': arr_json(wave_extra['fw'], 5)}],
                       'bands': [{'x0': (near_c - W // 2) / fs, 'x1': (near_c + W // 2) / fs, 'label': '近道取谱窗'},
                                 {'x0': (far_c - W // 2) / fs, 'x1': (far_c + W // 2) / fs, 'label': '远道取谱窗'}],
                       'marks': [{'x': near_c / fs, 'label': '近道 t=%.2f s' % (near_c / fs), 'color': 'p'},
                                 {'x': far_c / fs, 'label': '远道 (+%.2f s)' % dt, 'color': 's'}]})
    sf = sel['f']; snear = sel['near']; sfar = sel['far']
    panels.append({'type': 'line', 'id': 'spectra', 'title': '%s：近道/远道振幅谱（频带 %g–%g Hz 高亮）' % (sel['label'], lo, hi),
                   'xLabel': '频率 (Hz)', 'xUnit': 'Hz', 'yLabel': '幅度（单边）',
                   'x': arr_json(sf, 3),
                   'series': [{'name': '近道 A_near', 'color': 'blue', 'data': arr_json(snear, 5)},
                              {'name': '远道 A_far', 'color': 's', 'data': arr_json(sfar, 5)}],
                   'bands': [{'x0': lo, 'x1': hi, 'label': '拟合频带'}], 'marks': []})
    ell = sel['u']; er = sel['ratio']; exf = sf[sel['band'] & ~sel['valid']]
    scatter = {'type': 'scatter', 'id': 'logratio', 'title': '对数谱比 ln(A远/A近) 与拟合直线（%s，R²=%s）' % (sel['label'], ('%.4f' % sel['r2']) if 'r2' in sel else '—'),
               'xLabel': '频率 (Hz)', 'xUnit': 'Hz', 'yLabel': 'ln(A远/A近)',
               'x': arr_json(sf, 3),
               'series': [{'name': '有效频点', 'color': 'blue', 'points': [[round(float(ell[i]), 3), round(float(er[i]), 5)] for i in range(ell.size)]},
                          {'name': '剔除频点', 'color': 'muted', 'points': [[round(float(v), 3), None] for v in exf]}],
               'marks': [], 'bands': [{'x0': lo, 'x1': hi, 'label': '频带'}]}
    if 'slope' in sel:
        scatter['fitLine'] = {'x': [round(float(ell.min()), 3), round(float(ell.max()), 3)],
                              'y': [round(float(sel['intercept'] + sel['slope'] * ell.min()), 5), round(float(sel['intercept'] + sel['slope'] * ell.max()), 5)]}
    panels.append(scatter)

    ok = ('slope' in sel) and sel['slope'] < 0 and sel['r2'] >= p['r2_min']
    q = sel.get('q') if ok else None
    notes = []
    if 'slope' not in sel:
        notes.append('有效频点 %d < 8 或谱比无可辨变化：不给出斜率/Q。' % int(sel['u'].size))
    elif not ok:
        notes.append('不满足 Q 有效条件：' + ('斜率为非负；' if sel['slope'] >= 0 else '') + ('R² %.4f < 门槛 %g' % (sel['r2'], p['r2_min']) if sel['r2'] < p['r2_min'] else ''))
    notes.append('模型：ln(A远/A近) = c − πΔt·f/Q ⇒ Q = −πΔt/slope（Δt=%.2f s）。当前谱源=%s，斜率=%s，R²=%s，有效点 %d。' % (
        dt, src, ('%.5f' % sel['slope']) if 'slope' in sel else '—', ('%.4f' % sel['r2']) if 'r2' in sel else '—', int(sel['u'].size)))
    if has_wave:
        notes.append('合成输入已补齐：近道波形中心 200、远道波形中心 250（延迟 Δt=0.5 s，零相位衰减），取谱窗均为 200 点 Hann 并中心对齐；理论谱对 Q=%s、波形取谱 Q=%s。' % (
            ('%.3f' % th['q']) if 'q' in th else '—', ('%.3f' % wave['q']) if 'q' in wave else '—'))
    notes += ['R² 只是拟合质量筛选规则，不能单凭拟合分数确认地层吸收性质。',
              '有效频点 %d；剔除 %d 点（窗外/非正值）。' % (int(sel['u'].size), int(exf.size))]
    metrics = {'src': src, 'n_valid': int(sel['u'].size), 'n_excluded': int(exf.size), 'n_total': int(sf.size),
               'band': [lo, hi], 'delta_t': dt, 'r2_min': p['r2_min'],
               'slope': _num(sel.get('slope'), 6), 'intercept': _num(sel.get('intercept'), 6), 'r2': _num(sel.get('r2'), 5),
               'q': _num(q, 4) if ok else None, 'q_raw': _num(sel.get('q'), 4) if 'q' in sel else None,
               'q_theory': _num(th.get('q'), 4) if 'q' in th else None,
               'q_wave': _num(wave['q'], 4) if (wave is not None and 'q' in wave) else None,
               'q_wave_minus_theory': _num(wave['q'] - th['q'], 5) if (has_wave and 'q' in wave and 'q' in th) else None,
               'wave_centers': [200, 250] if has_wave else None, 'spectral_window': [W, 'hann'] if has_wave else None,
               'units': 'Q 无量纲；slope (1/Hz)'}
    return {'status': 'ok' if ok else 'insufficient', 'metrics': metrics, 'panels': panels, 'notes': notes,
            'quality': {'q_valid': bool(ok), 'has_waveforms': bool(has_wave)}}


'''
s = s[:i0] + new_att + s[i1:]

# ---------------- 替换 _m_avo ----------------
i0 = s.index('def _m_avo(')
i1 = s.index('def _m_transform(')
new_avo = '''def _m_avo(x_full, picks, start, end, p, meta):
    dm = demo(); ang = dm['angles'].astype(float); g = dm['gather'].astype(float)
    fs = meta['fs']; t0 = int(p['t0'])
    if not (0 <= t0 < g.shape[1]):
        raise ValueError('界面采样点越界')
    if p['sample_mode'] == 'rms3':
        a0, a1 = max(0, t0 - 2), min(g.shape[1], t0 + 3)
        amp = np.sign(g[:, t0]) * np.sqrt(np.mean(g[:, a0:a1] ** 2, axis=1)); used_desc = '界面 ±2 点 RMS（带符号）'
    else:
        amp = g[:, t0].copy(); used_desc = '界面单点振幅'
    lo, hi = float(p['ang_lo']), float(p['ang_hi'])
    if lo > hi:
        lo, hi = hi, lo
    in_range = (ang >= lo - 1e-9) & (ang <= hi + 1e-9)
    excl = int(p['exclude'])
    ex_mask = np.isclose(ang, excl) if excl >= 0 else np.zeros(ang.size, bool)
    mask = in_range & ~ex_mask
    used_ang = ang[mask]; used_amp = amp[mask]
    excluded_angles = [float(v) for v in ang[ex_mask & in_range]]
    out_range = [float(v) for v in ang[~in_range]]
    u = np.sin(np.deg2rad(used_ang)) ** 2
    ok_angles = used_ang.size >= 4 and float(np.ptp(used_ang)) >= 10 and float(used_ang.min()) >= 0 and float(used_ang.max()) <= 30
    gpanel = {'type': 'gather', 'id': 'gather',
              'title': '叠前角度道集（合成，%d 道 × %d 点；摆动曲线、统一幅度尺度、保留极性与相对振幅；界面 t0=%d）' % (ang.size, g.shape[1], t0),
              'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '角度 (°)',
              'x': arr_json(np.arange(g.shape[1]) / fs, 4),
              'traces': [arr_json(g[k], 5) for k in range(ang.size)],
              'labels': ['%.0f°' % a for a in ang],
              'highlight': int(np.argmax(mask)) if mask.any() else -1,
              'excludedIdx': [int(i) for i in np.flatnonzero(~mask)],
              'pickIndex': t0, 'pickLabel': '界面 t0=%d (%.2f s)' % (t0, t0 / fs)}
    panels = [gpanel]
    if not ok_angles:
        return {'status': 'insufficient', 'metrics': {'n_used': int(used_ang.size), 'angles_used': [float(v) for v in used_ang],
                                                      'excluded': excluded_angles, 'out_of_range': out_range,
                                                      'ang_lo': lo, 'ang_hi': hi, 't0': t0,
                                                      'delta_deg': float(np.ptp(used_ang)) if used_ang.size else 0},
                'panels': panels,
                'notes': ['角度条件不足（需 ≥4 个不同角度、跨度 ≥10°、范围 0–30°）：有效角度 %s，剔除 %s，范围外 %s。' % (
                    [float(v) for v in used_ang], excluded_angles, out_range)], 'quality': {'angles_ok': False}}
    B, A = np.polyfit(u, used_amp, 1)   # polyfit 返回 [斜率, 截距] → B(梯度), A(截距)
    fit = A + B * u
    rr = float(np.sqrt(np.mean((fit - used_amp) ** 2)))
    pts = [[round(float(u[i]), 5), round(float(used_amp[i]), 6)] for i in range(u.size)]
    excl_pts = []
    for a in excluded_angles:
        k = int(np.argmin(np.abs(ang - a)))
        excl_pts.append([round(float(np.sin(np.deg2rad(a)) ** 2), 5), round(float(amp[k]), 6)])
    panels.append({'type': 'scatter', 'id': 'fit', 'title': '振幅 vs sin²θ 与 A+B·sin²θ 拟合（%s，t0=%d，角度 %g–%g°）' % (used_desc, t0, lo, hi),
                   'xLabel': 'sin²θ', 'xUnit': '', 'yLabel': '振幅（带符号）',
                   'x': arr_json(u, 5),
                   'fitLine': {'x': [round(float(u.min()), 5), round(float(u.max()), 5)], 'y': [round(float(A + B * u.min()), 5), round(float(A + B * u.max()), 5)]},
                   'series': [{'name': '有效角度', 'color': 'blue', 'points': pts}] + ([{'name': '剔除角度', 'color': 'muted', 'points': excl_pts}] if excl_pts else []),
                   'marks': []})
    return {'status': 'ok', 'metrics': {'n_used': int(used_ang.size), 'angles_used': [float(v) for v in used_ang],
                                        'amplitudes_used': [round(float(v), 6) for v in used_amp],
                                        'excluded': excluded_angles, 'out_of_range': out_range, 'ang_lo': lo, 'ang_hi': hi,
                                        'delta_deg': float(np.ptp(used_ang)), 'intercept': _num(A, 6), 'gradient': _num(B, 6),
                                        'residual_rms': _num(rr, 6), 't0': t0, 'sample_mode': p['sample_mode']},
            'panels': panels,
            'notes': ['二项近似 A+B·sin²θ：截距 %.4f、梯度 %.4f、残差 RMS %.5f；有效角度 %s（n=%d，跨度 %.0f°）；剔除 %s；范围外 %s。' % (
                A, B, rr, [float(v) for v in used_ang], used_ang.size, float(np.ptp(used_ang)), excluded_angles, out_range),
                      '每次调整都会从道集按 t0/取样方式重新取样（当前：%s）。' % used_desc,
                      'AVO 需保幅、同反射界面、已校正的叠前角度道集（≥4 个不同角度、跨度≥10°、范围 0–30°）；当前为合成道集（A=0.2, B=−0.1 已知，禁止以偏移距代替角度）。'],
            'quality': {}}


'''
s = s[:i0] + new_avo + s[i1:]

# ---------------- coherence gather panel: highlight + no pickIndex ----------------
a = """         'traces': [[_num(float(v), 5) for v in sub[ii, jj]] for ii in range(len(ci)) for jj in range(len(cj))],
         'labels': ['il%d xl%d' % (ci[ii] + 1, cj[jj] + 1) for ii in range(len(ci)) for jj in range(len(cj))]},"""
b = """         'traces': [[_num(float(v), 5) for v in sub[ii, jj]] for ii in range(len(ci)) for jj in range(len(cj))],
         'labels': ['il%d xl%d' % (ci[ii] + 1, cj[jj] + 1) for ii in range(len(ci)) for jj in range(len(cj))],
         'highlight': 4, 'xStart': int(a)},"""
assert a in s
s = s.replace(a, b, 1)

io.open(p, 'w', encoding='utf-8').write(s)
import ast
ast.parse(s)
print('engine patched ok, len', len(s))
