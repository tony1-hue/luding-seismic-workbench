# 泸定震相迁移 × 地震属性分析工作台

**仓库地址（公开）**：https://github.com/tony1-hue/luding-seismic-workbench

PhaseNet / EQTransformer 震相迁移训练与验收 + **11 种地震属性交互分析** 的本地研究工作台（Python 标准库 HTTP 服务 + 原生 Canvas 前端，无第三方前端依赖）。

- **版本**：2.3.0（`server.py`）；属性算法 `attr-1.2.0`；合成实验 `synthetic-v3`
- **形态**：只读本地服务 `http://127.0.0.1:8787/`，6 个页签：模型探索 / 训练中心 / 阈值分析 / 环境管理 / 验收报告 / **地震属性**
- **配套 Agent**：`seismic-transfer` 专用 DSH Agent 预设（检查 / 试训 / 验收 / 地震属性检索与深链）

> ⚠️ **数据说明（重要）**：本仓库**不包含**任何原始或派生的台站波形数据、模型权重、训练检查点与逐窗概率（`dev_windows.npz`、`web/data/windows/`、`web/data/imports/` 等已排除）。仓库只含代码、文档、测试、验证日志、**合成实验输入**（`ATTR/store/demo_inputs.npz`，由本项目生成）与界面截图。请在拥有授权的数据环境内运行真实数据部分。

---

## 一、界面一瞥

![11 种方法总览](ATTR/shots/overview_11_methods.png)

| 参考帧锁定 · 叠加 | 差值（零中心双色，相位圆周差） |
|---|---|
| ![](ATTR/shots/attr_02_ref_lock_overlay_1440.png) | ![](ATTR/shots/attr_03_compare_diff_1440.png) |

| 悬停读数 | 通道对比（Z/N/E 同窗同参） |
|---|---|
| ![](ATTR/shots/b2_01_hover_tip_1440.png) | ![](ATTR/shots/b2_03_channel_compare_1440.png) |

| AVO 摆动道集 + 界面取样点 | 衰减：近/远道时间波形 + 理论/波形取谱 |
|---|---|
| ![](ATTR/shots/b2_06_avo_wiggle_1440.png) | ![](ATTR/shots/b2_07_attenuation_waves_1440.png) |

动态演示（复地震道，锁定参考帧播放 + 调参恢复）：`ATTR/shots/demo_playback_param.gif`；深链恢复实测：`ATTR/shots/b2_09_deeplink_q4.png`。

---

## 二、核心能力

### 1. 地震属性页（11 种方法，统一工作区）
- **原始输入**始终显示：Z/N/E 三道概览（选中分量高亮）、P/S 参考线、当前帧/参考帧阴影、SNR 噪声/信号窗（可拖边界）、十字线、框选缩放/滚轮缩放/双击复位/点击跳帧；放大仍按像素桶保峰。
- **11 种方法**：自相关、傅里叶谱+Welch PSD、振幅特征、复地震道、信噪比、相对分辨率、自回归 AR(p)、地层吸收衰减、相干体、AVO、变换（STFT 时频 / 正则反褶积）。每种方法都有：参数面板（滑块+数值联动、范围、说明、恢复默认）、指标表（当前 / 参考 / Δ）、质量提示与解释、多 panel 主图（折线/柱/散点/热图/道集，面板内可点击图例显隐、悬停读数、标记线/频带/色标）。
- **多帧**：统一帧控制器（默认 2 s 窗 / 0.5 s 步 → 117 帧；SNR 4 s 窗 113 帧；AR 3 s 窗 115 帧；STFT 4 s 窗 113 帧；反褶积整窗单帧；相干 21 点窗步 5 → 117 帧），可自定义帧窗/步长；播放（默认 2 fps，1/2/4/8×、循环）、暂停、⏮◀▶⏭、滑块、←/→、空格；慢请求期间跳过 tick 不堆积，过期响应按 token+AbortController 丢弃。
- **对比**：锁定参考帧（独立快照并重算）→ 叠加（灰虚线）/ 差值（零中心双色；相位用圆周差 `atan2(sinΔ,cosΔ)`）/ 并排；**通道对比**（同方法/同窗/同参叠加 N/E 并出多通道指标表）；**参数对比**（`/api/attr/scan` 2–7 个合法值 → 指标曲线 + 表格 + 按序播放）；**帧对比**（等价帧内相对时间，索引对齐；时间帧可固定坐标）。
- **深链**：地址栏 `#attr=<URL 编码 JSON>` 保存 来源/行/通道/方法/参数/帧/参考帧/对比/通道对比/固定坐标；「复制链接」；新页自动切到本页并恢复；同页 hashchange 重放；样本不在当前数据版本时提示回退。
- **导出**：PNG（原波形+主图+参数+帧+版本）、HTML 报告、**全分辨率 CSV**（`POST /api/attr/csv`：头注+`wave_frame` 原始采样逐点+面板全数组+指标）。
- **检索**：中文或条件检索（`/api/attr/search`，如「Z 分量 P 相信噪比低于 5 dB 的漏拾窗」→ 条件回显 + 命中列表，点击打开对应窗）。

