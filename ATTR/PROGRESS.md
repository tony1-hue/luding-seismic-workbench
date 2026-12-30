# 进度与问题记录（2026-12-30，V2.2 地震属性）

按时间顺序记录本次「接入 11 种地震属性 + 多帧/参考帧/参数对比/联动」的执行事实，含失败与修复。

## 1. 资产准备

1. 阅读两份需求（`00_直接复制给DSH_完整提示词.txt`、`01_十一种方法可视化与多帧验收_直接复制给DSH.txt`），确认工作台 v2.1.0（V2_续作）、sjg 只读环境、650 开发窗与阈值回归口径。
2. 复制参考实现 `attributes.py`、`verify.py` 到 `scripts/attributes/`；`verify.py` 通过（"PASS: 11 methods, invalid inputs, scan, search, frame"）。
3. 在 sjg（只读）运行 `prepare_dev.py` 抽取 650 开发窗 → `dev_windows.npz`（21,210,174 B，650×3×6000，float32，ZNE）；拉回 `ATTR/store/`（源数据 5998 窗未下载，sha `1a140b78…` 记录在 npz meta 与 `/api/attr/meta`）。
4. 编写 `attr_engine.py`（11 方法、参数校验、帧栅格、缓存、JSON 安全、wave/wave3、wave_overlay）；编写 `attr_api.py`（meta/windows/compute/scan/search/build_index；中文检索解析）；`make_demo_inputs.py` 生成合成实验输入（`synthetic-v1`）。
5. 生成索引：`attr_api.py build-index`（4.6 s；650 行；1 条通道失败 row1523 DFU N 常量道）。脚本、命令、日志均已存 `ATTR/tests`、`ATTR/logs/build_index.log`。

## 2. 引擎与接口

6. `test_engine.py` 首轮：SNR/AR 在合成 600 点帧失败 → 根因一：`_m_snr` 把 3 元组解成 4 个（`snr_of` 返回 `(db, info, why)`）；根因二：`_m_ar` 预测用 `y[i-1:i-order-1:-1]`，当 i-order-1==-1 时切片为空。修复后重跑仍失败：**失败结果已被缓存**（`_store` 对 failed 也缓存）→ 改为 failed 不缓存、清缓存目录；`test_engine.py` 42/42 通过。
7. 手工检验：`max_lag_s` 超界被拒（`超出范围 [0.05, 2.0]`）、未知顶层字段 `evil` 返回 `invalid`、AR 阶数扫描 4/8/12 合法、SNR 手选窗与独立公式一致（−4.3238）。
8. server.py：`VERSION=2.2.0`；`attr_api()` 延迟加载；加 `GET /api/attr/meta|windows`、`POST /api/attr/{compute,scan,search}`（值错误→200+invalid/notes；其它→500）；写保护头/回环/白名单沿用。先在 8791 开发实例验证（meta 11 方法、compute ac0=1）。
9. 检索接口修正：索引 `snr` 存为 `{P: float, S: float}` 而非嵌套 dict，`search` 里 `snr.get('db')` 报错 → 兼容 float/dict。检索结果：低 SNR 漏拾 5 行、背景超阈 0.30→6 行/0.50→3 行、`Z 分量 主频` 650。

## 3. 前端页面（`web/app_attr.js`、`index.html`、`style.css`、`app.js`）

10. 新增页签「地震属性」+ `#view-attr`：左栏检索/方法、顶部信息条、波形画布、主图、帧控制、右栏参数。
11. 首测 0 错误但**主图空白**：CSS 栅格多插了一个 6px 行（head,w文,主图,帧条）导致主图高度 6px；去掉后主图正常；同时修正波形底部"采样点"与时间刻度文字重叠、标题过长略去、合成/真实说明。
12. 发现真实/合成徽标所有方法都带 `· STFT` → 仅 transform 显示子页。
13. 检索按钮/导出按钮/热图点击/波形交互/分隔条全部无响应（`attachAttrEvents()` 从未调用）→ `attrInit` 首行调用；随后检索、点击跳窗、波形点击/框选/双击/滚轮/十字线、相干与 STFT 热图点击全部通过。
14. 反褶积单帧：切 sub 时旧子帧 [start,end] 被用于反褶积（峰 196…199 而非 200/400）→ 前端在 `frames.mode=single` 且 payload 帧非整窗时自动重取 [0,length)；引擎把 transform 帧宽 2→4 s（STFT 9 时列）；修复后合成反褶积帧 [0,600) 峰 200 (+0.47051)、400 (−0.2822)、验证与参考 verify 一致。
15. SNR 默认帧不含噪声窗（row93 帧 33.. 不足）→ 切换方法时 `attrPickFrame` 自动选帧（真实 → [1700,2100)、6.3759 dB；合成 → [0,400)、29.0567 dB）；手选窗参数补齐（m_sig0/1、m_noise0/1）并验证 −4.3238。
16. 图像细节修复：差值模式图例只显示「差值 当前−参考」；左轴标签与刻度重叠（L 52→62）；自相关/分辨率主瓣镜像显示需对称 x 域；AVO 道集用发散色标（±对称，蓝正/橙负）；相干热图保持方形并靠近色标；面板内加系列图例（含参考/差值）；AR 四联图权重调整；SNR 波形上画噪声/信号窗高亮与标签。
17. 2 处 JS 运行期错误：`drawHeatPanel` 中 `isSlice` 在 `cellW` 之后声明（`Cannot access 'isSlice' before initialization`，导致热图面板抛错、后续绘制异常）→ 声明前移；并排模式 `ref.panels.length`（`ref` 已是数组）→ `ref.length`、`ref[k]`。修复后全方法扫描 0 错误。
18. 1280×720：抽屉断点从 1150 提到 1320；发现此时 center 被排到 0 宽的列（隐藏 vsplit 后自动排布）→ 显式 `.attr-left{grid-column:1}`、`.attr-center{grid-column:3}`；复核 1280 页宽无横向滚动、center 正常、抽屉可开合。
19. 相位差值：差值模式对 `circular` 面板使用 `atan2(sinΔ, cosΔ)` 并在图内标注「圆周差」；引擎相位面板始终 `circular:true`。

