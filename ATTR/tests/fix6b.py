# -*- coding: utf-8 -*-
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'

# ---- attr_engine.py ----
p = base + r'\scripts\attributes\attr_engine.py'
s = io.open(p, encoding='utf-8').read()


def rep(a, b, optional=False):
    global s
    if a not in s:
        if optional:
            print('SKIP (not found):', a[:60]); return
        raise SystemExit('MISSING: ' + a[:100])
    s = s.replace(a, b, 1)


rep("    A, B = np.polyfit(u, used_amp, 1)\n    fit = A + B * u",
    "    B, A = np.polyfit(u, used_amp, 1)   # polyfit 返回 [斜率, 截距] → B(梯度), A(截距)\n    fit = A + B * u")
rep("""                _p('il', '中心 inline', 4, 1, 7, 1, '', '9×9 网格的 3×3 邻域中心（1–7）', True),
                _p('xl', '中心 crossline', 4, 1, 7, 1, '', '', False)],""",
    """                _p('il', '中心 inline（原 9×9 网格行号）', 5, 2, 8, 1, '', '3×3 邻域中心，取 2–8；错位界面在行 4–5', True),
                _p('xl', '中心 crossline（原 9×9 网格列号）', 5, 2, 8, 1, '', '', False)],""")
rep("    'scan': ['width']},\n    {'id': 'avo'", "    'scan': ['width', 'il']},\n    {'id': 'avo'")
rep("""    il = int(min(max(1, p['il']), 7)); xl = int(min(max(1, p['xl']), 7))
    mp = coh[:, :, idx]
    il_z = np.arange(1, 8)[:, None] * np.ones((1, 7)); xl_z = np.ones((7, 1)) * np.arange(1, 8)[None, :]
    z = [[_num(mp[i, j], 4) for j in range(7)] for i in range(7)]
    curve = coh[il - 1, xl - 1, :]
    ct = (np.arange(T) + (width - 1) / 2.0) / meta['fs']
    ci = np.arange(il - 2, il + 1); cj = np.arange(xl - 2, xl + 1)
    ci = [i for i in ci if 0 <= i < 9]; cj = [j for j in cj if 0 <= j < 9]
    traces = cube[ci][:, cj, :]""",
    """    il = int(min(max(2, p['il']), 8)); xl = int(min(max(2, p['xl']), 8))   # 原 9×9 网格中心（1-based）
    mp = coh[:, :, idx]                    # (7,7)：mp[i,j] 的邻域中心 = 原网格 (i+2, j+2)
    z = [[_num(mp[i, j], 4) for j in range(7)] for i in range(7)]
    curve = coh[il - 2, xl - 2, :]
    ct = (np.arange(T) + (width - 1) / 2.0) / meta['fs']
    ci = [i for i in (il - 2, il - 1, il) if 0 <= i < 9]; cj = [j for j in (xl - 2, xl - 1, xl) if 0 <= j < 9]
    traces = cube[ci][:, cj, :]""")
rep("    val_center = mp[il - 1, xl - 1]", "    val_center = mp[il - 2, xl - 2]")
rep("'x': list(range(1, 8)), 'y': list(range(1, 8)),\n         'z': z, 'pixelEdges': None, 'marks': [{'ix': il - 1, 'iy': xl - 1}],",
    "'x': list(range(2, 9)), 'y': list(range(2, 9)),\n         'z': z, 'pixelEdges': None, 'marks': [{'ix': xl - 2, 'iy': il - 2}],")
rep("'title': '相干时间切片（inline × crossline，中心采样 %.1f = %.3f s）'",
    "'title': '相干时间切片（原网格 inline × crossline 中心 2–8，中心采样 %.1f = %.3f s）'", optional=True)
rep("'grid': '9×9×600 合成（错位界面 inline 3–5，t≥350，shift=5）'",
    "'grid': '9×9×600 合成（已知错位界面 inline 4–5，t≥350，+5 点；3×3 邻域可见）'", optional=True)
rep("'nan_ratio': round(nan_frac, 4), 'n_time': int(T), 'channels_note': '空间邻道为三维网格，不是 ZNE 或独立事件'},",
    "'nan_ratio': round(nan_frac, 4), 'n_time': int(T), 'center_grid': [il, xl],\n"
    "                                        'coh_zone_centers': 'il∈{2,3,7,8} 相干≈1；il∈{4,5,6}（邻域跨错位行 4–5）、t≥350 相干下降',\n"
    "                                        'channels_note': '空间邻道为三维网格，不是 ZNE 或独立事件'},", optional=True)
rep("'零能量给空白（NaN→null）；9×9 合成体中 inline 3–5、t≥350 存在 +5 点已知错位界面，相干应下降。'",
    "'零能量给空白（NaN→null）；9×9 合成体中 inline 行 4–5、t≥350 存在 +5 点已知错位界面：中心 il∈{4,5,6} 的 3×3 邻域跨越该界面，相干应<1；il∈{2,3,7,8} 应为 1。空间中心取原网格 1-based 行/列 2–8。'", optional=True)
io.open(p, 'w', encoding='utf-8').write(s)
print('engine written')

# ---- attr_api.py synthetic info ----
p = base + r'\scripts\attributes\attr_api.py'
s = io.open(p, encoding='utf-8').read()
a = "'synthetic': {'version': v['demoSha'], 'info': 'seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 空间网格（含错位界面）· 7 角度道集 · Q=80 谱对',"
b = "'synthetic': {'version': v['demoSha'], 'info': 'synthetic-v2 · seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 空间网格（错位界面 inline 4–5，t≥350，+5 点）· 7 角度道集 · Q=80 谱对',"
if a in s:
    s = s.replace(a, b, 1)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('attr_api written')

# ---- app_attr.js coherence click mapping ----
p = base + r'\web\app_attr.js'
s = io.open(p, encoding='utf-8').read()
a = """      A.params.il = row + 1; A.params.xl = col + 1;
      toast('相干空间位置：inline ' + (row + 1) + ' / crossline ' + (col + 1));"""
b = """      A.params.il = row + 2; A.params.xl = col + 2;
      toast('相干空间中心（原 9×9 网格）：inline ' + (row + 2) + ' / crossline ' + (col + 2));"""
if a in s:
    s = s.replace(a, b, 1)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('app_attr written')
print('done')
