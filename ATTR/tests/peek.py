import io
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
# --- make_demo_inputs: 改变错位界面为可被 3x3 邻域感知的两行 ---
p=base+r'\scripts\attributes\make_demo_inputs.py'
s=io.open(p,encoding='utf-8').read()
import re
print('--- current cube lines ---')
for ln in s.splitlines():
    if 'cube' in ln or 'demo-v' in ln or 'version' in ln: print(ln)
