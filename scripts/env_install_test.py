# -*- coding: utf-8 -*-
"""隔离环境按需安装测试：项目内 venv + 小包（tabulate）安装 → import → 二次离线复用。

不改系统 Python；全部在 V2/state/venv-test 与 V2/state/wheelhouse 中完成。
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / 'V2/state'
VENV = STATE / 'venv-test'
WHEELS = STATE / 'wheelhouse'
PKG = 'tabulate'
OUT = STATE / 'env_install_test.json'


def run(args, timeout=180):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    return p.returncode, p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(OUT))
    ap.add_argument('--offline', action='store_true')
    args = ap.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    WHEELS.mkdir(parents=True, exist_ok=True)
    rec = {'startedAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'package': PKG, 'venv': str(VENV), 'steps': [], 'ok': False}
    t0 = time.time()
    try:
        vpy = VENV / ('Scripts/python.exe' if sys.platform.startswith('win') else 'bin/python')
        if not vpy.exists():
            rec['steps'].append('创建隔离 venv…')
            code, out = run([sys.executable, '-m', 'venv', str(VENV)])
            rec['steps'].append('venv 创建退出码 %s' % code)
            if code != 0:
                raise RuntimeError('venv 创建失败: ' + out[-300:])
        code, out = run([str(vpy), '-c', 'import importlib.util as u;print("has" if u.find_spec("%s") else "no")' % PKG])
        if code == 0 and 'has' in out:
            rec['mode'] = 'reuse'
            rec['steps'].append('venv 中已存在 %s，直接复用（离线可启动）' % PKG)
        else:
            rec['mode'] = 'offline' if args.offline else 'online'
            if args.offline:
                rec['steps'].append('离线安装：仅从本地 wheelhouse 安装…')
                code, out = run([str(vpy), '-m', 'pip', 'install', '--no-index', '--find-links', str(WHEELS), PKG], timeout=120)
                rec['steps'].append('pip(offline) 退出码 %s' % code)
                if code != 0:
                    raise RuntimeError('离线安装失败（无本地 wheel）: ' + out[-300:])
            else:
                rec['steps'].append('从 PyPI 下载 wheel 到项目 wheelhouse…')
                code, out = run([str(vpy), '-m', 'pip', 'download', '--no-deps', '-d', str(WHEELS), PKG], timeout=120)
                rec['steps'].append('pip download 退出码 %s' % code)
                if code != 0:
                    raise RuntimeError('下载失败: ' + out[-300:])
                code, out = run([str(vpy), '-m', 'pip', 'install', '--no-index', '--find-links', str(WHEELS), PKG], timeout=120)
                rec['steps'].append('pip install(本地 wheel) 退出码 %s' % code)
                if code != 0:
                    raise RuntimeError('安装失败: ' + out[-300:])
        code, out = run([str(vpy), '-c', 'import %s,sys;print(%s.__version__)' % (PKG, PKG)])
        rec['importExit'] = code
        rec['version'] = out.strip().splitlines()[-1] if out.strip() else None
        if code != 0:
            raise RuntimeError('import 失败: ' + out[-300:])
        wheels = [{'name': p.name, 'bytes': p.stat().st_size} for p in WHEELS.glob('*.whl')]
        rec['wheelhouse'] = wheels
        rec['elapsedMs'] = int((time.time() - t0) * 1000)
        rec['ok'] = True
        rec['finishedAt'] = time.strftime('%Y-%m-%d %H:%M:%S')
    except Exception as e:  # noqa
        rec['error'] = str(e)
        rec['elapsedMs'] = int((time.time() - t0) * 1000)
    Path(args.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({'ok': rec['ok'], 'mode': rec.get('mode'), 'version': rec.get('version'), 'error': rec.get('error')}, ensure_ascii=False))
    return 0 if rec['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
