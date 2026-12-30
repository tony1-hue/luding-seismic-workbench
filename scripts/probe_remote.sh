set -e
echo ===python===
which python python3
python -V
python -c "import torch,seisbench,numpy;print('torch',torch.__version__,'cuda',torch.cuda.is_available(),'sb',seisbench.__version__,'np',numpy.__version__)" 2>&1 | tail -3
echo ===npz===
python - <<'EOF'
import numpy as np
d=np.load("/public/songyc/projects/seismology/eqt_work/tl_luding/datasets/official_clean_days.npz")
for k in d.files: print(k, d[k].shape, d[k].dtype)
x=d["x"]; a=d["arrivals"]; v=d["val"]
print("val sum", int(v.sum()), "train", int((~v).sum()))
print("arr sample", a[:5])
import numpy as np
print("neg windows", int((a<0).all(axis=1).sum()), "pos", int((~(a<0).all(axis=1)).sum()))
EOF
echo ===weights===
ls -la /public/songyc/projects/seismology/eqt_work/tl_luding/split_20261218 2>&1 | head -40
echo ===top===
ls -la /public/songyc/projects/seismology/eqt_work/tl_luding/ | grep -Ei "eqt|pn_|phase|split_2026|\.pt$|\.h5$" | head -40
echo ===caches===
ls ~/.seisbench/models 2>&1 | head
ls ~/.seisbench/models/PhaseNet ~/.seisbench/models/EQTransformer 2>&1 | head -30