## 4. 合成数据与语义修正

20. `acceptance_math.py` 首轮 3 失败：
    - `+6.0206 dB` 校验用了被缓存的旧结果（脚本改了内存 demo 数据，缓存键基于文件 sha）→ 自检使用独立缓存目录 `ATTR/cache_selftest` 并清空；
    - AVO 截距/梯度互换（`np.polyfit` 返回 `[斜率, 截距]`）→ `B, A = polyfit(...)`，修复后 A=0.2、B=−0.1；
    - 相干错位无下降：原合成体把 3–5 行**整体**平移（3×3 邻域看不出）+ 用 1..7 输出下标当中心 → 改合成体错位行 4–5、行高 t≥350、中心语义为原 9×9 网格 1–9 中的 2–8；`il/xl` 默认 5、点击换算 `+2`、说明与回归说明同步（`synthetic-v2`，demo sha `ec1b2c89…`）。修复后：相干 (3,3)=1.0、(5,5)@center380=0.5967、(5,5)@center390=0.1891、31 点窗 0.4095；`verify.py` 仍 PASS。
21. `acceptance_math.py` 17/17 通过（含 650 唯一、1949/1 分量、10 窗 30 条复算、阈值回归 4 条、10 Hz 幅值 1.99999、Welch PSD 积分 2.0003、0 dB、+6.0206 dB、Q=80、AVO、相干、反褶积峰、117 帧/尾帧、verify）。

## 5. 截图、导出、Agent

22. 截图流程：`shots_final.mjs`（23 步：真实 8 方法、参考叠加/差值/并排、检索、合成 7 方法+衰减/相干/AVO/STFT/反褶积、1280/1280 抽屉/1920）→ 0 失败、`errs:[]`；`make_media.py` 缩放 38 张、合成 12 格总览 `overview_11_methods.png`、12 帧 GIF `demo_playback_param.gif`（锁定参考帧播放 + mask_thr 0.05→0.2）。
23. 导出：CSV（autocorr row93 f43，307 行含 `# metrics`）、PNG（complex row93 f38，902 KB）、HTML（反褶积合成，1.06 MB）。曾因 Chromium "允许下载多个文件" 权限弹窗中断脚本（任务空间被用户接管），改为每会话单次下载并 `takeOverTaskSpace` 恢复后逐个成功；产品上用户点一次允许即可。
24. Agent：SKILL.md 增「地震属性分析（V2.2）」章节（接口、参数白名单、11 方法表、帧栅格、逐帧取窗、参考帧/差值/圆周差、覆盖与回归基准、请求→执行映射、禁止事项）；同步 persona 到：预设包 `cordis.patch.yml`、桌面 `desktop/cordis.patch.yml` 的 preset 块、隔离 `seismic-agent-test/cordis.patch.yml`（personaPrefix 由折叠标量改为字面标量 `|` 以保留表格/列表）；`--dump-config` 验证可加载且含新章节；备份在 `ATTR/backup_before/`。
25. 隔离 profile 真跑 3 个属性会话：
    - Q1（自动检索）：初版 49 s 成功但指出 `/api/version` 仍是 2.1.0（读 V2/version.json）→ 修 server（优先 `ATTR/version.json`，附 `v2` 子对象）+ 新建 `ATTR/version.json`，重跑 73 s 一致（total 5、row 2434 −3.3913）；
    - Q2（合成 11 方法）：68 s；12 次计算全 ok，产出 15 个 JSON+SUMMARY 于 `attr_synthetic_v2/`（已移入 `ATTR/agent/attr_synthetic_v2/`）；
    - Q3（参数扫描+帧对比）：69 s；AR/SNR 扫描 + 复地震道两帧（0.4049 vs 0.4563）+ 规则说明；证据 `agent/q3_attr_compare_evidence.json`。
    - Q1 写入 `V2/exports` 的两个证据 JSON 已迁到 `ATTR/agent/evidence/`（V2 原文件未改）。
26. 版本/部署：`ATTR/version.json`（v2.2.0，18 文件指纹、算法/合成/数据版本、回滚）；8787 原 pid 14564（v2.1.0，runs 14/active 0）停止后启动 v2.2.0（pid 见 `logs/deploy8787.txt`）；`prod_check.mjs` 在 8787 复核（health/version 2.2.0、6 页签、11 方法、117 帧、参考帧对比 0.4563/0.4049、errs []、runs 14/active 0），截图 `shots/attr_17_prod8787_1440.png`。

## 6. 收尾

27. 代码副本 `ATTR/code/`（attributes.py、verify.py、attr_engine.py、attr_api.py、make_demo_inputs.py、prepare_dev.py、app_attr.js）；清理临时生成文件（`demo_inputs_164056.npz` 删除、`ATTR/state` 空目录保留说明）；重算 version.json 指纹；根 README 增加 2.2.0 记录。
28. 遗留：真实缺条件 4 项、多文件下载一次确认、真实数据未标定单位、host 重载后桌面 preset 生效。详见 README §7。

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
