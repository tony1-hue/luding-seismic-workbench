import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\scripts\attributes\make_demo_inputs.py'
s=io.open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert a in s, 'MISSING '+a[:70]
    s=s.replace(a,b,1)
rep("""    f = np.arange(5., 31.)
    near = abs(np.fft.rfft(w, fs))[f.astype(int)]
    far = near * np.exp(-np.pi * f * .5 / 80)""",
"""    f = np.arange(5., 31.)
    near = abs(np.fft.rfft(w, fs))[f.astype(int)]
    far = near * np.exp(-np.pi * f * .5 / 80)
    # 近/远道时间波形（0.5 s 传播时差、Q=80 零相位衰减；各 600 点，中心 200/250）
    N = 600
    wf = np.fft.rfft(w, N)
    fk = np.fft.rfftfreq(N, 1.0 / fs)
    w_att = np.fft.irfft(wf * np.exp(-np.pi * fk * .5 / 80.0), N)
    near_wave = np.zeros(N); far_wave = np.zeros(N)
    near_wave[200 - 40:200 + 41] = w
    far_wave[250 - 40:250 + 41] = w_att[:len(w)]""")
rep("""            'attenuation': {'delta_t': 0.5, 'Q_true': 80}, 'avo': {'intercept': 0.2, 'gradient': -0.1},""",
"""            'attenuation': {'delta_t': 0.5, 'Q_true': 80, 'near_wave_center': 200, 'far_wave_center': 250,
                            'near_wave_span': [160, 241], 'far_wave_span': [210, 291],
                            'wave_build': 'near: Ricker(81) at 160..241; far: irfft(rfft(w,600)*exp(-pi*f*0.5/80)) at 210..291',
                            'spectral_window': {'length': 200, 'kind': 'hann(periodic)', 'center_near': 200, 'center_far': 250}},
            'avo': {'intercept': 0.2, 'gradient': -0.1, 'angles': [0, 5, 10, 15, 20, 25, 30], 'interface_sample': 200},""")
rep("'version': 'synthetic-v2'}", "'version': 'synthetic-v3'}")
rep("""    return dict(x=x, fs=fs, wavelet=w, cube=cube, angles=angle, gather=gather, freq=f, near=near, far=far,
                delta_t=0.5, picks=np.array([200, 400], dtype=np.int32),""",
"""    return dict(x=x, fs=fs, wavelet=w, cube=cube, angles=angle, gather=gather, freq=f, near=near, far=far,
                near_wave=near_wave, far_wave=far_wave,
                delta_t=0.5, picks=np.array([200, 400], dtype=np.int32),""")
s=s.replace('衰减谱对 (freq, near, far, Δt)。','衰减理论谱对 (freq, near, far, Δt) + 近/远道时间波形 near_wave/far_wave（600 点，中心 200/250）。')
s=s.replace('"""生成可追溯合成输入集（seed=42，12 Hz Ricker 子波）：','"""生成可追溯合成输入集（synthetic-v3，seed=42，12 Hz Ricker 子波）：')
io.open(p,'w',encoding='utf-8').write(s)
import ast; ast.parse(s); print('make_demo_inputs updated')
