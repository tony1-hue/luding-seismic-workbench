# -*- coding: utf-8 -*-
"""导入权重 → 真实加载 → 前向验证 → 生成架构图与特征（sjg 端，只读）。

安全：torch.load(weights_only=True)；不执行上传文件中的任何代码；仅接受 state_dict（含 'state_dict' 键时解包）。
输出（--out 目录）：arch_<kind>.json / features_<kind>.json / import_meta.json / import_result.json
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seismic_export import (DATA, block_defs, model_input, pick_samples, run, summarize)  # noqa: E402

BENCH = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230')


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def make(kind, weight_path):
    from seisbench.models import EQTransformer, PhaseNet
    m = PhaseNet.from_pretrained('original') if kind == 'phasenet' else EQTransformer.from_pretrained('original')
    info = {'loaded': False, 'missing': [], 'unexpected': [], 'shapeMismatch': []}
    if weight_path:
        try:
            sd = torch.load(str(weight_path), map_location='cpu', weights_only=True)
        except Exception as e:  # noqa
            raise RuntimeError('权重文件无法以 weights_only 方式读取：%s' % e)
        if isinstance(sd, dict) and 'state_dict' in sd and isinstance(sd['state_dict'], dict):
            sd = sd['state_dict']
        if not isinstance(sd, dict) or not all(torch.is_tensor(v) or isinstance(v, dict) for v in sd.values()):
            raise RuntimeError('不是 state_dict（顶层应为 张量/字典）')
        sd = {k: v for k, v in sd.items() if torch.is_tensor(v)}
        own = m.state_dict()
        miss = [k for k in own if k not in sd]
        unexp = [k for k in sd if k not in own]
        shapes = [(k, list(sd[k].shape), list(own[k].shape)) for k in own if k in sd and tuple(sd[k].shape) != tuple(own[k].shape)]
        info.update(missing=miss[:20], unexpected=unexp[:20], shapeMismatch=[{'key': k, 'got': g, 'expect': e} for k, g, e in shapes[:20]])
        if miss or unexp or shapes:
            raise RuntimeError('state_dict 与 %s 结构不匹配：缺 %d 键 %s；多 %d 键 %s；形状冲突 %d 个 %s' % (
                kind, len(miss), miss[:4], len(unexp), unexp[:4], len(shapes), shapes[:3]))
        m.load_state_dict(sd, strict=True)
        info['loaded'] = True
    m.eval()
    return m, info


def leaf_index(model):
    out, names = {}, []
    for n, mod in model.named_modules():
        if not n or len(list(mod.children())) > 0:
            continue
        ps = list(mod.parameters(recurse=False))
        out[n] = {'name': n, 'type': type(mod).__name__, 'params': int(sum(p.numel() for p in ps)),
                  'trainable': bool(all(p.requires_grad for p in ps)) if ps else False,
                  'hasParams': bool(ps), 'frozen': bool(ps) and not any(p.requires_grad for p in ps)}
        names.append(n)
    return out, names


def probs_of(out, kind):
    if kind == 'phasenet':
        p = out[0].detach().cpu().numpy()
        return {'N': p[0], 'P': p[1], 'S': p[2]}
    return {'D': out[0][0].detach().cpu().numpy(), 'P': out[1][0].detach().cpu().numpy(), 'S': out[2][0].detach().cpu().numpy()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', required=True, choices=['phasenet', 'eqtransformer'])
    ap.add_argument('--weight', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--name', default='')
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    kind = args.model
    wp = Path(args.weight)
    res = {'ok': False, 'model': kind, 'weight': str(wp), 'generatedAt': time.strftime('%Y-%m-%d %H:%M:%S')}
    try:
        wsha = sha256_file(wp)
        res['sha256'] = wsha
        res['bytes'] = wp.stat().st_size
        d = np.load(DATA)
        samples = pick_samples(d)
        xs = {}
        for s in samples:
            raw = d['x'][s['index']].astype(np.float32)
            xs[s['id']] = raw

        base, info0 = make(kind, None)
        imp, info1 = make(kind, wp)
        params_total = sum(p.numel() for p in imp.parameters())
        li, leaf_names = leaf_index(imp)
        blocks, edges, columns = block_defs(kind)
        arch = {'model': kind, 'name': ('PhaseNet' if kind == 'phasenet' else 'EQTransformer') + '（导入）',
                'inputShape': [1, 3, 3001] if kind == 'phasenet' else [1, 3, 6000],
                'window': 3001 if kind == 'phasenet' else 6000,
                'channels': ['E', 'N', 'Z'] if kind == 'phasenet' else ['Z', 'N', 'E'], 'sr': 100,
                'columns': columns, 'blocks': [], 'edges': edges,
                'leaves': li,
                'notes': '由导入权重在 sjg 真实加载并 forward hook 提取；未执行上传文件代码',
                'source': 'remote_import.py（torch load_state_dict strict + forward hook）',
                'import': {'sha256': wsha, 'file': wp.name}}
        for b in blocks:
            kids = [ln for ln in b['leaves'] if ln in li]
            b2 = dict(b); b2['childLeaves'] = kids; b2['params'] = int(sum(li[x]['params'] for x in kids))
            arch['blocks'].append(b2)
        (out / ('arch_%s.json' % kind)).write_text(json.dumps(arch, ensure_ascii=False))

        feats = {'model': kind, 'weights': {}}
        model_meta = {'id': kind, 'name': arch['name'], 'inputShape': arch['inputShape'], 'window': arch['window'],
                      'channels': arch['channels'], 'weights': {}, 'leaves': len(leaf_names)}
        sds = {}
        for wname, model in (('original', base), ('imported', imp)):
            wmeta = {'totalParams': int(sum(p.numel() for p in model.parameters())),
                     'trainableParams': int(sum(p.numel() for p in model.parameters() if p.requires_grad)),
                     'leafCount': len(leaf_names),
                     'file': ({'path': 'seisbench original', 'sha256': '', 'bytes': 0} if wname == 'original'
                              else {'path': str(wp), 'sha256': wsha, 'bytes': wp.stat().st_size})}
            run_feats = {}
            for s in samples:
                seg, off = model_input(xs[s['id']], kind)
                r = run(model, seg, kind)
                entry = {'leaves': {ln: r['act'][ln] for ln in leaf_names if ln in r['act']},
                         'probs': r['probs'], 'peaks': r['peaks'], 'order': r['order'],
                         'leaf_shapes': {ln: {'in': r['in'].get(ln), 'out': r['out'].get(ln)} for ln in leaf_names},
                         'arrivals': {'P': (int(d['arrivals'][s['index'], 0]) + off) if 0 <= int(d['arrivals'][s['index'], 0]) + off < seg.shape[1] else -1,
                                      'S': (int(d['arrivals'][s['index'], 1]) + off) if int(d['arrivals'][s['index'], 1]) >= 0 and 0 <= int(d['arrivals'][s['index'], 1]) + off < seg.shape[1] else -1}}
                run_feats[s['id']] = entry
            feats['weights'][wname] = {'file': wmeta['file'], 'model': wmeta, 'samples': run_feats}
            model_meta['weights'][wname] = wmeta
            sds[wname] = {n: t.detach().float().cpu() for n, t in model.state_dict().items()}
            del model

        delta, bn_stats = {}, {}
        for n, a in sds['original'].items():
            b = sds['imported'].get(n)
            if b is None or a.shape != b.shape:
                delta[n] = {'missing': True}; continue
            diff = (b - a).abs()
            delta[n] = {'max': round(float(diff.max()), 6), 'l2': round(float(torch.sqrt((diff ** 2).sum())), 6),
                        'changed': bool(float(diff.max()) > 0), 'shape': list(a.shape), 'numel': int(a.numel())}
            if 'running_mean' in n or 'running_var' in n or 'num_batches_tracked' in n:
                bn_stats[n] = {'before': None, 'after': None, 'delta': round(float((b - a).abs().max()), 6)}
        changed = sum(1 for v in delta.values() if v.get('changed'))
        feats['paramDelta'] = {'tensors': len(delta), 'changed': changed, 'leafDelta': delta, 'bnStats': bn_stats,
                               'maxDelta': max([v.get('max', 0.0) for v in delta.values()] or [0.0])}
        model_meta['paramDelta'] = {'tensors': len(delta), 'changed': changed, 'maxDelta': feats['paramDelta']['maxDelta']}
        (out / ('features_%s.json' % kind)).write_text(json.dumps(feats, ensure_ascii=False))
        (out / 'import_model.json').write_text(json.dumps(model_meta, ensure_ascii=False, indent=1))

        # 与 official original 对照：参数量/叶子数/输出形状/概率差异
        ck = feats['weights']['imported']['samples'][samples[0]['id']]
        pk = feats['weights']['original']['samples'][samples[0]['id']]
        p_diff = max(abs(ck['probs'][k][i] - pk['probs'][k][i]) for k in ('P', 'S') for i in range(len(ck['probs']['P'])))
        res.update({'ok': True, 'params': int(params_total), 'leaves': len(leaf_names),
                    'inputShape': arch['inputShape'], 'leafParams': li,
                    'probMaxDiffVsOriginal': round(float(p_diff), 5),
                    'changedTensors': changed, 'tensors': len(delta),
                    'outDir': str(out), 'verified': {'strictLoad': True, 'forwardOk': True}})
        (out / 'import_result.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
        print(json.dumps({k: res[k] for k in ('ok', 'params', 'leaves', 'probMaxDiffVsOriginal', 'changedTensors', 'sha256')}, ensure_ascii=False))
        return 0
    except Exception as e:  # noqa
        res['error'] = str(e)[:500]
        (out / 'import_result.json').write_text(json.dumps(res, ensure_ascii=False, indent=1))
        print(json.dumps({'ok': False, 'error': res['error']}, ensure_ascii=False))
        return 3


if __name__ == '__main__':
    sys.exit(main())
