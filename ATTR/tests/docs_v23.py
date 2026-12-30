# -*- coding: utf-8 -*-
import io
import time

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'

# ---------------- README ----------------
p = base + r'\ATTR\README.md'
s = io.open(p, encoding='utf-8').read()

s = s.replace("工作台 **v2.2.0** · 属性算法 **attr-1.1.0** · 合成实验 **synthetic-v2** · 服务 `http://127.0.0.1:8787/`（只绑定回环）。",
              "工作台 **v2.3.0** · 属性算法 **attr-1.2.0** · 合成实验 **synthetic-v3** · 服务 `http://127.0.0.1:8787/`（只绑定回环）。")
s = s.replace("- 健康：`GET /api/health`（`version=2.2.0`）、`GET /api/version`（读本目录 `version.json`，`2.2.0`，附 V2 版本子对象）。",
              "- 健康：`GET /api/health`（`version=2.3.0`）、`GET /api/version`（读本目录 `version.json`，`2.3.0`，附 V2 版本子对象）。")

EXTRA_README = '''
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
'''

if '## 2.1 V2.3 补强' not in s:
    s = s.replace('## 3. 只读 API（`/api/attr/*`）', EXTRA_README + '\n## 3. 只读 API（`/api/attr/*`）', 1)
    # API 表加 csv 行
    s = s.replace("| POST | `/api/attr/search` | `{q?, filters?, limit?}`；中文 `q` 会解析成可解释条件（返回 `conditions/notes`） |",
                  "| POST | `/api/attr/search` | `{q?, filters?, limit?}`；中文 `q` 会解析成可解释条件（返回 `conditions/notes`） |\n| POST | `/api/attr/csv` | 与 compute 同 payload；返回全分辨率 CSV 文本（原始波形逐采样 + 面板数组 + 指标 + 头注） |")
    # 目录补充
    s = s.replace("  logs/            数值验收、流程日志、Agent 会话日志（*.jsonl/*.final.md）、部署记录",
                  "  logs/            数值验收（acceptance_math/edge_cases/acceptance_table/perf_attr/smoke_b2/collect_table）、Agent 会话日志（*.jsonl/*.final.md）、部署记录")
    # 复现命令补充
    s = s.replace("& $py -X utf8 \"$w\\ATTR\\tests\\collect_table.py\"                   # 重新生成验收表数字",
                  "& $py -X utf8 \"$w\\ATTR\\tests\\collect_table.py\"                   # 重新生成验收表数字\n& $py -X utf8 \"$w\\ATTR\\tests\\edge_cases.py\"                     # 边界/异常输入 24 项\n# 浏览器（8787 生产；任务空间 seismic-attr2，自动建/复用）：\n#   smoke_b2.mjs（悬停/图例/固定坐标/通道对比/SNR 拖动/自定义帧/扫描播放/合成 AVO+衰减/深链/CSV）\n#   perf_attr.mjs（慢请求乱序/断线恢复/冷热耗时/长播放/其它页签）\n#   shots_final.mjs / flow_refshots.mjs / flow_gif.mjs / make_media.py（截图与 GIF）")
    # 剩余问题补充
    s = s.replace("## 8. 回滚", """## 7.1 V2.3 后仍未实现/部分实现的 01 细化项（如实记录）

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

## 8. 回滚""")
    s = s.replace("- 代码层：`server.py` 的 `VERSION` 改回 `2.1.0` 并恢复 `/api/version` 读 V2/version.json；",
                  "- 代码层：`server.py` 的 `VERSION` 改回 `2.1.0`（或 2.2.0）并恢复 `/api/version` 读 V2/version.json；`/api/attr/csv` 映射可保留或删除；")
    io.open(p, 'w', encoding='utf-8').write(s)
    print('README updated')

