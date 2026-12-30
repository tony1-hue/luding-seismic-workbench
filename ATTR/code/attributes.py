"""地震属性分析。时窗用左闭右开采样点，频率 Hz，时间 s。"""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy import signal

def trace(x, fs, start=0, picks=None, wavelet=None):
    x = np.asarray(x, float)
    if x.ndim != 1 or x.size < 64 or not np.isfinite(x).all() or not np.isfinite(fs) or fs <= 0:
        raise ValueError("需要至少64个有限采样点及正采样率")
    n = x.size
    y = x - x.mean()
    energy = y @ y
    if energy <= 0:
        raise ValueError("常量道，无有效波动")
    t = (start + np.arange(n)) / fs
    # 1. 去均值、零延迟归一化，保留非负延迟
    ac = signal.correlate(y, y, mode="full", method="fft")[n-1:] / energy
    # 2. Hann 相干增益校正，DC 和 Nyquist 不翻倍
    win = signal.windows.hann(n, sym=False)
    amp = abs(np.fft.rfft(y * win)) / win.sum()
    amp[1:] *= 2
    if n % 2 == 0:
        amp[-1] /= 2
    freq = np.fft.rfftfreq(n, 1/fs)
    k = min(n, 512)
    f, psd = signal.welch(y, fs, nperseg=k, noverlap=k//2, scaling="density")
    # 3. 原幅值，标出峰值位置
    peak = np.argmax(abs(x))
    # 4. 复道，低包络和两端不解释瞬时相位与频率
    z = signal.hilbert(y)
    env = abs(z)
    phase = np.unwrap(np.angle(z))
    inst = np.gradient(phase) * fs / (2*np.pi)
    good = env > 0.05 * env.max()
    edge = max(2, n//50)
    good[:edge] = good[-edge:] = False
    # 5. 分相估算等长信号窗与前置噪声窗的 RMS 比，预留保护间隔
    snr = {}
    width = max(1, round(fs))
    gap = max(1, round(0.2*fs))
    for name, sample in (picks or {}).items():
        i = int(sample) - start
        a, b = i-gap-width, i-gap
        if sample < 0 or a < 0 or i+width > n:
            continue
        if name == "S" and picks.get("P", -1) >= 0 and a+start <= picks["P"] < i+start:
            continue
        noise = np.linalg.norm(x[a:b])
        sig = np.linalg.norm(x[i:i+width])
        if noise > 0 and sig > 0:
            snr[name] = dict(db=20*np.log10(sig/noise), noise=[a+start,b+start],
                             signal=[i+start,i+start+width])
    # 6. 自相关主瓣半高全宽，单位秒，作为相对分辨率指标
    cross = np.flatnonzero(ac <= .5)
    j = int(cross[0])
    half = (j-1 + (ac[j-1]-.5)/(ac[j-1]-ac[j])) / fs
    # 7. AR(8) 最小二乘，报告预测残差和极点
    p = 8
    design = np.lib.stride_tricks.sliding_window_view(y, p+1)
    a = design[:, :-1][:, ::-1]
    coef, _, rank, _ = np.linalg.lstsq(a, design[:, -1], rcond=None)
    residual = design[:, -1] - a @ coef
    # 11. STFT 和已知子波的正则反褶积
    size = min(256, n)
    sf, st, spec = signal.stft(y, fs, nperseg=size, noverlap=3*size//4,
                               boundary=None, padded=False)
    result = dict(time=t, lag=np.arange(n)/fs, autocorrelation=ac, frequency=freq,
                  amplitude=amp, psd_frequency=f, psd=psd, rms=np.sqrt(np.mean(x*x)),
                  peak_abs=abs(x[peak]), peak_sample=start+int(peak), envelope=env,
                  phase_rad=np.where(good, phase, np.nan), instantaneous_hz=np.where(good, inst, np.nan),
                  snr=snr, ac_fwhm_s=2*half, ar=coef, ar_rank=int(rank),
                  ar_max_pole=abs(np.roots(np.r_[1,-coef])).max(), ar_residual=residual,
                  stft_frequency=sf, stft_time=st+start/fs, stft_abs=abs(spec))
    if wavelet is not None:
        w = np.asarray(wavelet, float)
        if w.ndim != 1 or not 0 < len(w) <= n or not np.isfinite(w).all() or not np.any(w):
            raise ValueError("子波无效")
        # 零时刻在子波中心，线性卷积同长截取，边缘结果需谨慎
        length = n + len(w) - 1
        W = np.fft.rfft(w, length)
        X = np.fft.rfft(x, length)
        inverse = X * W.conj() / (abs(W)**2 + 0.01*abs(W).max()**2)
        r = np.fft.irfft(inverse, length)
        result["reflectivity"] = np.roll(r, (len(w)-1)//2)[:n]
    return result

def attenuation(f, near, far, delta_t):
    # 8. 同源、响应校正且可比的振幅谱，拟合 ln(A远/A近) = c - πΔt f/Q
    f, near, far = map(lambda v: np.asarray(v, float), (f, near, far))
    if f.ndim != 1 or f.shape != near.shape or f.shape != far.shape or not np.isfinite(delta_t) or delta_t <= 0:
        raise ValueError("需要同频网格及正传播时差")
    valid = np.isfinite(f+near+far) & (f>0) & (near>0) & (far>0)
    u, v = f[valid], np.log(far[valid]/near[valid])
    if np.unique(u).size < 8 or np.ptp(v) < 1e-10:
        raise ValueError("有效频带不足或无可辨衰减")
    slope, intercept = np.polyfit(u, v, 1)
    fit = intercept + slope*u
    r2 = 1 - np.sum((v-fit)**2)/np.sum((v-v.mean())**2)
    if slope >= 0 or r2 < .8:
        raise ValueError("负斜率或拟合质量不满足条件")
    return dict(q=-np.pi*delta_t/slope, r2=r2, frequency=u, log_ratio=v, fit=fit)

def coherence(cube, width=21):
    # 9. 已对齐的空间网格 [inline,crossline,time]，3×3 邻域滑窗 semblance
    cube = np.asarray(cube, float)
    if cube.ndim != 3 or min(cube.shape[:2]) < 3 or not 2 <= width <= cube.shape[2] or not np.isfinite(cube).all():
        raise ValueError("需要有效空间网格与时间窗")
    patches = np.lib.stride_tricks.sliding_window_view(cube, (3,3), axis=(0,1))
    top = patches.sum(axis=(-1,-2))**2
    bottom = 9*(patches**2).sum(axis=(-1,-2))
    def integrate(v):
        return np.lib.stride_tricks.sliding_window_view(v, width, axis=-1).sum(axis=-1)
    num, den = integrate(top), integrate(bottom)
    return np.divide(num, den, out=np.full_like(num, np.nan), where=den>0)

def avo(angle_deg, amplitudes):
    # 10. 保幅、同反射界面、有入射角的叠前道集，二项近似
    angle, amp = np.asarray(angle_deg, float), np.asarray(amplitudes, float)
    if angle.ndim != 1 or angle.shape != amp.shape or not np.isfinite(angle+amp).all() or np.unique(angle).size < 4 or np.ptp(angle)<10 or angle.min()<0 or angle.max()>30:
        raise ValueError("需要至少4个不同入射角，跨度≥10°，范围0–30°")
    u = np.sin(np.deg2rad(angle))**2
    gradient, intercept = np.polyfit(u, amp, 1)
    fit = intercept + gradient*u
    return dict(intercept=intercept, gradient=gradient, fitted=fit,
                residual_rms=np.sqrt(np.mean((fit-amp)**2)))

def demo():
    # 一个可复现的合成实验，单道、空间邻域、角度道集和传播谱共用同一子波
    fs = 100
    rng = np.random.default_rng(42)
    t = np.arange(-40,41)/fs
    u = (np.pi*12*t)**2
    w = (1-2*u)*np.exp(-u)
    x = rng.normal(0, .005, 600)
    for i, strength in [(200,1), (400,-.6)]:
        x[i-40:i+41] += strength*w
    result = trace(x, fs, picks={"P":200,"S":400}, wavelet=w)
    f = np.arange(5.,31.)
    near = abs(np.fft.rfft(w, fs))[f.astype(int)]
    far = near*np.exp(-np.pi*f*.5/80)
    result["attenuation"] = attenuation(f, near, far, .5)
    cube = np.broadcast_to(x,(3,3,len(x))).copy()
    cube[:,2,300:] = np.roll(cube[:,2,300:], 5, axis=-1)
    result["coherence"] = coherence(cube)
    angle = np.arange(0,31,5)
    gather = (.2-.1*np.sin(np.deg2rad(angle))**2)[:,None]*w
    result["avo"] = avo(angle,gather[:,40])
    return result

def inspect_data(path):
    with np.load(path, allow_pickle=False) as data:
        x, arrivals, val = (data[k] for k in ("x","arrivals","val"))
        if x.ndim != 3 or x.shape[1:] != (3,6000) or arrivals.shape != (len(x),2):
            raise ValueError("仅接受已核实的 ZNE 6000点波形和 P/S 到时")
        if val.dtype.kind != "b" or val.shape != (len(x),):
            raise ValueError("val 必须是逐窗布尔标记")
        if not np.isfinite(arrivals).all() or np.any(arrivals != np.floor(arrivals)) or np.any(arrivals >= 6000):
            raise ValueError("到时索引无效")
        if "sr" in data and float(data["sr"]) != 100:
            raise ValueError("采样率与声明不符")
        return x, arrivals.astype(int), np.flatnonzero(val)

def scan(path, output, confirmed_background=False):
    x, arrivals, rows = inspect_data(path)
    if not len(rows):
        raise ValueError("没有开发窗")
    with output.open("x", encoding="utf-8") as stream:
        for row in rows:
            p, s = map(int, arrivals[row])
            item = dict(row=int(row), P=p, S=s, channels={},
                        kind="event" if max(p,s)>=0 else ("background" if confirmed_background else "unknown"))
            for name, channel in zip("ZNE", x[row]):
                try:
                    r = trace(channel, 100, picks={"P":p,"S":s})
                    item["channels"][name] = dict(rms=r["rms"], peak=r["peak_abs"],
                        dominant_hz=r["frequency"][np.argmax(r["amplitude"])],
                        resolution_s=r["ac_fwhm_s"], snr=r["snr"],
                        ar_residual_rms=np.sqrt(np.mean(r["ar_residual"]**2)))
                except ValueError as exc:
                    item["channels"][name] = {"error":str(exc)}
            stream.write(json.dumps(item, ensure_ascii=False, allow_nan=False)+"\n")

def search(index, channel, phase, max_db, kind):
    with index.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if kind and row["kind"] != kind:
                continue
            info = row["channels"][channel]
            if max_db is not None and info.get("snr",{}).get(phase,{}).get("db",np.inf) > max_db:
                continue
            print(json.dumps(row, ensure_ascii=False))

def save(output, result):
    # 数组和标量分开存储，避免 pickle；缺失瞬时量保留 NaN 掩码
    arrays, scalars = {}, {}
    for key, value in result.items():
        if isinstance(value, np.ndarray):
            arrays[key] = value
        elif isinstance(value, dict) and key != "snr":
            for sub, field in value.items():
                name = key+"_"+sub
                if isinstance(field,np.ndarray):
                    arrays[name] = field
                else:
                    scalars[name] = field
        else:
            scalars[key] = value
    arrays["metadata"] = np.array(json.dumps(scalars,ensure_ascii=False,allow_nan=False))
    with output.open("xb") as stream:
        np.savez_compressed(stream, **arrays)

def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("action",choices=["demo","scan","search","frame"])
    cli.add_argument("--data",type=Path)
    cli.add_argument("--out",type=Path)
    cli.add_argument("--row",type=int)
    cli.add_argument("--channel",choices=list("ZNE"),default="Z")
    cli.add_argument("--phase",choices=["P","S"],default="P")
    cli.add_argument("--max-db",type=float)
    cli.add_argument("--kind",choices=["event","unknown","background"])
    cli.add_argument("--start",type=int,default=0)
    cli.add_argument("--end",type=int,default=6000)
    cli.add_argument("--confirmed-background",action="store_true")
    a = cli.parse_args()
    if a.action != "demo" and a.data is None:
        cli.error("需要 --data")
    if a.action != "search" and a.out is None:
        cli.error("需要 --out，且文件必须为新文件")
    if a.action == "demo":
        save(a.out,demo())
    elif a.action == "scan":
        scan(a.data,a.out,a.confirmed_background)
    elif a.action == "search":
        search(a.data,a.channel,a.phase,a.max_db,a.kind)
    else:
        x, picks, rows = inspect_data(a.data)
        if a.row not in rows or not 0 <= a.start < a.end <= 6000:
            cli.error("请使用开发集源行号和有效区间")
        i = "ZNE".index(a.channel)
        r = trace(x[a.row,i,a.start:a.end],100,a.start,dict(zip("PS",picks[a.row])))
        r.update(row=a.row,channel=a.channel,fs=100,start=a.start,end=a.end)
        save(a.out,r)

if __name__ == "__main__":
    main()
