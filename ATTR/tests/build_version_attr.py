# -*- coding: utf-8 -*-
import ast
import hashlib
import io
import json
import time
from pathlib import Path

ROOT = Path(r'F:\dsh-lab\workspace\outputs\seismic-transfer')

# ---- server.py: ATTR 常量 + /api/version 优先 ATTR/version.json ----
p = ROOT / 'server.py'
s = io.open(p, encoding='utf-8').read()
if "ATTR = ROOT / 'ATTR'" not in s:
    s = s.replace("STATE = V2 / 'state'", "STATE = V2 / 'state'\nATTR = ROOT / 'ATTR'", 1)
    a = "        if path == '/api/version':\n            return self.send_json(200, read_json(V2 / 'version.json') or {'version': VERSION})"
    b = ("        if path == '/api/version':\n"
         "            cur = read_json(ATTR / 'version.json') if (ATTR / 'version.json').exists() else None\n"
         "            if cur:\n"
         "                cur = dict(cur); cur.setdefault('version', VERSION); cur['v2'] = read_json(V2 / 'version.json')\n"
         "                return self.send_json(200, cur)\n"
         "            return self.send_json(200, read_json(V2 / 'version.json') or {'version': VERSION})")
    assert a in s
    s = s.replace(a, b, 1)
    ast.parse(s)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('server /api/version patched')


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()[:16]


files = ['server.py', 'web/index.html', 'web/app.js', 'web/app_v3.js', 'web/app_attr.js', 'web/style.css',
         'scripts/attributes/attributes.py', 'scripts/attributes/verify.py', 'scripts/attributes/attr_engine.py',
         'scripts/attributes/attr_api.py', 'scripts/attributes/make_demo_inputs.py', 'scripts/attributes/prepare_dev.py',
         'agent/seismic-transfer-preset/cordis.patch.yml', 'agent/seismic-transfer-preset/skills/seismic-transfer/SKILL.md',
         'ATTR/store/index.jsonl', 'ATTR/store/demo_inputs.npz', 'ATTR/store/dev_windows.npz']
ver = {'version': '2.3.0', 'builtAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'parent': '2.2.0 (ATTR 第一轮)；2.1.0 (V2_续作)',
       'features': ['地震属性页（11 方法·多帧·锁定参考帧·参数扫描·对比/差值/并排·检索·导出）',
                    '属性 API：/api/attr/meta|windows|compute|scan|search|csv（全分辨率 CSV）',
                    'v2.3：URL 深链状态恢复(#attr=)+复制链接；主图悬停读数与图例显隐；固定坐标；通道对比；SNR 拖动色带；自定义帧宽/步长；扫描按序播放；AVO 摆动道集+角度范围；衰减近远道波形(理论/波形取谱)；深链自动打开',
                    'Agent SKILL/persona 增加地震属性能力；隔离 profile 同步'],
       'algorithmVersion': 'attr-1.2.0', 'syntheticVersion': 'synthetic-v3',
       'dataVersion': {'devMirrorSha': '1fa2e0f5feaa4457', 'sourceSha256': '1a140b782494da576fba5bfa8fbe906b041df6c743fdc8dc8c0b8ce9efceaaa7', 'syntheticSha': '6442ceea5d0a5a75'},
       'files': {}, 'rollback': 'ATTR/backup_before/ 与 V2_续作/backup_v2/；server.py 版本号可在 VERSION 常量回退'}
for rel in files:
    fp = ROOT / rel
    if fp.exists():
        ver['files'][rel] = sha(fp)
    else:
        ver['files'][rel] = 'MISSING'
ver['files']['ATTR/version.json'] = 'self'
(ROOT / 'ATTR' / 'version.json').write_text(json.dumps(ver, ensure_ascii=False, indent=1), encoding='utf-8')
print('version.json written; files', len(ver['files']), 'missing', [k for k, v in ver['files'].items() if v == 'MISSING'])
