# 地震属性分析交付目录（ATTR）

工作台 **v2.3.0** · 属性算法 **attr-1.2.0** · 合成实验 **synthetic-v3** · 服务 `http://127.0.0.1:8787/`（只绑定回环）。

本目录是「11 种地震属性方法 → 工作台页面 + 只读 API + Agent 能力」的独立交付物：包含代码副本、数据/索引、测试与日志、验收记录、截图与动态演示、导出样例、版本与回滚材料。

---

## 1. 启动与入口

```powershell
# 工作台（默认 8787）
powershell -ExecutionPolicy Bypass -File "F:\dsh-lab\workspace\outputs\seismic-transfer\start.ps1"
# 或直接
& "C:\Users\八方丘岳\AppData\Local\Programs\Python\Python312\python.exe" `
  "F:\dsh-lab\workspace\outputs\seismic-transfer\server.py" 8787
```

- 页面：`http://127.0.0.1:8787/` → 顶部页签 **「地震属性」**（第 6 个）。
- 健康：`GET /api/health`（`version=2.3.0`）、`GET /api/version`（读本目录 `version.json`，`2.3.0`，附 V2 版本子对象）。
- 测试端口（交付过程用）：8791（开发验证实例，可在 8787 已被占用时并跑）。

## 2. 「地震属性」页能做什么

| 区域 | 内容 |
|---|---|
| 左栏（可拖宽） | 真实/合成来源切换、数据集版本、上一窗/下一窗、**中文或条件检索**（通道/相位/类别/判定/最大 SNR）、11 种方法列表（真实可用/真实缺条件/合成徽标）、transform 子页（STFT / 反褶积） |
| 顶部信息条 | 方法、行号/台站/类别/P·S 到时、通道、fs、记录规格、单位、来源徽标（真实数据 / 合成实验独立标注）、数据版本/算法版本 |
| 原始波形画布 | Z/N/E 三道概览（选中通道高亮，±峰值标注）、P/S 参考线、当前帧（蓝）与参考帧（灰虚线）阴影、SNR 信号/噪声窗高亮、十字线读数（采样/时间/相对到时/幅值）、**拖动框选缩放、滚轮缩放、双击复位、点击跳帧**；图上降采样为 min/max 保峰桶 |
| 主分析图 | 依据方法渲染 1–4 个 panel：折线/柱/散点/热图/道集；面板内图例；标记线（半高、旁瓣、主频、分界、切片…）；频带阴影；热图色标；**点热图**（STFT 选时窗、相干选空间中心）；参考帧 **叠加（灰虚线）/ 差值（零中心双色填充）/ 并排**；相位差用圆周差 |
| 时间轴/播放 | ⏮ ◀ ▶/⏸ ▶ ⏭、循环、倍速 1/2/4/8 fps（默认 2 fps）、帧号/总数/时间/采样区间/P·S、滑块；←/→ 逐帧、空格播放/暂停、Esc 退出专注；慢请求期间不堆积，过期响应按 token 丢弃 |
| 右侧参数栏 | 参数控件（滑块+数值同步、bool、枚举）、恢复默认、**参数扫描**（2–7 个合法值 → 指标曲线 + 表格，点曲线/表格采用该值）、当前指标表（当前/参考/变化 Δ）、质量提示/说明、状态/缓存/耗时 |
| 导出 | PNG（原波形+主图+参数/帧/版本）、CSV（面板数据+参考列+指标）、HTML 一页报告（图+参数+帧+指标+说明+版本） |
| 其它 | 1280×720 时右栏自动改为**参数抽屉**（"参数"按钮）；左右分隔条可拖；「专注」隐藏次要控件；窗口 < 1320 宽生效 |


## 2.1 V2.3 补强（2026-12-30 第二轮）

