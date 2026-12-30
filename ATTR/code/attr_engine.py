# -*- coding: utf-8 -*-
"""地震属性引擎：11 种方法（参数显式、可复算、可缓存），统一返回 panels/metrics/notes。

- 时窗一律左闭右开采样点；时间秒 = 采样点/fs；频率 Hz。
- 数值计算保留完整精度，图表数组仅做「保峰/均值」显示降采样并标注。
- 计算失败/数据不足返回 status 与原因，不伪造数值；JSON 中不允许 NaN/Infinity（统一转 null）。
"""
import hashlib
import json
import math
import os
import time
from pathlib import Path

import numpy as np
from scipy import signal

ROOT = Path(__file__).resolve().parent.parent.parent
STORE = ROOT / 'ATTR' / 'store'
CACHE = ROOT / 'ATTR' / 'cache'
DEV_PATH = STORE / 'dev_windows.npz'
DEMO_PATH = STORE / 'demo_inputs.npz'
ALGO_VERSION = 'attr-1.2.0'
FS = 100
WIN = 6000
CH = {'Z': 0, 'N': 1, 'E': 2}
CACHE.mkdir(parents=True, exist_ok=True)

_STATE = {}


def data_versions():
    st = _STATE
    if 'ver' not in st:
        def sha(p):
            h = hashlib.sha256()
            with open(p, 'rb') as f:
                for b in iter(lambda: f.read(1 << 20), b''):
                    h.update(b)
            return h.hexdigest()
        st['ver'] = {'devSha': sha(DEV_PATH)[:16], 'devBytes': DEV_PATH.stat().st_size,
                     'demoSha': sha(DEMO_PATH)[:16] if DEMO_PATH.exists() else '',
                     'algo': ALGO_VERSION, 'fs': FS, 'win': WIN}
    return st['ver']


def dev():
    """延迟加载开发集窗口（650×3×6000 float32）。"""
    if 'dev' not in _STATE:
        d = np.load(DEV_PATH, allow_pickle=False)
        _STATE['dev'] = {'x': d['x'], 'arrivals': d['arrivals'], 'rows': d['rows'], 'stations': d['stations'],
                         'groups': d['groups'], 'meta': json.loads(str(d['meta']))}
        _STATE['row2i'] = {int(r): i for i, r in enumerate(d['rows'])}
    return _STATE['dev']


def demo():
    if 'demo' not in _STATE:
        d = np.load(DEMO_PATH, allow_pickle=False)
        _STATE['demo'] = {k: d[k] for k in d.files}
    return _STATE['demo']


def sha1(obj):
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def frame_ranges(start, end, width, step):
    if not (0 <= start < end and 0 < step <= width):
        raise ValueError('时间范围、窗长或步长无效')
    left = start
    while left < end:
        right = min(left + width, end)
        yield left, right
        if right == end:
            break
        left += step


def phase_difference(current, reference):
    diff = np.asarray(current, float) - np.asarray(reference, float)
    return np.arctan2(np.sin(diff), np.cos(diff))


# ------------------------------------------------------------------ JSON helpers
def _num(v, nd=6):
    if v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    if not math.isfinite(f):
        return None
    return round(f, nd)


def arr_json(a, nd=5):
    a = np.asarray(a, float).ravel()
    return [_num(v, nd) if np.isfinite(v) else None for v in a]


def decimate(y, maxpts=700):
    """均值桶降采样（None 保留为缺口）。"""
    y = np.asarray(y, float)
    n = y.size
    if n <= maxpts:
        return [_num(v, 5) if np.isfinite(v) else None for v in y]
    edges = np.linspace(0, n, maxpts + 1).astype(int)
    out = []
    for i in range(maxpts):
        a, b = edges[i], max(edges[i + 1], edges[i] + 1)
        seg = y[a:b]
        fin = seg[np.isfinite(seg)]
        out.append(_num(fin.mean(), 5) if fin.size else None)
    return out


def minmax_wave(y, buckets=600):
    y = np.asarray(y, float)
    n = y.size
    edges = np.linspace(0, n, buckets + 1).astype(int)
    t, mn, mx = [], [], []
    for i in range(buckets):
        a, b = edges[i], max(edges[i + 1], edges[i] + 1)
        seg = y[a:b]
        if not seg.size:
            continue
        t.append(round(((a + b - 1) / 2.0) / FS, 4))
        mn.append(_num(seg.min(), 5)); mx.append(_num(seg.max(), 5))
    return t, mn, mx


def wavelet_panel(x, fs=FS, picks=None, start=0, title='原始波形（当前帧）'):
    t = (np.arange(x.size) + start) / fs
    return {'type': 'line', 'id': 'wave', 'title': title, 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度',
            'x': [round(float(v), 4) for v in t] if x.size <= 800 else None,
            'series': [{'name': '波形', 'color': 'blue', 'data': decimate(x)}],
            'sampleSeries': [{'name': '波形', 'color': 'blue', 'data': arr_json(x, 5)}] if x.size <= 800 else None,
            'marks': [{'x': round(p / fs, 4), 'label': k, 'color': 'p' if k == 'P' else 's'} for k, p in (picks or {}).items() if p is not None and start <= p < start + x.size],
            'notes': '显示降采样：均值桶（≤700 点）；图形缩放不改变计算。'}


# ------------------------------------------------------------------ method metadata
def _p(key, label, default, vmin, vmax, step, unit='', desc='', scan=False):
    return {'key': key, 'label': label, 'unit': unit, 'default': default, 'min': vmin, 'max': vmax,
            'step': step, 'desc': desc, 'scan': scan, 'type': 'number'}


def _e(key, label, default, options, desc='', scan=False):
    return {'key': key, 'label': label, 'default': default, 'options': options, 'desc': desc, 'scan': scan, 'type': 'enum'}


def _b(key, label, default, desc='', scan=False):
    return {'key': key, 'label': label, 'default': default, 'desc': desc, 'scan': scan, 'type': 'bool'}


