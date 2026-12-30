# -*- coding: utf-8 -*-
import ast
import io

p = r'F:\dsh-lab\workspace\outputs\seismic-transfer\server.py'
s = io.open(p, encoding='utf-8').read()
old_ver = "VERSION = '2.1.0'"
assert old_ver in s
s = s.replace(old_ver, "VERSION = '2.2.0'")

helper = '''
_ATTR_MOD = None


def attr_api():
    """延迟加载地震属性引擎（numpy/scipy；仅本工程 scripts/attributes）。"""
    global _ATTR_MOD
    if _ATTR_MOD is None:
        import importlib.util
        sp = importlib.util.spec_from_file_location('attr_api', str(ROOT / 'scripts' / 'attributes' / 'attr_api.py'))
        m = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(m)
        _ATTR_MOD = m
    return _ATTR_MOD


'''
anchor = '# ------------------------------------------------------------------ HTTP'
assert anchor in s
s = s.replace(anchor, helper + anchor, 1)

a = "        if path == '/api/health':"
b = ("        if path == '/api/attr/meta':\n"
     "            try:\n"
     "                return self.send_json(200, attr_api().meta())\n"
     "            except Exception as e:  # noqa\n"
     "                return self.send_json(500, {'ok': False, 'error': str(e)})\n"
     "        if path == '/api/health':")
assert a in s
s = s.replace(a, b, 1)

a2 = "        if path == '/api/train/preflight':\n            return self.send_json(200, preflight(body))"
b2 = ("        if path.startswith('/api/attr/'):\n"
      "            name = path[len('/api/attr/'):]\n"
      "            try:\n"
      "                fn = getattr(attr_api(), name, None)\n"
      "                if name not in ('compute', 'scan', 'search') or fn is None:\n"
      "                    return self.send_json(404, {'ok': False, 'error': '未知属性接口'})\n"
      "                return self.send_json(200, fn(body))\n"
      "            except ValueError as e:\n"
      "                return self.send_json(200, {'ok': False, 'status': 'invalid', 'error': str(e), 'metrics': {}, 'panels': [], 'notes': [str(e)]})\n"
      "            except Exception as e:  # noqa\n"
      "                return self.send_json(500, {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)})\n"
      "        if path == '/api/train/preflight':\n            return self.send_json(200, preflight(body))")
assert a2 in s
s = s.replace(a2, b2, 1)
ast.parse(s)
io.open(p, 'w', encoding='utf-8').write(s)
print('server patched ok')
