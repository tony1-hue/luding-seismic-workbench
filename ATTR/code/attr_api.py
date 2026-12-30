# -*- coding: utf-8 -*-
"""地震属性 API（供 server.py 调用）：meta / compute / scan / search / 索引构建。

- 参数与数据 ID 白名单校验；不存在任意路径/命令。
- 计算走 attr_engine.compute（带结果缓存）。
"""
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import attr_engine as E  # noqa: E402

ROOT = HERE.parent.parent
STORE = ROOT / 'ATTR' / 'store'
INDEX_PATH = STORE / 'index.jsonl'
THRESH = ROOT / 'web' / 'data' / 'thresholds.json'
HINTS = {
    'attenuation': '需同源可比谱对、传播时差、响应校正与有效频带；真实单台波形不满足',
    'coherence': '需有空间几何、采样一致且已对齐的三维网格；三分量与独立事件不能当作空间邻道',
    'avo': '需保幅、同界面、已校正的叠前角度道集（≥4 角度、0–30°）',
}
INDEX_META = {'builtAt': None, 'n': 0, 'source': 'dev_windows.npz'}


def _r(v, nd=4):
    try:
        f = float(v)
        return round(f, nd) if f == f and abs(f) != float('inf') else None
    except Exception:
        return None


def windows():
    rows = []
    for it in _load_index():
        rows.append({'row': it['row'], 'i': it.get('i'), 'station': it.get('station'), 'event': it.get('event'),
                     'kind': it.get('kind'), 'P': it.get('P'), 'S': it.get('S')})
    return {'ok': True, 'windows': rows, 'index': index_stats(), 'dataset': meta()['dataset']}


def meta():
    v = E.data_versions()
    idx = index_stats()
    methods = []
    for m in E.METHODS:
        d = {k: m[k] for k in ('id', 'name', 'short', 'group', 'frames', 'frame', 'real', 'synthetic', 'desc', 'params', 'scan')}
        d['defaults'] = E.default_params(m['id'])
        d['hint'] = HINTS.get(m['id'], '')
        methods.append(d)
    return {'ok': True, 'algorithmVersion': E.ALGO_VERSION, 'dataVersion': v, 'methods': methods,
            'dataset': {'name': 'official_clean_days.npz (dev only)', 'sha256': (E.dev()['meta'] or {}).get('sourceSha256', ''),
                        'devMirrorSha': v['devSha'], 'fs': E.FS, 'winSamples': E.WIN,
                        'sr': 100, 'channels': ['Z', 'N', 'E'], 'nWindows': 650, 'nComponentRecords': 1950,
                        'source': (E.dev()['meta'] or {}).get('source', ''),
                        'note': '仅授权开发集 650 窗（sjg 只读镜像，float32）；原始 5998 窗数据留在 sjg'},
            'synthetic': {'version': v['demoSha'], 'info': 'synthetic-v3 · seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 空间网格（错位界面 inline 4–5，t≥350，+5 点）· 7 角度道集 · Q=80 理论谱对 + 近/远道时间波形（中心 200/250）',
                          'methods': [m['id'] for m in E.METHODS if not m['real']]},
            'index': idx}


def index_stats():
    if not INDEX_PATH.exists():
        return {'built': False, 'n': 0}
    meta_p = STORE / 'index_meta.json'
    m = json.loads(meta_p.read_text(encoding='utf-8')) if meta_p.exists() else {}
    return {'built': True, 'n': m.get('n', 0), 'builtAt': m.get('builtAt'), 'failed': m.get('failed', 0),
            'sources': m.get('sources'), 'bytes': INDEX_PATH.stat().st_size}


