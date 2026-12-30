# -*- coding: utf-8 -*-
"""实机短训验收：基线 vs 候选（同开发集、同阈值、同容差）
   - 开发集 P/S 峰值命中率、到时误差、背景窗超阈比例、损失
   - 参数差（分 BN 统计量单列）
   - 梯度探针（一次 backward 的逐组梯度范数）
   结果写 train_acceptance.json
"""
import argparse, json, math, time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path('/public/songyc/projects/seismology/eqt_work/tl_luding')
DATA = ROOT / 'datasets/official_clean_days.npz'


def load_model(candidate_path=None):
    from seisbench.models import EQTransformer
    m = EQTransformer.from_pretrained('original')
    if candidate_path:
        sd = torch.load(str(candidate_path), map_location='cpu')
        if isinstance(sd, dict) and 'state_dict' in sd:
            sd = sd['state_dict']
        m.load_state_dict(sd, strict=True)
    return m


def normalize_np(x):
    x = x - x.mean(axis=-1, keepdims=True)
    sd = x.std(axis=-1, keepdims=True)
    return (x / np.maximum(sd, 1e-8)).astype(np.float32)


def gaussian_targets(picks, N=6000, sigma=10.0):
    t = torch.arange(N, dtype=torch.float32).view(1, 1, N)
    pk = picks.unsqueeze(-1).float()
    tgt = torch.exp(-0.5 * ((t - pk) / sigma) ** 2)
    return tgt * (picks >= 0).unsqueeze(-1).float()


def offfix_loss(model, x, picks, pos_w=12.0, det_w=0.5):
    """与 offfix_train.py 的 dev 评估同一公式（无增广、eval 模式、gaussian 标签）。"""
    device = next(model.parameters()).device
    x = torch.from_numpy(x).to(device)
    picks = torch.from_numpy(picks).to(device)
    N = x.shape[-1]
    targets = gaussian_targets(picks, N)
    detection, p, s = model(x, logits=True)
    scores = torch.stack((p, s), dim=1)
    element_loss = F.binary_cross_entropy_with_logits(scores, targets, reduction='none')
    negative = (picks < 0).all(dim=1)
    valid_phases = (picks >= 0).unsqueeze(-1)
    w_pos = (1 + pos_w * targets) * valid_phases.float()
    w_neg = torch.ones((len(x), 1, N), device=device)
    weighted = torch.where(negative[:, None, None], w_neg, w_pos)
    l_ps = (element_loss * weighted).sum() / weighted.sum().clamp_min(1)
    both = (picks >= 0).all(dim=1) & (picks[:, 1] > picks[:, 0])
    t = torch.arange(N, device=device).float().view(1, N)
    end = picks[:, 1] + 1.4 * (picks[:, 1] - picks[:, 0])
    det_t = ((t >= picks[:, :1].float()) & (t <= end[:, None].float())).float()
    det_t = torch.where(negative[:, None], torch.zeros_like(det_t), det_t)
    det_mask = (both | negative)[:, None].expand(-1, detection.shape[-1]).float()
    det_loss = F.binary_cross_entropy_with_logits(detection, det_t, reduction='none')
    l_det = (det_loss * det_mask).sum() / det_mask.sum().clamp_min(1)
    return float(l_ps + det_w * l_det), float(l_ps), float(l_det)


@torch.no_grad()
def eval_dev(model, x_all, picks_all, idx, batch=16, thresholds=(0.1, 0.2, 0.3, 0.5), tol=50):
    model.eval()
    device = next(model.parameters()).device
    losses = []
    probs_p = []
    probs_s = []
    for i in range(0, len(idx), batch):
        j = idx[i:i + batch]
        x = normalize_np(x_all[j])
        loss, _, _ = offfix_loss(model, x, picks_all[j])
        losses.append(loss)
        xt = torch.from_numpy(x).to(device)
        _, p, s = model(xt, logits=True)
        probs_p.append(torch.sigmoid(p).cpu().numpy())
        probs_s.append(torch.sigmoid(s).cpu().numpy())
    P = np.concatenate(probs_p, axis=0)     # (n, N)
    S = np.concatenate(probs_s, axis=0)
    picks = picks_all[idx]
    N = P.shape[1]
    out = {'loss_offfix_style': round(float(np.mean(losses)), 6), 'n_dev': int(len(idx))}
    for thr in thresholds:
        res = {'P': {}, 'S': {}, 'bg': {}}
        for ph, pr, ref in (('P', P, picks[:, 0]), ('S', S, picks[:, 1])):
            labeled = ref >= 0
            peak = pr.argmax(axis=1)
            pmax = pr.max(axis=1)
            hit = labeled & (pmax >= thr) & (np.abs(peak - ref) <= tol)
            err = np.abs(peak - ref)[hit]
            res[ph] = {
                'n_labeled': int(labeled.sum()),
                'hits': int(hit.sum()),
                'hit_rate': round(float(hit.sum() / max(1, labeled.sum())), 4),
                'mean_abs_err_samples': round(float(err.mean()), 2) if err.size else None,
                'mean_abs_err_s': round(float(err.mean() / 100), 3) if err.size else None,
                'tol_samples': tol,
            }
        bg = (picks < 0).all(axis=1)
        mx = np.maximum(P, S).max(axis=1)
        res['bg'] = {'n_bg': int(bg.sum()),
                     'exceed': int((mx[bg] >= thr).sum()),
                     'exceed_frac': round(float((mx[bg] >= thr).mean()), 4) if bg.any() else None,
                     'mean_peak': round(float(mx[bg].mean()), 4) if bg.any() else None}
        # offfix 自带口径：argmax 命中 @20 点，分母=有标签
        for ph, pr, ref in (('P', P, picks[:, 0]), ('S', S, picks[:, 1])):
            labeled = ref >= 0
            guess = pr.argmax(axis=1)
            res[ph]['hits_offfix'] = int((labeled & (np.abs(guess - ref) <= 20)).sum())
        res['threshold'] = thr
        out['thr_%s' % thr] = res
    return out


