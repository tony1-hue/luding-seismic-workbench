# -*- coding: utf-8 -*-
"""从 sjg 上真实加载 PhaseNet / EQTransformer 权重，导出：
   - 真实模块层级（按 forward hook 记录调用顺序与输入输出形状）
   - 真实参数量、可训练状态、BN 统计量
   - 三个开发集样本上的逐叶子模块激活摘要（均值/方差/峰/稀疏度/48 点时间序列）
   - P/S(/D) 概率曲线与峰值
   - 原版 vs 候选 的逐模块参数差
输出到 OUT 目录，由本机工作台读取。
"""
import argparse, hashlib, json, os, sys, time
from pathlib import Path

import numpy as np
import torch

ROOT = Path('/public/songyc/projects/seismology/eqt_work/tl_luding')
DATA = ROOT / 'datasets/official_clean_days.npz'
BENCH = ROOT / 'transfer_bench_20261230'


def sha256_file(p, limit=None):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def shapes_of(v):
    """递归找第一个 tensor 的形状。"""
    if torch.is_tensor(v):
        return [int(s) for s in v.shape]
    if isinstance(v, (tuple, list)):
        for x in v:
            s = shapes_of(x)
            if s:
                return s
        return None
    if isinstance(v, dict):
        for x in v.values():
            s = shapes_of(x)
            if s:
                return s
    return None


def first_tensor(v):
    if torch.is_tensor(v):
        return v
    if isinstance(v, (tuple, list)):
        for x in v:
            t = first_tensor(x)
            if t is not None:
                return t
    return None


def pool_series(s, bins=48):
    n = len(s)
    if n == 0:
        return [0.0] * bins
    edges = np.linspace(0, n, bins + 1).astype(int)
    out = []
    for i in range(bins):
        a, b = int(edges[i]), max(int(edges[i + 1]), int(edges[i]) + 1)
        b = min(b, n)
        seg = s[a:b]
        out.append(float(np.mean(seg)) if seg.size else 0.0)
    return out


def summarize(t, bins=48):
    a = t.detach().float().cpu().numpy()
    flat = a.reshape(-1, a.shape[-1]) if a.ndim >= 2 else a.reshape(1, -1)
    s = flat.mean(axis=0)
    ser = pool_series(s, bins)
    # 真实特征热力图：最多 16 个通道 × 16 个时间分箱（通道均值）
    ch = min(flat.shape[0], 16)
    tb = 16
    edges = np.linspace(0, flat.shape[1], tb + 1).astype(int)
    heat = []
    for r in range(ch):
        row = []
        for k in range(tb):
            lo, hi = int(edges[k]), max(int(edges[k + 1]), int(edges[k]) + 1)
            seg = flat[r, lo:min(hi, flat.shape[1])]
            row.append(round(float(seg.mean()) if seg.size else 0.0, 3))
        heat.append(row)
    return {
        'mean': round(float(flat.mean()), 4),
        'std': round(float(flat.std()), 4),
        'max': round(float(flat.max()), 4),
        'min': round(float(flat.min()), 4),
        'sparsity': round(float((np.abs(flat) < 1e-6).mean()), 4),
        'peak': round(float(np.abs(flat).max()), 4),
        'series': [round(v, 3) for v in ser],
        'heat': heat, 'heatChannels': int(ch), 'heatBins': int(tb),
    }


def downsample(arr, bins=500):
    n = arr.shape[-1]
    edges = np.linspace(0, n, bins + 1).astype(int)
    out = []
    for i in range(bins):
        a, b = int(edges[i]), max(int(edges[i + 1]), int(edges[i]) + 1)
        b = min(b, n)
        out.append(float(arr[a:b].mean()))
    return [round(v, 4) for v in out]


