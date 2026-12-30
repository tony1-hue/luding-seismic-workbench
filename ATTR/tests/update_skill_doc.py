# -*- coding: utf-8 -*-
"""把地震属性分析能力追加到 SKILL.md（并同步 personaPrefix 到 preset/desktop/isolated profile）。"""
import io
import re

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
skill_p = base + r'\agent\seismic-transfer-preset\skills\seismic-transfer\SKILL.md'
s = io.open(skill_p, encoding='utf-8').read()
s = s.replace('# 震相迁移训练（V2）', '# 震相迁移训练与地震属性分析（V2.2）', 1)
s = s.replace('description: 负责泸定 PhaseNet 与 EQTransformer 震相迁移训练的样本检查、单次试训、权重验收、阈值对比和工作台报告导出。用户要求检查训练、试跑、比对权重或阈值时使用。',
              'description: 负责泸定 PhaseNet 与 EQTransformer 震相迁移训练的样本检查、单次试训、权重验收、阈值对比、地震属性分析与工作台报告导出。用户要求检查训练、试跑、比对权重/阈值、查看或检索地震属性时使用。')

ATTR = '''## 地震属性分析（V2.2）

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

- 合成实验：`source:"synthetic"`（synthetic-v2，seed=42，12 Hz Ricker，P=200/S=400，9×9×600 空间网格含已知错位界面 inline 行 4–5/t≥350/+5 点，7 角度道集，Q=80 谱对，已知子波）。合成结果必须标注「合成」，不得当作真实资料结论。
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

'''

anchor = '## 工作台入口（供人工复核）'
if '## 地震属性分析（V2.2）' not in s:
    assert anchor in s
    s = s.replace(anchor, ATTR + anchor, 1)
    io.open(skill_p, 'w', encoding='utf-8').write(s)
    print('SKILL.md updated, len', len(s))
else:
    print('SKILL already has attr section')

# ---- persona 正文 = SKILL.md 去掉 YAML front matter ----
body = s
if body.startswith('---'):
    body = body.split('---', 2)[2].lstrip('\n')
body = body.rstrip('\n')
lines = body.split('\n')


def rewrite_block(path, key_re, indent_required, header_out, new_key=None):
    src = io.open(path, encoding='utf-8').read().split('\n')
    out = []
    i = 0
    n = len(src)
    done = 0
    while i < n:
        ln = src[i]
        if re.match(key_re, ln) and (len(ln) - len(ln.lstrip(' '))) == indent_required:
            out.append(new_key if new_key else ln)
            i += 1
            # 跳过原块内容（缩进 > indent_required 的行，含空行）
            while i < n:
                nxt = src[i]
                if nxt.strip() == '':
                    i += 1
                    continue
                ind = len(nxt) - len(nxt.lstrip(' '))
                if ind > indent_required:
                    i += 1
                    continue
                break
            # 新内容
            for bl in lines:
                out.append((' ' * header_out + bl) if bl.strip() else '')
            done += 1
            continue
        out.append(ln)
        i += 1
    txt = '\n'.join(out)
    io.open(path, 'w', encoding='utf-8').write(txt)
    print('persona rewritten', done, path)


# preset 文件与 desktop profile 的 preset 块：prefix: | 缩进 14，文本缩进 16
rewrite_block(base + r'\agent\seismic-transfer-preset\cordis.patch.yml', r'^\s*prefix:\s*\|', 14, 16)
rewrite_block(r'E:\dsh-lab\home-B\profiles\desktop\cordis.patch.yml', r'^\s*prefix:\s*\|', 14, 16)
# 隔离测试 profile：personaPrefix 改为字面标量 |（避免折叠把表格/列表行并成一行），缩进 4，文本缩进 6
rewrite_block(r'E:\dsh-lab\home-B\profiles\seismic-agent-test\cordis.patch.yml', r'^\s*personaPrefix:\s*[>|]', 4, 6, new_key='    personaPrefix: |')
print('done')