| 能力 | 说明 | 入口 |
|---|---|---|
| 深链状态恢复 | `#attr=<URL 编码 JSON>` 记录来源/行/通道/方法/参数/帧/参考帧/对比方式/通道对比/固定坐标；打开自动切到「地震属性」并恢复（含参考帧重算）；同页 `hashchange` 也会重新应用 | 工具栏「复制链接」或手工拼 URL |
| 主图悬停读数 | 折线面板十字线 + 数值浮窗（x + 各系列/参考/差值/对比通道值）；离开隐藏 | 鼠标悬停主图 |
| 图例显隐 | 点击面板内图例条目隐藏/恢复该系列 | 主图面板右上图例 |
| 固定坐标 | 按 方法+参数+通道+样本 记住各面板首帧纵轴（播放/切帧不跳）；「坐标复位」重采 | 帧条「固定坐标」「坐标复位」 |
| 通道对比 | 叠加同方法/同窗/同帧/同参数的 N/E 通道曲线，参数栏多通道指标表（绝对时间对齐） | 工具栏「对比通道」Z/N/E |
| SNR 拖动色带 | 波形上噪声/信号窗可拖左右边界；拖动即转 `mode=manual` 预览，松开重算；返回 `power_ratio` | 波形拖动（仅 SNR） |
| 自定义帧宽/步长 | 帧条输入帧窗/步长（秒）→ 前端重新切帧（算法按帧重算）；「默认帧」恢复 | 帧条「帧窗/步」输入 + 应用 |
| 扫描按序播放 | 参数扫描后「按序播放」逐配置真实计算（非插值动画），可停止 | 参数扫描结果区 |
| AVO 摆动道集 | gather 面板摆动曲线（统一尺度/保极性），界面线与每道取样点、剔除道灰显；`ang_lo/ang_hi` 角度范围 | 合成 AVO |
| 衰减近/远道波形 | 合成新增 `near_wave/far_wave`（中心 200/250，Δt=0.5 s，Q=80 零相位衰减）；`src:"wave"`（默认，波形取谱）/`"theory"`（解析谱对）；同时返回 `q_wave/q_theory/q_wave_minus_theory` | 合成衰减 |
| 全分辨率 CSV | `POST /api/attr/csv` 服务端生成：头注+`wave_frame`（原始波形逐采样完整精度）+面板全数组+指标；页面「CSV」优先调用 | 导出 CSV |
| 版本校验字段 | compute 可带 `dataId/dataVersion/algorithmVersion`；不匹配返回 `status:"stale"`（深链样本不在当前版本时前端提示并回退） | API |
| 深链自动打开 | 地址含 `#attr=` 自动切页并恢复 | URL |

API 新增：`POST /api/attr/csv`（与 compute 同 payload，返回 `{ok,filename,csv,lines,bytes,status,dataVersion,algorithmVersion}`）。
合成 `synthetic-v3`（`ATTR/store/demo_inputs.npz`，demoSha 前 16 位 `6442ceea5d0a5a75`）；旧版 `backup_demo_inputs_v1/v2.npz` 保留。
页面字体：画布刻度/说明 12px、标题/图例 12.5–13px；左/右栏正文 12–13px（目标 14px 仅主体段落达标为「约」）。

## 3. 只读 API（`/api/attr/*`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/attr/meta` | 11 种方法定义（参数白名单/范围/默认、帧栅格、真实/合成适用性）、算法/数据版本、索引统计 |
| GET | `/api/attr/windows` | 650 窗清单（row、station、event、kind、P、S） |
| POST | `/api/attr/compute` | `{source, method, row, channel, start, end, params, sub?}` → `status/metrics/panels/notes/quality/frames/wave/wave3/cache/timingMs` |
| POST | `/api/attr/scan` | 固定输入扫描 1 个参数（2–7 个合法值）→ 每个值的 `status+metrics` |
| POST | `/api/attr/search` | `{q?, filters?, limit?}`；中文 `q` 会解析成可解释条件（返回 `conditions/notes`） |
| POST | `/api/attr/csv` | 与 compute 同 payload；返回全分辨率 CSV 文本（原始波形逐采样 + 面板数组 + 指标 + 头注） |