def build_model(kind, weight, weight_path):
    from seisbench.models import PhaseNet, EQTransformer
    # 两种权重共用同一份“从 original 预训练构造”的结构（EQTransformer original 为
    # original_compatible='conservative'，候选权重即在该结构上训练，key 才一致）
    if kind == 'phasenet':
        m = PhaseNet.from_pretrained('original')
    else:
        m = EQTransformer.from_pretrained('original')
    if weight != 'original':
        sd = torch.load(str(weight_path), map_location='cpu')
        if isinstance(sd, dict) and 'state_dict' in sd:
            sd = sd['state_dict']
        missing, unexpected = m.load_state_dict(sd, strict=False)
        if missing or unexpected:
            raise RuntimeError('state_dict mismatch missing=%s unexpected=%s' % (missing[:5], unexpected[:5]))
    m.eval()
    return m


def block_defs(kind):
    if kind == 'phasenet':
        blocks = [
            {'id': 'input', 'label': '输入波形', 'sub': '3 × 3001 · 100 Hz · ENZ', 'col': 0, 'leaves': [], 'virtual': True},
            {'id': 'inc', 'label': '输入卷积', 'sub': 'Conv1d 3→8 + BN', 'col': 0, 'leaves': ['inc', 'in_bn']},
        ]
        for i in range(5):
            if i < 4:
                leaves = ['down_branch.%d.%d' % (i, j) for j in range(4)]
                sub = 'Conv %d→%d · 步长 4' % (8 * 2 ** i, 8 * 2 ** (i + 1))
            else:
                leaves = ['down_branch.4.0', 'down_branch.4.1']
                sub = '瓶颈 128 通道'
            blocks.append({'id': 'down%d' % i, 'label': 'Down %d' % i, 'sub': sub, 'col': 1, 'leaves': leaves})
        for i in range(4):
            leaves = ['up_branch.%d.%d' % (i, j) for j in range(4)]
            blocks.append({'id': 'up%d' % i, 'label': 'Up %d' % i, 'sub': '反卷积 + 跳连拼接', 'col': 2, 'leaves': leaves})
        blocks.append({'id': 'out', 'label': '输出头', 'sub': '1×1 Conv → N/P/S', 'col': 3, 'leaves': ['out', 'softmax']})
        edges = [
            {'from': 'input', 'to': 'inc', 'kind': 'flow'},
            {'from': 'inc', 'to': 'down0', 'kind': 'flow'},
            {'from': 'down0', 'to': 'down1', 'kind': 'flow'},
            {'from': 'down1', 'to': 'down2', 'kind': 'flow'},
            {'from': 'down2', 'to': 'down3', 'kind': 'flow'},
            {'from': 'down3', 'to': 'down4', 'kind': 'flow'},
            {'from': 'down4', 'to': 'up0', 'kind': 'flow'},
            {'from': 'up0', 'to': 'up1', 'kind': 'flow'},
            {'from': 'up1', 'to': 'up2', 'kind': 'flow'},
            {'from': 'up2', 'to': 'up3', 'kind': 'flow'},
            {'from': 'up3', 'to': 'out', 'kind': 'flow'},
            {'from': 'down3', 'to': 'up0', 'kind': 'skip', 'label': '跳连 1/2'},
            {'from': 'down2', 'to': 'up1', 'kind': 'skip', 'label': '跳连 1/4'},
            {'from': 'down1', 'to': 'up2', 'kind': 'skip', 'label': '跳连 1/8'},
            {'from': 'down0', 'to': 'up3', 'kind': 'skip', 'label': '跳连 1/16'},
        ]
        columns = [
            {'id': 'c0', 'title': '输入', 'blocks': ['input', 'inc']},
            {'id': 'c1', 'title': '编码主干下采样 ↓', 'blocks': ['down0', 'down1', 'down2', 'down3', 'down4']},
            {'id': 'c2', 'title': '解码上采样 ↑', 'blocks': ['up0', 'up1', 'up2', 'up3']},
            {'id': 'c3', 'title': '输出', 'blocks': ['out']},
        ]
        return blocks, edges, columns

    # EQTransformer
    enc_leaves = ['encoder.convs.%d' % i for i in range(7)] + ['encoder.pools.%d' % i for i in range(7)]
    res_leaves = []
    for k in range(8):
        res_leaves += ['res_cnn_stack.members.%d.%s' % (k, x) for x in ('norm1', 'conv1', 'norm2', 'conv2')]
    bilstm_leaves = []
    for k in range(3):
        bilstm_leaves += ['bi_lstm_stack.members.%d.%s' % (k, x) for x in ('lstm.cell_f', 'lstm.cell_b', 'conv', 'norm')]
    tr_leaves = []
    for t in ('transformer_d0', 'transformer_d'):
        tr_leaves += [t + '.attention', t + '.norm1', t + '.ff.lin1', t + '.ff.lin2', t + '.norm2']
    det_leaves = ['decoder_d.upsample'] + ['decoder_d.convs.%d' % i for i in range(8)] + ['conv_d']
    p_leaves = ['pick_lstms.0.cell_f', 'pick_attentions.0', 'pick_decoders.0.upsample'] + \
               ['pick_decoders.0.convs.%d' % i for i in range(8)] + ['pick_convs.0']
    s_leaves = ['pick_lstms.1.cell_f', 'pick_attentions.1', 'pick_decoders.1.upsample'] + \
               ['pick_decoders.1.convs.%d' % i for i in range(8)] + ['pick_convs.1']
    blocks = [
        {'id': 'input', 'label': '输入波形', 'sub': '3 × 6000 · 100 Hz · ZNE', 'col': 0, 'leaves': [], 'virtual': True},
        {'id': 'encoder', 'label': 'Encoder', 'sub': 'Conv+MaxPool ×7', 'col': 1, 'leaves': enc_leaves},
        {'id': 'res', 'label': 'ResCNN', 'sub': '8 × 残差卷积块', 'col': 2, 'leaves': res_leaves, 'residual': True},
        {'id': 'bilstm', 'label': 'BiLSTM', 'sub': '双向 LSTM ×3', 'col': 3, 'leaves': bilstm_leaves},
        {'id': 'transformer', 'label': 'Transformer', 'sub': '自注意力 ×2（残差）', 'col': 4, 'leaves': tr_leaves, 'residual': True},
        {'id': 'det', 'label': 'Detection 头', 'sub': 'Decoder → D', 'col': 5, 'leaves': det_leaves},
        {'id': 'p', 'label': 'P 分支', 'sub': 'LSTM·Attn·Decoder', 'col': 5, 'leaves': p_leaves},
        {'id': 's', 'label': 'S 分支', 'sub': 'LSTM·Attn·Decoder', 'col': 5, 'leaves': s_leaves},
    ]
    edges = [
        {'from': 'input', 'to': 'encoder', 'kind': 'flow'},
        {'from': 'encoder', 'to': 'res', 'kind': 'flow'},
        {'from': 'res', 'to': 'bilstm', 'kind': 'flow'},
        {'from': 'bilstm', 'to': 'transformer', 'kind': 'flow'},
        {'from': 'transformer', 'to': 'det', 'kind': 'flow'},
        {'from': 'transformer', 'to': 'p', 'kind': 'flow'},
        {'from': 'transformer', 'to': 's', 'kind': 'flow'},
        {'from': 'res', 'to': 'res', 'kind': 'residual', 'label': '块内残差'},
        {'from': 'transformer', 'to': 'transformer', 'kind': 'residual', 'label': '注意力/前馈残差'},
    ]
    columns = [
        {'id': 'c0', 'title': '输入', 'blocks': ['input']},
        {'id': 'c1', 'title': '共享编码主干', 'blocks': ['encoder', 'res', 'bilstm', 'transformer']},
        {'id': 'c2', 'title': '输出分支', 'blocks': ['det', 'p', 's']},
    ]
    return blocks, edges, columns


