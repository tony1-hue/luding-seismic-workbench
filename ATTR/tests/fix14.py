import io, ast
base=r'F:\dsh-lab\workspace\outputs\seismic-transfer'
p=base+r'\web\app_attr.js'; s=io.open(p,encoding='utf-8').read()
a="    A.row = (st0.row && A.rowMap[st0.row]) ? Number(st0.row) : def.row;"
b="    A.row = (st0.row && A.rowMap[st0.row]) ? Number(st0.row) : def.row;\n    if (st0.row && !A.rowMap[st0.row]) toast('深链样本 row ' + st0.row + ' 不在当前数据版本（650 开发窗索引），已回退到 row ' + def.row, 'err');"
assert a in s; s=s.replace(a,b,1)
io.open(p,'w',encoding='utf-8').write(s)
p=base+r'\scripts\attributes\attr_api.py'; s=io.open(p,encoding='utf-8').read()
a="""def compute(payload, timing=False):
    t0 = time.time()
    try:
        res = E.compute(payload)"""
b="""def compute(payload, timing=False):
    \"\"\"计算入口。除 compute 字段外，可选携带 dataId / dataVersion / algorithmVersion 做版本校验（不匹配返回 status='stale'）。\"\"\"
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
        res = E.compute(payload)"""
assert a in s; s=s.replace(a,b,1)
ast.parse(s)
io.open(p,'w',encoding='utf-8').write(s)
print('fix14 ok')