def param_diff(base_path, cand_path):
    base = load_model()
    cand = load_model(cand_path)
    sb = base.state_dict()
    sc = cand.state_dict()
    stat = {'changed': 0, 'unchanged': 0, 'max_abs': 0.0, 'rows': [], 'bn': [],
            'changed_params': 0, 'total_params': 0, 'unchanged_tensors': [], 'bn_changed': 0}
    for k in sb:
        a = sb[k].float()
        b = sc[k].float()
        diff = (b - a).abs()
        mx = float(diff.max()) if diff.numel() else 0.0
        is_bn = ('running_mean' in k or 'running_var' in k or 'num_batches_tracked' in k)
        if is_bn:
            if mx > 0:
                stat['bn_changed'] += 1
            stat['bn'].append({'name': k, 'before': round(float(a.flatten()[0]), 6),
                               'after': round(float(b.flatten()[0]), 6),
                               'delta': round(mx, 6)})
            continue
        stat['total_params'] += int(a.numel())
        if mx > 0:
            stat['changed'] += 1
            stat['changed_params'] += int(a.numel())
            stat['max_abs'] = max(stat['max_abs'], mx)
            stat['rows'].append({'name': k, 'max_abs': round(mx, 6), 'numel': int(a.numel()),
                                 'mean_abs': round(float(diff.mean()), 8)})
        else:
            stat['unchanged'] += 1
            stat['unchanged_tensors'].append(k)
    stat['rows'].sort(key=lambda r: -r['max_abs'])
    stat['top'] = stat['rows'][:15]
    stat['name'] = '可训练参数张量变化 %d / %d；元素变化 %d / %d' % (
        stat['changed'], stat['changed'] + stat['unchanged'], stat['changed_params'], stat['total_params'])
    del stat['rows']
    return stat


