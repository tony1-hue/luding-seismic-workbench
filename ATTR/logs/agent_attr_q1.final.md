## 结论（仅引用 `/api/attr/search` 返回数据）

**总命中数：5 条 / 索引 650 窗（缺少通道的窗口 0 条）**。条件：`channel=Z`、`phase=P`、`max_db=5`、`verdict=miss`、`weight=candidate`、`thr=0.30`、`tol=50`。返回的 `notes` 说明：max_db=5（来自“低于 5 dB”）、漏拾对应 verdict=miss、通道为 Z、phase=P。5 条全部为 `kind=event`，P 到时参考均为 2000 点（20.00 s）。

| # | row | 台站 | 事件 | 类别 | Z/P SNR (dB) | 主频 (Hz) | 分辨率 (s) | 候选@0.30/50 判定 | P 峰值/位置 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | **2434** | JLO | SC.202209072038.0001 | event | −3.391 | 0.2 | 1.14375 | 漏拾（hit:false） | 0.1692 @ 5（参考 2000） |
| 2 | 3466 | SMI | SC.202209082147.0001 | event | −1.526 | 3.2833 | 0.04903 | 漏拾（hit:false） | 0.8781 @ 4152（参考 2000） |
| 3 | 105 | GZA | SC.202209060046.0001 | event | −0.719 | 0.2167 | 1.09393 | 漏拾（hit:false） | 0.1710 @ 5（参考 2000） |
| 4 | 174 | JLO | SC.202209060138.0001 | event | 0.571 | 0.2 | 0.03925 | 漏拾（hit:false） | 0.6185 @ 3920（参考 2000） |
| 5 | 916 | SMI | SC.202209061410.0001 | event | 3.944 | 0.2333 | 0.05879 | 漏拾（hit:false） | 0.7901 @ 1222（参考 2000） |

（附：row 3466 与 row 174 的 S 标签为 −1，接口原样返回；本查询只针对 P 相。）

**代表窗复算（只读 `/api/attr/compute`，SNR 方法）**：row 2434、Z 分量、帧 [1700,2100)、`phase=P, sig_s=1, noise_s=1, gap_s=0.2, mode=auto` → `status:"ok"`、`snr_db = -3.3913`（信号窗 [2000,2100)、噪声窗 [1880,1980)、`contaminated:false`），与检索索引中的 −3.391 dB 一致。

## 实际发送的接口与条件

- 请求：`POST http://127.0.0.1:8787/api/attr/search`，头 `X-Workbench-Request: v2`，body：
```json
{"q":"Z 分量 P 相信噪比低于 5 dB 的漏拾窗",
 "filters":{"channel":"Z","phase":"P","max_db":5,"verdict":"miss","weight":"candidate","thr":0.30,"tol":50},
 "limit":10}
```
- 请求：`POST http://127.0.0.1:8787/api/attr/compute`（同一写保护头），body：
```json
{"source":"real","method":"snr","row":2434,"channel":"Z","start":1700,"end":2100,
 "params":{"phase":"P","sig_s":1.0,"noise_s":1.0,"gap_s":0.2,"mode":"auto"}}
```
- 版本/口径：`algorithmVersion = attr-1.1.0`；`dataVersion.devSha = 1fa2e0f5feaa4457`（源数据 sha256 `1a140b78…`，650 窗）；`thresholdsVersion = 2026-12-30T03:00:01+08:00`；索引 `builtAt 2026-12-30 16:22:39`。
- 本次未启动训练、未改阈值/权重/标签；除 `/api/attr/search`、`/api/attr/compute` 外仅调用了只读 `/api/health`、`/api/attr/meta`。

## 工作台属性页定位第一个窗（row 2434）的操作步骤

1. 打开 `http://127.0.0.1:8787/`，点顶部页签 **「地震属性」**（`data-tab="attr"`）。
2. 左上「检索与样本」确认来源为 **真实数据**。
3. 在「样本检索」输入框（`#attrQ`，占位提示即“如：Z 分量 P 相信噪比低于 5 dB 的漏拾窗”）输入中文请求，或直接设置条件下拉框：**通道 Z、相位 P、类别留空、判定 漏拾**，「最大SNR dB」填 **5**，点 **检索**。
   - 说明：页面的检索控件只显式传 `channel/phase/kind/verdict/max_db`（加 `q`，`limit=30`），权重/阈值/容差由服务端按默认 candidate / 0.30 / 50 应用（接口返回可核对 `conditions`）。因此页面检索应得同样的 5 条。
4. 结果区显示“命中 5 / 索引 650”，列表首项为 **`2434 JLO`（事件）**；**点击该条**即调用打开该窗（默认落在包含 P 到时的帧）。
5. 若要核对 SNR：在「11 种方法」中点击 **信噪比分析（SNR）**，参考相位选 P，默认 `sig_s=1 / noise_s=1 / gap_s=0.2` 时自动选到帧 **[1700,2100)**，主图指标 `snr_db` 应为 **−3.3913**；也可用右上 PNG/CSV/HTML 导出该窗（含参数、帧、数据/算法版本）。
6. 也可跳过检索，直接在页面样本导航/输入 row 定位 2434；但检索列表点击更直接。

## 证据路径

- 检索原始返回：`F:\dsh-lab\workspace\outputs\seismic-transfer\V2\exports\attr_search_Z_P_snr_lt5_miss_candidate030.json`
- row 2434 SNR 复算返回：`F:\dsh-lab\workspace\outputs\seismic-transfer\V2\exports\attr_compute_snr_row2434_Z_P_f1700_2100.json`
- 元数据/版本来源：`GET /api/attr/meta` 与 `GET /api/health` 返回（`algorithmVersion=attr-1.1.0`，`devSha=1fa2e0f5feaa4457`）。