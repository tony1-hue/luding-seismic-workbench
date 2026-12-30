---
name: seismic-transfer
description: 负责泸定 PhaseNet 与 EQTransformer 震相迁移训练的样本检查、单次试训、权重验收、阈值对比、地震属性分析与工作台报告导出（含属性深链与全分辨率 CSV 导出）。用户要求检查训练、试跑、比对权重/阈值、查看或检索地震属性时使用。
---

# 震相迁移训练与地震属性分析（V2.3）

默认只读检查。用户明确要求试训时，限指定模型和数据集的一次短跑。用户要求验收时读取既有产物。每次只处理一个模型，优先复用已验证的项目入口。缺少模型、数据或脚本时列出缺项并停止对应操作。

工作台与数据根目录：`F:\dsh-lab\workspace\outputs\seismic-transfer\`（服务 127.0.0.1:8787；重装/迁移后路径以 `/api/health` 返回的 root 为准）。

## 检查

1. 查找项目根目录、训练脚本、解释器、原始权重和样本清单。按实际路径核对，记录版本或文件摘要。读取 `web/data/manifest.json` 与 `web/data/thresholds.json`。记录事件、站点、时间段和分组，检查跨组事件与波形重叠（manifest.dataset.train/dev 与重叠数）。缺少分组依据时标记待核实，禁止给出独立验证结论。
2. 核对 100 Hz、通道顺序和窗长。PhaseNet 为 ENZ 3001 点，EQTransformer 为 ZNE 6000 点。检查 P/S 标签索引、缺失相位掩码和背景窗来源。双相缺失但来源不明时停止试训。
3. 先用同一开发集测原始权重。固定阈值、容差、去重和分母，保存基线。缺少基线时只做链路检查。开发集阈值指标以 `web/data/thresholds.json`（逐窗峰值）现算为准，不要手写计数。
4. 只读核对接口：`GET /api/health`、`/api/version`、`/api/env`、`/api/runs`；这些不产生训练进程或权重写入。

## 试训

在新运行目录执行，保存配置、日志和逐轮产物。默认 1 轮、batch 8、seed 42，优先采用脚本支持的参数。PhaseNet 检查实际学习率和 BN 冻结状态，复用 train_bnfreeze.py 时核对衰减步长。EQT 使用 offfix_train.py 时传入明确的 --data 和 --out，学习率 5e-5。先核对设备与资源。发现非有限损失、有效学习率为零或参数未更新时停止。禁止覆盖原权重、自动扩训或自动部署。

工作台训练中心（只读预检 + 显式提交）：
- `POST /api/train/preflight`（头 `X-Workbench-Request: v2`，JSON 字段白名单 model/weight/dataset/epochs/batch/lr/seed/device/mode/freeze…），返回 errors/checks/command/trainable 比例。
- `POST /api/train/submit`：`mode=micro` 只启动本机隔离微型联调（合成数据，`V2/state/runs/run-*`，不是科研结果）；`mode=real` 本轮未启用，只返回预检与命令草案，需要人工显式确认后再启动，禁止由助手自动发起整轮科研训练。
- 运行状态：`GET /api/runs/<id>?since=<seq>`（增量日志/指标）、`POST /api/runs/<id>/cancel`（仅本项目创建的微型运行）。
- 环境作业：`POST /api/jobs/{reparse,envcheck,installtest,fetchweight}` → `GET /api/jobs/<id>`。

## 验收

比较训练前后可训练参数，用参数名及最大绝对差记录证据，单列 BN 统计量。仅有文件变化或 BN 变化时判训练失败。检查 P/S 梯度与标签覆盖。重载候选权重，在同一开发集复测 P/S 命中、到时误差和背景窗峰值超阈比例。缺失指标标记待核实。损失下降但任一相命中下降或背景超阈比例上升时保留基线，列出差值。开发集改善仅标记候选，独立评估后再决定替换。

阈值口径（两者都是开发集，必须标注）：
- 独立评估：峰值概率 ≥ 阈值 且 |argmax − 参考| ≤ 容差（默认 0.30 / 50 点）。
- offix：每相 argmax 距参考 ≤ 20 点，不加概率门槛。
回归断言（EQTransformer run1，开发集 650 窗）：0.30/50 原版 P 329/423、S 245/359、背景 0/182；候选 P 396/423、S 343/359、背景 6/182。0.50/50 原版 P 277/423、S 183/359、背景 0/182；候选 P 396/423、S 343/359、背景 3/182。offix 20 点原版 P 341/423、S 256/359；候选 P 345/423、S 270/359。若与这些不一致，先核对 thresholds.json 与 train_acceptance.json 的版本/生成时间再下结论。

返回一页结果，包含运行目录、实际命令、数据与权重版本、基线和候选指标、链路结论、选型结论及证据路径。优先复用现有绘图脚本，输出一张同窗波形与 P/S 概率对照图，标明参考到时及阈值。无法绘图时说明缺项。

## 地震属性分析（V2.2）

工作台「地震属性」页与接口（`http://127.0.0.1:8787`，全部只读，服务只绑定回环）。**属性分析不启动训练、不改阈值/权重/标签。**