### 2. 属性 API（只读，`/api/attr/*`；`X-Workbench-Request: v2` + 回环 + 白名单）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/attr/meta` | 11 种方法定义（参数白名单/范围/默认、帧栅格、真实/合成适用性）、版本、索引统计 |
| GET | `/api/attr/windows` | 650 开发窗清单（row/station/event/kind/P/S） |
| POST | `/api/attr/compute` | `{source, method, row, channel, start, end, params, sub?}` + 可选 `dataId/dataVersion/algorithmVersion`（不匹配→`stale`）；返回 metrics/panels/notes/quality/frames/wave/wave3/cache/timingMs |
| POST | `/api/attr/scan` | 固定输入扫描 1 个参数（2–7 合法值） |
| POST | `/api/attr/search` | `{q?, filters?, limit?}`（中文 q 解析为可解释条件） |
| POST | `/api/attr/csv` | 与 compute 同 payload → 全分辨率 CSV |

### 3. 真实资料适用性（如实标注）
| 可用（8 项） | 真实数据不足（4 项，均写明原因） |
|---|---|
| 自相关、频谱/PSD、振幅、复地震道、SNR、分辨率、AR、STFT 时频 | 衰减（缺同源可比谱对/传播时差/响应校正）、相干（单台 ZNE 无空间几何网格）、AVO（缺保幅叠前角度道集）、反褶积（无已核准子波） |

真实数据不足的方法在**合成实验**（`synthetic-v3`：seed=42、12 Hz Ricker、P=200/S=400、9×9×600 空间网格含已知错位界面 inline 4–5/t≥350/+5 点、7 角度道集、Q=80 理论谱对+近/远道时间波形、已知子波）中完成全流程与数值核对，界面与接口均明确区分来源。

### 4. 震相迁移部分（原 V2 能力，保留）
EQTransformer（ZNE 6000 点）与 PhaseNet（ENZ 3001 点）的 650 开发窗检查、单次短跑试训、权重验收、阈值对比、650 窗波形浏览器、权重导入、正式训练预检/提交（sjg 远端只读/受控）、环境管理、验收报告导出。阈值回归（thresholds.json 现算，容差 50 点）：候选 0.30 → P 396/423、S 343/359、背景 6/182；0.50 → P 396/423、S 343/359、背景 3/182。

---

## 三、快速开始

```powershell
# 依赖：Python 3.12（numpy、scipy；测试截图另需 Pillow）
pip install -r requirements.txt

# 启动（默认 8787，建议在装有授权数据的环境）
python server.py 8787
# 或：powershell -ExecutionPolicy Bypass -File .\start.ps1
# 打开 http://127.0.0.1:8787/  → 页签「地震属性」
```

**合成演示（无需真实数据集）**
```powershell
# 1) 生成合成输入（如缺少 ATTR/store/demo_inputs.npz，可重新生成）
python scripts\attributes\make_demo_inputs.py   # 生成到 ATTR/store/demo_inputs_<hhmmss>.npz，重命名为 demo_inputs.npz
# 2) 启动服务后在「地震属性」页把来源切到「合成实验」，即可跑全部 11 种方法
```
**真实数据（需授权，本仓库不含）**
- `ATTR/store/dev_windows.npz`（650×3×6000，float32，ZNE，100 Hz，60 s；可由 `scripts/attributes/prepare_dev.py` 在数据环境生成或复制）
- `web/data/windows/`、`web/data/samples.json`、`web/data/thresholds.json` 等（由项目数据管线生成）
- 远端训练组件读取 `sjg` 主机别名与远端路径（`server.py` 顶部 `REMOTE`），请按自己环境修改。