# ---------------- ACCEPTANCE ----------------
p = base + r'\ATTR\ACCEPTANCE.md'
s = io.open(p, encoding='utf-8').read()
s = s.replace('# 地震属性分析 · 验收记录（v2.2.0 / attr-1.1.0 / synthetic-v2）', '# 地震属性分析 · 验收记录（v2.3.0 / attr-1.2.0 / synthetic-v3）')
ADD_ACC = '''
---

# V2.3 补强轮验收（2026-12-30 晚，工作台 2.3.0 / attr-1.2.0 / synthetic-v3）

原始请求：重新完整执行 01 文档并在页面实查修复。本轮对 01 逐条复核后补齐了「深链、悬停读数、图例显隐、固定坐标、通道对比、SNR 拖动色带、自定义帧、扫描按序播放、AVO 摆动道集/角度范围/取样点、衰减近远道波形与理论/波形取谱、全分辨率 CSV、版本校验 stale、深链自动打开、边界用例、慢请求/断线/长播放实测」等；并在过程中修复 3 个新缺陷。

## I.1 本轮实测（命令 → 结论）

| 测试 | 命令/脚本 | 结果 |
|---|---|---|
| 引擎自检 | `ATTR/tests/test_engine.py` | 42/42 PASS（实时） |
| 数值验收 | `ATTR/tests/acceptance_math.py` | **19/19 PASS**（新增：波形取谱 Q=80.2387 vs 理论 80.0，差 0.2388、R²=1；理论源 Q=80 精确；AVO 0–10° → insufficient n=3） |
| 边界用例 | `ATTR/tests/edge_cases.py` | **24/24 PASS**（短窗 40/10/30 → failed 带原因；零能量通道 autocorr→insufficient、amplitude rms=0 不造数；背景无 P 标签→insufficient；奇/偶窗长 128/127 → df 0.7812/0.7874；STFT 奇窗 33 合法；NaN/Inf/越界参数 → invalid；真实相干/AVO/反褶积 → insufficient+原因；版本字段匹配 ok / 不匹配 stale；width>length 帧单帧 [0,60)；非法帧范围拒绝） |
| 界面补强 | `ATTR/tests/smoke_b2.mjs`（8787，日志 `logs/smoke_b2.log`） | 13/13 步骤通过、`errs: []`：悬停读数（如 19.49 s：原始 838.0 / 去均值 178.92）；图例点击隐藏/恢复 `seg|去均值`；固定坐标两帧坐标完全一致、复位后变化；通道对比 N/E 均 ok 且出现多通道指标表；SNR 拖信号窗右边界 21.0→24.0 s ⇒ snr 6.3759→6.0342 dB、power_ratio 4.341→4.0921、sig_window [2000,2400]，恢复后回 auto/6.3759；自定义帧 300/100 点 → 58 帧，默认帧回 200/50 → 117 帧；扫描按序播放 order 4→6→8→10→12（真实计算）；AVO gather+pick=200；角度上限 10° → insufficient；衰减 `src=wave` Q=80.2387/51 点、`src=theory` Q=80.0/26 点；真实衰减 insufficient；深链恢复 mid/frame/mask 0.1/ref [1850,2050]/差值全部一致且参考结果重算 ok；CSV 走服务端下载 `attr_complex_row93_Z_1900_2100.csv` |
| 深链直开 | `ATTR/tests/deeplink_q4.mjs`（Agent Q4 生成的链接，新页打开） | 自动切到「地震属性」；mid=complex、row 93、帧 38 [1900,2100)、mask_thr 0.05、lock [1850,2050) 且 refRes=ok、refHz=0.4049、curHz=0.4563、valid 0.96、masked 8、edge 4、out_of_band 31、cmp=diff；`errs: []`；截图 `shots/b2_09_deeplink_q4.png` |
| 稳健性/耗时 | `ATTR/tests/perf_attr.mjs`（`logs/perf_attr.log`） | **乱序**：先发帧 2000（人为延迟 1.4 s）再发 2600 → 最终 frame 49 [2450,2650) 与 resFrame 一致（旧响应被 token 丢弃）；**断线**：模拟 fetch 拒绝 → 报错显示、旧图保留（[2450,2650)）、恢复后重算 [2850,3050) ok；**耗时**：cold 123 ms（服务端 111）/ warm 14 ms（4）；方法冷：spectrum 92、AR 100、STFT 112 ms（热 10–14 ms）；**长播放** 20 s@4 fps（loop）：帧推进稳健、日志封顶 40 条、JS 堆约 11–15 MB 无持续增长；**其它页签** explore/train/threshold/env/accept 全部渲染且 0 错误 |
| Agent 新会话 Q4 | `logs/agent_attr_q4.jsonl/.final.md`（154 s，skill2/pwsh12/write1） | 帧 37–41（参考 37 + 后 4 帧）逐帧指标与掩蔽解释；产出深链（f=38/lock=37/diff），已用 `deeplink_q4.mjs` 在浏览器实际打开验证；证据 JSON 存 `ATTR/agent/evidence/attr_row93_complex_20261230/`（已从项目根迁入） |
| Agent 新会话 Q5 | `logs/agent_attr_q5.jsonl/.final.md`（59 s，skill2/pwsh5） | 检索 total 5（row 2434 等）；`/api/attr/scan` sig_s 0.5/1/2（帧 [1850,2250)）= 各 status/sig_window/noise_window/RMS/power_ratio/snr_db；S 相污染验证（row 2434 S：contaminated=false，sig [3111,3211)、noise [2991,3091)、snr −1.2696 dB，并对照 row 105/916）；给出 SNR 深链 f=37 |
| 字体/布局 | 画布刻度 12px / 标题与图例 12.5–13px；左右栏 12–13px；左栏宽 220（窄屏 200）；1280/1440/1920 重新实拍 | 见 `shots/`（重新生成 39 张 + 9 张 b2 补强图 + 总览 + GIF） |

## I.2 01 文档逐节状态（通过 / 部分通过 / 数据不足 / 未做）

| 01 小节 | 状态 | 说明（已做 / 缺什么） |
|---|---|---|
| 一 统一工作区 | **部分通过** | 布局/来源/通道/导出/分隔条/1280 抽屉/专注（保留样本头）/字体已达标；缺失：参数逐项「参考值」列（用指标表Δ代替）、"仅显示 vs 改算法" 分区标签；专注模式保留样本信息已补；波形缩放固定 600 桶未按视图重分桶；滤波曲线未单独绘制 |
| 1 自相关 | **部分通过** | 去均值前后波形、R(τ)、R(0)=1、半高线、首次交点、旁瓣、镜像主瓣、117 帧、参考叠加/差值 ✓；缺：单边/双边切换、点击 τ 显示两片段、归一化方式可选（固定能量归一化） |
| 2 频谱/PSD | **部分通过** | Hann 增益校正、奇偶长度、DC/Nyquist、Welch、上下同轴、频带阴影、线性/对数掩码、主频/Δf/奈奎斯特 ✓；缺：加窗半透明轮廓、频带能量随帧曲线 |
| 3 振幅 | **部分通过** | 峰/峰峰/能量/分位/滑动 RMS/峰峰值/直方图、乘 2 核对、说明与归一化提示、通道对比、固定坐标 ✓；缺：直方图区间点击定位样本、跨样本对比 |
| 4 复地震道 | **部分通过** | 包络/相位（包裹/展开）/瞬时频率（有符号、异常频带、Nyquist 线）、低包络+边缘掩码留空、有效率、逐帧 Hilbert、参考帧对比、圆周差 ✓；缺：正交分量与负包络曲线、斜纹掩码；已在说明写明 |
| 5 SNR | **通过**（部分细项） | 信号/噪声色带（新增可拖动）、保护间隔、曲线、P/S、手选/自动标注、功率比/两段 RMS、越界/零噪声/无标签原因、S 污染提示、0 dB/+6.0206 dB 核对 ✓；「两窗重叠」检测靠 gap≥0 结构保证；不同分量比较用通道对比 |
| 6 分辨率 | **部分通过** | 对称主瓣 FWHM、比例可调、频带预处理、时间尺度限定、双峰局部说明在说明文字 ✓；缺：不同频带/窗段的并列比较图、合成双反射示例 |
| 7 AR | **通过**（部分细项） | AR(p) 最小二乘、拟合/验证时间划分+范围、预测/残差/系数/极点单位圆、秩/极点模/稳定、4/8/12 扫描、无关验证样本 ✓；缺：独立验证段起点参数（现由 fit_frac 决定） |
| 8 衰减 | **通过（合成）/ 数据不足（真实）** | 近/远道时间波形（新增）+取谱窗+Δt 标记、理论谱对与波形取谱双源、ln 谱比拟合、频点剔除、Q=−πΔt/slope、R² 门槛、非负斜率/低质量不给 Q、Q_wave vs Q_theory 偏差核对 ✓；真实 insufficient 且写明缺项 |
| 9 相干 | **通过（合成）/ 数据不足（真实）** | 9×9×600 合成网格含已知错位（行 4–5，t≥350，+5 点）、7×7 切片、中心曲线、九道邻域+中央/剔除高亮、点击空间位置联动、色标固定 0–1、零能量 NaN、输出中心时间、3×3 邻域固定已写明 ✓；九道面板位置在第三行（非顶部）；邻域尺寸不可调（写明仅 3×3） |
| 10 AVO | **通过（合成）/ 数据不足（真实）** | 摆动道集（统一尺度/保极性）、角度标注、界面线与每道取样点、角度范围 0–30 + 剔除 + 取样方法、≥4 角度/跨度≥10 校验、A=0.2/B=−0.1、残差、无效条件 ✓；单帧（角度道集无时间多帧语义）；剔除仅单角度 |
| 11 变换 STFT | **部分通过** | 4 s 帧 9 时列热图、win/step/window/fft/dyn、点击选时窗并更新频谱、时间中心映射、dB 色标固定（floor..0）、576 等 ✓；缺：点击在原波形画定位线、扫频信号轨迹测试（仅正弦幅值/PSD 验证） |
| 11 反褶积 | **部分通过** | 子波/零点、反射系数、正演重构、残差、reg 可调、线性卷积+零点居中、边缘说明、峰 200/400、重构误差、缺子波提示、储层适用性说明 ✓；缺：有效频带/子波选择参数 |
| 三 帧控制器与对比 | **部分通过** | 2s/0.5s 默认、自由设置（新增）、播放/暂停/循环/倍速/方向键/拖动/锁定参考、帧号/总数/时间/采样/P·S、单帧方法参数对比、叠加/差值/并排、参考帧快照独立、差值零中心双色、圆周差、固定坐标（新增）、参数扫描按序播放（新增）、通道对比（C 之通道部分）、差异不可比时并排、token/AbortController、暂停不跳、切方法重算参考 ✓；缺：前后预取、跨样本/跨权重 C 对比、网格异构重采样、图上双绝对采样点悬浮、波形按键重分桶 |
| 四 Agent 自动分析 | **通过** | 4 类请求均真实新会话跑通（Q4 深链/Q5 SNR 扫描/Q3 AR 扫描/Q2 合成 11）；深链由浏览器实测打开恢复；检索空结果 UI 显示零条；未用合成冒充真实；证据 jsonl+final+截图 |
| 五.1 浏览器逐项 | **通过** | 11 方法 + transform 双子页均实拍；每方法参数改变/恢复与至少一帧对照（脚本 + `acceptance_table.json`）；真实缺条件提示并转合成完成 |
| 五.2 专项验证 | **通过** | `edge_cases.py` 24/24（含零能量/空道、短窗、边界/无标签、奇偶窗长、不足角度、无几何、无子波、非有限参数、版本 stale） |
| 五.3 650 窗覆盖 | **通过** | 650/1950，1949 ok / 1 数据不足（row1523 DFU N）；10 窗 30 条复算；类别 event 468/bg 182；抽样覆盖双相/单相/背景/漏拾/超阈/低 SNR/边界 |
| 五.4 稳定性与性能 | **通过（除预取）** | 117 帧/尾帧/暂停/复位/快速切换/倍速/参考锁定/参数变化/样本切换/断线恢复/缓存复用/导出均实测；慢请求乱序与长播放实测（见 I.1）；预取未做 |
| 五.5 多尺寸/动图/导出 | **通过** | 1280/1440/1920 实拍并复检；GIF（播放+调参）；PNG/CSV/HTML 均已落盘（CSV 新增服务端全分辨率版 `exports/attr_complex_row93_Z_1900_2100.csv`）；字体已提升 |
| 五.6 交付目录/工作台回查 | **通过** | `ATTR/` 完整；其它 5 个页签渲染无错；8787 可用（2.3.0） |
| 五.7 最终回复 | **通过** | 本条消息给出地址、验收表、截图、动图、Agent 证据、覆盖与剩余问题（详见下方 I.3 与 README §7.1） |

## I.3 本轮遗留（与 README §7.1 对应）

- **仍未实现**：帧预取；跨样本/跨权重样本对比（C 完全体）及按参考到时对齐；网格异构时的重采样比较；自相关双边显示/点击 τ 两片段；频谱窗口轮廓与频带能量-时间曲线；振幅直方图定位；复地震道正交分量/负包络曲线；相干邻域尺寸可调；反褶积有效频带与子波选择；STFT 波形定位线与扫频轨迹测试；独立验证段起点（AR）。
- **形态差异**：掩码为留空断线（非斜纹）；相干九道面板在第三行；波形缩放为 600 桶 min/max；参数无逐项参考值列（指标表给参考+Δ）；时间帧叠加按索引对齐（等价帧内相对时间）。
- **数据不足（设计）**：真实衰减/相干/AVO/反褶积；单条开发集只有合成来源可完成。
- 这些均在 README §7.1 逐条列明，不影响本轮 11 方法可用、参数复算、参考帧/播放/对比/联动/导出与 Agent 深链交付。

'''
if 'V2.3 补强轮验收' not in s:
    s = s.rstrip() + '\n' + ADD_ACC
    io.open(p, 'w', encoding='utf-8').write(s)
    print('ACCEPTANCE appended')

