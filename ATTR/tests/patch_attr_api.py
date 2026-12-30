# -*- coding: utf-8 -*-
import ast
import io

base = r'F:\dsh-lab\workspace\outputs\seismic-transfer'

# 1) attr_api.windows()
p = base + r'\scripts\attributes\attr_api.py'
s = io.open(p, encoding='utf-8').read()
if 'def windows():' not in s:
    a = 'def meta():'
    b = '''def windows():
    rows = []
    for it in _load_index():
        rows.append({'row': it['row'], 'i': it.get('i'), 'station': it.get('station'), 'event': it.get('event'),
                     'kind': it.get('kind'), 'P': it.get('P'), 'S': it.get('S')})
    return {'ok': True, 'windows': rows, 'index': index_stats(), 'dataset': meta()['dataset']}


def meta():'''
    assert a in s
    s = s.replace(a, b, 1)
    ast.parse(s)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('attr_api windows added')

# 2) server GET /api/attr/windows
p = base + r'\server.py'
s = io.open(p, encoding='utf-8').read()
a = "        if path == '/api/attr/meta':"
if '/api/attr/windows' not in s:
    b = ("        if path == '/api/attr/windows':\n"
         "            try:\n"
         "                return self.send_json(200, attr_api().windows())\n"
         "            except Exception as e:  # noqa\n"
         "                return self.send_json(500, {'ok': False, 'error': str(e)})\n"
         "        if path == '/api/attr/meta':")
    assert a in s
    s = s.replace(a, b, 1)
    ast.parse(s)
    io.open(p, 'w', encoding='utf-8').write(s)
    print('server windows route added')