**自检命令**
```powershell
python scripts\attributes\verify.py            # 参考实现回归：11 方法 + 非法输入 + scan/search/frame
python ATTR\tests\test_engine.py               # 引擎自检 42 项
python ATTR\tests\acceptance_math.py           # 数值验收 19 项（650 覆盖/回归/合成已知量）
python ATTR\tests\edge_cases.py                # 边界与异常输入 24 项
```
浏览器验证脚本在 `ATTR/tests/*.mjs`（基于 ego-browser 的任务空间，需本机安装）。

---

## 四、仓库结构

```
server.py                  本地 HTTP 服务（静态页 + /api/*；仅 127.0.0.1）
web/                       前端：index.html、style.css、app.js、app_v3.js、app_attr.js（地震属性页）
web/data/                  模型架构/验收/训练记录（数据派生文件已排除）
scripts/                   训练/阈值/导出/远端脚本
scripts/attributes/        属性引擎：attributes.py、verify.py、attr_engine.py、attr_api.py、make_demo_inputs.py
agent/seismic-transfer-preset/   DSH Agent 预设：cordis.patch.yml + skills/seismic-transfer/SKILL.md
docs/                      验收报告、历史 README（HISTORY.md）
ATTR/                      独立属性可视化交付目录
  README.md / ACCEPTANCE.md / PROGRESS.md / version.json
  code/                    属性源码副本
  tests/                   引擎/验收/浏览器/截图/Agent 辅助脚本
  logs/                    验收数据、流程日志、Agent 会话记录（jsonl + final.md）
  shots/                   1440×900 / 1280×720 / 1920×1080 实拍、总览、GIF
  exports/                 示例导出（PNG/CSV/HTML）
  agent/                   Agent 提示词、证据、合成自检 JSON
  store/demo_inputs.npz    合成实验输入（20 KB，synthetic-v3）
```

## 五、验证摘要（详见 `ATTR/ACCEPTANCE.md`）

| 项目 | 结果 |
|---|---|
| 开发集覆盖 | 650 窗 × 3 分量 = **1950** 条记录：1949 ok / **1 数据不足**（row 1523 DFU N 常量零能量） |
| 阈值回归 | 0.30 → 396/423, 343/359, 6/182；0.50 → 396/423, 343/359, 3/182（与 thresholds.json 现算一致） |
| 数值验收 | 42（引擎）+ 19（数值）+ 24（边界）= 全过 |
| 合成已知量 | 10 Hz/幅值 2 正弦：幅值谱≈2、PSD 积分≈2；等 RMS→0 dB、×2→+6.0206 dB；Q_wave 80.2387 / Q_theory 80.0（R²=1）；AVO A=0.2/B=−0.1；相干 1.0 / 0.1891（错位）；反褶积峰 200/400；117 帧 + 尾帧 [400,573) |
| 交互实测 | 悬停/图例/固定坐标/通道对比/SNR 拖动/自定义帧/扫描播放/深链/CSV 共 13 步、控制台 0 错误 |
| 稳健性 | 慢请求乱序（1.4 s 延迟）终态正确；断线保留旧图并可恢复；cold 123 ms / warm 14 ms；20 s@4fps 播放堆稳定 ~11–15 MB |
| Agent | 隔离 profile 5 个真实新会话（检索、合成 11 方法、参数扫描、复地震道多帧+深链、SNR 窗扫描） |

**已知限制**：帧预取未实现；样本对比仅通道维度；自相关单/双边、频谱窗轮廓、复地震道正交分量、相干邻域可调、反褶积有效频带/子波选择、STFT 定位线等为部分实现或未实现；详见 `ATTR/README.md §7.1` 与 `ATTR/ACCEPTANCE.md` 逐节状态表。

## 六、许可与使用

研究/教学用途。数据集与模型权重不在本仓库，使用须遵守原数据环境授权；合成实验输入（`ATTR/store/demo_inputs.npz`）由本项目脚本生成，可自由用于复现本仓库的合成验证。

---

*本 README 由项目方整理；历史交付记录见 `docs/HISTORY.md`，完整验收见 `ATTR/ACCEPTANCE.md`，进度与问题见 `ATTR/PROGRESS.md`。*
