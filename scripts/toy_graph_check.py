# -*- coding: utf-8 -*-
"""A 项验收：本地可控小模型 + forward hook，验证「结构改变 → 图数据改变」。
生成 V2/state/toy_graph.json（与工作台 arch_*.json 同构的块/叶子/边/形状/参数）。"""
import json, time, sys
from pathlib import Path
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parent.parent


class Block(nn.Module):
    def __init__(self, cin, cout, k=3):
        super().__init__()
        self.conv = nn.Conv1d(cin, cout, k, padding=k // 2)
        self.act = nn.ReLU()

    def forward(self, x):
        return self.act(self.conv(x))


class ToyNet(nn.Module):
    """小型 1D 网络：输入 3×256 → 两段卷积 → 3 类输出。"""
    def __init__(self):
        super().__init__()
        self.enc = Block(3, 8)
        self.mid = Block(8, 4)
        self.head = nn.Conv1d(4, 3, 1)

    def forward(self, x):
        x = self.enc(x)
        x = self.mid(x)
        return self.head(x)


def main():
    m = ToyNet().eval()
    out_shapes, in_shapes = {}, {}
    handles = []
    for n, mod in m.named_modules():
        if not n or list(mod.children()):
            continue
        def pre(mm, inp, n=n):
            in_shapes[n] = [list(t.shape) for t in inp if torch.is_tensor(t)][0]
        def post(mm, inp, out, n=n):
            out_shapes[n] = list(out.shape)
        handles.append(mod.register_forward_pre_hook(pre)); handles.append(mod.register_forward_hook(post))
    with torch.no_grad():
        y = m(torch.randn(1, 3, 256))
    for h in handles:
        h.remove()
    leaves = [n for n, mod in m.named_modules() if n and not list(mod.children())]
    blocks = [
        {'id': 'input', 'label': '输入', 'leaves': [], 'params': 0},
        {'id': 'enc', 'label': 'Enc', 'leaves': ['enc.conv', 'enc.act'], 'params': sum(p.numel() for p in m.enc.parameters())},
        {'id': 'mid', 'label': 'Mid', 'leaves': ['mid.conv', 'mid.act'], 'params': sum(p.numel() for p in m.mid.parameters())},
        {'id': 'head', 'label': 'Head', 'leaves': ['head'], 'params': sum(p.numel() for p in m.head.parameters())},
    ]
    edges = [{'from': 'input', 'to': 'enc', 'kind': 'flow'}, {'from': 'enc', 'to': 'mid', 'kind': 'flow'}, {'from': 'mid', 'to': 'head', 'kind': 'flow'}]
    leaves_info = {n: {'name': n, 'type': type(dict(m.named_modules())[n]).__name__,
                       'params': sum(p.numel() for p in dict(m.named_modules())[n].parameters()),
                       'in': in_shapes.get(n), 'out': out_shapes.get(n)} for n in leaves}
    data = {'model': 'toynet', 'name': 'ToyNet', 'generatedAt': time.strftime('%Y-%m-%d %H:%M:%S'),
            'inputShape': [1, 3, 256], 'outputShape': list(y.shape), 'blocks': blocks, 'edges': edges, 'leaves': leaves_info,
            'totalParams': sum(p.numel() for p in m.parameters())}
    out = ROOT / 'V2/state/toy_graph.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    # 与真实模型对照：叶子数/参数量/输出形状都不同
    ref = json.loads((ROOT / 'web/data/manifest.json').read_text(encoding='utf-8'))
    eqt = [x for x in ref['models'] if x['id'] == 'eqtransformer'][0]
    assert len(leaves) == 5 and data['totalParams'] != eqt['weights']['original']['totalParams']
    assert data['outputShape'] == [1, 3, 256] and out_shapes['enc.conv'] == [1, 8, 256] and out_shapes['mid.conv'] == [1, 4, 256]
    print(json.dumps({'ok': True, 'leaves': len(leaves), 'totalParams': data['totalParams'], 'out': data['outputShape'],
                      'enc_shape': out_shapes['enc.conv'], 'mid_shape': out_shapes['mid.conv'],
                      'eqt_params': eqt['weights']['original']['totalParams']}, ensure_ascii=False))
    print('WROTE', out)


if __name__ == '__main__':
    main()
