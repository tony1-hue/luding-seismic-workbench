# 泸定震相迁移 · 模型工作台（seismic-transfer）

浅色中文可视化工作台：读 **真实** PhaseNet / EQTransformer 结构与权重（sjg 实机 forward hook 导出），
联动三分量波形、P/S 概率与参考到时，附带本机实测验收与可执行规则验收。

**入口：** 双击 `start.cmd`（或 `powershell -ExecutionPolicy Bypass -File start.ps1`）→ 浏览器打开 `http://127.0.0.1:8787/`
（服务只绑定 127.0.0.1；本次交付时该服务已在 8787 运行）。

---

## 1. 目录

| 路径 | 内容 |
|---|---|
| `start.cmd` / `start.ps1` | 启动入口：检查 Python → 缺失数据时自动同步 → 启动服务 → 打开页面 |
| `sync_from_server.ps1` | 从 sjg 重跑导出（结构/激活/验收）+ 拉取结果 + 生成验收汇总 |
| `server.py` | 本地静态服务（仅标准库，`/api/health` 健康检查） |
| `web/` | 工作台前端（`index.html` / `app.js` / `style.css` / `data/*.json`） |
| `scripts/seismic_export.py` | sjg 端：加载 2 模型 × 2 权重，forward hook 抓取层级、形状、参数、激活，导出 JSON |
| `scripts/seismic_eval.py` | sjg 端：基线/候选同开发集评估、参数差、梯度探针 |
| `scripts/acceptance_guard.py` | 本地：规则守卫 + S1–S7 模拟验收 + 读取 S8 实测，生成 `acceptance.json` |
| `scripts/ego_*.mjs` | 浏览器实拍与交互验收脚本（ego-browser） |
| `agent/seismic-transfer-preset/` | 可移植 DSH bundle：`package.json` + `cordis.patch.yml` + `skills/seismic-transfer/SKILL.md` |
| `work/` | `metrics.json`、`train.log`、`train_acceptance.json`、`env.json`、服务日志 |
| `data/` | 导出数据存档（与 `web/data/` 同源） |
| `screenshots/` | 10 张实拍（1440×900 / 1280×720），缩放自 1.1× 超采样原始图 |
| `exports/` | 导出样例：架构 SVG、波形 PNG、一页验收单 HTML |
| `docs/` | 验收报告、证据索引 |

## 2. 启动与缓存

1. **依赖**：本机 Python 3.12，工作台只用标准库（`http.server`），无 pip 安装。模型相关依赖在 sjg 的既有 conda 环境
   `/public/songyc/envs/eqt`（Python 3.10.22、torch 2.14.1+cu130、seisbench 0.12.6、numpy 1.26.4、scipy 1.15.3，L20 GPU）。
   本次**未安装任何新依赖**。
2. **第一次启动**：`web/data` 缺文件时自动调用 `sync_from_server.ps1`，经 ssh 别名 `sjg` 运行导出（带进度、3 次重试与失败原因）。
3. **第二次启动**：检测到缓存即跳过同步，直接起服务（已实测）。
4. 换端口：`powershell -ExecutionPolicy Bypass -File start.ps1 -Port 8790`；不自动开浏览器加 `-NoBrowser`；
   强制重同步加 `-Sync`。
5. 数据/权重原件留在 sjg 与原桌面目录，未复制原始波形与权重进交付包。

## 3. Agent 注册（seismic-transfer）

- **DSH 实际方式**：agent preset（`@deepseek-ai/dsh-agent-preset`）。
- **可移植 bundle**：`agent/seismic-transfer-preset/`
  - `cordis.patch.yml` 插入 `preset-seismic-transfer`，`config.id = seismic-transfer`，显示名「震相迁移训练」，`order: 20`；
  - `persona` 前缀 = `01_Agent/SKILL.md` 正文；`skill-filesystem` 把 bundle 的 `skills/` 目录加入技能目录（技能名 `seismic-transfer`）；
  - 工具：pwsh/bash、fs、fs-search、jobs、skill、ask-user、todo、web、present。
- **已注册的 profile 位置**：`E:\dsh-lab\home-B\profiles\desktop\cordis.patch.yml`（追加了同一段 `- insert: preset-seismic-transfer`；
  备份 `cordis.patch.yml.bak-seismic-transfer-20261230-0140`）。其他 Agent 与原有配置未改动。
- **校验**：YAML 解析通过；用临时 profile `E:\dsh-lab\home-B\profiles\seismic-verify` 跑
  `dsh --profile seismic-verify --dump-config`，输出包含完整的 `preset-seismic-transfer` 行（见 `work/dumpconfig-preset.txt`）。
