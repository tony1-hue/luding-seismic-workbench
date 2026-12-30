import io
p=r'F:\dsh-lab\workspace\outputs\seismic-transfer\ATTR\tests\acceptance_math.py'
s=io.open(p,encoding='utf-8').read()
a="""r_att = E.compute({'source': 'synthetic', 'method': 'attenuation', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
chk('synthetic attenuation Q≈80, R²=1', abs(r_att['metrics']['q'] - 80) < 0.01, r_att['metrics'])"""
b="""r_att = E.compute({'source': 'synthetic', 'method': 'attenuation', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
qm = r_att['metrics']
chk('synthetic attenuation (wave-extracted) Q≈80, theory Q=80, R²=1',
    abs(qm['q'] - qm['q_wave']) < 1e-9 and abs(qm['q_theory'] - 80) < 1e-6 and abs(qm['q_wave'] - 80) < 0.6 and abs(qm['r2'] - 1) < 1e-6,
    {'q_wave': qm['q_wave'], 'q_theory': qm['q_theory'], 'diff': qm['q_wave_minus_theory'], 'r2': qm['r2'], 'n': qm['n_valid']})
r_att2 = E.compute({'source': 'synthetic', 'method': 'attenuation', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {'src': 'theory'}})
chk('attenuation theory source returns Q=80 exactly', r_att2['status'] == 'ok' and abs(r_att2['metrics']['q'] - 80) < 1e-9, r_att2['metrics']['q'])"""
assert a in s; s=s.replace(a,b,1)
a2="""r_avo = E.compute({'source': 'synthetic', 'method': 'avo', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
chk('synthetic AVO intercept 0.2 gradient -0.1', abs(r_avo['metrics']['intercept'] - 0.2) < 1e-6 and abs(r_avo['metrics']['gradient'] + 0.1) < 1e-6, r_avo['metrics'])"""
b2="""r_avo = E.compute({'source': 'synthetic', 'method': 'avo', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {}})
chk('synthetic AVO intercept 0.2 gradient -0.1', abs(r_avo['metrics']['intercept'] - 0.2) < 1e-6 and abs(r_avo['metrics']['gradient'] + 0.1) < 1e-6, r_avo['metrics'])
r_avo2 = E.compute({'source': 'synthetic', 'method': 'avo', 'channel': 'Z', 'start': 0, 'end': 600, 'params': {'ang_hi': 10}})
chk('AVO angle range 0-10° -> insufficient (needs >=4 angles/span>=10)', r_avo2['status'] == 'insufficient' and r_avo2['metrics']['n_used'] == 3, r_avo2['metrics'].get('angles_used'))"""
assert a2 in s; s=s.replace(a2,b2,1)
io.open(p,'w',encoding='utf-8').write(s)
print('acceptance_math updated')
