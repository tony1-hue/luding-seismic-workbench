import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\ATTR\tests\acceptance_math.py'
s=io.open(p,encoding='utf-8').read()
def rep(a,b):
    global s
    assert a in s, 'MISSING '+a[:80]
    s=s.replace(a,b,1)
rep("""import attributes as A0  # noqa: E402
""","""import attributes as A0  # noqa: E402

# 自检使用独立缓存目录（避免与线上结果缓存混用）
E.CACHE = ROOT / 'ATTR' / 'cache_selftest'
E.CACHE.mkdir(parents=True, exist_ok=True)
for _f in E.CACHE.glob('*.json'):
    _f.unlink()
""")
rep("""r_coh0 = E.compute({'source': 'synthetic', 'method': 'coherence', 'channel': 'Z', 'start': 0, 'end': 21, 'params': {'width': 21, 'il': 4, 'xl': 4}})
r_coh1 = E.compute({'source': 'synthetic', 'method': 'coherence', 'channel': 'Z', 'start': 380, 'end': 401, 'params': {'width': 21, 'il': 4, 'xl': 4}})
# 同一 (il=4,xl=4) 落在错位区 inline3-5 → 相干应低于 1""",
"""r_coh0 = E.compute({'source': 'synthetic', 'method': 'coherence', 'channel': 'Z', 'start': 380, 'end': 401, 'params': {'width': 21, 'il': 3, 'xl': 3}})
r_coh1 = E.compute({'source': 'synthetic', 'method': 'coherence', 'channel': 'Z', 'start': 380, 'end': 401, 'params': {'width': 21, 'il': 5, 'xl': 5}})
# 中心 il=3 邻域不含错位行 → ≈1；中心 il=5 邻域跨错位行 4–5，t≈390 → 低于 1""")
io.open(p,'w',encoding='utf-8').write(s)
print('ok')
