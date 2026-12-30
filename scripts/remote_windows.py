# -*- coding: utf-8 -*-
"""在 sjg 为 650 个开发窗生成按需读取的绘图数据（int8 量化）：

  windows/<model>/index.json      650 窗元数据 + 两权重峰位/峰值（全分辨率）
  windows/<model>/<i>.json        第 i 个开发窗：波形（保峰 int8）+ P/S(/D/N) 概率曲线（500 箱 uint8）

按模型口径：EQTransformer = ZNE 6000 点；PhaseNet = ENZ 3001 点（从 60s 窗偏移 500 起裁窗）。
不复制原始 float 波形（int8 量化 + 每通道 scale 可复核峰位）。
"""
import argparse
import base64
import hashlib
import json
import time
from pathlib import Path

import numpy as np
import torch

BENCH = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230')
DATA = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/datasets/official_clean_days.npz')
WEIGHTS = {
    'eqtransformer': {'original': None, 'candidate': BENCH / 'run1/final.pt'},
    'phasenet': {'original': None, 'candidate': BENCH / 'weights/phasenet_luding_v1.pt'},
}


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def b64(arr):
    return base64.b64encode(arr.tobytes()).decode('ascii')


def qwave(wave):
    """(C,T) float → int8 + 每通道 scale（保峰：除以 max|v|）。"""
    sc = np.maximum(np.abs(wave).max(axis=1), 1e-6)
    q = np.clip(np.round(wave / sc[:, None] * 127.0), -127, 127).astype(np.int8)
    return q, [round(float(v), 5) for v in sc]


def qprob(p):
    return np.clip(np.round(p * 255.0), 0, 255).astype(np.uint8)


def downsample(arr, bins=500):
    n = arr.shape[-1]
    edges = np.linspace(0, n, bins + 1).astype(int)
    out = np.empty(bins)
    for i in range(bins):
        a, b = int(edges[i]), max(int(edges[i + 1]), int(edges[i]) + 1)
        out[i] = arr[a:min(b, n)].mean()
    return out


