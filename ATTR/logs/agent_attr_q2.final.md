## 合成资料（synthetic-v2）11 种属性方法逐一自检结果

**口径与版本**
- 服务：`http://127.0.0.1:8787`（workbench 2.2.0，只读属性接口，请求头 `X-Workbench-Request: v2`）
- 算法版本：`attr-1.1.0`；数据版本：devSha `1fa2e0f5feaa4457`，synthetic-v2 标识 `ec1b2c891d17cfb2`
- 输入：`source:"synthetic"`、`row:0`、`channel:"Z"`；合成参考 P=200、S=400，窗长 600 点（6 s，100 Hz），`start/end` 左闭右开
- **以下全部为合成实验结果，不是真实资料结论**；未改阈值/权重/标签，未启动训练

| # | 方法 | status | 帧/窗口 | 关键指标（取自接口返回 `metrics`） |
|---|---|---|---|---|
| 1 | autocorr | ok | [0,600) | ac0=1.0；half_lag_s=0.01248；fwhm_s=0.02496；首个旁瓣 lag=0.08 s，value=0.10969 |
| 2 | spectrum | ok | [0,600) | dominant_hz=12.3333；peak_amp=0.024988；psd_integral=0.007827；df_welch_hz=0.7812（band 2–20 Hz） |
| 3 | amplitude | ok | [0,600) | rms=0.075599；peak_abs=1.001819 @200；peak_neg=−0.600767 @400；p95=0.00976 |
| 4 | complex | ok | [0,600) | valid_ratio=0.0467（28/600）；median_inst_hz=10.6655；max_env=1.001829；masked=572 |
| 5 | snr（P） | ok | 帧 [0,400) | snr_db=29.0567；信号窗 [200,300)，噪声窗 [80,180)；contaminated=false |
| 6 | resolution | ok | [0,600) | fwhm_s=0.02496；fwhm_samples=2.496；half_lag_s=0.01248；frac=0.5 |
| 7 | ar | ok | 帧 [0,300) | order=8；fit_resid_rms=0.025421；val_resid_rms=0.019362；max_pole=0.9531，stable=true |
| 8 | attenuation | ok | 单帧 [0,600) | Q=80.0；R²=1.0；n_valid=26/26；band 5–30 Hz，delta_t=0.5 |
| 9 | coherence | ok | 见注 | il=5,xl=5 帧 [350,400) 中心 t=374.5 → coh_center=0.4264，coh_mean=0.6608，coh_min=0.3865；il=3,xl=3 → 1.0；il=5,xl=5 全窗默认切片中心 t=299.5（错位界面之前）→ 1.0 |
| 10 | avo | ok | 单帧 [0,600) | 截距 A=0.2；梯度 B=−0.1；n_used=7（0–30°）；residual_rms=0.0 |
| 11a | transform / stft | ok | 帧 [0,400) | dominant_hz=12.109；win=128，step=32，fft_len=256；n_time=9，n_freq=129；df_hz=0.3906 |
| 11b | transform / deconv | ok | 单帧 [0,600) | 峰值位置 sample 200（0.47051）、400（−0.2822）；reg=0.01；wavelet_len=81；recon_err_rms=0.10597 |

**真实资料适用性（按接口方法定义）**
- **可用**：autocorr、spectrum、amplitude、complex、snr、resolution、ar、transform（STFT 时频）
- **数据不足**：
  - `attenuation`：缺同源可比谱对、传播时差与响应校正，真实单台波形不满足
  - `coherence`：缺已对齐、有空间几何的三维网格；ZNE 三分量或独立事件不能当空间邻道
  - `avo`：缺保幅、同界面、已校正的角度道集（≥4 角度、0–30°）
  - `transform/deconv`：真实数据无已核准子波，只提供 STFT

**证据路径**
- 汇总：`F:\dsh-lab\workspace\outputs\seismic-transfer\attr_synthetic_v2\SUMMARY_CN.md`
- 逐方法返回：同目录下 `autocorr.json`、`spectrum.json`、`amplitude.json`、`complex.json`、`snr.json`、`resolution.json`、`ar.json`、`attenuation.json`、`coherence.json`、`coherence_il5_frame350_400.json`、`coherence_il3_full.json`、`avo.json`、`transform_stft.json`、`transform_deconv.json`

所有 12 次计算（11 种方法，transform 分 STFT 与反褶积）均返回 `status:"ok"`；合成结果仅用于验证接口与算法链路，不能当作真实样本属性结论。