def pick_samples(d):
    x, arr, val, groups, sts = d['x'], d['arrivals'], d['val'], d['groups'], d['stations']
    dev = np.flatnonzero(val)
    has_p = arr[dev, 0] >= 0
    has_s = arr[dev, 1] >= 0
    both = dev[has_p & has_s]
    p_only = dev[has_p & ~has_s]
    s_only = dev[~has_p & has_s]
    bg = dev[~(has_p | has_s)]
    picks = []
    picks.append(('event_both', int(both[0]) if len(both) else None))
    picks.append(('event_p_only', int(p_only[0]) if len(p_only) else None))
    picks.append(('event_s_only', int(s_only[0]) if len(s_only) else None))
    picks.append(('background', int(bg[0]) if len(bg) else None))
    out = []
    for kind, idx in picks:
        if idx is None:
            continue
        g = str(groups[idx]); sta = str(sts[idx])
        out.append({
            'id': '%s-%s-%d' % (kind, sta, idx),
            'kind': kind,
            'index': idx,
            'station': sta,
            'eventId': g,
            'split': 'dev',
            'arrivals': {'P': int(arr[idx, 0]), 'S': int(arr[idx, 1])},
        })
    return out


def model_input(x_raw, kind):
    """返回 (name, normalized tensor, offsets)：模型口径的输入与标签偏移。
    x_raw: (3, 6000) Z,N,E 原始。
    """
    if kind == 'phasenet':
        seg = x_raw[:, 500:3501][[2, 1, 0], :]   # ENZ
        offset = -500
    else:
        seg = x_raw
        offset = 0
    seg = seg.astype(np.float32)
    mu = seg.mean(axis=1, keepdims=True)
    sd = seg.std(axis=1, keepdims=True)
    seg = (seg - mu) / np.maximum(sd, 1e-8)
    return seg, offset