### 接口（写保护头 `X-Workbench-Request: v2`）
- `GET /api/attr/meta`：11 种方法定义（params 白名单/范围/默认、frame 栅格、real/synthetic 适用性）、算法版本 `attr-1.1.0`、数据版本（dev 镜像 sha `1fa2e0f5feaa4457`，源数据 sha `1a140b78…`）、索引统计。
- `GET /api/attr/windows`：650 窗清单（row、station、event、kind、P、S）。
- `POST /api/attr/compute`：`{source:"real"|"synthetic", method, row, channel:"Z"|"N"|"E", start, end, params:{…}, sub?}`。
  - `start/end` 为采样点，**左闭右开**；real 窗长 6000 点（100 Hz/60 s，ZNE），synthetic 长 600 点（6 s）。
  - 返回 `status`（ok/insufficient/failed）、`metrics`（全分辨率）、`panels`（图上降采样）、`notes`、`quality`、`frames`（`mode/width/step/total/length`）、`wave`/`wave3`、`dataVersion`、`algorithmVersion`、`cache`、`timingMs`。NaN 一律为 `null`，不得把 `null` 当 0 写进结论。
  - 未知字段/越界参数返回 `status:"invalid"` + error，不会执行。
- `POST /api/attr/scan`：固定输入下扫描 1 个可扫描参数（2–7 个合法值），返回每个值的 status 与 metrics（用于「同窗调参/参数对比」）。
- `POST /api/attr/search`：`{q?, filters?, limit?}`。filters 白名单：kind(event|background)、channel、phase(P|S)、row、station、max_db、min_db、dominant_min/max、resolution_min/max、verdict(hit|miss|bg_over|bg_ok)、weight(original|candidate)、thr、tol、limit。`q` 支持中文（如「Z 分量 P 相信噪比低于 5 dB 的漏拾窗」「背景 超阈」→ 返回可解释的 conditions/notes）。命中数、阈值判定一律以接口返回为准，不手算。

### 11 种方法与真实资料适用性
| # | id | 方法 | 真实数据 | 关键参数（默认） |
|---|---|---|---|---|
| 1 | autocorr | 自相关 | 可用 | max_lag_s=1.0（只裁图）、detrend=true；R(0)=1 |
| 2 | spectrum | 傅里叶谱+Welch PSD | 可用 | window=hann、seg_len=128、overlap=50、fft_len=512、band 2–20 Hz、scale linear/log |
| 3 | amplitude | 振幅特征（峰/RMS/能量/分位/滑动滑窗/直方图） | 可用 | win_s=0.5、step_s=0.1、baseline=mean、percentile=95 |
| 4 | complex | 复地震道（包络/相位/瞬时频率，掩码留空） | 可用 | mask_thr=0.05、edge_frac=0.02、smooth_s=0.05、phase_mode |
| 5 | snr | 信噪比 20log10(RMSs/RMSn) | 可用 | phase P/S、sig_s=1、noise_s=1、gap_s=0.2、mode auto/manual（手选 4 个窗口参数） |
| 6 | resolution | 自相关半高全宽 FWHM | 可用 | frac=0.5、band_lo/hi=0（不滤波） |
| 7 | ar | AR(p) 最小二乘+残差+极点 | 可用 | order=8、fit_frac=0.7、detrend=true |
| 8 | attenuation | 地层 Q（谱比拟合） | **数据不足**（缺可比谱对/时差/响应校正） | band 5–30 Hz、delta_t=0.5、r2_min=0.8；合成 Q=80 |
| 9 | coherence | 3×3 semblance 相干体 | **数据不足**（缺空间网格；ZNE≠空间邻道） | width=21、il/xl=5（原 9×9 网格中心 2–8）；合成 7×7 输出 |
| 10 | avo | A+B·sin²θ 拟合 | **数据不足**（缺保幅角度道集） | t0=200、sample_mode、exclude=-1；合成 A=0.2 B=−0.1 |
| 11 | transform | STFT 时频（子页 stft） | 可用 | win=128、step=32、window=hann、fft_len=256、dyn=60、t_sel |
| 11 | transform | 正则反褶积（sub=deconv） | **数据不足**（真实数据无已核准子波） | reg=0.01（×max|W|²）；合成 12 Hz Ricker 已知 |

