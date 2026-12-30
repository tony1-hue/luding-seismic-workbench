# -*- coding: utf-8 -*-
"""sjg 真实训练执行器（EQTransformer / PhaseNet，PyTorch + SeisBench）。

固定入口：只有本脚本会被工作台通过 ssh 调用；参数为结构化白名单（服务器端已校验）。
  - EQT：沿用 offfix_train.py 语义（gaussian σ=10 标签、检测段 P..S+1.4Δ、GaussianNoise U(0,0.15)、
    AdamW + clip 5、pos_w 加权 BCE、det_w 检测项、负样本窗只进检测项）
  - PhaseNet：SeisBench PyTorch（ENZ、100Hz、3001 点、softmax N/P/S）、官方语义软交叉熵
  - 冻结层（按模块 id 前缀）、BN 策略（update | freeze）
  - 每步写 status.json / train.jsonl；结束时写 metrics.json（含冻结层不变、可训练变化数、验证指标）
  - --accept 1：服务端硬限制 ≤2 个优化步 + 隔离小样本，仅用于验收联调
"""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

BENCH = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230')
DATA = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/datasets/official_clean_days.npz')
# 候选权重（历史 run1 与历史 PhaseNet v1）；original 表示 SeisBench 官方 original
CANDIDATE = {'eqtransformer': str(BENCH / 'run1/final.pt'), 'phasenet': str(BENCH / 'weights/phasenet_luding_v1.pt')}

FREEZE_MAP = {
    'eqtransformer': {
        'encoder': ['encoder'], 'res': ['res_cnn_stack'], 'bilstm': ['bi_lstm_stack'],
        'transformer': ['transformer_d0', 'transformer_d'],
        'det': ['decoder_d', 'conv_d'],
        'p': ['pick_lstms.0', 'pick_attentions.0', 'pick_decoders.0', 'pick_convs.0'],
        's': ['pick_lstms.1', 'pick_attentions.1', 'pick_decoders.1', 'pick_convs.1'],
    },
    'phasenet': {
        'inc': ['inc', 'in_bn'], 'down0': ['down_branch.0'], 'down1': ['down_branch.1'], 'down2': ['down_branch.2'],
        'down3': ['down_branch.3'], 'down4': ['down_branch.4'],
        'up0': ['up_branch.0'], 'up1': ['up_branch.1'], 'up2': ['up_branch.2'], 'up3': ['up_branch.3'],
        'out': ['out'],
    },
}


