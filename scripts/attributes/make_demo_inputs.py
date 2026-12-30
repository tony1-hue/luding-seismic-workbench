# -*- coding: utf-8 -*-
"""生成可追溯合成输入集（synthetic-v3，seed=42，12 Hz Ricker 子波）：
   单道 x、子波、空间网格 cube(9×9×600, 已知错位界面 inline 4-5, t>=350, +5 点)、角度道集 gather(7×600)、衰减理论谱对 (freq, near, far, Δt) + 近/远道时间波形 near_wave/far_wave（600 点，中心 200/250）。
"""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
OUT = ROOT / 'ATTR' / 'store' / 'demo_inputs.npz'


def build():
    fs = 100
    rng = np.random.default_rng(42)
    t = np.arange(-40, 41) / fs
    u = (np.pi * 12 * t) ** 2
    w = (1 - 2 * u) * np.exp(-u)
    x = rng.normal(0, .005, 600)
    for i, strength in [(200, 1), (400, -.6)]:
        x[i - 40:i + 41] += strength * w
    cube = np.broadcast_to(x, (9, 9, len(x))).copy()
    cube[4:6, :, 350:] = np.roll(cube[4:6, :, 350:], 5, axis=-1)   # 已知错位界面（inline 4-5 错位 +5 点，t>=350；3x3 邻域内可见）
    angle = np.arange(0, 31, 5).astype(float)
    amp = (.2 - .1 * np.sin(np.deg2rad(angle)) ** 2)
    gather = np.zeros((len(angle), 600))
    gather[:, 200 - 40:200 + 41] = amp[:, None] * w[None, :]
    f = np.arange(5., 31.)
    near = abs(np.fft.rfft(w, fs))[f.astype(int)]
    far = near * np.exp(-np.pi * f * .5 / 80)
    # 近/远道时间波形（0.5 s 传播时差、Q=80 零相位衰减；各 600 点，中心 200/250）
    N = 600
    wf = np.fft.rfft(w, N)
    fk = np.fft.rfftfreq(N, 1.0 / fs)
    w_att = np.fft.irfft(wf * np.exp(-np.pi * fk * .5 / 80.0), N)
    near_wave = np.zeros(N); far_wave = np.zeros(N)
    near_wave[200 - 40:200 + 41] = w
    far_wave[250 - 40:250 + 41] = w_att[:len(w)]
    meta = {'seed': 42, 'fs': 100, 'wavelet_hz': 12, 'wavelet_len': int(len(w)), 'picks': {'P': 200, 'S': 400},
            'attenuation': {'delta_t': 0.5, 'Q_true': 80, 'near_wave_center': 200, 'far_wave_center': 250,
                            'near_wave_span': [160, 241], 'far_wave_span': [210, 291],
                            'wave_build': 'near: Ricker(81) at 160..241; far: irfft(rfft(w,600)*exp(-pi*f*0.5/80)) at 210..291',
                            'spectral_window': {'length': 200, 'kind': 'hann(periodic)', 'center_near': 200, 'center_far': 250}},
            'avo': {'intercept': 0.2, 'gradient': -0.1, 'angles': [0, 5, 10, 15, 20, 25, 30], 'interface_sample': 200},
            'interface_bad': {'inline': [3, 4, 5], 'from_sample': 350, 'shift': 5},
            'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'version': 'synthetic-v3'}
    return dict(x=x, fs=fs, wavelet=w, cube=cube, angles=angle, gather=gather, freq=f, near=near, far=far,
                near_wave=near_wave, far_wave=far_wave,
                delta_t=0.5, picks=np.array([200, 400], dtype=np.int32),
                meta=np.array(json.dumps(meta, ensure_ascii=False)))


if __name__ == '__main__':
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        OUT = OUT.with_name('demo_inputs_%s.npz' % time.strftime('%H%M%S'))
    np.savez_compressed(OUT, **build())
    print(json.dumps({'ok': True, 'out': str(OUT), 'bytes': OUT.stat().st_size}, ensure_ascii=False))