- 写保护：POST 需 `X-Workbench-Request: v2`，仅回环源。字段/参数/筛选条件全部白名单校验，越界与未知字段返回 `invalid`；**不接受任何路径或命令参数**。
- 结果缓存：键 = 数据版本 + 算法版本 + 行/通道/窗口 + 参数；`cache: hit/miss`；失败结果不缓存。缓存目录 `ATTR/cache/`（上限 600 条，原子写入）。

## 4. 数据与版本

- 真实数据：`official_clean_days.npz` 的**开发集 650 窗**（源 sha256 `1a140b782494…`，原始 5998 窗留在 sjg，未下载）。
  - 本地镜像 `ATTR/store/dev_windows.npz`（21,210,174 B，float32，650×3×6000，ZNE，100 Hz，60 s；sha 前 16 位 `1fa2e0f5feaa4457` 作为 `devSha`）。
- 合成实验：`ATTR/store/demo_inputs.npz`（`synthetic-v2`，seed=42，12 Hz Ricker，P=200/S=400，9×9×600 空间网格（**已知错位界面 inline 4–5，t≥350，+5 点**）、7 角度道集、Q=80 谱对、已知子波；sha 前 16 位 `ec1b2c891d17cfb2`）。
  - v1 网格（3 行整体错位）保留在 `ATTR/store/backup_demo_inputs_v1.npz`（3×3 邻域察觉不到整体平移，已废弃）。
- 索引：`ATTR/store/index.jsonl`（650 行）+ `index_meta.json`；按 `attributes.py trace()` 默认参数计算每通道 rms/peak/dominant_hz/resolution_s/snr{P,S}/ar_residual_rms；kind：事件 468 / 背景 182。
- 版本：`ATTR/version.json`（v2.2.0，含 18 个文件指纹、算法/合成/数据版本、回滚说明）；`GET /api/version` 已切换为优先读本文件（`/api/health` 的 `versionFile` 仍指 V2/version.json 作为历史对照）。
- 阈值口径**未改**：阈值/权重/标签/训练记录只读；回归见 ACCEPTANCE。

## 5. 目录

```
ATTR/
  README.md ACCEPTANCE.md PROGRESS.md version.json
  code/            属性代码副本（与 scripts/attributes/<同名>.py 同步；web/app_attr.js 副本）
  store/           dev_windows.npz、demo_inputs.npz、index.jsonl、index_meta.json、demo 备份
  cache/           计算结果缓存（可删，自动重建）
  cache_selftest/  数值自检专用缓存（隔离，可删）
  state/           空目录（保留位）
  tests/           自检、验收、界面/截图/GIF/Agent 辅助脚本
  logs/            数值验收（acceptance_math/edge_cases/acceptance_table/perf_attr/smoke_b2/collect_table）、Agent 会话日志（*.jsonl/*.final.md）、部署记录
  shots/           1440×900 / 1280×720 / 1920×1080 截图、11 方法总览、GIF、raw 与 gif 源帧
  exports/         PNG/CSV/HTML 导出样例
  agent/           Agent 提示词、证据文件、Agent 生成的合成自检 JSON 与摘要
  backup_before/   本次改动前的 SKILL.md 与 3 处 persona/配置备份
```

规范源码位置（副本仅便于交付审阅）：`scripts/attributes/{attributes,verify,attr_engine,attr_api,make_demo_inputs,prepare_dev}.py`、`web/app_attr.js`。

## 6. 复现命令