- **新会话验证**：在 DSH 新会话的 Agent 选择里选「震相迁移训练」，输入
  `检查泸定 EQTransformer 迁移训练条件，只读`，应返回脚本/数据/设备/缺项且不启动训练。
  ⚠ 本次交付未重启正在承载对话的 DSH 桌面宿主（重启会中断本会话），所以**界面里的新会话加载未由我点选确认**；
  该 preset 行已写入宿主启动时读取的 profile 层。

## 4. 数据、权重与缓存

| 项 | 位置 / 值 |
|---|---|
| 数据 | `/public/songyc/projects/seismology/eqt_work/tl_luding/datasets/official_clean_days.npz`，shape 5998×3×6000，ZNE，100 Hz，训练 5348 / 开发 650，**事件组重叠 0**，sha256 见 `web/data/manifest.json` |
| EQT 原版 | seisbench 缓存 `~/.seisbench/models/v3/eqtransformer/original.pt.v3`（sha256 前缀 c363c59dfb45） |
| EQT 候选 | 本次短训 `transfer_bench_20261230/run1/final.pt`（sha256 前缀 825f8b781fde，1,588,111 B） |
| PN 原版 | `~/.seisbench/models/v3/phasenet/original.pt.v2`（sha256 前缀 184dd85b896e） |
| PN 候选 | 历史权重 `phasenet_luding_v1.pt`（来自原项目 `EQT_PhaseNet_迁移训练_20261028/models/`，本轮未训练；sha256 前缀 4813449051e8） |
| 模型缓存 | 均在 sjg；本次无新下载（原版权重走已有 seisbench 缓存） |

两模型实测：PhaseNet 38 个叶子模块、268,443 参数、输入 3×3001 ENZ；EQTransformer 108 个叶子模块、376,935 参数、输入 3×6000 ZNE；
参数总量、输入/输出形状和跳连/残差关系全部来自真实 forward（非手绘）。切换权重时结构拓扑复用、激活与逐层参数差重算。

## 5. 本次实机短训（EQTransformer）

- 命令：`python -u offfix_train.py --data official_clean_days.npz --out run1 --epochs 1 --batch 8 --lr 5e-5 --seed 42 --pos-w 12 --det-w 0.5 --label gaussian --threads 3`
- 运行目录（新）：`transfer_bench_20261230/run1`；669 步；181.4 s；原权重未覆盖。
- offix 脚本自带口径（argmax ≤20 点）：基线 loss 0.477883，P 341/423 (80.61%)，S 256/359 (71.31%)
  → 轮 1 loss 0.075233，P 345/423 (81.56%)，S 270/359 (75.21%)；训练损失 0.135066。
- 独立复核（eval 模式、阈值 0.30、容差 50 点 = 0.5 s，`seismic_eval.py`）：

| 指标 | 基线 original | 候选 candidate | 变化 |
|---|---:|---:|---:|
| P 命中率 | 77.78% (329/423) | 93.62% (396/423) | +15.84 pp |
| S 命中率 | 68.25% (245/359) | 95.54% (343/359) | +27.29 pp |
| P 平均绝对误差（命中） | 7.91 点 / 0.079 s | 8.44 点 / 0.084 s | +0.53 点 |
| S 平均绝对误差（命中） | 11.78 点 / 0.118 s | 12.75 点 / 0.127 s | +0.97 点 |
| 背景窗超阈比例 | 0.00% (0/182) | 3.30% (6/182) | +3.30 pp |
| 开发损失（offix 公式复算） | 0.464840 | 0.073007 | −0.391833 |

- 参数更新：198/198 个可训练参数张量、376,935/376,935 个元素变化，非 BN 最大 |Δ| = 0.029961；
  BN 统计量（51 个张量变化）单列，不计入参数判据。
- 梯度探针（同 loss 公式、seed 42、batch 8）：loss 0.38552，梯度总范数 18.5592，11 组梯度全部有限；
  一步 AdamW 后 198 个张量更新、最大 |Δ| = 5.245e−5。
- **判定（按 SKILL.md）**：训练链路通过；损失降、P/S 命中升，但背景窗超阈比例上升 3.30 pp
  → **保留基线，候选不替换**；且无独立盲测，候选只作候选。阈值 0.1/0.2 时候选背景窗超阈为 100%（均值峰值 0.2457 vs 原版 0.0002），
  说明候选概率整体偏高，这也是开发集不能判为「全面不劣」的原因。

## 6. 验收状态

- 逻辑验收 S1–S7（隔离模拟记录）：**全部通过**（只读检查、ENZ/3001 拦截、跨组事件拦截、学习率下溢仅 BN 变化判失败、
  S 命中 71.3%→40.7% 判保留基线并报告 −30.6 pp、改善但缺盲测只标候选、缺背景指标/基线判待核实）。
