# -*- coding: utf-8 -*-
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p = base + r'\server.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("VERSION = '2.2.0'", "VERSION = '2.3.0'")
io.open(p, 'w', encoding='utf-8').write(s)

p = base + r'\ATTR\tests\build_version_attr.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("'version': '2.2.0', 'builtAt'", "'version': '2.3.0', 'builtAt'")
s = s.replace("'parent': '2.1.0 (V2_续作)'", "'parent': '2.2.0 (ATTR 第一轮)；2.1.0 (V2_续作)'")
s = s.replace("'algorithmVersion': 'attr-1.1.0', 'syntheticVersion': 'synthetic-v2',", "'algorithmVersion': 'attr-1.2.0', 'syntheticVersion': 'synthetic-v3',")
s = s.replace("'dataVersion': {'devMirrorSha': '1fa2e0f5feaa4457', 'sourceSha256': '1a140b782494da576fba5bfa8fbe906b041df6c743fdc8dc8c0b8ce9efceaaa7'},",
              "'dataVersion': {'devMirrorSha': '1fa2e0f5feaa4457', 'sourceSha256': '1a140b782494da576fba5bfa8fbe906b041df6c743fdc8dc8c0b8ce9efceaaa7', 'syntheticSha': '6442ceea5d0a5a75'},")
s = s.replace("""       'features': ['地震属性页（11 方法·多帧·锁定参考帧·参数扫描·对比/差值/并排·检索·导出）',
                    '属性 API：/api/attr/meta|windows|compute|scan|search',
                    'Agent SKILL/persona 增加地震属性能力；隔离 profile 同步'],""",
"""       'features': ['地震属性页（11 方法·多帧·锁定参考帧·参数扫描·对比/差值/并排·检索·导出）',
                    '属性 API：/api/attr/meta|windows|compute|scan|search|csv（全分辨率 CSV）',
                    'v2.3：URL 深链状态恢复(#attr=)+复制链接；主图悬停读数与图例显隐；固定坐标；通道对比；SNR 拖动色带；自定义帧宽/步长；扫描按序播放；AVO 摆动道集+角度范围；衰减近远道波形(理论/波形取谱)；深链自动打开',
                    'Agent SKILL/persona 增加地震属性能力；隔离 profile 同步'],""")
io.open(p, 'w', encoding='utf-8').write(s)
print('bump scripts updated')