# ------------------------------------------------------------------ compute / scan
def compute(payload, timing=False):
    """计算入口。除 compute 字段外，可选携带 dataId / dataVersion / algorithmVersion 做版本校验（不匹配返回 status='stale'）。"""
    t0 = time.time()
    if isinstance(payload, dict):
        extra = {}
        for k in ('dataId', 'dataVersion', 'algorithmVersion'):
            if k in payload:
                extra[k] = payload.pop(k)
        if extra:
            v = E.data_versions(); src = payload.get('source', 'real')
            if extra.get('dataId') and extra['dataId'] not in ('dev', 'dev650', 'synthetic', 'official_clean_days'):
                return {'ok': False, 'status': 'invalid', 'error': 'dataId 未登记：%s（允许 dev/dev650/synthetic/official_clean_days）' % extra['dataId'],
                        'metrics': {}, 'panels': [], 'notes': []}
            if extra.get('dataVersion'):
                cur = v['devSha'] if src == 'real' else v['demoSha']; dv = str(extra['dataVersion'])
                if not (cur.startswith(dv) or dv.startswith(cur)):
                    return {'ok': False, 'status': 'stale', 'error': 'dataVersion 不匹配：请求 %s / 当前 %s（请重新计算）' % (dv, cur),
                            'metrics': {}, 'panels': [], 'notes': ['数据版本已变化']}
            if extra.get('algorithmVersion') and extra['algorithmVersion'] != E.ALGO_VERSION:
                return {'ok': False, 'status': 'stale', 'error': 'algorithmVersion 不匹配：请求 %s / 当前 %s（请重新计算）' % (extra['algorithmVersion'], E.ALGO_VERSION),
                        'metrics': {}, 'panels': [], 'notes': ['算法版本已变化']}
    try:
        res = E.compute(payload)
    except ValueError as e:
        return {'ok': False, 'status': 'invalid', 'error': str(e), 'metrics': {}, 'panels': [], 'notes': ['参数校验失败：%s' % e]}
    res['timingMs'] = int((time.time() - t0) * 1000)
    return res


def scan(payload):
    """固定输入与除一个参数外的全部参数，扫描一个参数（3–7 个合法值）。"""
    if not isinstance(payload, dict):
        return {'ok': False, 'error': '请求体必须是对象'}
    allowed = {'source', 'method', 'row', 'channel', 'start', 'end', 'params', 'sub', 'param', 'values'}
    bad = [k for k in payload if k not in allowed]
    if bad:
        return {'ok': False, 'error': '字段不在白名单：%s' % bad}
    mid = payload.get('method')
    m = E.METHOD_BY_ID.get(mid)
    if not m:
        return {'ok': False, 'error': '未知方法'}
    param = payload.get('param')
    if param not in (m.get('scan') or []):
        return {'ok': False, 'error': '参数 %s 不可扫描（允许：%s）' % (param, m.get('scan'))}
    values = payload.get('values')
    if not isinstance(values, list) or not (2 <= len(values) <= 7):
        return {'ok': False, 'error': '扫描值需为 2–7 个'}
    base = dict(payload)
    base.pop('param', None); base.pop('values', None)
    base_params = dict(payload.get('params') or {})
    out = []
    for v in values:
        p2 = dict(base_params); p2[param] = v
        payload2 = dict(base, params=p2)
        try:
            E.validate_params(mid, p2)
        except ValueError as e:
            out.append({'value': v, 'status': 'invalid', 'error': str(e), 'metrics': {}})
            continue
        r = E.compute(payload2)
        out.append({'value': v, 'status': r.get('status', 'ok' if r.get('ok') else 'failed'), 'metrics': r.get('metrics', {}),
                    'cache': r.get('cache')})
    return {'ok': True, 'method': mid, 'param': param, 'results': out}