- 实机验收 S8：**通过**（权重可重载、参数差/逐轮日志/同集对照/波形图齐全）。
- 选型：`保留基线`（见上）。
- 角色加载：preset 已写入 profile 并通过组合校验；运行中的桌面宿主未重启，界面点选待确认。

逐项表与证据路径见 `docs/验收报告.md` 与 `web/data/acceptance.json`。

## 7. 工作台操作

- 顶栏：模型切换（PhaseNet / EQTransformer）、权重选择（原版 / 候选）、状态、导出架构图/波形图/一页验收单。
- 左栏：模型卡（输入窗口、通道、参数量、叶子层数）、权重卡（参数量、说明、sha256）、样本卡（开发集 4 个窗：双相/仅 P/仅 S/背景）。
- 中央：真实架构，按模块折叠；点「点击展开」看子层（类型、形状、参数、48 点激活 sparkline）；搜索回车定位并高亮；
  `+ / − / 适应` 或滚轮缩放、拖拽平移；选中模块/叶子在右栏查看形状、激活统计、激活曲线、权重差与 BN 差。
- 下方：三分量波形（模型口径：PN=ENZ/3001，EQT=ZNE/6000，per-channel z-score 同评估口径）、P/S 概率曲线、参考到时虚线、阈值滑杆、
  峰值标注，可叠加另一权重（虚线）对比。切换样本/权重/模型即联动刷新。
- 页签：训练记录（本次实测 + 历史权重说明）、验收报告（4 级结论 + 8 项表 + 一页结论 + 证据）。
- 状态处理：首次加载进度条、缺数据错误框（带重试）、导出完成 toast；空数据/加载失败有占位提示。

## 8. 截图（`screenshots/`）

| 文件 | 内容 |
|---|---|
| `01_arch_1440x900.png` | 首屏：EQTransformer 架构总览（候选权重）+ 三分量波形 + P/S 概率 |
| `02_layer_selected_1440x900.png` | 展开 Encoder 并选中 `encoder.convs.2`，右栏参数/激活曲线 |
| `03_sample_switch_1440x900.png` | 切换样本（仅 P 窗）后的波形与激活联动 |
| `04_phasenet_1440x900.png` | PhaseNet 架构（含 4 条跳连） |
| `05_phasenet_layer_1440x900.png` | PhaseNet 展开 Down2 并选中 BN 叶子 |
| `06_train_1440x900.png` | 训练记录页签（实测短训 + 对照表） |
| `07_accept_1440x900.png` | 验收报告页签（4 级 + 8 项表） |
| `08_arch_1280x720.png` | 1280×720 首屏 |
| `09_train_1280x720.png` | 1280×720 训练记录 |
| `10_accept_1280x720.png` | 1280×720 验收报告 |

## 9. 已知缺项 / 边界

1. PhaseNet 候选是**历史权重**，本轮未启动 PN 训练，无本次训练曲线；其参数差来自导出时的 state_dict 对比。
2. 无独立盲测：候选只标候选，不能据此下「可替换」结论；开发集结论只代表该开发集。
3. DSH 桌面宿主未重启，`seismic-transfer` 预设未在运行中的界面里点选验证；注册文件与组合校验已就绪。
4. 旧可视化包（`03_可视化`）只作参考：缺共享渲染器 `pnfilm.py` 与 17 个观测点的原始激活，且混有旧时间索引；
   本工作台未复用其成片/旧页，激活与结构全部按实际模型重新生成。
5. 工作台数据是 sjg 导出的快照（`generatedAt` 见 manifest）；没有实时训练监控（本轮限定单次短训，未做连续调度）。
6. 背景窗指标对阈值敏感，已在训练页列出 0.1/0.2/0.3/0.5 四档（`train_acceptance.json`）。

---

## V2 升级（2026-12-30）

- 入口不变：http://127.0.0.1:8787/ ；/api/health version=2.0.0；新页面含「模型探索 / 训练中心 / 阈值分析 / 环境管理 / 验收报告」五个页签。
- 训练中心：配置 → 只读预检 → 提交（本机隔离微型联调已实测：正常/取消/故障/刷新恢复）；正式 sjg 科研训练未在本轮启用（mode=real 返回预检与命令草案，需人工显式提交）。
- 阈值分析：web/data/thresholds.json 逐窗峰值 650 窗 × 2 权重，任意阈值/容差现算；0.30 与 0.50 的 P/S/背景计数与历史证据一致（详见 V2/ACCEPTANCE.md）。
- 环境管理：本机 / sjg 环境卡与作业；依赖安装测试（隔离 venv）与官方权重获取（隔离缓存，网络超时回退 sjg 缓存）已实测。
- 专用 Agent：gent/seismic-transfer-preset/ 与 profile 中的 persona 已更新为 V2 接口与阈值口径；宿主未重启，新会话真实加载待确认。
- 升级记录与回滚：V2/README.md、V2/ACCEPTANCE.md、V2/PROGRESS.md、V2/version.json；旧版备份 V2/backup_v1/。

