# -*- coding: utf-8 -*-
import io
import re

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
sk = base + r'\agent\seismic-transfer-preset\skills\seismic-transfer\SKILL.md'
s = io.open(sk, encoding='utf-8').read()
s = s.replace('# 震相迁移训练与地震属性分析（V2.2）', '# 震相迁移训练与地震属性分析（V2.3）')
s = s.replace("description: 负责泸定 PhaseNet 与 EQTransformer 震相迁移训练的样本检查、单次试训、权重验收、阈值对比、地震属性分析与工作台报告导出。",
              "description: 负责泸定 PhaseNet 与 EQTransformer 震相迁移训练的样本检查、单次试训、权重验收、阈值对比、地震属性分析与工作台报告导出（含属性深链与全分辨率 CSV 导出）。")

ADD = '''### V2.3 补强（深链、对比、读数与导出；算法 attr-1.2.0 / 合成 synthetic-v3 / 工作台 2.3.0）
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

'''
anchor = '## 工作台入口（供人工复核）'
if '### V2.3 补强' not in s:
    assert anchor in s
    s = s.replace(anchor, ADD + anchor, 1)
    # 同步替换旧合成说明与版本
    s = s.replace('synthetic-v2', 'synthetic-v3')
    io.open(sk, 'w', encoding='utf-8').write(s)
    print('SKILL updated len', len(s))
else:
    print('SKILL already has V2.3')

# ---- persona 同步（提取 SKILL 正文重写 3 处配置块） ----
body = s
if body.startswith('---'):
    body = body.split('---', 2)[2].lstrip('\n')
body = body.rstrip('\n')
lines = body.split('\n')


def rewrite_block(path, key_re, indent_required, header_out):
    src = io.open(path, encoding='utf-8').read().split('\n')
    out = []; i = 0; n = len(src); done = 0
    while i < n:
        ln = src[i]
        if re.match(key_re, ln) and (len(ln) - len(ln.lstrip(' '))) == indent_required:
            out.append(ln); i += 1
            while i < n:
                nxt = src[i]
                if nxt.strip() == '':
                    i += 1; continue
                ind = len(nxt) - len(nxt.lstrip(' '))
                if ind > indent_required:
                    i += 1; continue
                break
            for bl in lines:
                out.append((' ' * header_out + bl) if bl.strip() else '')
            done += 1; continue
        out.append(ln); i += 1
    io.open(path, 'w', encoding='utf-8').write('\n'.join(out))
    print('persona rewritten', done, path)


rewrite_block(base + r'\agent\seismic-transfer-preset\cordis.patch.yml', r'^\s*prefix:\s*\|', 14, 16)
rewrite_block(r'E:\dsh-lab\home-B\profiles\desktop\cordis.patch.yml', r'^\s*prefix:\s*\|', 14, 16)
rewrite_block(r'E:\dsh-lab\home-B\profiles\seismic-agent-test\cordis.patch.yml', r'^\s*personaPrefix:\s*[>|]', 4, 6)
print('sync done')
