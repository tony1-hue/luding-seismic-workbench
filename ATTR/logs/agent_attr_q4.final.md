## 选窗与接口核对

- **样本**：`/api/attr/windows` 中 row **93**，站点 **TQU**，事件 **SC.202209060037.0001**，kind=event，**P=2000**（20.00 s）、S=3145；`/api/attr/compute` 返回的 `wave.picks` 同为 `{"P":2000,"S":3145}`。
- **数据与算法版本**：`dataVersion=1fa2e0f5feaa4457`（dev 镜像，与 `/api/attr/meta` 一致，100 Hz、6000 点、ZNE）；`algorithmVersion=attr-1.2.0`；工作台 `/api/health` 返回 version 2.2.0。
- **方法**：`method=complex`，通道 `Z`，`source=real`，参数取默认 `mask_thr=0.05, edge_frac=0.02, smooth_s=0.05, phase_mode=unwrapped`；帧栅格 117 帧、帧长 200 点（2 s）、步长 50 点（0.5 s）。只读调用 `/api/attr/compute`（带 `X-Workbench-Request: v2`），未启动训练、未改阈值/权重/标签。

## 逐帧结果（均 `status:"ok"`，n=200）

| 帧 | 采样范围 [start,end) | status | valid_ratio | masked_samples | edge_samples | median_inst_hz | inst_out_of_band |
|---|---|---|---|---|---|---|---|
| **37（参考帧）** | [1850, 2050) | ok | 0.96 | 8 | 4 | **0.4049** | 8 |
| 38（当前帧） | [1900, 2100) | ok | 0.96 | 8 | 4 | 0.4563 | 31 |
| 39 | [1950, 2150) | ok | 0.96 | 8 | 4 | 0.4504 | 45 |
| 40 | [2000, 2200) | ok | 0.96 | 8 | 4 | 0.4713 | 37 |
| 41 | [2050, 2250) | ok | 0.96 | 8 | 4 | 0.4489 | 29 |

补充：5 帧 `valid_samples=192`、`max_env` 分别为 4143.477315 / 2110.477504 / 1727.535203 / 4301.881066 / 5546.054682；相对参考帧 37 的 `median_inst_hz` 差值依次为 **+0.0514 / +0.0455 / +0.0664 / +0.0440 Hz**（仅描述接口数值差）。

## 掩蔽点解释

- **低包络掩蔽**：包络 < `mask_thr × 当前帧最大包络`（默认 5%×峰值）的点不计算相位/频率，留空（接口中为 `null`），**不填 0**。5 帧对应阈值（5%×max_env）为 207.17 / 105.52 / 86.38 / 215.09 / 277.30。
- **边缘掩蔽**：每帧两端各 `edge_frac×n = 2%×200 = 4` 点不解释相位/频率（`edge_samples=4`）。
- **本组实际点位**：5 帧的相位/瞬时频率面板空缺点均为 **index 0–3 与 196–199**（两端各 4 点，共 8 点），恰等于 `masked_samples=8`、`valid_samples=200−8=192`、`valid_ratio=0.96`。因此这 5 帧**没有额外的内部低包络掩蔽点**；5 帧包络峰值都落在帧端（index 0 或 199），阈值因此随帧变化。
- **为什么这样做**：Hilbert 相位与瞬时频率在弱信号处由噪声主导、数值不稳定；有限长窗口的两端存在端点/吉布斯效应。留空可避免把不可靠读数当有效值，不填零可避免被误读为 0 Hz 或 0 rad。另有 `inst_out_of_band` 统计的是“有符号瞬时频率 <0 或 >Nyquist(50 Hz)”的有效点数（上表 8→45→…→29），这些点**不掩蔽、不截断**，仅计数提示。
- **逐帧 Hilbert 重算（非全窗截取）**：每帧只用自己的 200 点窗口独立计算解析信号（包络、相位、瞬时频率），而不是对 6000 点全窗算一次 Hilbert 再切段。因此每帧的包络峰值/5% 阈值、相位展开起点、两端掩蔽都只由该帧决定；同一时刻在不同帧中的读数可以不同（如 P=2000 在帧 38 内为 1.0 s 处，在帧 40 内恰在左端，被边缘掩蔽）。帧间比较是“同长重叠窗的独立观测”，不是一条全局连续曲线的截段。

## 工作台深链（该样本 + 复地震道 + 参考帧 37 + 当前帧 38 + 差值）

```
http://127.0.0.1:8787/#attr=%7B%22s%22%3A%22r%22%2C%22row%22%3A93%2C%22ch%22%3A%22Z%22%2C%22m%22%3A%22complex%22%2C%22f%22%3A38%2C%22p%22%3A%7B%22mask_thr%22%3A0.05%2C%22edge_frac%22%3A0.02%2C%22smooth_s%22%3A0.05%2C%22phase_mode%22%3A%22unwrapped%22%7D%2C%22cmp%22%3A%22diff%22%2C%22lock%22%3A%7B%22f%22%3A37%2C%22frame%22%3A%5B1850%2C2050%5D%7D%7D
```

解码为：`{"s":"r","row":93,"ch":"Z","m":"complex","f":38,"p":{"mask_thr":0.05,"edge_frac":0.02,"smooth_s":0.05,"phase_mode":"unwrapped"},"cmp":"diff","lock":{"f":37,"frame":[1850,2050]}}`，与上表当前帧 38、参考帧 37 及参数完全一致。

**浏览器打开后应看到**：自动切到“地震属性”页，恢复为真实数据 row 93 / TQU / Z 分量 / 复地震道 / 当前帧 38 `[1900,2100)`，锁定参考帧 37 `[1850,2050)`，对比方式“差值”（零中心双色逐点差，相位差用圆周差 `atan2(sinΔ, cosΔ)`）；主图含“包络与正交分量（原始波形+包络）”“瞬时相位（展开，两端 4 点空缺）”“瞬时频率（有符号，标 0 Hz 与 50 Hz 线，两端 4 点空缺）”；指标区显示当前帧 `status=ok, valid_ratio=0.96, masked_samples=8, edge_samples=4, median_inst_hz=0.4563, inst_out_of_band=31`，参考帧 `median_inst_hz=0.4049`，数据版本 `1fa2e0f5feaa4457`、算法 `attr-1.2.0`。

说明：深链已按接口同口径 JSON 生成并回解校验；本机 ego lite 未连接，未能做浏览器端自动打开/截图验证（脚本 `open_deeplink.mjs` 已备好）。

## 证据路径（均为接口响应留存）

`F:\dsh-lab\workspace\outputs\seismic-transfer\evidence\attr_row93_complex_20261230\`
- `frame37.json`、`frame38.json`、`frame39.json`、`frame40.json`、`frame41.json`（完整返回：metrics、panels、wave、版本、cache/timing）
- `summary_frames37-41.csv`（上表汇总）
- `open_deeplink.mjs`（深链打开脚本）