def build(kind):
    from seisbench.models import PhaseNet, EQTransformer
    models = {}
    for wname, path in WEIGHTS[kind].items():
        m = PhaseNet.from_pretrained('original') if kind == 'phasenet' else EQTransformer.from_pretrained('original')
        if path is not None:
            sd = torch.load(str(path), map_location='cpu', weights_only=True)
            if isinstance(sd, dict) and 'state_dict' in sd:
                sd = sd['state_dict']
            m.load_state_dict(sd, strict=True)
        m.eval()
        models[wname] = m
    return models


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True, choices=['phasenet', 'eqtransformer'])
    ap.add_argument('--out', default=str(BENCH / 'windows'))
    ap.add_argument('--batch', type=int, default=16)
    ap.add_argument('--device', default='cuda')
    args = ap.parse_args()
    kind = args.model
    dev = args.device if torch.cuda.is_available() else 'cpu'
    out = Path(args.out) / kind
    out.mkdir(parents=True, exist_ok=True)

    th = json.loads((BENCH / 'export' / 'thresholds.json').read_text(encoding='utf-8'))
    rows = th['rows']
    d = np.load(DATA)
    x_all = d['x']
    idxs = np.array([int(r['idx']) for r in rows])
    if kind == 'phasenet':
        x_in = np.ascontiguousarray(x_all[idxs][:, :, 500:3501][:, [2, 1, 0], :])
        off = -500
    else:
        x_in = np.ascontiguousarray(x_all[idxs])
        off = 0
    T = x_in.shape[-1]
    mu = x_in.mean(axis=2, keepdims=True)
    sdv = x_in.std(axis=2, keepdims=True)
    xn = ((x_in - mu) / np.maximum(sdv, 1e-8)).astype(np.float32)

    models = build(kind)
    ws_meta = {}
    for wname, path in WEIGHTS[kind].items():
        p = Path.home() / ('.seisbench/models/v3/%s/original.pt.%s' % (kind, 'v2' if kind == 'phasenet' else 'v3'))
        ws_meta[wname] = {'sha256': sha256_file(path) if path else (sha256_file(p) if p.exists() else ''),
                          'path': str(path) if path else 'seisbench original'}

    # 批量前向
    probs = {w: {k: np.empty((len(rows), T), dtype=np.float32) for k in (('D', 'P', 'S') if kind == 'eqtransformer' else ('N', 'P', 'S'))} for w in models}
    with torch.inference_mode():
        for wname, m in models.items():
            m = m.to(dev)
            for i in range(0, len(rows), args.batch):
                b = torch.from_numpy(xn[i:i + args.batch]).to(dev)
                o = m(b)
                if kind == 'phasenet':
                    # SeisBench PhaseNet 默认输出已做 softmax（N,P,S）
                    p = o.cpu().numpy()
                    probs[wname]['N'][i:i + len(p)] = p[:, 0]
                    probs[wname]['P'][i:i + len(p)] = p[:, 1]
                    probs[wname]['S'][i:i + len(p)] = p[:, 2]
                else:
                    # SeisBench EQTransformer 默认输出已做 sigmoid（D,P,S）
                    det, pp, ss = [t.cpu().numpy() for t in o]
                    probs[wname]['D'][i:i + len(det)] = det
                    probs[wname]['P'][i:i + len(pp)] = pp
                    probs[wname]['S'][i:i + len(ss)] = ss
                if (i // args.batch) % 10 == 0:
                    print('fwd', wname, i, '/', len(rows), flush=True)
            m.to('cpu')
            torch.cuda.empty_cache() if torch.cuda.is_available() else None

    meta = {'model': kind, 'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'weights': ws_meta, 'n': len(rows), 'sr': 100, 'len': int(T),
            'channels': 'ENZ' if kind == 'phasenet' else 'ZNE', 'cropOffset': off,
            'quant': {'wave': 'int8 * scale/127', 'prob': 'uint8/255', 'probBins': 500},
            'note': '由 sjg 真实模型 eval 前向生成；峰位为全分辨率 argmax，概率显示曲线 500 箱均值',
            'windows': []}
    for i, r in enumerate(rows):
        idx = int(r['idx'])
        P = int(r['P']) + off if int(r['P']) >= 0 else -1
        S = int(r['S']) + off if int(r['S']) >= 0 else -1
        if P < 0 and int(r['P']) >= 0:
            P = -1
        if S < 0 and int(r['S']) >= 0:
            S = -1
        if not (0 <= P < T):
            P = -1
        if not (0 <= S < T):
            S = -1
        bg = (int(r['P']) < 0 and int(r['S']) < 0)
        raw = x_all[idx].astype(np.float32)
        if kind == 'phasenet':
            raw = raw[:, 500:3501][[2, 1, 0], :]
        q, sc = qwave(raw)
        wmeta = {}
        wp = {}
        for wname in models:
            entry = {'D': None}
            peaks = {}
            for ph in ('P', 'S'):
                arr = probs[wname][ph][i]
                pos = int(arr.argmax()); val = float(arr[pos])
                peaks[ph] = [pos, round(val, 5)]
                entry[ph] = b64(qprob(downsample(arr)))
            if kind == 'eqtransformer':
                arr = probs[wname]['D'][i]
                pos = int(arr.argmax()); peaks['D'] = [pos, round(float(arr[pos]), 5)]
                entry['D'] = b64(qprob(downsample(arr)))
            else:
                arr = probs[wname]['N'][i]
                peaks['N'] = [int(arr.argmax()), round(float(arr.max()), 5)]
                entry['N'] = b64(qprob(downsample(arr)))
            wp[wname] = entry
            wmeta[wname] = peaks
        win = {'i': i, 'idx': idx, 'P': P, 'S': S, 'bg': bg, 'wave': [b64(q[c]) for c in range(q.shape[0])], 'scale': sc,
               'probs': wp, 'peaks': wmeta}
        (out / ('%d.json' % i)).write_text(json.dumps(win, separators=(',', ':')), encoding='utf-8')
        meta['windows'].append({'i': i, 'idx': idx,
                                'station': r.get('station'), 'event': r.get('event'),
                                'P': P, 'S': S, 'bg': bg,
                                'peaks': wmeta, 'kind': ('bg' if bg else ('both' if (P >= 0 and S >= 0) else ('p_only' if P >= 0 else 's_only')))})
        if i % 50 == 0:
            print('win', i, '/', len(rows), flush=True)
    (out / 'index.json').write_text(json.dumps(meta, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    print('DONE', kind, len(rows), 'channels', meta['channels'], 'len', T, flush=True)


if __name__ == '__main__':
    main()
