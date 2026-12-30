# -*- coding: utf-8 -*-
"""隔离微型训练联调：合成数据 + 小 1D CNN，真实优化步骤，模拟 1D 震相拾取的三项指标。

只用于验证「提交 → 监控 → 取消/故障 → 刷新恢复」管线；不读取科研数据、不写生产权重。
输出（run 目录）：metrics.json（实时快照）、train.jsonl（逐 step 日志）、state 由 job.json 同步。
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F


def write_json(path, obj):
    tmp = Path(str(path) + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def set_state(job_file, state, **extra):
    try:
        job = json.loads(Path(job_file).read_text(encoding='utf-8'))
    except Exception:
        job = {}
    job['state'] = state
    job.update(extra)
    write_json(job_file, job)


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.c1 = nn.Conv1d(3, 16, 5, padding=2)
        self.c2 = nn.Conv1d(16, 16, 5, padding=2)
        self.c3 = nn.Conv1d(16, 3, 1)

    def forward(self, x):
        h = torch.relu(self.c1(x))
        h = torch.relu(self.c2(h)) + h
        return self.c3(h)


def make_batch(rng, n, L=256):
    """合成窗：有事件（P≈80,S≈150）或背景；返回 x、目标 P/S 高斯软标签、参考位置。"""
    def rnd(): return float(torch.rand(1, generator=rng).item())
    def rint(a, b): return int(torch.randint(a, b, (1,), generator=rng).item())
    x = torch.zeros(n, 3, L)
    tp = torch.zeros(n, L)
    ts = torch.zeros(n, L)
    ref_p = torch.full((n,), -1, dtype=torch.long)
    ref_s = torch.full((n,), -1, dtype=torch.long)
    t = torch.arange(L).float()
    for i in range(n):
        ev = rnd() < 0.6
        base = torch.randn(L, generator=rng) * 0.6
        x[i] = torch.randn(3, L, generator=rng) * 0.6 + base
        if ev:
            p = rint(50, 110)
            s = rint(50, 80) + p
            s = min(L - 20, s)
            ref_p[i], ref_s[i] = p, s
            for c in range(3):
                x[i, c, p:p + 14] += torch.randn(14, generator=rng) * 1.6
                x[i, c, s:s + 24] += torch.randn(24, generator=rng) * 2.2
            tp[i] = torch.exp(-0.5 * ((t - p) / 4.0) ** 2)
            ts[i] = torch.exp(-0.5 * ((t - s) / 5.0) ** 2)
    return x, torch.stack([1 - torch.clamp(tp + ts, max=1), tp, ts], 1), ref_p, ref_s


def norm(x):
    return (x - x.mean(-1, keepdim=True)) / x.std(-1, keepdim=True).clamp_min(1e-5)


@torch.no_grad()
def evaluate(model, x, y, ref_p, ref_s, thr=0.35, tol=12):
    model.eval()
    out = torch.sigmoid(model(x))
    p, s = out[:, 1], out[:, 2]
    hits = []
    for pr, rf in ((p, ref_p), (s, ref_s)):
        m = rf >= 0
        if m.any():
            pos = pr.argmax(1)
            hit = m & (pr.max(1).values >= thr) & ((pos - rf).abs() <= tol)
            hits.append([int(hit.sum()), int(m.sum())])
        else:
            hits.append([0, 0])
    bg = (ref_p < 0) & (ref_s < 0)
    mx = torch.maximum(p, s).max(1).values
    bgx = [int((mx[bg] >= thr).sum()), int(bg.sum())] if bg.any() else [0, 0]
    model.train()
    return {'P': hits[0], 'S': hits[1], 'bg': bgx}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-dir', required=True)
    ap.add_argument('--steps', type=int, default=90)
    ap.add_argument('--seed', type=int, default=42)
    ap.add_argument('--batch', type=int, default=16)
    ap.add_argument('--lr', type=float, default=1e-3)
    ap.add_argument('--mode', default='normal', choices=['normal', 'cancel', 'fail'])
    args = ap.parse_args()
    rd = Path(args.run_dir)
    rd.mkdir(parents=True, exist_ok=True)
    job_file = rd / 'job.json'
    try:
        job = json.loads(job_file.read_text(encoding='utf-8'))
    except Exception:
        job = {}
    torch.manual_seed(args.seed)
    gen = torch.Generator().manual_seed(args.seed)
    model = Net()
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr)
    xv, yv, rpv, rsv = make_batch(torch.Generator().manual_seed(7), 64)
    xv = norm(xv)
    t0 = time.time()
    model.train()
    set_state(job_file, 'running', startedAt=time.strftime('%Y-%m-%d %H:%M:%S'))
    step = 0
    logf = open(rd / 'train.jsonl', 'a', encoding='utf-8')
    try:
        for step in range(1, args.steps + 1):
            if (rd / 'cancel.flag').exists():
                set_state(job_file, 'cancelled', finishedAt=time.strftime('%Y-%m-%d %H:%M:%S'))
                write_json(rd / 'metrics.json', {'state': 'cancelled', 'step': step - 1, 'totalSteps': args.steps,
                                                 'updatedAt': time.strftime('%Y-%m-%d %H:%M:%S')})
                logf.write(json.dumps({'seq': step - 1, 't': time.strftime('%H:%M:%S'), 'msg': 'cancelled by request'}, ensure_ascii=False) + '\n')
                logf.flush()
                print('cancelled at step', step - 1)
                return 0
            if args.mode == 'fail' and step == 12:
                raise RuntimeError('模拟故障：step 12 注入异常（用于验证失败态与恢复）')
            x, y, rp, rs = make_batch(gen, args.batch)
            x = norm(x)
            opt.zero_grad()
            out = model(x)
            loss = F.binary_cross_entropy(torch.sigmoid(out), y)
            loss.backward()
            gn = float(torch.sqrt(sum((p.grad ** 2).sum() for p in model.parameters() if p.grad is not None)))
            opt.step()
            elapsed = time.time() - t0
            bce = float(loss)
            item = {'seq': step, 't': time.strftime('%H:%M:%S'), 'step': step,
                    'loss': round(bce, 5), 'gradNorm': round(gn, 5), 'lr': args.lr,
                    'throughput': round(step * args.batch / max(elapsed, 1e-6), 1)}
            if step % 5 == 0 or step == 1:
                ev = evaluate(model, xv, yv, rpv, rsv)
                item['val'] = ev
            logf.write(json.dumps(item, ensure_ascii=False) + '\n')
            logf.flush()
            snap = {'state': 'running', 'step': step, 'totalSteps': args.steps, 'loss': item['loss'],
                    'gradNorm': item['gradNorm'], 'lr': args.lr, 'elapsed': round(elapsed, 2),
                    'throughput': item['throughput'],
                    'eta': round(elapsed / step * (args.steps - step), 1),
                    'updatedAt': time.strftime('%Y-%m-%d %H:%M:%S')}
            if 'val' in item:
                snap['val'] = item['val']
            if (rd / 'metrics.json').exists():
                old = json.loads((rd / 'metrics.json').read_text(encoding='utf-8'))
                snap['val'] = item.get('val', old.get('val'))
            write_json(rd / 'metrics.json', snap)
            time.sleep(0.05)   # 让监控能看到逐步更新（总计 ~10s 内完成）
        ev = evaluate(model, xv, yv, rpv, rsv)
        write_json(rd / 'metrics.json', {'state': 'completed', 'step': args.steps, 'totalSteps': args.steps,
                                         'loss': round(float(loss), 5), 'val': ev, 'gradNorm': round(gn, 5),
                                         'throughput': round(args.steps * args.batch / max(time.time() - t0, 1e-6), 1),
                                         'elapsed': round(time.time() - t0, 2), 'eta': 0, 'lr': args.lr,
                                         'paramChanged': int(sum(1 for p in model.parameters())),
                                         'updatedAt': time.strftime('%Y-%m-%d %H:%M:%S')})
        set_state(job_file, 'completed', finishedAt=time.strftime('%Y-%m-%d %H:%M:%S'))
        print('completed', args.steps, 'steps')
        return 0
    except Exception as e:  # noqa
        write_json(rd / 'metrics.json', {'state': 'failed', 'step': step, 'totalSteps': args.steps,
                                         'error': str(e), 'updatedAt': time.strftime('%Y-%m-%d %H:%M:%S')})
        set_state(job_file, 'failed', finishedAt=time.strftime('%Y-%m-%d %H:%M:%S'), error=str(e))
        logf.write(json.dumps({'seq': step, 't': time.strftime('%H:%M:%S'), 'msg': 'ERROR ' + str(e)}, ensure_ascii=False) + '\n')
        logf.flush()
        print('failed:', e)
        return 1
    finally:
        logf.close()


if __name__ == '__main__':
    sys.exit(main())
