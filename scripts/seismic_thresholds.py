# -*- coding: utf-8 -*-
"""导出 EQTransformer 开发集逐窗峰值（原版/候选），供工作台按任意阈值重算命中率与背景超阈。
不修改科研数据；只读数据、只读权重，输出 JSON。
"""
import json, time
from pathlib import Path
import numpy as np
import torch

ROOT = Path('/public/songyc/projects/seismology/eqt_work/tl_luding')
DATA = ROOT / 'datasets/official_clean_days.npz'
BENCH = ROOT / 'transfer_bench_20261230'
CAND = BENCH / 'run1/final.pt'
OUT = BENCH / 'export/thresholds.json'


def load_model(cand=None):
    from seisbench.models import EQTransformer
    m = EQTransformer.from_pretrained('original')
    if cand:
        m.load_state_dict(torch.load(str(cand), map_location='cpu'))
    m.eval()
    return m


def normalize(x):
    x = x - x.mean(axis=-1, keepdims=True)
    return (x / np.maximum(x.std(axis=-1, keepdims=True), 1e-8)).astype(np.float32)


@torch.no_grad()
def scan(model, x, idx, batch=16):
    out_p, out_s = [], []
    for i in range(0, len(idx), batch):
        j = idx[i:i + batch]
        xt = torch.from_numpy(normalize(x[j]))
        _, p, s = model(xt, logits=True)
        prob_p = torch.sigmoid(p).numpy()
        prob_s = torch.sigmoid(s).numpy()
        out_p.append(prob_p)
        out_s.append(prob_s)
    P = np.concatenate(out_p, 0)
    S = np.concatenate(out_s, 0)
    return P, S


def peaks(curve):
    pos = curve.argmax(axis=1)
    prob = curve[np.arange(len(curve)), pos]
    return pos.astype(int), prob.astype(float)


def main():
    d = np.load(DATA)
    x, arr, val, groups, sts = d['x'], d['arrivals'], d['val'], d['groups'], d['stations']
    dev = np.flatnonzero(val)
    meta = {
        'model': 'eqtransformer', 'n_dev': int(len(dev)), 'window': 6000, 'sr': 100,
        'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'note': '逐窗峰值：argmax 位置的采样下标与概率；阈值命中=峰值概率≥阈值且 |峰值位置-参考|≤容差；背景窗=max(P,S) 峰值≥阈值计 1 次',
    }
    rows = []
    for i in dev:
        rows.append({
            'idx': int(i), 'event': str(groups[i]), 'station': str(sts[i]),
            'P': int(arr[i, 0]), 'S': int(arr[i, 1]),
        })
    out = {'meta': meta, 'rows': rows, 'weights': {}}
    for wname, cand in (('original', None), ('candidate', CAND)):
        model = load_model(cand)
        P, S = scan(model, x, dev)
        pp, pv = peaks(P)
        sp, sv = peaks(S)
        out['weights'][wname] = {
            'P_pos': pp.tolist(), 'P_prob': [round(float(v), 5) for v in pv],
            'S_pos': sp.tolist(), 'S_prob': [round(float(v), 5) for v in sv],
        }
        print('scanned', wname, flush=True)
        del model
    OUT.write_text(json.dumps(out, ensure_ascii=False))
    print('WROTE', OUT, OUT.stat().st_size, flush=True)


if __name__ == '__main__':
    main()