- 合成实验：`source:"synthetic"`（synthetic-v3，seed=42，12 Hz Ricker，P=200/S=400，9×9×600 空间网格含已知错位界面 inline 行 4–5/t≥350/+5 点，7 角度道集，Q=80 谱对，已知子波）。合成结果必须标注「合成」，不得当作真实资料结论。
- 多帧：默认 2 s 窗/0.5 s 步 → 6000 点共 **117 帧**（首帧 [0,200)，末帧 [5800,6000)）；SNR 用 4 s 窗（113 帧）；AR 3 s 窗（115 帧）；transform 4 s 窗（STFT 113 帧；反褶积为整窗单帧）；coherence 以 width 为窗长、步长 5 点（合成 600 点 117 帧）；attenuation/AVO 单帧。尾帧可为短帧（左闭右开，不补零）。
- 逐帧取窗（SNR）：默认帧可能不同时包含信号窗与噪声窗 → `status:"insufficient"`；应选择满足 `frame.start ≤ 到时−间隔−噪声长` 且 `frame.end ≥ 到时+信号长` 的帧（真实 P=2000 的 row 93 在 `sig_s=1` 下用帧 [1700,2100)，db=6.3759）。S 相噪声窗可能含 P 尾波（`contaminated:true`）。
- 锁定参考帧：参考帧按当前方法/参数与当时快照重算（数据版本、行、通道、窗口、参数、算法版本）；对比方式 叠加 / 差值（零中心双色，逐点差）/ 并排。相位差用圆周差 `atan2(sin Δ, cos Δ)`。网格不一致时只并排，不伪造差值。
- 缓存：结果缓存键 = 数据版本+算法版本+行/通道/帧+参数；参数变化或恢复默认会重算（`cache:"miss"`）；陈旧/取消响应不得覆盖当前图。

### 覆盖与回归（可作为核对基准，仍以接口现算为准）
- 开发集 650 窗 × 3 分量 = 1950 条记录：**1949 条 ok，1 条数据不足**（row 1523 / DFU / N 分量为常量零能量）。
- 索引按 `attributes.py trace()` 默认参数生成：`ATTR/store/index.jsonl`（650 行），含每通道 rms、peak、dominant_hz、resolution_s、snr{P,S}、ar_residual_rms；kind 事件 468 / 背景 182。
- 阈值回归（thresholds.json 现算，容差 50 点）：候选 0.30 → P 396/423、S 343/359、背景 6/182；0.50 → P 396/423、S 343/359、背景 3/182。背景超阈 0.30 共 6 窗（rows 4180/4202/4979/5228/5229/5501），0.50 共 3 窗（4979/5228/5501）。
- Z 分量、P 相、SNR<5 dB、漏拾（候选@0.30）：5 窗（rows 2434/3466/105/174/916）。
- 数值自检：10 Hz 幅值 2 正弦 → Hann 幅值谱峰值≈2、Welch PSD 积分≈2；等 RMS → 0 dB、信号×2 → +6.0206 dB；合成 Q=80（R²=1）；AVO A=0.2/B=−0.1；相干 1（中心 il=3, xl=3）与 0.5967（il=5, xl=5，t≈3.8 s）；反褶积首峰 200、负峰 400；AR 残差有限；越界/非法输入报错。