# ------------------------------------------------------------------ search
def _load_index():
    rows = []
    if INDEX_PATH.exists():
        with open(INDEX_PATH, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def _load_thresholds():
    if not THRESH.exists():
        return None
    try:
        return json.loads(THRESH.read_text(encoding='utf-8'))
    except Exception:
        return None


def parse_query(q):
    """中文请求 → 白名单筛选参数（可解释）。"""
    f = {}
    notes = []
    if not q:
        return f, notes
    t = str(q)[:200]
    m = re.search(r'(?:低于|小于|不超过|<)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:db|dB|分贝)?', t)
    if m:
        f['max_db'] = float(m.group(1)); notes.append('max_db=%s（来自“%s”）' % (m.group(1), m.group(0)))
    m = re.search(r'(?:高于|大于|超过|>)\s*([0-9]+(?:\.[0-9]+)?)\s*(?:db|dB|分贝)?', t)
    if m:
        f['min_db'] = float(m.group(1)); notes.append('min_db=%s' % m.group(1))
    if re.search(r'低信噪比|低\s*snr', t, re.I) and 'max_db' not in f:
        f['max_db'] = 5.0; notes.append('低信噪比 → max_db=5')
    if re.search(r'高信噪比', t):
        f['min_db'] = 10.0; notes.append('高信噪比 → min_db=10')
    m = re.search(r'([0-9]+(?:\.[0-9]+)?)\s*秒', t)
    if m:
        f['resolution_min'] = float(m.group(1)); notes.append('resolution_min=%s s' % m.group(1))
    if re.search(r'漏拾|未命中|miss', t, re.I):
        f['verdict'] = 'miss'; notes.append('漏拾 → verdict=miss')
    elif re.search(r'命中', t):
        f['verdict'] = 'hit'; notes.append('命中 → verdict=hit')
    if re.search(r'超阈|超阈值', t):
        f['verdict'] = 'bg_over'; f.setdefault('kind', 'background'); notes.append('超阈 → verdict=bg_over')
    if re.search(r'背景', t) and 'kind' not in f:
        f['kind'] = 'background'; notes.append('背景 → kind=background')
    m = re.search(r'\b([ZNE])\s*(?:分量|通道|道)', t, re.I) or re.search(r'\b([ZNE])\b', t)
    if m:
        f['channel'] = m.group(1).upper(); notes.append('通道 → %s' % f['channel'])
    if re.search(r'\bP\s*相|P波', t) or ('P 相' in t):
        f['phase'] = 'P'; notes.append('phase=P')
    elif re.search(r'\bS\s*相|S波', t) or ('S 相' in t):
        f['phase'] = 'S'; notes.append('phase=S')
    return f, notes


def search(payload):
    if not isinstance(payload, dict):
        return {'ok': False, 'error': '请求体必须是对象'}
    allowed = {'filters', 'q', 'limit'}
    bad = [k for k in payload if k not in allowed]
    if bad:
        return {'ok': False, 'error': '字段不在白名单：%s' % bad}
    flt = dict(payload.get('filters') or {})
    notes = []
    if payload.get('q'):
        pf, pn = parse_query(payload['q'])
        for k, v in pf.items():
            flt.setdefault(k, v)
        notes += pn
    W = {'kind': {'any', 'event', 'background', 'unknown'}, 'channel': {'Z', 'N', 'E'}, 'phase': {'P', 'S'},
         'verdict': {'any', 'hit', 'miss', 'bg_over', 'bg_ok'}, 'weight': {'original', 'candidate'},
         'sort': {'row', 'db_asc', 'db_desc', 'dominant_desc', 'resolution_desc', 'snr_asc', 'snr_desc'},
         'max_db': 'num', 'min_db': 'num', 'snr_min': 'num', 'snr_max': 'num', 'row': 'int', 'station': 'str',
         'dominant_min': 'num', 'dominant_max': 'num', 'peak_min': 'num', 'peak_max': 'num',
         'resolution_min': 'num', 'resolution_max': 'num', 'thr': 'num', 'tol': 'num', 'limit': 'int'}
    clean = {}
    for k, v in flt.items():
        if k not in W:
            return {'ok': False, 'error': '筛选字段不在白名单：%s' % k}
        rule = W[k]
        if isinstance(rule, set):
            if v not in rule:
                return {'ok': False, 'error': '%s=%r 不在 %s' % (k, v, sorted(rule))}
            clean[k] = v
        elif rule == 'num':
            try:
                clean[k] = float(v)
            except Exception:
                return {'ok': False, 'error': '%s 需为数值' % k}
        elif rule == 'int':
            try:
                clean[k] = int(v)
            except Exception:
                return {'ok': False, 'error': '%s 需为整数' % k}
        else:
            clean[k] = str(v)[:40]
    channel = clean.get('channel', 'Z'); phase = clean.get('phase', 'P')
    weight = clean.get('weight', 'candidate'); thr = float(clean.get('thr', 0.3)); tol = float(clean.get('tol', 50))
    limit = int(min(200, max(1, clean.get('limit', 50))))
    kind = clean.get('kind', 'any'); verdict = clean.get('verdict', 'any')
    th = _load_thresholds()
    rows = _load_index()
    hits, missing = [], 0
    for it in rows:
        ch = (it.get('channels') or {}).get(channel) or {}
        if 'error' in ch:
            missing += 1
            continue
        snr = (ch.get('snr') or {}).get(phase)
        db = float(snr) if isinstance(snr, (int, float)) else (snr or {}).get('db')
        if clean.get('max_db') is not None and not (db is not None and db <= clean['max_db']):
            continue
        if clean.get('min_db') is not None and not (db is not None and db >= clean['min_db']):
            continue
        if kind != 'any' and it.get('kind') != kind:
            continue
        if clean.get('station') and clean['station'] not in str(it.get('station', '')):
            continue
        if clean.get('row') is not None and int(it['row']) != clean['row']:
            continue
        if clean.get('dominant_min') is not None and not (ch.get('dominant_hz') is not None and ch['dominant_hz'] >= clean['dominant_min']):
            continue
        if clean.get('dominant_max') is not None and not (ch.get('dominant_hz') is not None and ch['dominant_hz'] <= clean['dominant_max']):
            continue
        if clean.get('peak_min') is not None and not (ch.get('peak') is not None and ch['peak'] >= clean['peak_min']):
            continue
        if clean.get('peak_max') is not None and not (ch.get('peak') is not None and ch['peak'] <= clean['peak_max']):
            continue
        if clean.get('resolution_min') is not None and not (ch.get('resolution_s') is not None and ch['resolution_s'] >= clean['resolution_min']):
            continue
        if clean.get('resolution_max') is not None and not (ch.get('resolution_s') is not None and ch['resolution_s'] <= clean['resolution_max']):
            continue
        # 阈值判定（与 thresholds.json 逐窗峰值一致）
        thr_info = None
        if th and verdict != 'any':
            i = int(it.get('i', -1))
            if i < 0 or i >= len(th.get('rows', [])):
                continue
            Wt = th['weights'].get(weight) or {}
            refP, refS = th['rows'][i].get('P', -1), th['rows'][i].get('S', -1)
            ppos = Wt.get('P_pos', [0] * 9999)[i]; pprob = Wt.get('P_prob', [0] * 9999)[i]
            spos = Wt.get('S_pos', [0] * 9999)[i]; sprob = Wt.get('S_prob', [0] * 9999)[i]
            if refP >= 0 or refS >= 0:
                ph_hit = ((refP >= 0 and pprob >= thr and abs(ppos - refP) <= tol) or
                          (refS >= 0 and sprob >= thr and abs(spos - refS) <= tol))
                is_hit = bool(ph_hit)
                thr_info = {'weight': weight, 'thr': thr, 'tol': tol, 'hit': is_hit,
                            'P': {'peak': _r(pprob, 4), 'pos': int(ppos), 'ref': int(refP)},
                            'S': {'peak': _r(sprob, 4), 'pos': int(spos), 'ref': int(refS)}}
                if verdict == 'hit' and not is_hit:
                    continue
                if verdict == 'miss' and is_hit:
                    continue
            else:
                over = bool(max(pprob, sprob) >= thr)
                thr_info = {'weight': weight, 'thr': thr, 'tol': tol, 'bg_over': over,
                            'P': {'peak': _r(pprob, 4), 'pos': int(ppos)}, 'S': {'peak': _r(sprob, 4), 'pos': int(spos)}}
                if verdict == 'bg_over' and not over:
                    continue
                if verdict == 'bg_ok' and over:
                    continue
        e = {'row': it['row'], 'i': it.get('i'), 'station': it.get('station'), 'event': it.get('event'),
             'kind': it.get('kind'), 'P': it.get('P'), 'S': it.get('S'),
             'channel': channel, 'metrics': {'rms': _r(ch.get('rms'), 5), 'peak': _r(ch.get('peak'), 5),
                                             'dominant_hz': _r(ch.get('dominant_hz'), 4), 'resolution_s': _r(ch.get('resolution_s'), 5),
                                             'snr_db': _r(db, 3), 'snr_phase': phase, 'ar_residual_rms': _r(ch.get('ar_residual_rms'), 5)},
             'threshold': thr_info}
        hits.append(e)
    sort = clean.get('sort', 'row' if verdict == 'any' else ('db_asc' if clean.get('max_db') is not None else 'row'))
    def keyf(e):
        m = e['metrics']
        if sort == 'db_asc': return (m['snr_db'] is None, m['snr_db'] if m['snr_db'] is not None else 1e9, e['row'])
        if sort == 'db_desc': return (m['snr_db'] is None, -(m['snr_db'] or -1e9), e['row'])
        if sort == 'dominant_desc': return (m['dominant_hz'] is None, -(m['dominant_hz'] or 0), e['row'])
        if sort == 'resolution_desc': return (m['resolution_s'] is None, -(m['resolution_s'] or 0), e['row'])
        return (e['row'],)
    hits.sort(key=keyf)
    return {'ok': True, 'total': len(hits), 'returned': min(limit, len(hits)), 'hits': hits[:limit],
            'conditions': clean, 'notes': notes, 'indexed': len(rows), 'missing_channel': missing,
            'index': index_stats(), 'thresholdsVersion': (th or {}).get('meta', {}).get('generatedAt') if th else None}



# ------------------------------------------------------------------ CSV（全分辨率导出，服务端生成）
def export_csv(payload):
    """按当前请求重新取全分辨率结果并生成 CSV 文本（波形为原采样浮点值，面板不做显示降采样）。"""
    if not isinstance(payload, dict):
        return {'ok': False, 'error': '请求体必须是对象'}
    allowed = {'source', 'method', 'row', 'channel', 'start', 'end', 'params', 'sub'}
    bad = [k for k in payload if k not in allowed]
    if bad:
        return {'ok': False, 'error': '字段不在白名单：%s' % bad}
    try:
        res = E.compute(payload)
    except ValueError as e:
        return {'ok': False, 'error': str(e)}
    if res.get('status') == 'invalid' or res.get('error'):
        return {'ok': False, 'error': res.get('error') or 'invalid'}
    meta = res.get('meta') or {}
    params = res.get('params') or {}
    src = payload.get('source', 'real'); method = payload.get('method'); ch = payload.get('channel', 'Z')
    st, en = res.get('frame', {}).get('start', 0), res.get('frame', {}).get('end', 0)
    fs = meta.get('fs', 100)
    lines = []
    lines.append('# 泸定地震属性导出（全分辨率结果；图上降采样仅用于界面显示）')
    lines.append('# method=%s source=%s row=%s station=%s event=%s channel=%s frame=[%d,%d) time=[%.3f,%.3f)s' % (
        method, src, payload.get('row'), meta.get('station', ''), meta.get('event', ''), ch, st, en, st / fs, en / fs))
    lines.append('# params=' + json.dumps(params, ensure_ascii=False, sort_keys=True))
    lines.append('# dataVersion=%s algorithmVersion=%s fs=%d unit=%s length=%d status=%s' % (
        res.get('dataVersion'), res.get('algorithmVersion'), fs, meta.get('unit', ''), meta.get('length', 0), res.get('status')))
    lines.append('# metrics=' + json.dumps(res.get('metrics', {}), ensure_ascii=False))
    lines.append('# quality=' + json.dumps(res.get('quality', {}), ensure_ascii=False))
    for n in (res.get('notes') or [])[:8]:
        lines.append('# note=' + str(n).replace('\n', ' '))
    lines.append('# 降采样说明：wave_frame 段为原始采样浮点值（完整精度）；面板各段来自后端计算数组（line/scatter 为全分辨率数组，heat/gather 为计算网格原值）')

    try:
        x_full, _picks, lmeta = E._load_source(src, payload.get('row'), ch)
        lines.append('# section wave_frame: sample,time_s,amplitude（当前帧原始波形，未去均值）')
        lines.append('sample,time_s,amplitude')
        for i in range(st, en):
            lines.append('%d,%.4f,%r' % (i, i / fs, float(x_full[i])))
    except Exception as e:  # noqa
        lines.append('# wave_frame_error=' + str(e))

    for p in res.get('panels', []):
        typ = p.get('type'); pid = p.get('id')
        if typ == 'line' and p.get('x'):
            xs = p['x']; ser = p.get('series') or []
            lines.append('# section panel:%s type=line xLabel=%s yLabel=%s' % (pid, p.get('xLabel', ''), p.get('yLabel', '')))
            lines.append('x,' + ','.join(str(sf.get('name', 'v%d' % i)) for i, sf in enumerate(ser)))
            for i, xv in enumerate(xs):
                row = [repr(xv)]
                for sf in ser:
                    d = sf.get('data') or []
                    row.append(repr(d[i]) if i < len(d) and d[i] is not None else '')
                lines.append(','.join(row))
        elif typ == 'bars' and p.get('x'):
            chars = p.get('x'); ser = p.get('series') or []
            lines.append('# section panel:%s type=bars xLabel=%s yLabel=%s' % (pid, p.get('xLabel', ''), p.get('yLabel', '')))
            lines.append('x,' + ','.join(str(sf.get('name', 'v')) for sf in ser))
            for i, xv in enumerate(chars):
                lines.append(','.join([repr(xv)] + [repr((sf.get('data') or [None] * (i + 1))[i]) if i < len(sf.get('data') or []) and (sf.get('data') or [])[i] is not None else '' for sf in ser]))
        elif typ == 'scatter':
            for sf in (p.get('series') or []):
                pts = sf.get('points') or []
                lines.append('# section panel:%s type=scatter series=%s' % (pid, sf.get('name', '')))
                lines.append('x,y')
                for pt in pts:
                    lines.append('%s,%s' % (repr(pt[0]) if pt and pt[0] is not None else '', repr(pt[1]) if len(pt) > 1 and pt[1] is not None else ''))
            if p.get('fitLine'):
                fl = p['fitLine']
                lines.append('# section panel:%s fitLine' % pid)
                lines.append('x,y')
                for i in range(min(len(fl.get('x', [])), len(fl.get('y', [])))):
                    lines.append('%r,%r' % (fl['x'][i], fl['y'][i]))
        elif typ == 'heat':
            lines.append('# section panel:%s type=heat xLabel=%s yLabel=%s' % (pid, p.get('xLabel', ''), p.get('yLabel', '')))
            lines.append('y,' + ','.join(str(v) for v in p.get('x', [])))
            ys = p.get('y', []); z = p.get('z', [])
            for ri, row in enumerate(z):
                lines.append('%s,' % (ys[ri] if ri < len(ys) else ri) + ','.join('' if v is None else repr(v) for v in row))
        elif typ == 'gather':
            traces = p.get('traces') or []; xs = p.get('x') or []; labels = p.get('labels') or ['t%d' % i for i in range(len(traces))]
            lines.append('# section panel:%s type=gather traces=%d pickIndex=%s highlight=%s' % (pid, len(traces), p.get('pickIndex'), p.get('highlight')))
            lines.append('x,' + ','.join(str(v) for v in labels))
            for i, xv in enumerate(xs):
                row = [repr(xv)]
                for t in traces:
                    row.append(repr(t[i]) if i < len(t) and t[i] is not None else '')
                lines.append(','.join(row))

    lines.append('# section stats')
    lines.append('metric,value')
    for k, v in (res.get('metrics') or {}).items():
        if v is None:
            sv = ''
        elif isinstance(v, (dict, list)):
            sv = json.dumps(v, ensure_ascii=False)
        else:
            sv = str(v)
        if ',' in sv or '"' in sv:
            sv = '"' + sv.replace('"', '""') + '"'
        lines.append('%s,%s' % (k, sv))

    text = '\n'.join(lines) + '\n'
    tag = 'row%s' % payload.get('row') if src == 'real' else 'synth'
    sub = ('_' + payload.get('sub')) if payload.get('sub') else ''
    fname = 'attr_%s%s_%s_%s_%d_%d.csv' % (method, sub, tag, ch, st, en)
    return {'ok': True, 'filename': fname, 'csv': text, 'lines': len(lines), 'bytes': len(text.encode('utf-8')),
            'status': res.get('status'), 'dataVersion': res.get('dataVersion'), 'algorithmVersion': res.get('algorithmVersion')}



# ------------------------------------------------------------------ index builder
def build_index():
    import numpy as np
    sys.path.insert(0, str(HERE))
    import attributes as A  # noqa: E402
    d = E.dev()
    x = d['x']; arr = d['arrivals']; rows = d['rows']; sts = d['stations']; grp = d['groups']
    th = _load_thresholds()
    meta_map = {}
    if th:
        for i, r in enumerate(th.get('rows', [])):
            meta_map[int(r['idx'])] = {'i': i, 'station': r.get('station'), 'event': r.get('event')}
    tmp = INDEX_PATH.with_suffix('.jsonl.tmp')
    n = failed = 0
    t0 = time.time()
    with open(tmp, 'w', encoding='utf-8') as f:
        for j, row in enumerate(rows):
            p, s = int(arr[j, 0]), int(arr[j, 1])
            kind = 'event' if max(p, s) >= 0 else 'background'
            mm = meta_map.get(int(row), {})
            item = {'row': int(row), 'i': int(mm.get('i', j)), 'P': p, 'S': s,
                    'station': mm.get('station') or str(sts[j]), 'event': mm.get('event') or str(grp[j]),
                    'kind': kind, 'kindSource': 'thresholds.json rows / official_clean_days dev（双相缺失=背景窗，已在 V2 核实）',
                    'channels': {}}
            for name, ci in (('Z', 0), ('N', 1), ('E', 2)):
                try:
                    r = A.trace(x[j, ci, :], 100, picks={'P': p, 'S': s})
                    item['channels'][name] = {'rms': float(r['rms']), 'peak': float(r['peak_abs']),
                                              'dominant_hz': float(r['frequency'][int(np.argmax(r['amplitude']))]),
                                              'resolution_s': float(r['ac_fwhm_s']),
                                              'snr': {k: float(v['db']) for k, v in r['snr'].items()},
                                              'ar_residual_rms': float(np.sqrt(np.mean(r['ar_residual'] ** 2)))}
                except ValueError as e:
                    item['channels'][name] = {'error': str(e)}
                    failed += 1
            f.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + '\n')
            n += 1
            if n % 50 == 0:
                print('scan', n, '/', len(rows), round(time.time() - t0, 1), 's', flush=True)
            if j == 24:
                # 预检阶段测试：每 25 行截断时不再需要；此处仅保留进度刷新
                pass
    os.replace(tmp, INDEX_PATH)
    meta = {'builtAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'n': n, 'failed': failed, 'seconds': round(time.time() - t0, 1),
            'devSha': E.data_versions()['devSha'], 'algo': E.ALGO_VERSION,
            'sources': {'dataset': 'official_clean_days.npz dev 650 windows', 'channels': 'Z,N,E',
                        'trace': 'scripts/attributes/attributes.py trace()（默认参数）'}}
    (STORE / 'index_meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(meta, ensure_ascii=False))
    return meta


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'build-index':
        build_index()
    elif len(sys.argv) > 1 and sys.argv[1] == 'index-stats':
        print(json.dumps(index_stats(), ensure_ascii=False))
    elif len(sys.argv) > 1 and sys.argv[1] == 'meta':
        print(json.dumps(meta(), ensure_ascii=False)[:1200])
    else:
        print('usage: attr_api.py build-index | index-stats | meta')