# ---------------- PROGRESS ----------------
p = base + r'\ATTR\PROGRESS.md'
s = io.open(p, encoding='utf-8').read()
ADD_PRG = '''
---

# 第二轮（重发 01 请求后的补强，2026-12-30 21:0x，2.3.0）

1. 重读 01 全文，逐条对照已交付的 V2.2 → 列出差距（深链、悬停/图例、固定坐标、通道对比、SNR 可拖色带、自定义帧、扫描播放、AVO 摆动/角度范围、衰减波形/理论对照、全分辨率 CSV、版本校验、预取、C 完全体等）。
2. 引擎（`attr_engine.py`，ALGO 1.1.0→**1.2.0**）：SNR 增 `power_ratio`；衰减新增 `src`（wave/theory）+ 近/远道波形面板 + `q_wave/q_theory/q_wave_minus_theory`（波形取谱 Q=80.2387、理论 80.0、R²=1、51 点）；AVO 改摆动 gather 面板（pickIndex/剔除灰显/highlight）+ `ang_lo/ang_hi` 范围 + 越界道列表 + `amplitudes_used`；相干九道面板加 highlight/xStart。
3. `make_demo_inputs.py`：增加 near_wave/far_wave（中心 200/250、Q=80 零相位衰减、600 点）与相关元数据；版本→**synthetic-v3**（新 demo sha `6442ceea5d0a5a75`；旧 v1/v2 备份保留）。替换 store 并清缓存。
4. `attr_api`：合成说明 v3；新增 `export_csv(payload)`（服务端全分辨率 CSV：头注、wave_frame 逐采样、line/bars/scatter/heat/gather 全数组、stats）；`compute` 支持 `dataId/dataVersion/algorithmVersion` 校验（不匹配 `status:"stale"`）。`server.py` 的 `/api/attr/*` 分支加 `csv` 映射（首次写成 getattr(name) 导致 `csv` 404 → 改映射表 `{'csv':'export_csv'}` 修复）。
5. 前端 `app_attr.js` 大补强（新增 ~500 行/替换函数）：`attrComputeCmp` 通道对比；`attrHashState/attrStateUrl/attrUpdateHash/attrParseHash/attrSanitizeParams/attrCopyLink` 深链；`attrStopScanPlay/attrToggleScanPlay`；`attrInit` 读 hash 恢复并显示缺失行提示；`attrCompute` 改用 JSON 轮询安全（同前）+自定义帧保留 + 通道对比；`drawAttrFrameBar` 加固定坐标/复位/自定义帧输入；`drawPanel` 加图例显隐命中、固定坐标、通道对比曲线、差值/叠加逻辑保留；`drawGatherPanel` 加界面线/取样点/剔除灰显；`drawAttrChart` 加悬停十字线/取值点 + 图例；`attachAttrChartEvents` 加悬停读数浮窗（`#attrChartTip`）与图例点击；`attachAttrWaveEvents` 加 SNR 窗边界拖动；`drawAttrWave` 加拖动预览与 `snrBandGeom`；`attrExport` 异步并走 `/api/attr/csv`；`drawAllAttr` 调 `syncCmpBtns` 与 `attrUpdateHash`。另加 `hashchange` 重放与 `#attr=` 自动切页。
6. 过程中发现并修复：
   - SNR 拖动把参数名写成 `m_signal1`（应为 `m_sig1`）→ 服务端白名单拒绝（status invalid）；修正映射；并在 `attrCompute` 入口与 `attrResetParams` 用 schema 净化参数（清未知键/夹紧范围）。
   - `attrExport` 从 sync 改 async 时 replace 匹配类型错误（函数未替换）→ 改匹配 `function`。
   - 深链在同页仅改 hash 时不重载 → 增加 `hashchange` 处理；从外部打开深链自动切页（轮询至 `A.init`）。深链实测：`deeplink_q4.mjs` 恢复 complex/f=38/mask 0.05/lock [1850,2050)/diff，refRes=ok、curHz 0.4563/refHz 0.4049。
   - 字号提升后小面板 y 刻度拥挤 → 按面板高度减少刻度数（2/3/4）；左边距 62→70、下边距 24→28；图例/标题 y 微调。
   - 专注模式原先连样本头一起隐藏 → 保留 `.attr-head`（含样本/方法/单位/版本）。
   - 测试脚本任务空间被关闭（间隔 4h）→ 用 create/use 自适应封装 `seismic-attr2`。
7. 测试：`test_engine.py` 42/42；`acceptance_math.py` 19/19；`edge_cases.py` 24/24；`smoke_b2.mjs` 13 步 errs[]；`perf_attr.mjs`（乱序 1.4 s 延迟后终态帧 49 [2450,2650) 正确、断线保留旧图并恢复、cold 123 ms/warm 14 ms、长播放 20 s 4 fps 堆稳定 11–15 MB、其它 5 页签无错）；`shots_final` 23 步 errs[]；`flow_refshots` errs[]；GIF 12 帧重建；缩放 b2_* 9 张。
8. Agent：SKILL 增加「V2.3 补强」小节（含深链 JSON 字段、示例、CSV、版本校验字段、新参数、01 四类请求执行要点），三处 persona 同步并用 `--dump-config` 验证；新跑 Q4（complex 帧 37–41 + 深链）154 s、Q5（低 SNR 检索 + 0.5/1/2 s 扫描 + S 污染 + 深链）59 s；证据归入 `ATTR/agent/evidence/`（q4 写入的 `evidence/` 从项目根迁入）。
9. 版本：`server.py VERSION=2.3.0`；`ATTR/version.json` 重建（algorithmVersion attr-1.2.0、syntheticVersion synthetic-v3、demo sha 6442ceea…、files 18）；重启 8787 后 `/api/health` 2.3.0、`/api/version` 2.3.0、`/api/attr/meta` attr-1.2.0、demo 6442ceea5d0a5a75、index 650；记录 append `logs/deploy8787.txt`。
10. 文档：README（2.1 新功能表、API csv、复现命令、§7.1 未实现清单）、ACCEPTANCE（I.1 实测 I.2 逐节状态 I.3 遗留）、本 PROGRESS、根 README 追加 2.3.0 行。

## 仍未做/形态差异（与 README §7.1 同）

- 预取帧；C 完全体（跨样本/权重/对齐方式）；网格异构重采样；自相关单/双边与点击 τ 两片段；频谱窗轮廓与频带能量-时间；振幅直方图定位；复地震道正交/负包络曲线；相干邻域可调；反褶积频带/子波选择；STFT 定位线/扫频测试；AR 独立验证段参数；掩码非斜纹；波形缩放 600 桶；参数无逐项参考值列。
'''
if '第二轮（重发 01 请求后的补强' not in s:
    s = s.rstrip() + '\n' + ADD_PRG
    io.open(p, 'w', encoding='utf-8').write(s)
    print('PROGRESS appended')