---

## V2_续作 升级（2026-12-30，version 2.1.0）

- 正式训练入口已接通 sjg：preflight（真实只读检查）+ submit（confirm + 预检摘要 + 幂等键）+ 远端 
emote_train.py（EQT offix 语义 / PhaseNet SeisBench PyTorch）+ 监控/取消/日志/权重；实机验收（≤2 步）两模型均通过，正式整轮由本人界面确认提交。
- 导入权重：界面「导入权重…」→ 识别 → sjg strict load + 前向 → 自动生成架构图/特征/参数差 → 切换模型（已导入 4 份：EQT/PN 候选 + 两份验收新权重）。
- 650 开发窗：web/data/windows/<model>/ 按需读取，左栏样本浏览器（搜索/类别/台站/排序/←→ 切换/缓存预取），阈值案例点击跳转；逐窗校验通过。
- Agent：隔离 profile 真实新会话（三请求）已跑通；桌面 preset 文本同步（新会话待宿主重载）。
- 记录：V2_续作/（ACCEPTANCE/PROGRESS/README/version/logs/shots/tests/backup_v2）。

---

## V2.2 地震属性（2026-12-30，version 2.2.0）

- 新增页签「地震属性」（第 6 个）：11 种方法（自相关/频谱/振幅/复地震道/SNR/分辨率/AR/衰减/相干/AVO/STFT+反褶积）共用一套页面，原始波形（ZNE+当前通道）、分析图（多 panel、热图/散点/道集/直方图）、右栏参数与指标、帧控制条；参考帧锁定（叠加/差值/并排）、播放（默认 2 fps、1/2/4/8×、循环）、↔逐帧、框选/滚轮缩放/双击复位、十字线、参数扫描（曲线+表格点击采用）、中文检索；1280×720 自动抽屉；PNG/CSV/HTML 导出；数据/算法版本随图显示。
- 只读 API：`GET /api/attr/meta|windows`，`POST /api/attr/compute|scan|search`（回环 + `X-Workbench-Request: v2` + 白名单）；真实开发集 650 窗索引 650 行；1949/1950 分量记录 ok（row1523 DFU N 数据不足）。
- 合成实验 `synthetic-v2`：seed=42、12 Hz Ricker、P=200/S=400、9×9×600 网格（错位界面 inline 4–5，t≥350，+5 点）、7 角度道集、Q=80 谱对、已知子波；真实数据：衰减/相干/AVO/反褶积按设计返回 `insufficient`（原因写明）；其余 8 项可用。
- 阈值/权重/标签/训练记录只读未改；阈值回归 0.30 → P396/423 S343/359 bg6/182、0.50 → 396/423 343/359 3/182（现算一致）。
- 交付目录：`ATTR/`（README/ACCEPTANCE/PROGRESS/version.json/code/store/tests/logs/shots/exports/agent/backup_before）；版本 2.2.0（`/api/version` 读 ATTR/version.json，附 V2 子对象）；V2 与 V2_续作未改。
- Agent：SKILL.md 与三处 persona（预设包/桌面 preset 块/隔离测试 profile）加入地震属性能力；隔离 profile 3 个属性会话已跑通（见 ATTR/ACCEPTANCE.md §F）。

---

## V2.3 属性可视化补强（2026-12-30，version 2.3.0）

- 「地震属性」页交互补强：深链 `#attr=` 自动打开与状态恢复（样本/方法/参数/帧/参考帧/对比/通道对比/固定坐标）、复制链接、主图悬停读数、图例显隐、固定坐标、通道对比（同窗同参数 N/E）、SNR 波形色带拖动（自动转手选并重算）、自定义帧宽/步长、参数扫描按序播放。
- 算法 attr-1.2.0：SNR 功率比；衰减合成近/远道时间波形（`synthetic-v3`）与 `src=wave|theory` 双谱源（Q_wave 80.2387 vs Q_theory 80.0）；AVO 摆动道集 + 角度范围 `ang_lo/ang_hi` + 界面/取样点/剔除道标注；`/api/attr/csv` 全分辨率 CSV；compute 可带 `dataId/dataVersion/algorithmVersion`（不匹配返回 stale）。
- 验证：`edge_cases.py` 24/24；`acceptance_math.py` 19/19；`test_engine.py` 42/42；`smoke_b2.mjs` 13 步；乱序/断线/长播放/耗时见 `ATTR/logs/perf_attr.log`；Agent Q4/Q5 新会话含深链并实测打开。
- 版本 2.3.0（`/api/version` 读 ATTR/version.json）；其余交付记录见 ATTR/README.md §2.1、ACCEPTANCE.md V2.3 节（逐节状态表）、PROGRESS.md 第二轮。
