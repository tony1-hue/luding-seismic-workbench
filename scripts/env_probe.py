# -*- coding: utf-8 -*-
"""环境探测：本机工作台 + sjg 计算环境 + 模型缓存清单。只读，不输出任何凭据/环境变量。"""
import argparse
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SSH = shutil.which('ssh') or 'ssh'
REMOTE_PY = '/public/songyc/envs/eqt/bin/python'
REMOTE_CACHE = '/public/songyc/.seisbench/models/v3'


def ver(mod):
    try:
        m = importlib.import_module(mod)
        return getattr(m, '__version__', 'ok')
    except Exception:
        return None


def local_env():
    du = shutil.disk_usage(str(ROOT))
    return {
        'python': sys.version.split()[0], 'executable': sys.executable, 'platform': platform.platform(),
        'packages': {m: ver(m) for m in ('torch', 'numpy', 'PIL', 'seisbench', 'onnx')},
        'disk': {'path': str(ROOT), 'freeGB': round(du.free / 1e9, 1), 'totalGB': round(du.total / 1e9, 1)},
        'gpu': '本机 RTX 4060 Laptop 8GB（工作台不使用 GPU）',
    }


def sjg_env():
    script = (
        "import json,sys,torch,seisbench,numpy;"
        "print(json.dumps({'python':sys.version.split()[0],'torch':torch.__version__,"
        "'cuda':bool(torch.cuda.is_available()),'cudaVersion':torch.version.cuda,"
        "'device':torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,"
        "'seisbench':seisbench.__version__,'numpy':numpy.__version__}))"
    )
    try:
        p = subprocess.run([SSH, 'sjg', '%s -c "%s"' % (REMOTE_PY, script)], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=15)
        info = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 else {'error': p.stdout[-300:]}
    except Exception as e:
        info = {'error': str(e)}
    try:
        p2 = subprocess.run([SSH, 'sjg', 'nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | head -1'],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=10)
        if p2.returncode == 0:
            info['gpuLine'] = p2.stdout.strip()
    except Exception:
        pass
    try:
        p3 = subprocess.run([SSH, 'sjg', 'find %s -maxdepth 3 -type f -printf "%%p %%s\\n" | head -40' % REMOTE_CACHE],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15)
        files = []
        if p3.returncode == 0:
            for line in p3.stdout.strip().splitlines():
                parts = line.rsplit(' ', 1)
                if len(parts) == 2:
                    files.append({'path': parts[0], 'bytes': int(parts[1])})
        info['cacheFiles'] = files
    except Exception:
        pass
    du = shutil.disk_usage(str(ROOT))
    return {'host': 'sjg-node01', 'envdir': '/public/songyc/envs/eqt', **info}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'V2/state/env.json'))
    args = ap.parse_args()
    data = {'checkedAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'local': local_env(), 'sjg': sjg_env(),
            'workbench': {'version': '2.0.0', 'root': str(ROOT),
                          'data': [p.name for p in sorted((ROOT / 'web/data').glob('*.json'))]}}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    print('saved', args.out)


if __name__ == '__main__':
    main()