```powershell
$py = "C:\Users\八方丘岳\AppData\Local\Programs\Python\Python312\python.exe"
$w  = "F:\dsh-lab\workspace\outputs\seismic-transfer"
& $py -X utf8 "$w\scripts\attributes\verify.py"                  # 参考 verify：PASS 11 方法+非法输入+scan/search/frame
& $py -X utf8 "$w\ATTR\tests\test_engine.py"                     # 引擎自检 42 项
& $py -X utf8 "$w\ATTR\tests\acceptance_math.py"                 # 数值验收 17 项（650 覆盖/回归/合成已知量）
& $py -X utf8 "$w\ATTR\tests\collect_table.py"                   # 重新生成验收表数字
& $py -X utf8 "$w\ATTR\tests\edge_cases.py"                     # 边界/异常输入 24 项
# 浏览器（8787 生产；任务空间 seismic-attr2，自动建/复用）：
#   smoke_b2.mjs（悬停/图例/固定坐标/通道对比/SNR 拖动/自定义帧/扫描播放/合成 AVO+衰减/深链/CSV）
#   perf_attr.mjs（慢请求乱序/断线恢复/冷热耗时/长播放/其它页签）
#   shots_final.mjs / flow_refshots.mjs / flow_gif.mjs / make_media.py（截图与 GIF）
& $py -X utf8 "$w\ATTR\tests\build_version_attr.py"              # 重算 version.json 指纹
# 浏览器（ego-browser，任务空间 seismic-attr，需 8791 实例）：
ego-browser nodejs -e "await import('file:///$($w -replace '\\','/')/ATTR/tests/flow_attr2b.mjs')"
ego-browser nodejs -e "await import('file:///$($w -replace '\\','/')/ATTR/tests/flow_attr5.mjs')"    # 含一次 HTML 导出
ego-browser nodejs -e "await import('file:///$($w -replace '\\','/')/ATTR/tests/shots_final.mjs')"   # 11 方法/对比/三尺寸截图
ego-browser nodejs -e "await import('file:///$($w -replace '\\','/')/ATTR/tests/flow_gif.mjs')"      # GIF 源帧
& $py -X utf8 "$w\ATTR\tests\make_media.py"                      # 缩放截图 + 总览 + GIF
# Agent（隔离 profile；不碰 desktop、不重启宿主）：
& $py -X utf8 "$w\V2_续作\tests\run_agent_session.py" "$w\ATTR\agent\q1_attr_retrieval.txt" "$w\ATTR\logs\agent_attr_q1.jsonl" --json
& $py -X utf8 "$w\ATTR\tests\parse_agent.py" "$w\ATTR\logs\agent_attr_q1.jsonl" "$w\ATTR\logs\agent_attr_q1.final.md"
```

依赖：本机 Python 3.12（numpy 2.2.3、scipy 1.15.2、Pillow）；前端无外部库（原生 Canvas）；浏览器验收用 ego-browser。

## 7. 已知限制 / 剩余问题

1. **真实数据缺条件的方法**：衰减（8）、相干（9）、AVO（10）、反褶积（11b）在真实单台记录上按设计返回 `insufficient` 并写明原因；合成验证通过，真实资料需补对应输入（谱对/空间网格/角度道集/核准子波）。
2. 真实合成网格只覆盖小规模（9×9×600、7 角度）用于已知量核对，不代表生产级体数据性能。
3. 图上曲线/波形为显示降采样（波形 min/max 600 桶；折线 ≤700 点均值桶），指标与 CSV 的指标行为全分辨率；CSV 的曲线列即图上降采样点。
4. 振幅/瞬时频率等绝对量依赖数据集归一化（未标定物理单位）；SNR 为经验窗口估计（S 相噪声窗可能含 P 尾波，界面会给出污染提示）。
5. AVO/衰减/相干/反褶积的合成结论**不能**当真实资料结论；界面与接口均标注来源。
6. 浏览器**多文件导出**时 Chromium 会弹“允许下载多个文件”确认（用户点一次允许即可）；单次导出无此提示。
7. AR 在用真实窄帧且阶数偏高时会给出秩不足/不稳定提示（不裁剪数值）；`il/xl` 是原始 9×9 网格行/列（2–8），不是 7×7 输出下标。
8. Agent 会话中的文件路径在整理后可能移动：Agent 生成物已归入 `ATTR/agent/`（见 PROGRESS 的迁移记录）。
9. 宿主桌面 preset 文本已同步（新会话生效需宿主自行重载），本次未重启 DSH 宿主。