### 用户常见请求 → 执行方式
1. **自动检索可用地震属性 / 找低 SNR 漏拾窗**：`POST /api/attr/search`（中文 q 或 filters），列出 conditions、total、前 N 条（row/station/kind/SNR/主频/分辨率/阈值判定）；再对 1–2 个代表窗调用 `/api/attr/compute` 给指标；页面跳转：地震属性页 → 点检索结果或输入 row。
2. **用合成资料验证 11 种方法 / 产出方法适用性说明**：`source:"synthetic"`，逐个 method 调 `/api/attr/compute`（transform 另调 `sub:"deconv"`），汇总 status + 关键指标（ac0、Q/R²、相干中心、AVO A/B、反褶积峰位、AR 残差、有效比例、SNR…），并逐条说明真实数据缺条件原因。
3. **同窗调参对比**：`/api/attr/scan`（如 AR order 4/8/12；SNR sig_s 0.5/1/2；autocorr max_lag_s；coherence width；AVO exclude）。指出哪些参数只改显示（autocorr.max_lag_s）、哪些改变数值结果（order/sig_s/width/frac…）。
4. **多帧/参考帧对比**：按 `frames` 栅格选帧，比较两帧 metrics（如复地震道 median_inst_hz：帧 39 [1900,2100) 0.4563 Hz 与参考帧 38 [1850,2050) 0.4049 Hz，差 +0.0514）；说明叠加/差值/并排与相位圆周差规则。
5. **导出**：页面可导出 PNG/CSV/HTML（含原波形、结果、参数、帧范围、数据/算法版本、质量提示）。Agent 无法操作浏览器时，返回可复现的接口调用与页面操作路径，不臆造导出文件。

禁止：直接读任意文件路径（接口不接受路径参数）、执行训练、修改阈值/权重/标签、把 `null`/数据不足写成数值。所有结论附：数据版本/算法版本、方法与参数、窗口/帧、证据（接口返回或截图路径）。

### V2.3 补强（深链、对比、读数与导出；算法 attr-1.2.0 / 合成 synthetic-v3 / 工作台 2.3.0）
- **合成实验升级为 synthetic-v3**：除原有单道/子波/9×9×600 网格/角度道集/理论谱对外，**补齐近/远道时间波形**（近道中心 200、远道中心 250，延迟 0.5 s + Q=80 零相位衰减，各 600 点）；衰减方法默认 `src:"wave"` 从波形取谱拟合，`src:"theory"` 用理论谱对，两者同时返回 `q_wave`/`q_theory`/`q_wave_minus_theory` 便于核对偏差（默认 80.2387 vs 80.0，差 0.2388，R²=1.0，51 个频点）。真实数据仍为 `insufficient`（缺可比谱对/时差/响应校正）。
- **AVO**：新增 `ang_lo`/`ang_hi`（默认 0–30°，范围外道不参与并列入 `out_of_range`）；道集改为**摆动曲线 gather 面板**（统一幅度尺度、保极性、`labels` 为角度、`pickIndex=t0` 画界面线与每道取样点、`excludedIdx` 灰色标出剔除/范围外道）；角度不足（如 0–10° 只有 3 道）返回 `insufficient`。
- **SNR**：返回 `power_ratio=(RMSs/RMSn)²`；页面波形上可**拖动噪声/信号窗边界**（拖边后自动转 `mode:"manual"` 并重算；手选窗参数 `m_noise0/m_noise1/m_sig0/m_sig1`，单位 s）。`sig_s` 扫描 0.5/1/2 仍可用。
- **通道对比（样本对比的一种）**：页面工具栏「对比通道」可叠加同方法/同窗/同帧/同参数的 N/E 通道曲线并在参数栏给出多通道指标表；API 侧等价于对另一 `channel` 发 `/api/attr/compute`。对齐方式：同一窗/帧的绝对时间。
- **主图交互**：折线面板悬停读数（x + 各系列值 + 参考/差/对比通道）；点击面板图例显隐系列（再次点击恢复）；`固定坐标` 按 方法+参数+通道+样本 记住各面板纵轴，`坐标复位` 重新采集；相位差值用圆周差。
- **自定义时间帧**：页面帧条可设帧窗/步长（秒，仅前端切帧，算法按帧重算；`coherence`/`attenuation`/`avo` 不适用），`默认帧` 恢复方法默认（如 2 s/0.5 s=117 帧）。
- **参数扫描（B 参数对比）**：`/api/attr/scan` 后页面可「按序播放」真实计算各配置（非插值），点击曲线/表格采用配置。
- **全分辨率 CSV 导出**：`POST /api/attr/csv`（与 compute 同 payload）返回 `{ok, filename, csv, lines, bytes}`；CSV 含头注（方法/来源/行/站/事件/通道/帧/时间/参数/数据版本/算法版本/状态/质量）、`wave_frame`（**当前帧原始波形逐采样** sample,time_s,amplitude，完整精度）、各面板段（line/bars/scatter/heat/gather 全数组）、`stats` 指标。页面「CSV」按钮优先调用该接口，失败才回退本地降采样 CSV。PNG/HTML 仍由页面画布生成。
- **可恢复的工作台深链**：页面工具栏「复制链接」/浏览器地址 `#attr=<URL 编码 JSON>`，JSON 字段：
  `{"s":"r|s","row":<开发集行号>,"ch":"Z|N|E","m":"<方法 id>","f":<帧序号(0基)>,"p":{...参数},"cmp":"overlay|diff|side","lock":{"f":<参考帧序号>,"frame":[start,end]},"cmpch":["N","E"],"ax":1}`。
  打开该 URL 自动切到「地震属性」并恢复：来源、样本行、通道、方法、参数、帧、参考帧（重新计算参考结果）、对比方式、通道对比、固定坐标开关。示例：
  `http://127.0.0.1:8787/#attr=%7B%22s%22%3A%22r%22%2C%22row%22%3A93%2C%22ch%22%3A%22Z%22%2C%22m%22%3A%22complex%22%2C%22f%22%3A38%2C%22p%22%3A%7B%22mask_thr%22%3A0.05%2C%22edge_frac%22%3A0.02%2C%22smooth_s%22%3A0.05%2C%22phase_mode%22%3A%22unwrapped%22%7D%2C%22cmp%22%3A%22diff%22%2C%22lock%22%3A%7B%22f%22%3A37%2C%22frame%22%3A%5B1850%2C2050%5D%7D%7D`
  （= row 93 / Z / 复地震道 / 帧 38 [1900,2100) / 参考帧 37 [1850,2050) / 差值）。参数错误/越界会在打开时按 schema 净化；数据版本不同请重新核对 `dataVersion`。
