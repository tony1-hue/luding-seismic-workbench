# -*- coding: utf-8 -*-
import ast
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p = base + r'\scripts\attributes\attr_api.py'
s = io.open(p, encoding='utf-8').read()

# 合成说明
a = "'info': 'synthetic-v2 · seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 空间网格（错位界面 inline 4–5，t≥350，+5 点）· 7 角度道集 · Q=80 谱对',"
b = "'info': 'synthetic-v3 · seed=42 · 12 Hz Ricker · P=200/S=400 · 9×9×600 空间网格（错位界面 inline 4–5，t≥350，+5 点）· 7 角度道集 · Q=80 理论谱对 + 近/远道时间波形（中心 200/250）',"
if a in s:
    s = s.replace(a, b, 1)
else:
    print('WARN synthetic info pattern not found')

EXPORT = '''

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
        lines.append('# note=' + str(n).replace('\\n', ' '))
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

    text = '\\n'.join(lines) + '\\n'
    tag = 'row%s' % payload.get('row') if src == 'real' else 'synth'
    sub = ('_' + payload.get('sub')) if payload.get('sub') else ''
    fname = 'attr_%s%s_%s_%s_%d_%d.csv' % (method, sub, tag, ch, st, en)
    return {'ok': True, 'filename': fname, 'csv': text, 'lines': len(lines), 'bytes': len(text.encode('utf-8')),
            'status': res.get('status'), 'dataVersion': res.get('dataVersion'), 'algorithmVersion': res.get('algorithmVersion')}


'''
anchor = '\n# ------------------------------------------------------------------ index builder'
assert anchor in s
if 'def export_csv(' not in s:
    s = s.replace(anchor, EXPORT + anchor, 1)
ast.parse(s)
io.open(p, 'w', encoding='utf-8').write(s)
print('attr_api patched')

# ---- server: allow csv ----
p = base + r'\server.py'
s = io.open(p, encoding='utf-8').read()
a = "if name not in ('compute', 'scan', 'search') or fn is None:"
b = "if name not in ('compute', 'scan', 'search', 'csv') or fn is None:"
if a in s:
    s = s.replace(a, b, 1)
    ast.parse(s)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('server csv route allowed')
else:
    print('WARN server route pattern not found')
