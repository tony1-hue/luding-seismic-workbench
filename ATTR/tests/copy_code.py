# -*- coding: utf-8 -*-
"""把规范源码复制到 ATTR/code（交付副本）。"""
import shutil
from pathlib import Path
R = Path(r'F:\dsh-lab\workspace\outputs\seismic-transfer')
(R / 'ATTR' / 'code').mkdir(exist_ok=True)
for rel in ['attributes.py', 'verify.py', 'attr_engine.py', 'attr_api.py', 'make_demo_inputs.py', 'prepare_dev.py']:
    shutil.copy2(R / 'scripts' / 'attributes' / rel, R / 'ATTR' / 'code' / rel)
shutil.copy2(R / 'web' / 'app_attr.js', R / 'ATTR' / 'code' / 'app_attr.js')
print('copied')
