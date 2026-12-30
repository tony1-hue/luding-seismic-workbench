# -*- coding: utf-8 -*-
import io, shutil
from pathlib import Path
R=Path(r'F:\dsh-lab\workspace\outputs\seismic-transfer')
p=R/'ATTR'/'ACCEPTANCE.md'; s=io.open(p,encoding='utf-8').read()
s=s.replace('优先 ATAL/ATTR/version.json','优先读 ATTR/version.json')
io.open(p,'w',encoding='utf-8').write(s)
# code copies
(R/'ATTR'/'code').mkdir(exist_ok=True)
for rel in ['attributes.py','verify.py','attr_engine.py','attr_api.py','make_demo_inputs.py','prepare_dev.py']:
    shutil.copy2(R/'scripts'/'attributes'/rel, R/'ATTR'/'code'/rel)
shutil.copy2(R/'web'/'app_attr.js', R/'ATTR'/'code'/'app_attr.js')
(R/'ATTR'/'code'/'README.txt').write_text(
 '本目录为交付副本（便于独立审阅）。规范源码位置：\n'
 '  scripts/attributes/{attributes,verify,attr_engine,attr_api,make_demo_inputs,prepare_dev}.py\n'
 '  web/app_attr.js\n'
 '同步方式：运行 ATTR/tests/copy_code.py 或重新执行 ATTR/tests 下脚本后手工复制。\n'
 '版本：工作台 2.2.0 / 属性算法 attr-1.1.0 / 合成 synthetic-v2。\n', encoding='utf-8')
# cleanup
extra=R/'ATTR'/'store'/'demo_inputs_164056.npz'
if extra.exists(): extra.unlink(); print('removed temp demo npz')
# root README append
p=R/'README.md'; s=io.open(p,encoding='utf-8').read()
mark='## V2.2 地震属性（2026-12-30，version 2.2.0）'
if mark not in s:
    s += ('\n---\n\n' + mark + '\n\n'
      '- 新增页签「地震属性」（第 6 个）：11 种方法（自相关/频谱/振幅/复地震道/SNR/分辨率/AR/衰减/相干/AVO/STFT+反褶积）共用一套页面，'
      '原始波形（ZNE+当前通道）、分析图（多 panel、热图/散点/道集/直方图）、右栏参数与指标、帧控制条；参考帧锁定（叠加/差值/并排）、'
      '播放（默认 2 fps、1/2/4/8×、循环）、↔逐帧、框选/滚轮缩放/双击复位、十字线、参数扫描（曲线+表格点击采用）、中文检索；'
      '1280×720 自动抽屉；PNG/CSV/HTML 导出；数据/算法版本随图显示。\n'
      '- 只读 API：`GET /api/attr/meta|windows`，`POST /api/attr/compute|scan|search`（回环 + `X-Workbench-Request: v2` + 白名单）；'
      '真实开发集 650 窗索引 650 行；1949/1950 分量记录 ok（row1523 DFU N 数据不足）。\n'
      '- 合成实验 `synthetic-v2`：seed=42、12 Hz Ricker、P=200/S=400、9×9×600 网格（错位界面 inline 4–5，t≥350，+5 点）、7 角度道集、Q=80 谱对、已知子波；'
      '真实数据：衰减/相干/AVO/反褶积按设计返回 `insufficient`（原因写明）；其余 8 项可用。\n'
      '- 阈值/权重/标签/训练记录只读未改；阈值回归 0.30 → P396/423 S343/359 bg6/182、0.50 → 396/423 343/359 3/182（现算一致）。\n'
      '- 交付目录：`ATTR/`（README/ACCEPTANCE/PROGRESS/version.json/code/store/tests/logs/shots/exports/agent/backup_before）；'
      '版本 2.2.0（`/api/version` 读 ATTR/version.json，附 V2 子对象）；V2 与 V2_续作未改。\n'
      '- Agent：SKILL.md 与三处 persona（预设包/桌面 preset 块/隔离测试 profile）加入地震属性能力；隔离 profile 3 个属性会话已跑通（见 ATTR/ACCEPTANCE.md §F）。\n')
    io.open(p,'w',encoding='utf-8').write(s)
    print('root README updated')