# ---------------- root README ----------------
p = base + r'\README.md'
s = io.open(p, encoding='utf-8').read()
mark = '## V2.3 属性可视化补强（2026-12-30，version 2.3.0）'
if mark not in s:
    s += ('\n---\n\n' + mark + '\n\n'
          '- 「地震属性」页交互补强：深链 `#attr=` 自动打开与状态恢复（样本/方法/参数/帧/参考帧/对比/通道对比/固定坐标）、复制链接、主图悬停读数、图例显隐、固定坐标、'
          '通道对比（同窗同参数 N/E）、SNR 波形色带拖动（自动转手选并重算）、自定义帧宽/步长、参数扫描按序播放。\n'
          '- 算法 attr-1.2.0：SNR 功率比；衰减合成近/远道时间波形（`synthetic-v3`）与 `src=wave|theory` 双谱源（Q_wave 80.2387 vs Q_theory 80.0）；'
          'AVO 摆动道集 + 角度范围 `ang_lo/ang_hi` + 界面/取样点/剔除道标注；`/api/attr/csv` 全分辨率 CSV；compute 可带 `dataId/dataVersion/algorithmVersion`（不匹配返回 stale）。\n'
          '- 验证：`edge_cases.py` 24/24；`acceptance_math.py` 19/19；`test_engine.py` 42/42；`smoke_b2.mjs` 13 步；乱序/断线/长播放/耗时见 `ATTR/logs/perf_attr.log`；Agent Q4/Q5 新会话含深链并实测打开。\n'
          '- 版本 2.3.0（`/api/version` 读 ATTR/version.json）；其余交付记录见 ATTR/README.md §2.1、ACCEPTANCE.md V2.3 节（逐节状态表）、PROGRESS.md 第二轮。\n')
    io.open(p, 'w', encoding='utf-8').write(s)
    print('root README appended')

# ---------------- 版本构建（重算指纹） ----------------
print('docs done at', time.strftime('%H:%M:%S'))