def now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def write_json(path, obj):
    tmp = Path(str(path) + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def gpu_pick(want=-1):
    """返回 (index, name, used, total, util)；want>=0 时按指定卡。"""
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=index,name,memory.used,memory.total,utilization.gpu',
                              '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=10).stdout
        rows = []
        for line in out.strip().splitlines():
            p = [x.strip() for x in line.split(',')]
            if len(p) >= 5:
                rows.append((int(p[0]), p[1], int(p[2]), int(p[3]), int(p[4])))
        if not rows:
            return 0, 'unknown', 0, 0, 0
        if want >= 0:
            for r in rows:
                if r[0] == want:
                    return r
        r = min(rows, key=lambda x: (x[2], x[4]))
        return r
    except Exception:
        return 0, 'unknown', 0, 0, 0


def gpu_snapshot(index):
    try:
        r = gpu_pick(index)
        return {'index': r[0], 'name': r[1], 'usedMB': r[2], 'totalMB': r[3], 'utilPct': r[4]}
    except Exception:
        return {}


def param_hash(model):
    h = hashlib.sha256()
    for n, p in model.named_parameters():
        if p.requires_grad:
            continue
        h.update(n.encode())
        h.update(p.detach().cpu().numpy().tobytes())
    return h.hexdigest()


def snapshot(model):
    return {n: p.detach().float().clone() for n, p in model.named_parameters()}


def diff_stats(before, model, bn_trackers_before):
    changed = 0
    changed_tensors = []
    max_abs = 0.0
    frozen_changed = 0
    for n, p in model.named_parameters():
        if n not in before:
            continue
        d = (p.detach().float() - before[n]).abs()
        mx = float(d.max())
        if p.requires_grad:
            if mx > 0:
                changed += 1; changed_tensors.append(n); max_abs = max(max_abs, mx)
        else:
            if mx > 0:
                frozen_changed += 1
    bn_changed = 0
    for n, buf in model.named_buffers():
        if n in bn_trackers_before:
            if not torch.equal(buf.float(), bn_trackers_before[n]):
                bn_changed += 1
    return {'trainableChanged': changed, 'trainableTotal': sum(1 for p in model.parameters() if p.requires_grad),
            'frozenChanged': frozen_changed, 'maxAbs': round(max_abs, 8), 'bnChanged': bn_changed,
            'changedNames': changed_tensors[:8]}


def apply_freeze(model, model_kind, freeze_ids):
    prefixes = []
    for fid in freeze_ids:
        prefixes += FREEZE_MAP[model_kind].get(fid, [])
    frozen_mods, unknown = set(), []
    for fid in freeze_ids:
        if fid not in FREEZE_MAP[model_kind]:
            unknown.append(fid)
    for n, mod in model.named_modules():
        if n and any(n == pre or n.startswith(pre + '.') for pre in prefixes) and len(list(mod.children())) == 0:
            for p in mod.parameters(recurse=False):
                p.requires_grad_(False)
            frozen_mods.add(n)
    return sorted(frozen_mods), unknown


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--model', required=True, choices=['eqtransformer', 'phasenet'])
    ap.add_argument('--weight', default='original', choices=['original', 'candidate'])
    ap.add_argument('--weight-file', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--data', default=str(DATA))
    ap.add_argument('--epochs', type=int, default=1)
    ap.add_argument('--batch', type=int, default=8)
    ap.add_argument('--lr', type=float, default=5e-5)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--pos-w', type=float, default=12.0)
    ap.add_argument('--det-w', type=float, default=0.5)
    ap.add_argument('--label', default='gaussian')
    ap.add_argument('--threads', type=int, default=3)
    ap.add_argument('--freeze', default='')
    ap.add_argument('--bn-policy', default='update', choices=['update', 'freeze'])
    ap.add_argument('--gpu', type=int, default=-1)
    ap.add_argument('--accept', type=int, default=0)
    ap.add_argument('--max-steps', type=int, default=0)
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    accept = bool(args.accept)
    freeze_ids = [x for x in args.freeze.split(',') if x]

    st = {'runId': args.run_id, 'model': args.model, 'accept': accept, 'state': 'preparing', 'phase': 'preparing',
          'epoch': 0, 'step': 0, 'totalSteps': None, 'loss': None, 'lr': args.lr, 'gpu': None,
          'pid': os.getpid(), 'host': os.uname().nodename, 'updatedAt': now(), 'startedAt': now()}

    def flush(**kw):
        st.update(kw); st['updatedAt'] = now()
        write_json(out / 'status.json', st)

    def fail(msg):
        flush(state='failed', error=str(msg)[-400:], phase='failed')
        write_json(out / 'metrics.json', {'state': 'failed', 'error': str(msg)[-400:], 'step': st.get('step', 0)})
        print('FAILED', msg, flush=True)
        return 1

    logf = open(out / 'train.jsonl', 'a', encoding='utf-8')

    def emit(rec):
        logf.write(json.dumps(rec, ensure_ascii=False) + '\n'); logf.flush()

    try:
        g = gpu_pick(args.gpu)
        if g[1] == 'unknown' or 'L20' not in g[1] and not torch.cuda.is_available():
            pass
        st['gpu'] = {'index': g[0], 'name': g[1], 'usedMB': g[2], 'totalMB': g[3]}
        idx = g[0]
        os.environ['CUDA_VISIBLE_DEVICES'] = str(idx)
        torch.set_num_threads(max(1, args.threads))
        torch.manual_seed(args.seed)
        rng = np.random.default_rng(args.seed)
        torch.set_float32_matmul_precision('high')

        d = np.load(args.data)
        waveforms, arrivals, validation = d['x'], d['arrivals'], d['val']
        train_idx = np.flatnonzero(~validation)
        val_idx = np.flatnonzero(validation)
        if accept:
            train_idx = train_idx[:16]
            val_idx = val_idx[:32]

        from seisbench.models import EQTransformer, PhaseNet
        if args.model == 'eqtransformer':
            model = EQTransformer.from_pretrained('original')
        else:
            model = PhaseNet.from_pretrained('original')
        weight_path, weight_sha = '', ''
        if args.weight != 'original' or args.weight_file:
            weight_path = args.weight_file or CANDIDATE[args.model]
            weight_sha = hashlib.sha256(Path(weight_path).read_bytes()).hexdigest()
            sd = torch.load(weight_path, map_location='cpu', weights_only=True)
            if isinstance(sd, dict) and 'state_dict' in sd:
                sd = sd['state_dict']
            model.load_state_dict(sd, strict=True)
        model = model.cuda()

        frozen_mods, unknown_freeze = apply_freeze(model, args.model, freeze_ids)
        if unknown_freeze:
            return fail('未知冻结模块：%s' % unknown_freeze)
        bn_mods = [m for m in model.modules() if isinstance(m, (torch.nn.BatchNorm1d, torch.nn.BatchNorm2d, torch.nn.BatchNorm3d))]

        def set_modes():
            model.train()
            if args.bn_policy == 'freeze':
                for m in bn_mods:
                    m.eval()
        for fid in freeze_ids:
            pass
        # 冻结模块固定 eval（含 BN 统计不更新）
        frozen_prefixes = []
        for fid in freeze_ids:
            frozen_prefixes += FREEZE_MAP[args.model].get(fid, [])
        for n, mod in model.named_modules():
            if n and any(n == pre or n.startswith(pre + '.') for pre in frozen_prefixes) and len(list(mod.children())) == 0:
                mod.eval()

        trainable_params = [p for p in model.parameters() if p.requires_grad]
        opt = torch.optim.AdamW(trainable_params, lr=args.lr)
        n_total = sum(p.numel() for p in model.parameters())
        n_train = sum(p.numel() for p in trainable_params)
        meta = {'runId': args.run_id, 'model': args.model, 'weight': args.weight, 'weightPath': weight_path,
                'weightSha256': weight_sha, 'accept': accept, 'data': args.data,
                'dataSha256': hashlib.sha256(Path(args.data).read_bytes()).hexdigest(),
                'totalParams': n_total, 'trainableParams': n_train, 'frozenModules': frozen_mods,
                'freezeIds': freeze_ids, 'bnPolicy': args.bn_policy, 'bnModuleCount': len(bn_mods),
                'args': vars(args), 'torch': torch.__version__, 'cuda': torch.version.cuda,
                'gpu': st['gpu'], 'pid': os.getpid(), 'host': os.uname().nodename, 'startedAt': now(),
                'script': str(Path(__file__).resolve()), 'scriptSha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        write_json(out / 'meta.json', meta)
        before = snapshot(model)
        bn_before = {n: b.detach().float().clone() for n, b in model.named_buffers() if 'running_' in n or 'num_batches' in n}
        frozen_before = param_hash(model)
        flush(state='running', phase='training', totalParams=n_total, trainableParams=n_train,
              frozenModules=len(frozen_mods), bnPolicy=args.bn_policy)

        is_neg = (arrivals < 0).all(axis=1)
        pos_train = train_idx[~is_neg[train_idx]]
        neg_train = train_idx[is_neg[train_idx]]
        n_pos = len(pos_train)
        seq = 0

        def batch_eqt(indices, training, stats_out=None):
            samples = waveforms[indices].copy(); labels = arrivals[indices].copy()
            valid = np.ones((len(indices), 6000), dtype=bool)
            if training:
                for j, ps in enumerate(labels):
                    present = ps[ps >= 0]
                    if present.size == 0:
                        continue
                    lo, hi = max(-750, -int(present.min())), min(750, 5999 - int(present.max()))
                    off = int(rng.integers(lo, hi + 1)) if hi >= lo else 0
                    if off:
                        samples[j] = np.roll(samples[j], off, axis=-1)
                        deleted = slice(None, off) if off > 0 else slice(off, None)
                        samples[j, :, deleted] = 0
                        valid[j, deleted] = False
                        ps[ps >= 0] += off
                for j in range(len(samples)):
                    amp = float(np.std(samples[j])); sc = float(rng.uniform(0.0, 0.15))
                    if amp > 0 and sc > 0:
                        samples[j] = samples[j] + rng.normal(0.0, sc * amp, samples[j].shape).astype('float32')
            x = torch.from_numpy(samples).cuda()
            x = (x - x.mean(dim=-1, keepdim=True)) / x.std(dim=-1, keepdim=True).clamp_min(1e-8)
            picks = torch.from_numpy(labels).cuda()
            mask = torch.from_numpy(valid).cuda()
            t = torch.arange(6000, device='cuda').view(1, 1, -1)
            if args.label == 'gaussian':
                targets = torch.exp(-0.5 * ((t - picks.unsqueeze(-1)) / 10.0) ** 2)
            else:
                targets = torch.clamp(1.0 - (t - picks.unsqueeze(-1)).abs() / 20.0, min=0.0)
            valid_phases = (picks >= 0).unsqueeze(-1) & mask.unsqueeze(1)
            det, p, s = model(x, logits=True)
            scores = torch.stack((p, s), dim=1)
            el = F.binary_cross_entropy_with_logits(scores, targets, reduction='none')
            negative = (picks < 0).all(dim=1)
            w_pos = (1 + args.pos_w * targets) * valid_phases.float() if args.pos_w > 0 else valid_phases.float()
            w_neg = mask[:, None, :].float()
            w = torch.where(negative[:, None, None], w_neg, w_pos)
            l_ps = (el * w).sum() / w.sum().clamp_min(1)
            both = (picks >= 0).all(dim=1) & (picks[:, 1] > picks[:, 0])
            point = t[0]
            end = picks[:, 1] + 1.4 * (picks[:, 1] - picks[:, 0])
            det_t = ((point >= picks[:, :1]) & (point <= end[:, None])).float()
            det_t = torch.where(negative[:, None], torch.zeros_like(det_t), det_t)
            det_mask = (both | negative)[:, None] & mask
            l_det = (F.binary_cross_entropy_with_logits(det, det_t, reduction='none') * det_mask).sum() / det_mask.sum().clamp_min(1)
            loss = l_ps + args.det_w * l_det
            return loss, scores.detach()

        def batch_pn(indices, training):
            xs, ys, masks, refs = [], [], [], []
            for idx in indices:
                raw = waveforms[idx]  # Z,N,E 6000
                p_ref, s_ref = int(arrivals[idx, 0]), int(arrivals[idx, 1])
                ref = p_ref if p_ref >= 0 else (s_ref if s_ref >= 0 else 3000)
                start = int(min(max(ref - 1500, 0), 6000 - 3001))
                seg = raw[:, start:start + 3001][[2, 1, 0], :].astype(np.float32).copy()
                if training:
                    amp = float(np.std(seg)); sc = float(rng.uniform(0.0, 0.15))
                    if amp > 0 and sc > 0:
                        seg = seg + rng.normal(0.0, sc * amp, seg.shape).astype('float32')
                seg = (seg - seg.mean(axis=1, keepdims=True)) / np.maximum(seg.std(axis=1, keepdims=True), 1e-8)
                xs.append(seg)
                lp = p_ref - start if p_ref >= 0 and 0 <= p_ref - start < 3001 else -1
                ls = s_ref - start if s_ref >= 0 and 0 <= s_ref - start < 3001 else -1
                refs.append((lp, ls))
            x = torch.from_numpy(np.stack(xs)).cuda()
            t = torch.arange(3001, device='cuda').view(1, 1, -1)
            picks = torch.tensor(refs, device='cuda', dtype=torch.float32).unsqueeze(-1)
            tp = torch.where(picks[:, 0:1, :] >= 0, torch.exp(-0.5 * ((t - picks[:, 0:1, :]) / 10.0) ** 2), torch.zeros(1, 1, 3001, device='cuda'))
            ts = torch.where(picks[:, 1:2, :] >= 0, torch.exp(-0.5 * ((t - picks[:, 1:2, :]) / 10.0) ** 2), torch.zeros(1, 1, 3001, device='cuda'))
            tn = torch.clamp(1.0 - tp - ts, min=0.0)
            tgt = torch.cat([tn, tp, ts], dim=1)
            tgt = tgt / tgt.sum(dim=1, keepdim=True).clamp_min(1e-8)
            logits = model(x)  # (B,3,3001) N,P,S
            logp = torch.log_softmax(logits, dim=1)
            loss = -(tgt * logp).sum(dim=1).mean()
            probs = torch.softmax(logits.detach(), dim=1)
            pc = probs[:, 1:3]  # P,S in class order N,P,S
            return loss, pc

        def run_batch(indices, training, want_probs=True):
            if args.model == 'eqtransformer':
                loss, scores = batch_eqt(indices, training)
                probs = torch.sigmoid(scores)  # (B,2,6000) P,S
                refs = torch.from_numpy(arrivals[indices]).cuda()
            else:
                loss, probs = batch_pn(indices, training)
                refs = []
                for idx in indices:
                    p_ref, s_ref = int(arrivals[idx, 0]), int(arrivals[idx, 1])
                    ref = p_ref if p_ref >= 0 else (s_ref if s_ref >= 0 else 3000)
                    start = int(min(max(ref - 1500, 0), 6000 - 3001))
                    lp = p_ref - start if p_ref >= 0 and 0 <= p_ref - start < 3001 else -1
                    ls = s_ref - start if s_ref >= 0 and 0 <= s_ref - start < 3001 else -1
                    refs.append((lp, ls))
                refs = torch.tensor(refs, device='cuda', dtype=torch.long)
            return loss, probs, refs

        def eval_split(thr=0.30, tol=50):
            model.eval()
            tot, n = 0.0, 0
            hp = hS = np_ = nS_ = 0
            bg_n = bg_x = 0
            ep = eS = 0
            with torch.inference_mode():
                for i in range(0, len(val_idx), args.batch):
                    b = val_idx[i:i + args.batch]
                    loss, probs, refs = run_batch(b, False)
                    tot += float(loss) * len(b); n += len(b)
                    pk = probs.argmax(dim=-1); mx = probs.max(dim=-1).values
                    for ph in (0, 1):
                        r = refs[:, ph]
                        m = r >= 0
                        hit = m & (mx[:, ph] >= thr) & ((pk[:, ph] - r).abs() <= tol)
                        if ph == 0:
                            hp += int(hit.sum()); np_ += int(m.sum()); ep += int(((pk[:, ph] - r).abs() * hit).sum())
                        else:
                            hS += int(hit.sum()); nS_ += int(m.sum()); eS += int(((pk[:, ph] - r).abs() * hit).sum())
                    bgm = (refs < 0).all(dim=1)
                    if bgm.any():
                        bg_n += int(bgm.sum()); bg_x += int(((mx[bgm] >= thr).any(dim=1)).sum())
            model.train()
            if args.bn_policy == 'freeze':
                for m in bn_mods:
                    m.eval()
            for nme, mod in model.named_modules():
                if nme and any(nme == pre or nme.startswith(pre + '.') for pre in frozen_prefixes) and len(list(mod.children())) == 0:
                    mod.eval()
            return {'loss': round(tot / max(n, 1), 6), 'P': [hp, np_], 'S': [hS, nS_], 'bg': [bg_x, bg_n],
                    'meanErrP': round(ep / max(hp, 1), 3), 'meanErrS': round(eS / max(hS, 1), 3),
                    'thr': thr, 'tol': tol, 'nVal': n}

        # 训练计划
        order = rng.permutation(np.concatenate([pos_train, neg_train]))
        batches = [order[i:i + args.batch] for i in range(0, len(order), args.batch)]
        total_steps = len(batches) * args.epochs
        cap = 2 if accept else (args.max_steps if args.max_steps > 0 else 0)
        if cap:
            total_steps = min(total_steps, cap)
        flush(totalSteps=total_steps)
        t0 = time.time()
        baseline = eval_split()
        write_json(out / 'baseline.json', baseline)
        emit({'seq': 0, 't': now(), 'msg': 'baseline', 'baseline': baseline})
        print('BASELINE', json.dumps(baseline), flush=True)
        step = 0
        gpu_info = gpu_snapshot(idx)
        for epoch in range(1, args.epochs + 1):
            for b in batches:
                if step >= total_steps:
                    break
                if (out / 'cancel.flag').exists():
                    torch.save(model.state_dict(), out / 'final.pt')
                    write_json(out / 'metrics.json', {'state': 'cancelled', 'step': step, 'totalSteps': total_steps,
                                                      'baseline': baseline, 'sec': round(time.time() - t0, 1)})
                    flush(state='cancelled', phase='cancelled')
                    print('CANCELLED at step', step, flush=True)
                    return 0
                set_modes()
                opt.zero_grad()
                loss, _, _ = run_batch(b, True)
                if not torch.isfinite(loss):
                    return fail('训练损失非有限（step %d）' % (step + 1))
                loss.backward()
                gn = float(torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0, error_if_nonfinite=True))
                opt.step()
                step += 1
                el = time.time() - t0
                if step % 5 == 0 or step == 1 or step == total_steps:
                    gpu_info = gpu_snapshot(idx)
                rec = {'seq': step, 't': now(), 'epoch': epoch, 'step': step, 'loss': round(float(loss.detach()), 6),
                       'lr': args.lr, 'gradNorm': round(gn, 5), 'elapsed': round(el, 2),
                       'throughput': round(step * args.batch / max(el, 1e-6), 2),
                       'eta': round((total_steps - step) * el / step, 1) if step else None,
                       'gpuIndex': gpu_info.get('index'), 'vramMB': gpu_info.get('usedMB'), 'utilPct': gpu_info.get('utilPct')}
                emit(rec)
                flush(state='running', phase='training', epoch=epoch, step=step, totalSteps=total_steps,
                      loss=rec['loss'], gradNorm=rec['gradNorm'], elapsed=rec['elapsed'],
                      throughput=rec['throughput'], eta=rec['eta'], gpu=gpu_info)
                print('STEP', step, rec['loss'], 'gpu', rec.get('vramMB'), 'util', rec.get('utilPct'), flush=True)
            if step >= total_steps:
                break
        flush(phase='validating')
        val = eval_split()
        after = diff_stats(before, model, bn_before)
        frozen_ok = param_hash(model) == frozen_before
        metrics = {'state': 'completed', 'runId': args.run_id, 'model': args.model, 'accept': accept,
                   'step': step, 'totalSteps': total_steps, 'epochs': args.epochs, 'sec': round(time.time() - t0, 1),
                   'baseline': baseline, 'val': val, 'train': {'loss': rec['loss'] if step else None, 'lr': args.lr},
                   'paramDiff': after, 'frozenUnchanged': bool(frozen_ok), 'gpu': gpu_info,
                   'freeze': freeze_ids, 'bnPolicy': args.bn_policy, 'frozenModules': frozen_mods,
                   'trainableParams': n_train, 'totalParams': n_total,
                   'weightSha256': weight_sha, 'mode': 'acceptance' if accept else 'formal',
                   'finishedAt': now()}
        torch.save(model.state_dict(), str(out / 'final.pt'))
        write_json(out / 'metrics.json', metrics)
        flush(state='completed', phase='done', val=val, paramDiff=after, frozenUnchanged=bool(frozen_ok),
              finishedAt=now(), durationSec=round(time.time() - t0, 1))
        print('COMPLETE', json.dumps({'steps': step, 'val': val, 'paramDiff': after, 'frozenUnchanged': bool(frozen_ok)}), flush=True)
        return 0
    except Exception as e:  # noqa
        import traceback
        traceback.print_exc()
        return fail('%s: %s' % (type(e).__name__, e))
    finally:
        try:
            logf.close()
        except Exception:
            pass


if __name__ == '__main__':
    sys.exit(main())