## 7.1 V2.3 后仍未实现/部分实现的 01 细化项（如实记录）

- 帧预取：未实现前后预取（播放按请求推进；有缓存时命中很快，冷帧 80–130 ms）。`待实现`。
- 参数面板：没有为每个参数单列「参考值」（参考帧指标表给参考+Δ）；参数未显式分「仅显示/改算法结果」两个分区（靠说明文字）。
- 自相关：未做「单边/双边显示」切换与「点击延迟 τ 在原图显示相隔 τ 的两片段」；归一化方式固定为能量归一化（R(0)=1）；去均值仅开关。
- 频谱：未画加窗后半透明轮廓；未做「频带能量随时间」曲线（频带能量为当前帧指标）。
- 振幅：直方图点击定位样本未做；三分量对比有（通道对比），跨样本/跨权重对比未做。
- 复地震道：画布只画包络+原波形（正交分量未绘制）；掩码为空白断线（非斜纹）。
- SNR：保护间隔重叠/越界检测有（越界→insufficient），未显式判「两窗重叠」（gap≥0 且长度>0 时天然不重叠）；污染判定仅对 S 相噪声窗含 P 到时。
- 分辨率：频带预处理与帧窗口可调，但「不同频带主瓣对比曲线」与「合成双反射示例」未做。
- AR：阶数/拟合占比/去均值可调；验证段起点由 `fit_frac` 决定，未提供独立的验证段参数。
- 相干：3×3 邻域固定（已在说明写明）；九道面板在第三行（非顶部）；邻域尺寸不可调。
- AVO：单帧（角度道集没有时间多帧语义）；单角度剔除（`exclude`）与角度范围；剔除道/取样点/界面线已显示。
- STFT：点击热图只更新 `t_sel` 与频谱（原波形无定位线）；仅用 10 Hz 正弦验证谱峰/PSD，未做扫频轨迹测试。
- 反褶积：`reg` 可调；有效频带与子波选择未开放（子波固定为合成 12 Hz Ricker）。
- 样本对比 C：仅做了「同一窗/帧/参数下的通道对比」；跨样本、跨权重、按相对/参考到时对齐未实现。
- 时间帧对比：叠加/差值以「同索引对齐」（等同帧内相对时间）；未在图上同时显示两帧绝对采样点（悬浮显示当前帧绝对时间；参考帧采样范围在帧条）。
- 可比性校验：仅按序列长度/网格一致决定可否差值（不比较采样率/单位/空间坐标，因同一数据源内一致）；无重采样。
- 波形缩放：使用 600 桶 min/max（整窗固定分桶），缩放后不按新视图重新分桶；指标与 CSV 为原采样/全分辨率。
- 其它：导出 PNG 为画布合成图；导出数值精度以 CSV 为准（PNG 只是展示）。

## 8. 回滚

- 代码层：`server.py` 的 `VERSION` 改回 `2.1.0`（或 2.2.0）并恢复 `/api/version` 读 V2/version.json；`/api/attr/csv` 映射可保留或删除；`web/index.html` 去掉 `地震属性` 页签与 `app_attr.js` 脚本；`web/app.js` 的 `switchTab` 去掉 `'attr'` 与 `attrOnTab()`；`web/style.css` 删除末尾「地震属性页」段。V2 目录本身**未被改动**（`V2/version.json`、`V2/exports/*` 原样，`V2_续作/` 保持）。
- Agent：用 `ATTR/backup_before/{SKILL.before.md, preset_cordis.patch.before.yml, isolated_cordis.patch.before.yml, desktop_cordis.patch.before.yml}` 覆盖回原位。
- 数据/缓存：`ATTR/cache/` 直接删除；`ATTR/store/` 与 `web/data/` 未改动训练阈值/权重，无需回滚。
- 整机回滚到 2.1.0：`V2_续作/backup_v2/` 有上一版运行文件；本目录 `backup_before/` 只含本次会改的 Agent 文件。