METHODS = [
    {'id': 'autocorr', 'name': '自相关分析', 'short': 'Autocorr', 'group': '时域', 'frames': 'time',
     'frame': {'width': 2.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': '去均值后零延迟能量归一化自相关 R(τ)，标零延迟/半高/首次半高点/首个旁瓣。最大延迟只裁图，最大延迟窗改变才重算相关。',
     'params': [_p('max_lag_s', '最大显示延迟', 1.0, 0.05, 2.0, 0.01, 's', '仅裁剪显示范围，不影响相关计算', True),
                _b('detrend', '去均值', True, 'R(0)=1 以能量归一化（固定 energy 归一化）')],
     'scan': ['max_lag_s']},
    {'id': 'spectrum', 'name': '傅里叶谱与功率谱', 'short': 'Spectrum', 'group': '频域', 'frames': 'time',
     'frame': {'width': 2.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': '单边幅值谱（窗相干增益校正）与 Welch 功率谱密度（上/下两图共享频率轴）。',
     'params': [_e('window', '窗函数', 'hann', [['hann', 'Hann'], ['hamming', 'Hamming'], ['boxcar', '矩形']], '奇偶长度均正确', True),
                _p('seg_len', 'Welch 分段长度', 128, 32, 1024, 32, '点', '分段长度决定真实频率分辨率', True),
                _p('overlap', '重叠率', 50, 0, 90, 5, '%'),
                _p('fft_len', 'FFT 长度（零填充）', 512, 64, 4096, 64, '点', '只加密频率网格', True),
                _p('band_lo', '频带下限', 2.0, 0.0, 49.0, 0.5, 'Hz'), _p('band_hi', '频带上限', 20.0, 1.0, 50.0, 0.5, 'Hz'),
                _e('scale', '显示刻度', 'linear', [['linear', '线性'], ['log', '对数 (dB)']], '零值在对数下留空掩码', True)],
     'scan': ['window', 'seg_len']},
    {'id': 'amplitude', 'name': '振幅特征', 'short': 'Amplitude', 'group': '时域', 'frames': 'time',
     'frame': {'width': 2.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': '正/负/绝对峰与位置、RMS、峰峰值、能量、分位数、滑动 RMS/峰峰值与振幅直方图。能量=Σy²（幅度²·样本）。',
     'params': [_p('win_s', '滑窗长度', 0.5, 0.1, 2.0, 0.05, 's', '滑动 RMS/峰峰值窗长', True),
                _p('step_s', '滑窗步长', 0.1, 0.05, 1.0, 0.05, 's'),
                _e('baseline', '基线处理', 'mean', [['mean', '去均值'], ['none', '不去均值']], '原始幅度与去均值结果分别标注'),
                _p('percentile', '上分位', 95, 50, 99, 1, '%', 'P95 分位值', True)],
     'scan': ['win_s']},
    {'id': 'complex', 'name': '复地震道分析', 'short': 'Complex', 'group': '时域', 'frames': 'time',
     'frame': {'width': 2.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': 'Hilbert 解析信号：包络、正交分量、瞬时相位（弧度，支持包裹/展开）、瞬时频率（Hz，有符号）。低包络与边缘为空缺掩码，不填零。',
     'params': [_p('mask_thr', '低包络阈值', 0.05, 0.01, 0.5, 0.01, '峰值比', '包络 < 阈值×最大包络 → 掩蔽', True),
                _p('edge_frac', '边缘排除', 0.02, 0.0, 0.1, 0.005, '帧长比', '两端不解释相位/频率'),
                _p('smooth_s', '频率平滑宽度', 0.05, 0.0, 0.2, 0.01, 's', '瞬时频率滑动平均（0=不平滑）'),
                _e('phase_mode', '相位显示', 'unwrapped', [['unwrapped', '展开'], ['wrapped', '包裹 ±π']], '相位差用圆周差', True)],
     'scan': ['mask_thr']},
    {'id': 'snr', 'name': '信噪比分析', 'short': 'SNR', 'group': '质量', 'frames': 'time',
     'frame': {'width': 4.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': '20·log10(RMS信号/RMS噪声)。默认信号/噪声各 1 s、保护间隔 0.2 s；噪声窗在参考相位之前。帧内放不下两窗时给出原因并留空。',
     'params': [_e('phase', '参考相位', 'P', [['P', 'P 相'], ['S', 'S 相']], 'S 相噪声窗可能含 P 尾波（污染风险）', True),
                _p('sig_s', '信号窗长', 1.0, 0.25, 2.0, 0.25, 's', '信号窗 = [到时, 到时+长度)', True),
                _p('noise_s', '噪声窗长', 1.0, 0.25, 2.0, 0.25, 's', '噪声窗 = [到时-间隔-长度, 到时-间隔)', True),
                _p('gap_s', '保护间隔', 0.2, 0.0, 1.0, 0.05, 's'),
                _e('mode', '取窗方式', 'auto', [['auto', '按参考到时自动'], ['manual', '手选固定窗口（全窗时间）']], '手选窗与自动窗分别标注'),
                _p('m_sig0', '手选信号起', 20.0, 0.0, 60.0, 0.25, 's', 'manual 模式：信号窗起点（全窗时间）'),
                _p('m_sig1', '手选信号止', 21.0, 0.0, 60.0, 0.25, 's', 'manual 模式：信号窗终点'),
                _p('m_noise0', '手选噪声起', 18.8, 0.0, 60.0, 0.25, 's', 'manual 模式：噪声窗起点'),
                _p('m_noise1', '手选噪声止', 19.8, 0.0, 60.0, 0.25, 's', 'manual 模式：噪声窗终点')],
     'scan': ['sig_s', 'noise_s', 'gap_s']},
    {'id': 'resolution', 'name': '相对分辨率分析', 'short': 'Resolution', 'group': '时域', 'frames': 'time',
     'frame': {'width': 2.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': '自相关主瓣（对称）半高全宽 FWHM = 2×h，h 为首次下降到阈值比例的插值位置。仅时间尺度，无独立速度依据不换算厚度。',
     'params': [_p('frac', '半高比例', 0.5, 0.2, 0.8, 0.05, '比例', '改变比例即改变实际宽度定义', True),
                _p('band_lo', '预处理下限', 0.0, 0.0, 40.0, 1.0, 'Hz', '0=不做带通'),
                _p('band_hi', '预处理上限', 0.0, 0.0, 50.0, 1.0, 'Hz', '0=不做带通')],
     'scan': ['frac']},
    {'id': 'ar', 'name': '自回归分析', 'short': 'AR', 'group': '时域', 'frames': 'time',
     'frame': {'width': 3.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': 'AR(p) 最小二乘（默认 p=8）。前 fit_frac 样本拟合，其余留作验证（样本顺序划分，不用验证样本拟合）。极点模≥1 标为不稳定。',
     'params': [_p('order', '阶数 p', 8, 2, 24, 1, '', '阶数过大可能秩不足', True),
                _p('fit_frac', '拟合占比', 0.7, 0.4, 0.85, 0.05, '帧长比', '时间先后划分训练/验证', True),
                _b('detrend', '去均值', True, '')],
     'scan': ['order']},
    {'id': 'attenuation', 'name': '地层平均吸收衰减', 'short': 'Attenuation', 'group': '专门', 'frames': 'single',
     'frame': {'width': 6.0, 'step': 6.0}, 'real': False, 'synthetic': True,
     'desc': '同源可比谱对 ln(A远/A近)=c−πΔt·f/Q；需频带、传播时差、响应校正与拟合质量门槛（默认 R²≥0.8）。真实单台波形不满足条件 → 数据不足。',
     'params': [_e('src', '谱对来源', 'wave', [['wave', '近/远道波形取谱（默认）'], ['theory', '理论谱对（合成解析）']], '合成实验同时保存理论与波形取谱，分别核对', True),
                _p('band_lo', '频带下限', 5.0, 1.0, 20.0, 0.5, 'Hz', '参与拟合的频带', True),
                _p('band_hi', '频带上限', 30.0, 10.0, 48.0, 0.5, 'Hz', '', True),
                _p('delta_t', '传播时差 Δt', 0.5, 0.05, 2.0, 0.05, 's', '需独立依据', True),
                _p('r2_min', '拟合质量门槛', 0.8, 0.5, 0.99, 0.01, 'R²', '低于门槛不给有效 Q', True)],
     'scan': ['band_lo', 'band_hi', 'delta_t', 'src']},
    {'id': 'coherence', 'name': '相干体分析', 'short': 'Coherence', 'group': '专门', 'frames': 'time',
     'frame': {'width': 0.21, 'step': 0.05}, 'real': False, 'synthetic': True,
     'desc': '3×3 空间邻域 semblance 滑动（默认 21 点窗），输出对齐空间网格 [inline,crossline,time]。同相区域≈1，错位下降，零能量留空。仅已对齐、有几何的三维资料可用。',
     'params': [_p('width', '时间窗长', 21, 5, 41, 2, '点', '奇数窗；输出时间=窗口中心', True),
                _p('il', '中心 inline（原 9×9 网格行号）', 5, 2, 8, 1, '', '3×3 邻域中心，取 2–8；错位界面在行 4–5', True),
                _p('xl', '中心 crossline（原 9×9 网格列号）', 5, 2, 8, 1, '', '', False)],
     'scan': ['width', 'il']},
    {'id': 'avo', 'name': 'AVO 分析', 'short': 'AVO', 'group': '专门', 'frames': 'single',
     'frame': {'width': 6.0, 'step': 6.0}, 'real': False, 'synthetic': True,
     'desc': 'A+B·sin²θ 拟合（带符号振幅、小角度 0–30°）。需保幅、同反射界面、已校正、≥4 个不同角度且跨度≥10°。普通三分量台站不具备条件。',
     'params': [_p('t0', '界面采样点', 200, 100, 500, 5, '采样点', '从道集该处取样', True),
                _e('sample_mode', '取样方法', 'point', [['point', '单点振幅'], ['rms3', '界面±2 点 RMS']], '', True),
                _p('ang_lo', '角度范围下限', 0, 0, 30, 1, '°', '默认小角度 0–30°；超范围道不参与拟合', True),
                _p('ang_hi', '角度范围上限', 30, 5, 30, 1, '°', '', True),
                _p('exclude', '剔除角度(°)', -1, -1, 30, 1, '°', '-1 = 不剔除；可用扫描比较', True)],
     'scan': ['exclude', 'ang_lo', 'ang_hi']},
    {'id': 'transform', 'name': '变换与反演', 'short': 'STFT/Deconv', 'group': '变换', 'frames': 'time',
     'frame': {'width': 4.0, 'step': 0.5}, 'real': True, 'synthetic': True,
     'desc': 'STFT 时频热图（默认窗 min(256,帧长)、~75% 重叠）；已知子波正则反褶积（正则 = reg×max|W|²），缺核准子波时只提供 STFT。',
     'params': [_e('sub', '子页', 'stft', [['stft', 'STFT 时频'], ['deconv', '反褶积']], '', False),
                _p('win', 'STFT 窗长', 128, 32, 256, 16, '点', '默认 min(256,帧长)', True),
                _p('step', 'STFT 步长', 32, 4, 128, 4, '点'),
                _e('window', 'STFT 窗', 'hann', [['hann', 'Hann'], ['hamming', 'Hamming'], ['boxcar', '矩形']], '', True),
                _p('fft_len', 'FFT 长度', 256, 64, 1024, 64, '点'),
                _p('dyn', '显示动态范围', 60, 20, 120, 5, 'dB'),
                _p('t_sel', '定位时刻', 0.5, 0.0, 1.0, 0.05, '帧内比例', '点击热图更新（前端换算）'),
                _p('reg', '反褶积正则', 0.01, 0.0001, 1.0, 0.001, '×max|W|²', '越大越平滑', True)],
     'scan': ['win', 'reg']},
]
METHOD_BY_ID = {m['id']: m for m in METHODS}


def default_params(mid):
    return {p['key']: p['default'] for p in METHOD_BY_ID[mid]['params']}


def validate_params(mid, params):
    m = METHOD_BY_ID.get(mid)
    if not m:
        raise ValueError('未知方法：%s' % mid)
    out = {}
    raw = dict(default_params(mid))
    if params:
        for k, v in params.items():
            if k not in raw:
                raise ValueError('参数不在白名单：%s' % k)
            raw[k] = v
    for p in m['params']:
        k = p['key']; v = raw[k]
        if p['type'] == 'number':
            try:
                v = float(v)
            except Exception:
                raise ValueError('%s 需要数值' % k)
            if not (p['min'] - 1e-9 <= v <= p['max'] + 1e-9):
                raise ValueError('%s=%s 超出范围 [%s, %s]' % (k, v, p['min'], p['max']))
            if k in ('seg_len', 'fft_len', 'win', 'step', 'order', 'width', 'il', 'xl', 't0', 'dyn', 'exclude'):
                v = int(round(v))
            out[k] = v
        elif p['type'] == 'eval' or p['type'] == 'enum':
            opts = [o[0] for o in p['options']]
            if v not in opts:
                raise ValueError('%s=%s 不在 %s' % (k, v, opts))
            out[k] = v
        else:
            out[k] = bool(v)
    if mid == 'coherence' and out.get('width') % 2 == 0:
        out['width'] = int(out['width']) + 1
    return out


# ------------------------------------------------------------------ frames
def frame_grid(mid, params, source, length):
    m = METHOD_BY_ID[mid]
    if m['frames'] == 'single' or (mid == 'transform' and params.get('sub') == 'deconv'):
        return {'mode': 'single', 'width': length, 'step': length, 'total': 1, 'length': length}
    if mid == 'coherence':
        w = int(params.get('width', 21)); st = 5
    else:
        w = int(round(m['frame']['width'] * FS)); st = int(round(m['frame']['step'] * FS))
    w = min(w, length); st = max(1, min(st, w))
    total = 0
    for _ in frame_ranges(0, length, w, st):
        total += 1
    return {'mode': 'time', 'width': w, 'step': st, 'total': total, 'length': length}


# ------------------------------------------------------------------ loaders
def _load_source(source, row, channel):
    """返回 (x_full, picks_abs, meta)。real: row 为源行号；synthetic: row 忽略。"""
    if source == 'real':
        d = dev()
        i = _STATE['row2i'].get(int(row))
        if i is None:
            raise ValueError('行号 %s 不在开发集索引中' % row)
        x = d['x'][i, CH[channel], :].astype(np.float64)
        p, s = int(d['arrivals'][i, 0]), int(d['arrivals'][i, 1])
        _STATE['_x3'] = d['x'][i].astype(np.float32)
        return x, {'P': p if p >= 0 else None, 'S': s if s >= 0 else None}, {
            'source': 'real', 'row': int(row), 'devIndex': i, 'channel': channel, 'fs': FS, 'length': int(x.size),
            'station': str(d['stations'][i]), 'event': str(d['groups'][i]),
            'unit': '幅度（数据集归一化值）', 'dataVersion': data_versions()['devSha']}
    dm = demo()
    _STATE['_x3'] = None
    return dm['x'].astype(np.float64), {'P': int(dm['picks'][0]), 'S': int(dm['picks'][1])}, {
        'source': 'synthetic', 'row': None, 'channel': channel, 'fs': int(dm['fs']), 'length': int(dm['x'].size),
        'unit': '合成幅度（Ricker 子波叠加，无量纲）', 'dataVersion': data_versions()['demoSha'],
        'note': '合成实验（seed=42, 12 Hz Ricker, P=200, S=400）'}


# ------------------------------------------------------------------ compute
def compute(payload):
    """核心入口：payload={source, method, row, channel, start, end, params, sub}"""
    if not isinstance(payload, dict):
        raise ValueError('请求体必须是对象')
    allowed = {'source', 'method', 'row', 'channel', 'start', 'end', 'params', 'sub'}
    for k in payload:
        if k not in allowed:
            raise ValueError('字段不在白名单：%s' % k)
    source = payload.get('source', 'real')
    if source not in ('real', 'synthetic'):
        raise ValueError('source 必须是 real 或 synthetic')
    mid = payload.get('method')
    m = METHOD_BY_ID.get(mid)
    if not m:
        raise ValueError('未知方法：%s' % mid)
    channel = payload.get('channel', 'Z')
    if channel not in CH:
        raise ValueError('channel 必须是 Z/N/E')
    params = validate_params(mid, payload.get('params'))
    if payload.get('sub') and mid == 'transform':
        if payload['sub'] not in ('stft', 'deconv'):
            raise ValueError('sub 必须是 stft 或 deconv')
        params['sub'] = payload['sub']
    x_full, picks, meta = _load_source(source, payload.get('row'), channel)
    L = int(x_full.size)
    start = int(payload.get('start', 0)); end = int(payload.get('end', 0))
    if end <= start:
        end = min(L, start + int(m['frame']['width'] * meta['fs']))
    if not (0 <= start < end <= L):
        raise ValueError('时窗必须满足 0 ≤ start < end ≤ %d' % L)
    key = sha1({'v': data_versions(), 'algo': ALGO_VERSION, 'source': source, 'mid': mid, 'ch': channel,
                'row': payload.get('row'), 'start': start, 'end': end, 'params': params})
    cf = CACHE / ('%s.json' % key)
    if cf.exists():
        try:
            res = json.loads(cf.read_text(encoding='utf-8'))
            res['cache'] = 'hit'
            return res
        except Exception:
            pass
    grid = frame_grid(mid, params, source, L)
    res = {'ok': True, 'method': mid, 'methodName': m['name'], 'source': source, 'algorithmVersion': ALGO_VERSION,
           'dataVersion': meta['dataVersion'], 'params': params, 'frame': {'start': start, 'end': end},
           'frames': grid, 'meta': meta, 'cache': 'miss'}
    real_applicable = m['real']
    if source == 'real' and not real_applicable:
        res.update({'ok': False, 'status': 'insufficient', 'metrics': {}, 'panels': [],
                    'notes': ['真实单台三分量窗不具备本方法所需条件（%s）。' % _missing_hint(mid),
                              '可在“来源”切换到合成实验查看完整流程；合成结果单独标注，不用于真实数据结论。'],
                    'quality': {'status': 'insufficient'}})
        res['wave'] = _wave_full(source, channel, meta, x_full, picks, None, None, notes=None)
        _store(key, res)
        return res
    try:
        out = _COMPUTE[mid](x_full, picks, start, end, params, meta)
    except ValueError as e:
        res.update({'ok': False, 'status': 'failed', 'error': str(e), 'metrics': {}, 'panels': [],
                    'notes': ['计算失败：%s' % e], 'quality': {}})
        out = res
    except Exception as e:  # noqa
        res.update({'ok': False, 'status': 'failed', 'error': '%s: %s' % (type(e).__name__, e), 'metrics': {}, 'panels': [],
                    'notes': ['计算异常：%s' % e], 'quality': {}})
        out = res
    if out is not res:
        res.update(out)
        res['ok'] = res.get('status', 'ok') == 'ok'
    res.setdefault('status', 'ok' if res.get('ok') else 'failed')
    # 波形总览
    res['wave'] = _wave_full(source, channel, meta, x_full, picks, start, end, notes=None)
    res['wave3'] = _wave3(source, channel, meta, x_full, picks, start, end)
    _store(key, res)
    return res


def _missing_hint(mid):
    return {'attenuation': '缺同源可比谱对、传播时差与响应校正',
            'coherence': '缺有空间几何且已对齐的三维道集（当前为单台 ZNE 记录）',
            'avo': '缺保幅叠前角度道集（当前为三分量台站数据）'}.get(mid, '缺必要输入条件')


def _store(key, res):
    if res.get('status') == 'failed':
        return
    try:
        tmp = CACHE / ('%s.json.tmp' % key)
        tmp.write_text(json.dumps(res, ensure_ascii=False, allow_nan=False), encoding='utf-8')
        os.replace(tmp, CACHE / ('%s.json' % key))
        files = sorted(CACHE.glob('*.json'), key=lambda p: p.stat().st_mtime)
        for old in files[:-600]:
            old.unlink()
    except Exception:
        pass


def _wave3(source, channel, meta, x_full, picks, start, end):
    fs = meta['fs']
    x3 = _STATE.get('_x3')
    chan = [(n, x3[c].astype(float)) for c, n in enumerate('ZNE')] if (source == 'real' and x3 is not None) else [(channel, x_full)]
    buckets = 600
    out = []
    for nm, arr in chan:
        t, mn, mx = minmax_wave(arr, buckets)
        out.append({'name': nm, 't': t, 'min': mn, 'max': mx})
    return {'channels': out, 'fs': fs, 'length': int(x_full.size), 'picks': {'P': picks.get('P'), 'S': picks.get('S')},
            'selected': channel, 'frames': [start, end]}


def _wave_full(source, channel, meta, x_full, picks, start, end, notes=None):
    fs = meta['fs']; L = x_full.size
    buckets = min(700, max(120, L // 10))
    t, mn, mx = minmax_wave(x_full, buckets)
    return {'channel': channel, 'fs': fs, 'length': L, 't': t, 'min': mn, 'max': mx,
            'picks': {'P': picks.get('P'), 'S': picks.get('S')},
            'frame': [start, end] if start is not None else None,
            'unit': meta['unit'], 'source': source,
            'downsample': 'min/max 桶（%d 桶，保峰）；缩放不重采样原始计算' % buckets}


# ------------------------------------------------------------------ 11 methods
def _m_autocorr(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end]; n = seg.size
    if n < 64:
        raise ValueError('帧长 %d < 64 点，无法计算自相关' % n)
    y = seg - seg.mean() if p['detrend'] else seg
    energy = float(y @ y)
    if energy <= 0:
        return {'status': 'insufficient', 'metrics': {'n': n, 'energy': 0.0},
                'panels': [], 'notes': ['常量道/零能量：自相关无有效波动（未计算 R(τ)）。'], 'quality': {'constant': True}}
    ac = signal.correlate(y, y, mode='full', method='fft')[n - 1:] / energy
    maxlag = min(n - 1, int(round(p['max_lag_s'] * fs)))
    lags = np.arange(maxlag + 1) / fs
    acd = ac[:maxlag + 1]
    half = None; j = None
    below = np.flatnonzero(ac <= 0.5)
    if below.size:
        j = int(below[0])
        if j == 0:
            half = 0.0
        else:
            denom = (ac[j - 1] - ac[j]).item() if hasattr((ac[j - 1] - ac[j]), 'item') else (ac[j - 1] - ac[j])
            half = ((j - 1) + ((ac[j - 1] - 0.5) / denom if denom != 0 else 0)) / fs
    sidelobe = None
    if j is not None and j + 3 < n:
        k = int(np.argmax(ac[j + 2:min(n, j + 2 + int(fs))])) + j + 2
        sidelobe = {'lag_s': round(k / fs, 4), 'value': _num(ac[k], 5)}
    t = (np.arange(n) + start) / fs
    panels = [
        {'type': 'line', 'id': 'seg', 'title': '当前帧波形（去均值前/后）', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度',
         'x': arr_json(t, 4) if n <= 800 else [round(float(v), 4) for v in np.linspace(t[0], t[-1], 400)],
         'series': [{'name': '原始', 'color': 'muted', 'data': decimate(seg)}, {'name': '去均值', 'color': 'blue', 'data': decimate(y)}],
         'marks': [{'x': round(pp / fs, 4), 'label': k, 'color': 'p' if k == 'P' else 's'} for k, pp in picks.items() if pp is not None and start <= pp < end]},
        {'type': 'line', 'id': 'ac', 'title': '归一化自相关 R(τ)', 'xLabel': '延迟 (s)', 'xUnit': 's', 'yLabel': 'R(τ)',
         'x': arr_json(lags, 4), 'series': [{'name': '当前帧', 'color': 'blue', 'data': arr_json(acd, 5)}],
         'marks': [{'x': 0, 'label': '零延迟', 'color': 'blue'}] +
                  ([{'x': round(half, 4), 'label': '首次半高 %.3f s' % half, 'color': 'p'}] if half is not None else []) +
                  ([{'x': sidelobe['lag_s'], 'label': '首个旁瓣', 'color': 's'}] if sidelobe else []),
         'hlines': [{'y': 0.5, 'label': '半高'}], 'zeroLine': True},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'energy': round(energy, 4), 'ac0': _num(ac[0], 6), 'half_lag_s': _num(half, 5),
                                        'fwhm_s': _num(2 * half, 5) if half is not None else None, 'sidelobe': sidelobe,
                                        'max_lag_used_s': round(maxlag / fs, 3), 'detrend': bool(p['detrend'])},
            'panels': panels, 'notes': ['归一化：R(0)=1（能量归一化）。最大显示延迟只裁图，不改变相关计算。',
                                        '当前帧 [%d, %d) 共 %d 点。' % (start, end, n)], 'quality': {}}


def _m_spectrum(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end]; n = seg.size
    if n < 16:
        raise ValueError('帧长 %d < 16 点，无法计算频谱' % n)
    y = seg - seg.mean()
    wmap = {'hann': signal.windows.hann(n, sym=False), 'hamming': signal.windows.hamming(n, sym=False), 'boxcar': np.ones(n)}
    win = wmap[p['window']]
    amp = np.abs(np.fft.rfft(y * win)) / win.sum()
    amp[1:] *= 2.0
    if n % 2 == 0:
        amp[-1] /= 2.0
    freq = np.fft.rfftfreq(n, 1.0 / fs)
    nperseg = int(min(max(8, p['seg_len']), n)); noverlap = int(round(nperseg * p['overlap'] / 100.0))
    nfft = int(max(nperseg, p['fft_len']))
    fw, psd = signal.welch(y, fs, window=p['window'], nperseg=nperseg, noverlap=noverlap, nfft=nfft, scaling='density')
    lo, hi = p['band_lo'], p['band_hi']
    if lo > hi:
        lo, hi = hi, lo
    band = (freq >= lo) & (freq <= hi)
    dom = int(np.argmax(amp)) if amp.size else 0
    band_amp_energy = float(np.sum(amp[band] ** 2))
    psd_band = float(np.sum(psd[(fw >= lo) & (fw <= hi)]) * (fw[1] - fw[0])) if fw.size > 1 else 0.0
    psd_total = float(np.sum(psd) * (fw[1] - fw[0])) if fw.size > 1 else 0.0
    scale = p['scale']
    def tr(v, ref):
        if scale == 'linear':
            return v
        out = np.full_like(v, np.nan)
        pos = v > 0
        out[pos] = 10 * np.log10(v[pos] / ref)
        return out
    amp_ref = float(amp.max()) if amp.max() > 0 else 1.0
    psd_ref = float(psd.max()) if psd.max() > 0 else 1.0
    amp_y = tr(amp, amp_ref); psd_y = tr(psd, psd_ref)
    panels = [
        {'type': 'line', 'id': 'amp', 'title': '单边幅值谱（%s 窗，相干增益校正；%s）' % (p['window'], '线性' if scale == 'linear' else '归一化 dB'),
         'xLabel': '频率 (Hz)', 'xUnit': 'Hz', 'yLabel': '幅值' if scale == 'linear' else '幅值 (dB re max)',
         'x': arr_json(freq[:450], 4), 'series': [{'name': '幅值谱', 'color': 'blue', 'data': arr_json(amp_y[:450], 6)}],
         'bands': [{'x0': lo, 'x1': hi, 'label': '频带 %g–%g Hz' % (lo, hi)}],
         'marks': [{'x': round(float(freq[dom]), 4), 'label': '主频 %.2f Hz' % freq[dom], 'color': 'p'}]},
        {'type': 'line', 'id': 'psd', 'title': 'Welch 功率谱密度（nperseg=%d，nfft=%d）' % (nperseg, nfft),
         'xLabel': '频率 (Hz)', 'xUnit': 'Hz', 'yLabel': 'PSD (幅度²/Hz)' if scale == 'linear' else 'PSD (dB re max)',
         'x': arr_json(fw[:450], 4), 'series': [{'name': 'PSD', 'color': 's', 'data': arr_json(psd_y[:450], 6)}],
         'bands': [{'x0': lo, 'x1': hi, 'label': '频带'}], 'marks': []},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'window': p['window'], 'dominant_hz': round(float(freq[dom]), 4),
                                        'peak_amp': _num(amp[dom], 6), 'band_lo': lo, 'band_hi': hi,
                                        'band_amp_energy': round(band_amp_energy, 6), 'band_psd_power': _num(psd_band, 6),
                                        'psd_integral': _num(psd_total, 6), 'df_spec_hz': round(fs / n, 4),
                                        'df_welch_hz': round(fs / nperseg, 4), 'df_fft_hz': round(fs / nfft, 4),
                                        'nyquist_hz': fs / 2, 'band_energy': _num(psd_band, 6)},
            'panels': panels,
            'notes': ['幅值谱为单边谱：除 DC 与 Nyquist 外 ×2，并除以窗系数之和（相干增益校正）。',
                      '零填充只加密频率网格（Δf_fft=%.4f Hz）；真实分辨率由分段长度决定（Δf_welch=%.4f Hz）。' % (fs / nfft, fs / nperseg)],
            'quality': {}}


def _m_amplitude(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end]; n = seg.size
    if n < 4:
        raise ValueError('帧长不足')
    y = seg - seg.mean() if p['baseline'] == 'mean' else seg
    w = max(2, int(round(p['win_s'] * fs))); st = max(1, int(round(p['step_s'] * fs)))
    idx = np.arange(0, max(1, n - w + 1), st)
    rms_s, p2p_s, tc = [], [], []
    for i in idx:
        seg2 = y[i:i + w]
        if seg2.size < w:
            break
        rms_s.append(float(np.sqrt(np.mean(seg2 ** 2)))); p2p_s.append(float(seg2.max() - seg2.min()))
        tc.append((start + i + w / 2.0) / fs)
    ipp = int(np.argmax(y)); inn = int(np.argmin(y)); ia = int(np.argmax(np.abs(y)))
    hist, edges = np.histogram(y, bins=24)
    q = np.percentile(y, [5, 50, p['percentile']])
    energy = float(np.sum(y ** 2))
    panels = [
        {'type': 'line', 'id': 'rms', 'title': '滑动 RMS（窗 %g s，步 %g s）' % (p['win_s'], p['step_s']), 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': 'RMS',
         'x': [round(v, 4) for v in tc], 'series': [{'name': 'RMS', 'color': 'blue', 'data': arr_json(rms_s, 6)}], 'marks': []},
        {'type': 'line', 'id': 'p2p', 'title': '滑动峰峰值（同窗）', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '峰峰值',
         'x': [round(v, 4) for v in tc], 'series': [{'name': '峰峰值', 'color': 'p', 'data': arr_json(p2p_s, 6)}], 'marks': []},
        {'type': 'bars', 'id': 'hist', 'title': '振幅直方图（%s）' % ('去均值' if p['baseline'] == 'mean' else '原始'),
         'xLabel': '幅度区间中心', 'xUnit': '', 'yLabel': '计数',
         'x': [round(float((edges[i] + edges[i + 1]) / 2), 4) for i in range(len(hist))], 'binEdges': [round(float(v), 4) for v in edges],
         'series': [{'name': '计数', 'color': 'blue', 'data': [int(v) for v in hist]}], 'marks': []},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'rms': round(float(np.sqrt(np.mean(y ** 2))), 6), 'peak_abs': round(float(abs(y[ia])), 6),
                                        'peak_sample': start + ia, 'peak_pos': {'value': round(float(y[ipp]), 6), 'sample': start + ipp},
                                        'peak_neg': {'value': round(float(y[inn]), 6), 'sample': start + inn},
                                        'peak_to_peak': round(float(y.max() - y.min()), 6), 'energy': round(energy, 4),
                                        'p5': _num(q[0], 5), 'p50': _num(q[1], 5), 'p_hi': _num(q[2], 5), 'p_hi_label': int(p['percentile']),
                                        'baseline': p['baseline'], 'win_s': p['win_s']},
            'panels': panels,
            'notes': ['能量 = Σy²（幅度²·样本数），单位随输入；RMS 单位同输入幅度。',
                      '峰值/峰峰值/RMS 随帧变化；若输入为数据集归一化值，跨窗绝对幅度比较需同标定（本数据已注明归一化）。'],
            'quality': {}}


def _m_complex(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end]; n = seg.size
    if n < 64:
        raise ValueError('帧长 %d < 64 点，无法做 Hilbert' % n)
    y = seg - seg.mean()
    z = signal.hilbert(y)
    env = np.abs(z); quad = np.imag(z)
    ph = np.angle(z)
    phase = np.unwrap(ph) if p['phase_mode'] == 'unwrapped' else ph
    inst = np.gradient(np.unwrap(ph)) * fs / (2 * np.pi)
    sm = int(round(p['smooth_s'] * fs))
    if sm > 1:
        inst = np.convolve(inst, np.ones(sm) / sm, mode='same')
    good = env > p['mask_thr'] * env.max()
    edge = max(0, int(round(p['edge_frac'] * n)))
    if edge:
        good[:edge] = False; good[-edge:] = False
    inst_bad = good & ((inst > fs / 2) | (inst < 0))
    ph_m = np.where(good, phase, np.nan); fq = np.where(good, inst, np.nan)
    valid = int(good.sum())
    t = (np.arange(n) + start) / fs
    panels = [
        {'type': 'line', 'id': 'env', 'title': '包络与正交分量', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度',
         'x': arr_json(t, 4), 'series': [{'name': '包络 |z|', 'color': 'blue', 'data': arr_json(env, 6)}, {'name': '原波形', 'color': 'muted', 'data': arr_json(y, 6)}], 'marks': []},
        {'type': 'line', 'id': 'phase', 'title': '瞬时相位（%s，单位 rad；低包络/边缘空缺）' % ('展开' if p['phase_mode'] == 'unwrapped' else '包裹'), 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '相位 (rad)',
         'x': arr_json(t, 4), 'series': [{'name': '相位', 'color': 'd', 'data': arr_json(ph_m, 6)}], 'circular': True, 'marks': []},
        {'type': 'line', 'id': 'inst', 'title': '瞬时频率（Hz，有符号；异常频带标记见质量提示）', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '频率 (Hz)',
         'x': arr_json(t, 4), 'series': [{'name': '瞬时频率', 'color': 's', 'data': arr_json(fq, 6)}], 'marks': [], 'hlines': [{'y': fs / 2, 'label': 'Nyquist'}, {'y': 0, 'label': '0 Hz'}]},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'valid_samples': valid, 'valid_ratio': round(valid / n, 4),
                                        'masked_samples': n - valid, 'mask_thr': p['mask_thr'], 'edge_samples': edge,
                                        'edge_frac': p['edge_frac'], 'median_inst_hz': _num(np.nanmedian(fq), 4) if valid else None,
                                        'inst_out_of_band': int(inst_bad.sum()), 'smooth_s': p['smooth_s'],
                                        'phase_mode': p['phase_mode'], 'max_env': _num(env.max(), 6)},
            'panels': panels,
            'notes': ['逐帧 Hilbert 重算（非全窗截取）；边缘 %g%% 与包络低于 %g×峰值 的点为空白掩码，不填零。' % (p['edge_frac'] * 100, p['mask_thr']),
                      '瞬时频率保留有符号值；<0 或 >Nyquist 的点计入“异常频带”，不做截断。'],
            'quality': {'valid_ratio': round(valid / n, 4)}}


def _m_snr(x_full, picks, start, end, p, meta):
    fs = meta['fs']; L = x_full.size
    phase = p['phase']; sig_n = int(round(p['sig_s'] * fs)); noise_n = int(round(p['noise_s'] * fs)); gap = int(round(p['gap_s'] * fs))

    manual = p['mode'] == 'manual'
    m_sig = [int(round(p['m_sig0'] * fs)), int(round(p['m_sig1'] * fs))]
    m_noise = [int(round(p['m_noise0'] * fs)), int(round(p['m_noise1'] * fs))]

    def windows_for(fsmp):
        if manual:
            if not (0 <= m_sig[0] < m_sig[1] <= L and 0 <= m_noise[0] < m_noise[1] <= L):
                return None, None, '手选窗口越界或无效'
            return m_sig, m_noise, None
        ref = picks.get(phase)
        if ref is None:
            return None, None, '无 %s 相参考到时' % phase
        sig = [ref, ref + sig_n]; noise = [ref - gap - noise_n, ref - gap]
        return sig, noise, None

    def snr_of(fsmp):
        sig, noise, why = windows_for(fsmp)
        if why:
            return None, None, why
        if noise[0] < 0 or sig[1] > L:
            return None, None, '取窗越界（噪声 %s / 信号 %s）' % (noise, sig)
        ns = x_full[noise[0]:noise[1]]; sg = x_full[sig[0]:sig[1]]
        rn = float(np.sqrt(np.mean(ns ** 2))); rs = float(np.sqrt(np.mean(sg ** 2)))
        if rn <= 0:
            return None, None, '噪声窗零能量，SNR 未定义'
        if rs <= 0:
            return None, None, '信号窗零能量，SNR 未定义'
        return 20 * np.log10(rs / rn), (rn, rs, sig, noise), None

    def in_frame(win):
        return win is None or (win[0] >= start and win[1] <= end)

    # 帧内 SNR
    db, info, why = snr_of(None)
    sig, noise, w2 = windows_for(None)
    if why:
        status = 'insufficient'
    elif manual:
        # 手选固定窗口：不要求落在当前帧内，全窗有效即计算
        status = 'ok' if db is not None else 'insufficient'
    elif not (in_frame(sig) and in_frame(noise)):
        status = 'insufficient'
        why = '当前帧 [%d, %d) 未同时包含信号窗与噪声窗（帧宽不足/相位在帧外）' % (start, end)
    elif db is not None:
        status = 'ok'
    else:
        status = 'insufficient'
    # 逐帧曲线
    grid = frame_grid('snr', p, 'real' if meta['source'] == 'real' else 'synthetic', L)
    curve_t, curve_db = [], []
    for a, b in frame_ranges(0, L, grid['width'], grid['step']):
        d2, _, _ = snr_of(None)
        sig2, noise2, w3 = windows_for(None)
        ok = d2 is not None and sig2 is not None and noise2 is not None and (manual or (sig2[0] >= a and sig2[1] <= b and noise2[0] >= a and noise2[1] <= b))
        curve_t.append(round((a + b) / 2.0 / fs, 4)); curve_db.append(_num(d2, 4) if ok else None)
    panels = []
    if status == 'ok':
        panels.append({'type': 'line', 'id': 'snr_curve', 'title': '逐帧 SNR（dB，仅两窗均在帧内时有效）', 'xLabel': '帧中心时间 (s)', 'xUnit': 's', 'yLabel': 'SNR (dB)',
                       'x': curve_t, 'series': [{'name': 'SNR', 'color': 'blue', 'data': curve_db}],
                       'marks': [{'x': round((start + end) / 2.0 / fs, 4), 'label': '当前帧', 'color': 's'}], 'zeroLine': True})
    else:
        panels.append({'type': 'line', 'id': 'snr_curve', 'title': '逐帧 SNR（dB）', 'xLabel': '帧中心时间 (s)', 'xUnit': 's', 'yLabel': 'SNR (dB)',
                       'x': curve_t, 'series': [{'name': 'SNR', 'color': 'blue', 'data': curve_db}], 'marks': [], 'zeroLine': True})
    contaminated = False
    if phase == 'S' and picks.get('P') is not None and noise is not None and noise[0] <= picks['P'] < noise[1]:
        contaminated = True
    m = {'n': L, 'frame': [start, end], 'phase': phase, 'sig_s': p['sig_s'], 'noise_s': p['noise_s'], 'gap_s': p['gap_s'],
         'snr_db': _num(db, 4) if status == 'ok' else None, 'mode': p['mode'], 'contaminated': contaminated,
         'sig_window': sig, 'noise_window': noise,
         'rms_signal': _num(info[1], 6) if info else None, 'rms_noise': _num(info[0], 6) if info else None,
         'power_ratio': _num((info[1] / info[0]) ** 2, 4) if (info and info[0] > 0) else None}
    quality = {'status': status}
    if status == 'ok':
        quality['contaminated'] = contaminated
    wave = None
    notes = ['定义：SNR = 20·log10(RMS信号 / RMS噪声)，两窗分别按各自实际样本数求 RMS；功率比 = (RMSs/RMSn)²。',
             '信号窗=[到时, 到时+%.2f s)，噪声窗=[到时-%.2f s-%.2f s, 到时-%.2f s)。' % (p['sig_s'], p['gap_s'], p['noise_s'], p['gap_s'])]
    if manual:
        notes.append('手选固定窗口模式（不随帧移动）；当前手选：信号 [%.2f, %.2f) s / 噪声 [%.2f, %.2f) s。' % (p['m_sig0'], p['m_sig1'], p['m_noise0'], p['m_noise1']))
    if contaminated:
        notes.append('S 相噪声窗包含 P 相到时：存在 P 尾波污染，SNR 可能偏低，建议复核或改用手选窗。')
    if status != 'ok':
        notes.append('当前帧未给出有效 SNR：' + (why or '条件不足'))
    out = {'status': status, 'metrics': m, 'panels': panels, 'notes': notes, 'quality': quality}
    if status == 'ok':
        out['wave_overlay'] = {'noise': [x / fs for x in noise], 'signal': [x / fs for x in sig], 'label': '%s 相' % phase}
    return out


def _m_resolution(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end].astype(float); n = seg.size
    if n < 64:
        raise ValueError('帧长 %d < 64 点，无法计算主瓣' % n)
    y = seg - seg.mean()
    band = []
    if p['band_lo'] > 0 and p['band_hi'] > p['band_lo'] and p['band_hi'] < fs / 2:
        sos = signal.butter(4, [p['band_lo'], p['band_hi']], 'bandpass', fs=fs, output='sos')
        y = signal.sosfiltfilt(sos, y); band = [p['band_lo'], p['band_hi']]
    energy = float(y @ y)
    if energy <= 0:
        return {'status': 'insufficient', 'metrics': {'n': n}, 'panels': [], 'notes': ['零能量/常量帧，无法求主瓣宽度。'], 'quality': {'constant': True}}
    ac = signal.correlate(y, y, mode='full', method='fft')[n - 1:] / energy
    frac = p['frac']
    below = np.flatnonzero(ac <= frac)
    if not below.size or below[0] == 0:
        return {'status': 'insufficient', 'metrics': {'n': n, 'frac': frac, 'ac_tail_min': _num(ac.min(), 5)},
                'panels': [{'type': 'line', 'id': 'ac', 'title': '自相关（未找到 %g 交点）' % frac, 'xLabel': '延迟 (s)', 'xUnit': 's', 'yLabel': 'R(τ)', 'x': arr_json(np.arange(n) / fs, 4), 'series': [{'name': 'R(τ)', 'color': 'blue', 'data': decimate(ac)}], 'marks': []}],
                'notes': ['自相关未下降到 %g 以下：可能帧太短或信号近单频，未给出主瓣宽度。' % frac], 'quality': {'no_cross': True}}
    j = int(below[0])
    xh = ((j - 1) + (ac[j - 1] - frac) / (ac[j - 1] - ac[j])) if ac[j - 1] != ac[j] else float(j - 1)
    half_s = xh / fs
    fwhm_s = 2 * half_s
    m = max(4, int(min(n - 1, round(xh + 0.5 * fs))))
    lags = np.arange(0, m + 1) / fs
    panels = [
        {'type': 'line', 'id': 'lobe', 'title': '自相关主瓣（±延迟，阈值比例 %g）' % frac, 'xLabel': '延迟 (s)', 'xUnit': 's', 'yLabel': 'R(τ)',
         'x': arr_json(lags, 4), 'series': [{'name': '主瓣', 'color': 'blue', 'data': arr_json(ac[:m + 1], 6)}],
         'marks': [{'x': round(half_s, 4), 'label': '半高左 -%.4f s' % half_s, 'color': 'p'}, {'x': 0, 'label': '零延迟', 'color': 'blue'}],
         'mirror': True, 'hlines': [{'y': frac, 'label': '%g 比例线' % frac}]},
        {'type': 'line', 'id': 'seg', 'title': '帧内波形', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度',
         'x': arr_json((np.arange(n) + start) / fs, 4), 'series': [{'name': '波形', 'color': 'muted', 'data': arr_json(y, 6)}], 'marks': []},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'frac': frac, 'half_lag_s': _num(half_s, 5), 'fwhm_s': _num(fwhm_s, 5),
                                        'fwhm_samples': round(fwhm_s * fs, 3), 'left_right_s': [-round(half_s, 5), round(half_s, 5)],
                                        'band': band, 'interp': 'linear'},
            'panels': panels,
            'notes': ['对称主瓣半高全宽 FWHM = 2×h（h 由 R(τ)=%g 的线性插值交点得到）。' % frac,
                      '这是相对时间分辨率指标（秒/采样点）；没有独立速度/子波依据时不换算为厚度。'],
            'quality': {}}


def _m_ar(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end].astype(float); n = seg.size
    order = int(p['order'])
    nf = int(round(n * p['fit_frac']))
    if nf <= order + 2 or n - nf < max(4, order):
        raise ValueError('帧长 %d 点对 AR(%d) 的拟合/验证划分不足' % (n, order))
    y = seg - seg.mean() if p['detrend'] else seg
    design = np.lib.stride_tricks.sliding_window_view(y[:nf], order + 1)
    a = design[:, :-1][:, ::-1]
    coef, _, rank, _ = np.linalg.lstsq(a, design[:, -1], rcond=None)
    pred = np.full(n, np.nan)
    for i in range(order, n):
        pred[i] = float(np.dot(coef, y[i - order:i][::-1]))
    resid = y - pred
    rfit = resid[order:nf]; rval = resid[nf:]
    rank_ok = int(rank) >= order
    roots = np.roots(np.r_[1.0, -coef]) if coef.size else np.array([])
    maxpole = float(np.abs(roots).max()) if roots.size else None
    warnings = []
    if not rank_ok:
        warnings.append('设计矩阵秩 %d < 阶数 %d（秩不足）' % (rank, order))
    if maxpole is not None and maxpole >= 1:
        warnings.append('最大极点模 %.4f ≥ 1：模型不稳定' % maxpole)
    t = (np.arange(n) + start) / fs
    poles_re = [round(float(r.real), 5) for r in roots]; poles_im = [round(float(r.imag), 5) for r in roots]
    panels = [
        {'type': 'line', 'id': 'pred', 'title': '原波形与一步预测（前 %d 点无预测）' % order, 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度',
         'x': arr_json(t, 4), 'series': [{'name': '原波形', 'color': 'blue', 'data': arr_json(y, 6)}, {'name': '一步预测', 'color': 's', 'data': arr_json(pred, 6)}],
         'marks': [{'x': round((start + nf) / fs, 4), 'label': '拟合/验证分界', 'color': 'd'}]},
        {'type': 'line', 'id': 'resid', 'title': '残差（拟合段 / 验证段）', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '残差',
         'x': arr_json(t, 4), 'series': [{'name': '残差', 'color': 'd', 'data': arr_json(resid, 6)}], 'marks': [{'x': round((start + nf) / fs, 4), 'label': '分界', 'color': 'd'}]},
        {'type': 'bars', 'id': 'coef', 'title': 'AR(%d) 系数（a1..ap）' % order, 'xLabel': '系数阶', 'xUnit': '', 'yLabel': '值',
         'x': list(range(1, order + 1)), 'series': [{'name': '系数', 'color': 'blue', 'data': arr_json(coef, 6)}], 'marks': []},
        {'type': 'scatter', 'id': 'poles', 'title': '极点（单位圆内=稳定）', 'xLabel': 'Re', 'xUnit': '', 'yLabel': 'Im',
         'series': [{'name': '极点', 'color': 'd', 'points': [[poles_re[i], poles_im[i]] for i in range(len(poles_re))]}],
         'unitCircle': True, 'marks': []},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'order': order, 'rank': int(rank), 'fit_frac': p['fit_frac'],
                                        'fit_range': [start, start + nf], 'val_range': [start + nf, end],
                                        'coef': arr_json(coef, 6), 'fit_resid_rms': round(float(np.sqrt(np.mean(rfit ** 2))), 6),
                                        'val_resid_rms': round(float(np.sqrt(np.mean(rval ** 2))), 6),
                                        'max_pole': _num(maxpole, 5), 'stable': bool(maxpole is not None and maxpole < 1),
                                        'rank_ok': bool(rank_ok), 'warnings': warnings},
            'panels': panels,
            'notes': ['AR(%d) 最小二乘：拟合段 [%d, %d)，验证段 [%d, %d)（时间先后划分，验证样本不参与拟合）。' % (order, start, start + nf, start + nf, end),
                      '拟合残差与留出（验证）残差分别报告；极点模 ≥1 表示不稳定。'],
            'quality': {'warnings': warnings}}


def _m_attenuation(x_full, picks, start, end, p, meta):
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


def _coh_matrix(width):
    key = 'coh_%d' % width
    if key not in _STATE:
        cube = demo()['cube'].astype(float)
        patches = np.lib.stride_tricks.sliding_window_view(cube, (3, 3), axis=(0, 1))
        top = patches.sum(axis=(-1, -2)) ** 2
        bottom = 9 * (patches ** 2).sum(axis=(-1, -2))

        def integ(v):
            return np.lib.stride_tricks.sliding_window_view(v, width, axis=-1).sum(axis=-1)
        num, den = integ(top), integ(bottom)
        _STATE[key] = np.divide(num, den, out=np.full_like(num, np.nan), where=den > 0)
    return _STATE[key]


def _m_coherence(x_full, picks, start, end, p, meta):
    dm = demo(); cube = dm['cube']; width = int(p['width'])
    if width % 2 == 0:
        width += 1
    coh = _coh_matrix(width)              # (7,7, 600-width+1)
    T = coh.shape[-1]
    depth = end - start
    idx = min(max(0, start), T - 1)       # 时间窗起点 → 窗口中心 = start + (depth-1)/2（取样点）
    center_sample = start + (depth - 1) / 2.0
    il = int(min(max(2, p['il']), 8)); xl = int(min(max(2, p['xl']), 8))   # 原 9×9 网格中心（1-based）
    mp = coh[:, :, idx]                    # (7,7)：mp[i,j] 的邻域中心 = 原网格 (i+2, j+2)
    z = [[_num(mp[i, j], 4) for j in range(7)] for i in range(7)]
    curve = coh[il - 2, xl - 2, :]
    ct = (np.arange(T) + (width - 1) / 2.0) / meta['fs']
    ci = [i for i in (il - 2, il - 1, il) if 0 <= i < 9]; cj = [j for j in (xl - 2, xl - 1, xl) if 0 <= j < 9]
    traces = cube[ci][:, cj, :]
    # 9 道邻域段（以当前窗口为中心 ±(width*2)）
    a = max(0, start - width * 2); b = min(600, end + width * 2)
    sub = traces[:, :, a:b]
    z2 = [[_num(float(v), 5) for v in sub[ii, jj]] for ii in range(len(ci)) for jj in range(len(cj))]
    val_center = mp[il - 2, xl - 2]
    panels = [
        {'type': 'heat', 'id': 'slice', 'title': '相干时间切片（原网格 inline × crossline 中心 2–8，中心采样 %.1f = %.3f s）' % (center_sample, center_sample / meta['fs']),
         'xLabel': 'crossline', 'xUnit': '', 'yLabel': 'inline', 'colorbar': {'min': 0.0, 'max': 1.0, 'label': '相干值（空=NaN）'},
         'x': list(range(2, 9)), 'y': list(range(2, 9)),
         'z': z, 'pixelEdges': None, 'marks': [{'ix': xl - 2, 'iy': il - 2}],
         'clickHint': '点击格子切换中心位置（inline/crossline）'},
        {'type': 'line', 'id': 'coh_curve', 'title': '位置 (inline %d, crossline %d) 的相干曲线（窗口中心时间）' % (il, xl),
         'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '相干值', 'yMin': 0, 'yMax': 1,
         'x': arr_json(ct, 4), 'series': [{'name': '相干', 'color': 'blue', 'data': arr_json(curve, 4)}],
         'marks': [{'x': round(center_sample / meta['fs'], 4), 'label': '当前切片', 'color': 's'}]},
        {'type': 'gather', 'id': 'nbr', 'title': '中心点 3×3 邻域九道（%d 道，时间范围 %d–%d 点）' % (len(ci) * len(cj), a, b),
         'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '道序号', 'x': arr_json((np.arange(a, b) + 0) / meta['fs'], 4),
         'traces': [[_num(float(v), 5) for v in sub[ii, jj]] for ii in range(len(ci)) for jj in range(len(cj))],
         'labels': ['il%d xl%d' % (ci[ii] + 1, cj[jj] + 1) for ii in range(len(ci)) for jj in range(len(cj))],
         'highlight': 4, 'xStart': int(a)},
    ]
    nan_frac = float(np.isnan(mp).mean())
    return {'status': 'ok', 'metrics': {'grid': '9×9×600 合成（已知错位界面 inline 4–5，t≥350，+5 点；3×3 邻域可见）', 'width': width,
                                        'il': il, 'xl': xl, 'slice_index': int(idx), 'center_sample': round(float(center_sample), 2),
                                        'coh_center': _num(val_center, 4), 'coh_mean': _num(np.nanmean(mp), 4),
                                        'coh_min': _num(np.nanmin(mp), 4) if np.isfinite(mp).any() else None,
                                        'coh_max': _num(np.nanmax(mp), 4) if np.isfinite(mp).any() else None,
                                        'nan_ratio': round(nan_frac, 4), 'n_time': int(T), 'center_grid': [il, xl],
                                        'coh_zone_centers': 'il∈{2,3,7,8} 相干≈1；il∈{4,5,6}（邻域跨错位行 4–5）、t≥350 相干下降',
                                        'channels_note': '空间邻道为三维网格，不是 ZNE 或独立事件'},
            'panels': panels,
            'notes': ['3×3 邻域 semblance；输出时间对应窗口中心（奇数窗 %d 点 → 中心 %d 点）。' % (width, int((width - 1) // 2)),
                      '零能量给空白（NaN→null）；9×9 合成体中 inline 行 4–5、t≥350 存在 +5 点已知错位界面：中心 il∈{4,5,6} 的 3×3 邻域跨越该界面，相干应<1；il∈{2,3,7,8} 应为 1。空间中心取原网格 1-based 行/列 2–8。'],
            'quality': {}}


def _m_avo(x_full, picks, start, end, p, meta):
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


def _m_transform(x_full, picks, start, end, p, meta):
    fs = meta['fs']; seg = x_full[start:end].astype(float); n = seg.size
    if p['sub'] == 'stft':
        if n < 32:
            raise ValueError('帧长 %d < 32 点，无法做 STFT' % n)
        win = int(min(p['win'], n, 256)); step = int(max(1, min(p['step'], win)))
        nperseg = win; noverlap = max(0, win - step)
        nfft = int(max(p['fft_len'], win))
        y = seg - seg.mean()
        f, tt, Z = signal.stft(y, fs, window=p['window'], nperseg=nperseg, noverlap=noverlap, nfft=nfft, boundary=None, padded=False)
        mag = np.abs(Z)
        mx = float(mag.max()) if mag.size else 0.0
        if mx <= 0:
            return {'status': 'insufficient', 'metrics': {'n': n}, 'panels': [], 'notes': ['零能量帧：STFT 无定义。'], 'quality': {'constant': True}}
        db = 20 * np.log10(np.maximum(mag, 1e-12) / mx)
        floor_db = -float(p['dyn'])
        z = [[_num(db[fi, ti], 3) if db[fi, ti] >= floor_db else None for ti in range(db.shape[1])] for fi in range(db.shape[0])]
        tcol = int(min(max(0, round(p['t_sel'] * (tt.size - 1))), tt.size - 1)) if tt.size else 0
        t_abs = (tt + start / fs) if tt.size else tt
        panels = [
            {'type': 'heat', 'id': 'stft', 'title': 'STFT 时频热图（窗 %d 点，步 %d 点，fft %d，动态范围 %d dB）' % (win, step, nfft, p['dyn']),
             'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '频率 (Hz)',
             'colorbar': {'min': floor_db, 'max': 0.0, 'label': 'dB re max（低于 %d dB 留空）' % p['dyn']},
             'x': [round(float(v), 4) for v in t_abs], 'y': [round(float(v), 3) for v in f], 'z': z,
             'marks': [{'tx': tcol}], 'clickHint': '点击热图选择时窗（更新右下方频谱）'},
            {'type': 'line', 'id': 'spec', 'title': '所选时窗频谱（t=%.3f s，%d 点）' % ((t_abs[tcol] if tt.size else 0), tcol),
             'xLabel': '频率 (Hz)', 'xUnit': 'Hz', 'yLabel': '|STFT| 幅度',
             'x': arr_json(f, 3), 'series': [{'name': '频谱', 'color': 'blue', 'data': arr_json(mag[:, tcol] if mag.size else [], 5)}], 'marks': []},
        ]
        return {'status': 'ok', 'metrics': {'n': n, 'sub': 'stft', 'win_samples': win, 'step_samples': step, 'overlap_pct': round(100 * (1 - step / win), 1),
                                            'window': p['window'], 'fft_len': nfft, 'df_hz': round(fs / nfft, 4),
                                            'dt_s': round(step / fs, 4), 'n_time': int(mag.shape[1]), 'n_freq': int(mag.shape[0]),
                                            'dominant_hz': _num(f[int(np.argmax(mag.mean(axis=1)))], 3) if mag.size else None,
                                            't_sel': round(float(t_abs[tcol]), 4) if tt.size else None, 't_sel_index': int(tcol),
                                            'dyn_db': float(p['dyn']), 'time_pad': 'boundary=None, padded=False（不补零，时间中心=窗中心）'},
                'panels': panels,
                'notes': ['STFT 仅对当前帧计算；时间轴为帧内绝对时间，网格对应窗中心。',
                          '低于动态范围下限的点留空（null），不画成噪声底。'], 'quality': {}}
    # deconv
    if meta['source'] != 'synthetic':
        return {'status': 'insufficient', 'metrics': {'n': n}, 'panels': [],
                'notes': ['真实数据缺已核准子波（未登记子波文件）：仅提供 STFT。', '可在“来源”切换合成实验（12 Hz Ricker 子波已知）查看反褶积全流程。'],
                'quality': {'need_wavelet': True}}
    w = demo()['wavelet'].astype(float)
    y = seg
    length = n + len(w) - 1
    W = np.fft.rfft(w, length); X = np.fft.rfft(y, length)
    reg = float(p['reg']) * float((np.abs(W) ** 2).max())
    inv = X * np.conj(W) / (np.abs(W) ** 2 + reg)
    r = np.fft.irfft(inv, length)
    refl = np.roll(r, (len(w) - 1) // 2)[:n]
    recon = np.convolve(refl, w, mode='full')[:n]
    resid = y - recon
    peaks = []
    for k in np.argsort(-np.abs(refl))[:5]:
        peaks.append({'sample': int(start + k), 'index_in_frame': int(k), 'value': _num(refl[k], 5)})
    t = (np.arange(n) + start) / fs
    panels = [
        {'type': 'line', 'id': 'recon', 'title': '原波形与正演重构（卷积子波）', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '幅度',
         'x': arr_json(t, 4), 'series': [{'name': '原波形', 'color': 'blue', 'data': arr_json(y, 6)}, {'name': '重构', 'color': 's', 'data': arr_json(recon, 6)}], 'marks': []},
        {'type': 'line', 'id': 'refl', 'title': '反射系数估计（峰：%s）' % ', '.join('%d@%.2f' % (pkp['index_in_frame'], pkp['value']) for pkp in peaks[:3]),
         'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '反射系数',
         'x': arr_json(t, 4), 'series': [{'name': '反射系数', 'color': 'd', 'data': arr_json(refl, 6)}],
         'marks': [{'x': round((start + pkp['index_in_frame']) / fs, 4), 'label': '%d' % pkp['index_in_frame'], 'color': 'p'} for pkp in peaks[:3]]},
        {'type': 'line', 'id': 'resid', 'title': '重构残差', 'xLabel': '时间 (s)', 'xUnit': 's', 'yLabel': '残差',
         'x': arr_json(t, 4), 'series': [{'name': '残差', 'color': 'muted', 'data': arr_json(resid, 6)}], 'marks': []},
        {'type': 'line', 'id': 'wav', 'title': '已核准子波（%d 点，12 Hz Ricker）' % len(w), 'xLabel': '子波采样点', 'xUnit': '', 'yLabel': '幅度',
         'x': list(range(len(w))), 'series': [{'name': '子波', 'color': 'p', 'data': arr_json(w, 5)}], 'marks': [{'x': (len(w) - 1) // 2, 'label': '零点', 'color': 'd'}]},
    ]
    return {'status': 'ok', 'metrics': {'n': n, 'sub': 'deconv', 'reg': float(p['reg']), 'reg_abs': _num(reg, 8), 'wavelet_len': int(len(w)),
                                        'recon_err_rms': _num(np.sqrt(np.mean(resid ** 2)), 6), 'peaks': peaks,
                                        'edge_note': 'FFT 线性卷积（补零到 n+len(w)-1，roll 校正零点）；边缘 %d 点受边界影响' % ((len(w) - 1) // 2)},
            'panels': panels,
            'notes': ['正则项 = reg(%g) × max|W|²。线性卷积 + 零点居中回卷，避免循环绕回假峰。' % p['reg'],
                      '首强峰位置 %d（帧内）/ %d（窗内）。缺少井震标定与独立验证，不做储层参数预测。' % (peaks[0]['index_in_frame'], peaks[0]['sample'])],
            'quality': {}}


_COMPUTE = {'autocorr': _m_autocorr, 'spectrum': _m_spectrum, 'amplitude': _m_amplitude, 'complex': _m_complex,
            'snr': _m_snr, 'resolution': _m_resolution, 'ar': _m_ar, 'attenuation': _m_attenuation,
            'coherence': _m_coherence, 'avo': _m_avo, 'transform': _m_transform}
