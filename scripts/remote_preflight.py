# -*- coding: utf-8 -*-
"""sjg 只读预检：数据/权重/设备/入口/资源/分组泄漏。输出一份 JSON。"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

BENCH = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230')
DATA = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/datasets/official_clean_days.npz')
WEIGHTS = {'phasenet': {'original': None, 'candidate': BENCH / 'weights/phasenet_luding_v1.pt'},
           'eqtransformer': {'original': None, 'candidate': BENCH / 'run1/final.pt'}}
EXE = {'phasenet': BENCH / 'remote_train.py', 'eqtransformer': BENCH / 'remote_train.py'}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='eqtransformer')
    ap.add_argument('--weight', default='original')
    ap.add_argument('--accept', type=int, default=0)
    args = ap.parse_args()
    out = {'ok': True, 'errors': [], 'warnings': [], 'checks': [], 'host': os.uname().nodename,
           'python': sys.version.split()[0], 'pythonExe': sys.executable}

    def err(m):
        out['errors'].append(m); out['ok'] = False

    def warn(m):
        out['warnings'].append(m)

    def chk(m):
        out['checks'].append(m)

    try:
        import numpy as np
        import torch
        import seisbench
        out['torch'] = torch.__version__
        out['cuda'] = bool(torch.cuda.is_available())
        out['cudaVersion'] = torch.version.cuda
        out['seisbench'] = seisbench.__version__
        chk('环境：Python %s · torch %s (CUDA %s) · seisbench %s' % (out['python'], out['torch'], out.get('cudaVersion'), out['seisbench']))
        if not out['cuda']:
            err('torch 未见可用 CUDA')
    except Exception as e:  # noqa
        return print(json.dumps({'ok': False, 'errors': ['import 失败: %s' % e]}, ensure_ascii=False))

    # 数据
    if not DATA.exists():
        err('数据文件不存在：%s' % DATA)
    else:
        try:
            out['data'] = {'path': str(DATA), 'bytes': DATA.stat().st_size}
            if args.accept:
                d = np.load(DATA)
                x = d['x']; arr = d['arrivals']; val = d['val']; groups = d['groups']; sts = d['stations']
                train_i = np.flatnonzero(~val); dev_i = np.flatnonzero(val)
                g_tr = set(groups[train_i].tolist()); g_dv = set(groups[dev_i].tolist())
                s_tr = set(sts[train_i].tolist()); s_dv = set(sts[dev_i].tolist())
                neg = (arr < 0).all(axis=1)
                out['data'].update({
                    'representativeKey': 'x', 'representativeValue': 'ok',
                })
            else:
                d = np.load(DATA, mmap_mode='r')
                x = d['x']; arr = d['arrivals']; val = d['val']; groups = d['groups']; sts = d['stations']
                train_i = np.flatnonzero(np.asarray(val) == 0); dev_i = np.flatnonzero(np.asarray(val) == 1)
                g_tr = set(np.asarray(groups)[train_i].tolist()); g_dv = set(np.asarray(groups)[dev_i].tolist())
                s_tr = set(np.asarray(sts)[train_i].tolist()); s_dv = set(np.asarray(sts)[dev_i].tolist())
                arr = np.asarray(arr[dev_i]); neg = (arr < 0).all(axis=1)
            overlap = sorted(g_tr & g_dv)
            out['data'].update({
                'sha256': sha256_file(DATA), 'shape': [int(v) for v in x.shape], 'dtype': str(x.dtype),
                'devCount': int(len(dev_i)), 'trainCount': int(len(train_i)),
                'kinds': {'P': int((arr[:, 0] >= 0).sum()), 'S': int((arr[:, 1] >= 0).sum()), 'both': int(((arr[:, 0] >= 0) & (arr[:, 1] >= 0)).sum()), 'bg': int(neg.sum())},
                'groupOverlap': len(overlap), 'stationOverlap': len(s_tr & s_dv),
                'groupTrain': len(g_tr), 'groupDev': len(g_dv),
            })
            chk('数据：x%s · 训练 %d / 开发 %d · P %d / S %d / 双相 %d / 背景 %d' % (
                [int(v) for v in x.shape], len(train_i), len(dev_i), out['data']['kinds']['P'], out['data']['kinds']['S'],
                out['data']['kinds']['both'], out['data']['kinds']['bg']))
            if [int(v) for v in x.shape] != [5998, 3, 6000]:
                err('数据形状异常：期望 [5998, 3, 6000]，实际 %s' % [int(v) for v in x.shape])
            if out['data']['groupOverlap'] > 0:
                err('分组泄漏：训练/开发共享事件组 %d 个（%s）' % (len(overlap), overlap[:5]))
            else:
                chk('分组检查：训练/开发事件组无交集（训练组 %d / 开发组 %d）' % (len(g_tr), len(g_dv)))
            if out['data']['stationOverlap'] > 0:
                warn('站点重叠：%d 个台站同时出现在训练与开发（仅记录，不判泄漏）' % len(s_tr & s_dv))
            if out['data']['devCount'] != 650:
                err('开发集窗数 %d ≠ 650' % out['data']['devCount'])
        except Exception as e:  # noqa
            err('数据加载失败：%s' % e)

    # 权重
    out['weights'] = {}
    w = WEIGHTS[args.model]
    for kind, p in w.items():
        if p is None:
            out['weights'][kind] = {'path': 'seisbench original (在线标签)', 'exists': True, 'sha256': ''}
        elif Path(p).exists():
            out['weights'][kind] = {'path': str(p), 'exists': True, 'sha256': sha256_file(p), 'bytes': Path(p).stat().st_size}
            chk('权重：%s %s sha %s…' % (kind, Path(p).name, out['weights'][kind]['sha256'][:12]))
        else:
            out['weights'][kind] = {'path': str(p), 'exists': False}
            err('权重不存在：%s' % p)

    # 入口
    exe = EXE[args.model]
    out['entry'] = {'path': str(exe), 'exists': exe.exists(), 'sha256': sha256_file(exe) if exe.exists() else ''}
    if not exe.exists():
        err('训练入口不存在：%s' % exe)
    else:
        chk('入口：remote_train.py sha %s…' % out['entry']['sha256'][:12])

    # GPU
    gpus = []
    try:
        o = subprocess.run(['nvidia-smi', '--query-gpu=index,name,memory.used,memory.total,utilization.gpu', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=10).stdout
        for line in o.strip().splitlines():
            p = [x.strip() for x in line.split(',')]
            if len(p) >= 5:
                gpus.append({'index': int(p[0]), 'name': p[1], 'usedMB': int(p[2]), 'totalMB': int(p[3]), 'utilPct': int(p[4])})
    except Exception as e:  # noqa
        err('nvidia-smi 失败：%s' % e)
    out['gpus'] = gpus
    free = [g for g in gpus if g['usedMB'] < 4000 and g['utilPct'] < 20]
    if not gpus:
        err('未发现 GPU')
    elif not free:
        warn('无空闲 GPU（used<4GB 且 util<20%%）；当前最空 %s' % (min(gpus, key=lambda g: g['usedMB']) if gpus else None))
    else:
        pick = min(free, key=lambda g: (g['usedMB'], g['utilPct'], g['index']))
        out['gpuPick'] = pick
        chk('设备：%d 张 GPU，空闲 %d 张；预选 GPU%s %s（已用 %d/%d MB，util %d%%）' % (
            len(gpus), len(free), pick['index'], pick['name'], pick['usedMB'], pick['totalMB'], pick['utilPct']))
    # 磁盘与输出
    du = shutil.disk_usage(str(BENCH))
    out['disk'] = {'path': str(BENCH), 'freeGB': round(du.free / 1e9, 1), 'totalGB': round(du.total / 1e9, 1)}
    if du.free < 2e9:
        err('磁盘余量不足 2GB')
    out['outBase'] = {'accept': str(BENCH / 'accept_runs'), 'formal': str(BENCH / 'train_runs')}
    for k, p in out['outBase'].items():
        Path(p).mkdir(parents=True, exist_ok=True)
        okw = os.access(p, os.W_OK)
        out['outBase'][k] = {'path': p, 'writable': okw}
        if not okw:
            err('输出目录不可写：%s' % p)
    out['running'] = []
    try:
        o = subprocess.run(['pgrep', '-af', 'remote_train.py'], capture_output=True, text=True, timeout=5).stdout.strip()
        for line in o.splitlines():
            if line.strip():
                out['running'].append(line[:200])
        if out['running']:
            warn('远端已有 remote_train.py 进程在运行（%d 个），资源按实际 GPU 余量判断' % len(out['running']))
    except Exception:
        pass
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main()