- **稳健性**：切换/播放用 token+AbortController 丢弃过期响应；慢请求期间播放跳过 tick 不堆积；请求失败保留旧结果并显示错误（可重算恢复）。错误字段见 `A.error`、状态条「计算失败：…」。
- 01 文档的四类 Agent 请求执行要点：
  1. 「打开有 P 相参考到时的泸定窗，锁定到时前一帧，播放到时后四帧，展示原波形/包络/瞬时频率并解释掩蔽点」→ 用 `/api/attr/windows` 选有 P 的 run，`method:"complex"` 调 `/api/attr/compute`（帧含 P 前一帧与后四帧），解释 `valid_ratio`/`masked_samples`/`edge_samples`/`inst_out_of_band`，并以 `#attr=` 深链（`m:"complex"`, `lock`）给出可打开状态。
  2. 「检索 Z 分量低信噪比漏拾窗，选有效样本对比 0.5/1/2 s 信号窗 SNR 并显示噪声窗/间隔/污染风险」→ `/api/attr/search` + `/api/attr/scan`（`param:"sig_s"`, `values:[0.5,1,2]`，帧须同时含两窗，如 row 2434 帧 [1850,2250) 或 [1700,2100) 视到时）；S 相看 `contaminated`。
  3. 「同一段波形比较 AR 4/8/12 阶验证误差」→ `/api/attr/scan`（`method:"ar"`, `param:"order"`, `values:[4,8,12]`），报 `fit_resid_rms` 与 `val_resid_rms`，强调验证段不参与拟合。
  4. 「合成资料展示全部 11 种方法，列出当前泸定资料可用的方法」→ `source:"synthetic"` 逐方法 `/api/attr/compute`；真实可用 8 项（autocorr/spectrum/amplitude/complex/snr/resolution/ar/transform STFT），数据不足 4 项（attenuation/coherence/avo/transform deconv）。

## 工作台入口（供人工复核）

- 页面：`http://127.0.0.1:8787/`；页签：模型探索 / 训练中心 / 阈值分析 / 环境管理 / 验收报告；导出菜单：架构 SVG、波形 PNG、阈值 CSV、一页验收单 HTML。
- 导出/重解析等写操作必须带 `X-Workbench-Request: v2`；服务只绑定 127.0.0.1。