def run(model, x_norm, kind):
    names = [n for n, m in model.named_modules() if n and len(list(m.children())) == 0]
    rec_in, rec_out, rec_order, act = {}, {}, [], {}
    handles = []

    def make(n):
        def pre(mod, inp):
            if n not in rec_in:
                rec_in[n] = shapes_of(inp[0]) if inp else None

        def post(mod, inp, out):
            rec_out[n] = shapes_of(out)
            t = first_tensor(out)
            if t is not None:
                act[n] = summarize(t)
            if n not in rec_order:
                rec_order.append(n)

        return pre, post

    for n in names:
        mod = dict(model.named_modules())[n]
        pre, post = make(n)
        handles.append(mod.register_forward_pre_hook(pre))
        handles.append(mod.register_forward_hook(post))
    with torch.no_grad():
        x = torch.from_numpy(x_norm).unsqueeze(0)
        out = model(x)
    for h in handles:
        h.remove()
    if kind == 'phasenet':
        probs = out[0].cpu().numpy()          # (3, 3001) N,P,S
        curves = {'N': probs[0], 'P': probs[1], 'S': probs[2]}
    else:
        probs = [o[0].cpu().numpy() for o in out]  # D,P,S
        curves = {'D': probs[0], 'P': probs[1], 'S': probs[2]}
    res = {
        'order': rec_order,
        'in': rec_in,
        'out': rec_out,
        'act': act,
        'probs': {k: downsample(v, 500) for k, v in curves.items()},
        'peaks': {},
    }
    for k, v in curves.items():
        i = int(np.argmax(v))
        res['peaks'][k] = {'idx': i, 'value': round(float(v[i]), 4),
                           'idx_down': int(round(i / max(1, len(v) - 1) * 499))}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(BENCH / 'export'))
    ap.add_argument('--pn-weights', default=str(BENCH / 'weights/phasenet_luding_v1.pt'))
    ap.add_argument('--eqt-weights', default=str(BENCH / 'run1/final.pt'))
    ap.add_argument('--device', default='cpu')
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    d = np.load(DATA)
    samples = pick_samples(d)
    print('samples:', [(s['id'], s['arrivals']) for s in samples], flush=True)

    manifest = {
        'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'host': os.uname().nodename,
        'device': args.device,
        'dataset': {
            'path': str(DATA),
            'sha256': sha256_file(DATA),
            'bytes': DATA.stat().st_size,
            'shape': list(d['x'].shape),
            'train': int((~d['val']).sum()),
            'dev': int(d['val'].sum()),
            'channels': 'Z,N,E',
            'sr': 100,
            'note': 'official_clean_days.npz：按事件分组（groups 列）划分 train/dev，交叉组重叠=0',
        },
        'weights': {},
        'models': [],
    }

    # 权重文件摘要
    wt = {
        'phasenet': {
            'original': Path.home() / '.seisbench/models/v3/phasenet/original.pt.v2',
            'candidate': Path(args.pn_weights),
        },
        'eqtransformer': {
            'original': Path.home() / '.seisbench/models/v3/eqtransformer/original.pt.v3',
            'candidate': Path(args.eqt_weights),
        },
    }
    for kind, ws in wt.items():
        manifest['weights'][kind] = {}
        for w, p in ws.items():
            if not p.exists():
                raise SystemExit('缺少权重文件: %s' % p)
            manifest['weights'][kind][w] = {
                'path': str(p), 'bytes': p.stat().st_size, 'sha256': sha256_file(p),
            }

    # 样本波形（按模型口径预处理后的归一化显示波形）
    xs = []
    for s in samples:
        raw = d['x'][s['index']].astype(np.float32)   # (3,6000) Z,N,E
        entry = {'id': s['id'], 'kind': s['kind'], 'station': s['station'], 'eventId': s['eventId'],
                 'split': s['split'], 'sr': 100, 'arrivals': s['arrivals'], 'rawShape': [3, 6000]}
        for kind in ('phasenet', 'eqtransformer'):
            seg, off = model_input(raw, kind)
            entry[kind] = {
                'shape': list(seg.shape),
                'channels': ['E', 'N', 'Z'] if kind == 'phasenet' else ['Z', 'N', 'E'],
                'wave': [[round(float(v), 3) for v in ch] for ch in seg],
                'arrivals': {
                    'P': (s['arrivals']['P'] + off) if 0 <= s['arrivals']['P'] + off < seg.shape[1] else -1,
                    'S': (s['arrivals']['S'] + off) if s['arrivals']['S'] >= 0 and 0 <= s['arrivals']['S'] + off < seg.shape[1] else -1,
                },
            }
        xs.append(entry)
    (out / 'samples.json').write_text(json.dumps({'samples': xs}, ensure_ascii=False))

    for kind, label in (('phasenet', 'PhaseNet'), ('eqtransformer', 'EQTransformer')):
        blocks, edges, columns = block_defs(kind)
        model_meta = {'id': kind, 'name': label,
                      'inputShape': [1, 3, 3001] if kind == 'phasenet' else [1, 3, 6000],
                      'window': 3001 if kind == 'phasenet' else 6000,
                      'channels': ['E', 'N', 'Z'] if kind == 'phasenet' else ['Z', 'N', 'E'],
                      'weights': {}}
        feats = {'model': kind, 'weights': {}}
        leaf_index = None
        for wname in ('original', 'candidate'):
            wpath = wt[kind][wname]
            model = build_model(kind, wname, wpath)
            params_total = sum(p.numel() for p in model.parameters())
            trainable_total = sum(p.numel() for p in model.parameters() if p.requires_grad)
            state = {n: t.detach().float().cpu().clone() for n, t in model.state_dict().items()}
            leaf_index = {}
            leaf_names = []
            for n, mod in model.named_modules():
                if not n or len(list(mod.children())) > 0:
                    continue
                ps = list(mod.parameters(recurse=False))
                leaf_index[n] = {
                    'name': n,
                    'type': type(mod).__name__,
                    'params': int(sum(p.numel() for p in ps)),
                    'trainable': bool(all(p.requires_grad for p in ps)) if ps else False,
                    'hasParams': bool(ps),
                    'frozen': bool(ps) and not any(p.requires_grad for p in ps),
                }
                leaf_names.append(n)
            model_meta['weights'][wname] = {
                'totalParams': int(params_total), 'trainableParams': int(trainable_total),
                'leafCount': len(leaf_names), 'file': manifest['weights'][kind][wname],
            }
            run_feats = {}
            for s, sx in zip(samples, xs):
                seg = np.array(sx[kind]['wave'], dtype=np.float32)
                # 模型口径：per-channel z-score（与 offfix/eval 一致），显示波形同口径
                r = run(model, seg, kind)
                run_feats[s['id']] = {'leaves': {}, 'probs': r['probs'], 'peaks': r['peaks'],
                                      'arrivals': sx[kind]['arrivals']}
                for ln in leaf_names:
                    a = r['act'].get(ln)
                    if a:
                        run_feats[s['id']]['leaves'][ln] = a
                run_feats[s['id']]['order'] = r['order']
                run_feats[s['id']]['leaf_shapes'] = {
                    ln: {'in': r['in'].get(ln), 'out': r['out'].get(ln)} for ln in leaf_names}
            feats['weights'][wname] = {
                'file': manifest['weights'][kind][wname],
                'model': model_meta['weights'][wname],
                'samples': run_feats,
            }
            # 释放
            del model, state
            torch.cuda.empty_cache() if torch.cuda.is_available() else None

        # 参数差（candidate vs original）
        sd0 = None
        sd1 = None
        for wname in ('original', 'candidate'):
            model = build_model(kind, wname, wt[kind][wname])
            d_ = {n: t.detach().float().cpu().clone() for n, t in model.state_dict().items()}
            if wname == 'original':
                sd0 = d_
            else:
                sd1 = d_
            del model
        delta = {}
        bn_stats = {}
        for n in sd0:
            a, b = sd0[n], sd1.get(n)
            if b is None or a.shape != b.shape:
                delta[n] = {'missing': True}
                continue
            diff = (b - a).abs()
            delta[n] = {'max': round(float(diff.max()), 6), 'l2': round(float(torch.sqrt((diff ** 2).sum())), 6),
                        'changed': bool(float(diff.max()) > 0), 'shape': list(a.shape), 'numel': int(a.numel())}
            if 'running_mean' in n or 'running_var' in n or 'num_batches_tracked' in n:
                bn_stats[n] = {'before': round(float(a.flatten()[0]), 6) if a.numel() == 1 else None,
                               'after': round(float(b.flatten()[0]), 6) if b.numel() == 1 else None,
                               'delta': round(float((b - a).abs().max()), 6)}
        changed = sum(1 for v in delta.values() if v.get('changed'))
        feats['paramDelta'] = {
            'tensors': len(delta), 'changed': changed,
            'leafDelta': delta, 'bnStats': bn_stats,
            'maxDelta': max([v.get('max', 0.0) for v in delta.values()] or [0.0]),
        }
        model_meta['paramDelta'] = {'tensors': len(delta), 'changed': changed,
                                    'maxDelta': feats['paramDelta']['maxDelta']}
        # 架构文件：叶子/块的信息用 original 的叶子索引（结构真实来源）
        arch = {
            'model': kind, 'name': label,
            'inputShape': model_meta['inputShape'], 'window': model_meta['window'],
            'channels': model_meta['channels'], 'sr': 100,
            'columns': columns, 'blocks': [], 'edges': edges,
            'leaves': {n: leaf_index[n] for n in leaf_index},
            'notes': {
                'phasenet': 'EU-Net 一维卷积编解码，4 条跳连（BN1 激活 → 上采样拼接），N/P/S 三类 softmax。',
                'eqtransformer': '共享编码器 + 残差卷积 + BiLSTM + 两层自注意力；Detection 与 P/S 三分支，Sigmoid 输出。',
            }[kind],
            'source': 'torch forward hook（真实运行，不是手绘）',
        }
        for b in blocks:
            kids = []
            for ln in b['leaves']:
                li = leaf_index.get(ln)
                if li is None:
                    # 部分叶子可能名称不同（如 encoder.convs 只到 5）
                    continue
                kids.append(ln)
            b2 = dict(b)
            b2['childLeaves'] = kids
            b2['params'] = int(sum(leaf_index[x]['params'] for x in kids))
            arch['blocks'].append(b2)
        (out / ('arch_%s.json' % kind)).write_text(json.dumps(arch, ensure_ascii=False))
        (out / ('features_%s.json' % kind)).write_text(json.dumps(feats, ensure_ascii=False))
        model_meta['leaves'] = leaf_count = len(leaf_index)
        manifest['models'].append(model_meta)
        print('done', kind, 'leaves', leaf_count, 'params', model_meta['weights']['original']['totalParams'], flush=True)

    manifest['samples'] = [{
        'id': s['id'], 'kind': s['kind'], 'station': s['station'], 'eventId': s['eventId'],
        'split': s['split'], 'arrivals': s['arrivals'],
    } for s in samples]
    (out / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print('WROTE', out, flush=True)


if __name__ == '__main__':
    main()