def grad_probe(cand_path, x_all, picks_all, train_idx, seed=42, batch=8, lr=5e-5):
    torch.manual_seed(seed)
    model = load_model()
    model.train()
    rng = np.random.default_rng(seed)
    j = rng.choice(train_idx, size=batch, replace=False)
    x = normalize_np(x_all[j])
    picks = picks_all[j]
    model.zero_grad()
    loss, l_ps, l_det = offfix_loss(model, x, picks)
    loss_t = torch.tensor(loss)
    # 重新前向以保留计算图（offfix_loss 内部 detach 了 loss）
    device = next(model.parameters()).device
    xt = torch.from_numpy(x).to(device)
    pt = torch.from_numpy(picks).to(device)
    targets = gaussian_targets(pt, xt.shape[-1])
    detection, p, s = model(xt, logits=True)
    scores = torch.stack((p, s), dim=1)
    element_loss = F.binary_cross_entropy_with_logits(scores, targets, reduction='none')
    negative = (pt < 0).all(dim=1)
    valid_phases = (pt >= 0).unsqueeze(-1)
    w_pos = (1 + 12.0 * targets) * valid_phases.float()
    weighted = torch.where(negative[:, None, None], torch.ones_like(element_loss), w_pos)
    l_ps_t = (element_loss * weighted).sum() / weighted.sum().clamp_min(1)
    both = (pt >= 0).all(dim=1) & (pt[:, 1] > pt[:, 0])
    t = torch.arange(xt.shape[-1], device=device).float().view(1, -1)
    end = pt[:, 1] + 1.4 * (pt[:, 1] - pt[:, 0])
    det_t = ((t >= pt[:, :1].float()) & (t <= end[:, None].float())).float()
    det_t = torch.where(negative[:, None], torch.zeros_like(det_t), det_t)
    det_mask = (both | negative)[:, None].expand(-1, xt.shape[-1]).float()
    det_l = F.binary_cross_entropy_with_logits(detection, det_t, reduction='none')
    l_det_t = (det_l * det_mask).sum() / det_mask.sum().clamp_min(1)
    total = l_ps_t + 0.5 * l_det_t
    total.backward()
    groups = {}
    for n, p_ in model.named_parameters():
        if p_.grad is None:
            continue
        top = n.split('.')[0]
        g = groups.setdefault(top, {'norm': 0.0, 'count': 0, 'finite': True, 'absmax': 0.0})
        gn = float(p_.grad.norm())
        g['norm'] += gn * gn
        g['count'] += 1
        g['absmax'] = max(g['absmax'], float(p_.grad.abs().max()))
        g['finite'] = g['finite'] and bool(torch.isfinite(p_.grad).all())
    for k in groups:
        groups[k]['norm'] = round(math.sqrt(groups[k]['norm']), 6)
    before = {n: p.detach().clone() for n, p in model.named_parameters()}
    opt = torch.optim.AdamW(model.parameters(), lr=lr)
    opt.step()
    step_delta = 0.0
    changed = 0
    for n, p_ in model.named_parameters():
        dlt = float((p_.detach() - before[n]).abs().max())
        if dlt:
            changed += 1
        step_delta = max(step_delta, dlt)
    return {
        'seed': seed, 'batch': int(batch), 'lr': lr,
        'loss_total': round(float(total), 6), 'loss_ps': round(float(l_ps_t), 6),
        'loss_det': round(float(l_det_t), 6),
        'grad_norm_total': round(math.sqrt(sum((p_.grad.norm().item()) ** 2 for p_ in model.parameters() if p_.grad is not None)), 6),
        'grad_groups': {k: {'l2': v['norm'], 'tensors': v['count'], 'absmax': round(v['absmax'], 6),
                            'finite': v['finite']} for k, v in groups.items()},
        'after_one_adamw_step': {'changed_tensors': changed, 'max_abs_delta': round(step_delta, 8)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--candidate', default=str(ROOT / 'transfer_bench_20261230/run1/final.pt'))
    ap.add_argument('--metrics', default=str(ROOT / 'transfer_bench_20261230/run1/metrics.json'))
    ap.add_argument('--out', default=str(ROOT / 'transfer_bench_20261230/train_acceptance.json'))
    ap.add_argument('--tol', type=int, default=50)
    ap.add_argument('--thr', type=float, default=0.3)
    args = ap.parse_args()

    d = np.load(DATA)
    x = d['x']; arr = d['arrivals']; val = d['val']; groups = d['groups']
    dev_idx = np.flatnonzero(val)
    train_idx = np.flatnonzero(~val)
    res = {
        'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'dataset': {'path': str(DATA), 'train': int((~val).sum()), 'dev': int(val.sum()),
                    'overlap_groups': len(set(groups[val].tolist()) & set(groups[~val].tolist())),
                    'channels': 'Z,N,E', 'sr': 100, 'window': 6000},
        'binning': 'P/S 峰值：argmax 与参考到时差 ≤ %d 采样点（0.5 s）且峰值概率 ≥ 阈值；背景窗：max(P,S) ≥ 阈值' % args.tol,
        'tolerance_samples': args.tol,
    }
    base = load_model()
    cand = load_model(args.candidate)
    res['baseline'] = eval_dev(base, x, arr, dev_idx, tol=args.tol)
    res['candidate'] = eval_dev(cand, x, arr, dev_idx, tol=args.tol)
    res['param_diff'] = param_diff(None, args.candidate)
    res['grad_probe'] = grad_probe(args.candidate, x, arr, train_idx)
    if Path(args.metrics).exists():
        m = json.loads(Path(args.metrics).read_text())
        res['offfix_metrics'] = {
            'baseline': m.get('baseline'), 'history': m.get('history'),
            'optimizer_steps': m.get('optimizer_steps'), 'best_epoch': m.get('best_epoch'),
            'config': m.get('config'), 'baseline_attribution': m.get('baseline_attribution'),
        }
    thr = 'thr_%s' % args.thr
    b = res['baseline'][thr]; c = res['candidate'][thr]
    verdict = {
        'loss_delta': round(res['candidate']['loss_offfix_style'] - res['baseline']['loss_offfix_style'], 6),
        'P_hit_delta_pp': round((c['P']['hit_rate'] - b['P']['hit_rate']) * 100, 2),
        'S_hit_delta_pp': round((c['S']['hit_rate'] - b['S']['hit_rate']) * 100, 2),
        'bg_exceed_delta_pp': round((c['bg']['exceed_frac'] - b['bg']['exceed_frac']) * 100, 2),
    }
    verdict['link_pass'] = bool(res['param_diff']['changed_params'] > 0)
    verdict['dev_improved'] = bool(verdict['loss_delta'] <= 0 and verdict['P_hit_delta_pp'] >= 0
                                   and verdict['S_hit_delta_pp'] >= 0 and verdict['bg_exceed_delta_pp'] <= 0)
    verdict['decision'] = ('候选在开发集不劣于基线；无独立盲测，仅标记候选，不替换生产权重'
                           if verdict['dev_improved'] else '保留基线；候选未通过开发集三项不劣判据')
    res['verdict'] = verdict
    Path(args.out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps(verdict, ensure_ascii=False, indent=1))
    print('WROTE', args.out)


if __name__ == '__main__':
    main()
