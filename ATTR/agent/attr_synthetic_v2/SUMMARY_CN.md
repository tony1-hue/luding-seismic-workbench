# 合成资料（synthetic-v2）属性接口自检汇总
服务: http://127.0.0.1:8787  workbench 2.2.0
算法版本: attr-1.1.0
数据版本: devSha=1fa2e0f5feaa4457 / demoSha=ec1b2c891d17cfb2 (synthetic-v2, seed=42, 12 Hz Ricker, P=200/S=400, 9x9x600, 7 角度, Q=80)
输入: source=synthetic, row=0, channel=Z；start/end 为采样点、左闭右开（合成窗 600 点=6 s）
声明: 以下全部为合成实验结果，不是真实资料结论；未改阈值/权重/标签，未启动训练。

| 方法 | status | 帧 | 关键指标 |
|---|---|---|---|
| autocorr | ok | [0,600) | ac0=1.0; half_lag_s=0.01248; fwhm_s=0.02496; first sidelobe lag=0.08 s value=0.10969 |
| spectrum | ok | [0,600) | dominant_hz=12.3333; peak_amp=0.024988; band 2–20 Hz; psd_integral=0.007827; df_welch_hz=0.7812 |
| amplitude | ok | [0,600) | rms=0.075599; peak_abs=1.001819 @sample 200; peak_neg=-0.600767 @sample 400; p95=0.00976 |
| complex | ok | [0,600) | valid_ratio=0.0467 (28/600); median_inst_hz=10.6655; max_env=1.001829; masked=572 |
| snr (P) | ok | [0,400) frame | snr_db=29.0567; sig=[200,300); noise=[80,180); contaminated=false |
| resolution | ok | [0,600) | fwhm_s=0.02496; fwhm_samples=2.496; half_lag_s=0.01248; frac=0.5 |
| ar | ok | [0,300) | order=8; fit_resid_rms=0.025421; val_resid_rms=0.019362; max_pole=0.9531; stable=true |
| attenuation | ok | 单帧 [0,600) | Q=80.0; R²=1.0; n_valid=26/26; band 5–30 Hz; delta_t=0.5 |
| coherence | ok | 全窗切片/帧 [350,400) | 默认 il=5,xl=5 全窗中心 t=299.5 → coh_center=1.0；il=5,xl=5 帧 [350,400) 中心 t=374.5 → coh_center=0.4264, coh_mean=0.6608, coh_min=0.3865；il=3,xl=3 → 1.0 |
| avo | ok | 单帧 [0,600) | A(intercept)=0.2; B(gradient)=-0.1; n_used=7; angles 0–30°; residual_rms=0.0 |
| transform/stft | ok | [0,400) | dominant_hz=12.109; win=128; step=32; n_time=9; n_freq=129; df_hz=0.3906 |
| transform/deconv | ok | 单帧 [0,600) | peaks sample 200 (0.47051), 400 (-0.2822); reg=0.01; wavelet_len=81; recon_err_rms=0.10597 |

真实数据适用性:
- 可用: autocorr, spectrum, amplitude, complex, snr, resolution, ar, transform(STFT)
- 数据不足: attenuation（缺同源可比谱对/传播时差/响应校正）、coherence（缺空间网格；ZNE≠空间邻道）、avo（缺保幅角度道集）、transform/deconv（真实数据无已核准子波）
