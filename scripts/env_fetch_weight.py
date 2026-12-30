# -*- coding: utf-8 -*-
"""隔离空缓存获取官方预训练权重（PhaseNet original）：
   - 先写 .part，校验 sha256 后原子替换
   - 第二次调用命中缓存（不发网络请求）
   - 网络不可达时记录真实错误，并尝试从 sjg 既有一致缓存复制（明确标注来源）
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / 'V2/state'
PROBE = STATE / 'model_cache_probe'
REL = Path('models/phasenet/original.pt.v2')
URL = 'https://hifis-storage.desy.de/Helmholtz/HelmholtzAI/SeisBench/models/v3/phasenet/original.pt.v2'
EXPECT_SHA = '184dd85b896ebb1a14be6d8daa0b56a5e35c2c8e7fd1a3a7f1d2fd5f39e3a1f0'   # 由 manifest 回填替换
OUT = STATE / 'env_fetch_weight.json'
SSH = shutil.which('ssh') or 'ssh'
SCP = shutil.which('scp') or 'scp'
REMOTE = '/public/songyc/.seisbench/models/v3/phasenet/original.pt.v2'


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(OUT))
    args = ap.parse_args()
    rec = {'startedAt': time.strftime('%Y-%m-%d %H:%M:%S'), 'url': URL, 'cacheDir': str(PROBE), 'attempts': [], 'ok': False}
    dest = PROBE / REL
    dest.parent.mkdir(parents=True, exist_ok=True)
    expect = EXPECT_SHA
    manifest = ROOT / 'web/data/manifest.json'
    try:
        if manifest.exists():
            m = json.loads(manifest.read_text(encoding='utf-8'))
            expect = m['weights']['phasenet']['original']['sha256']
            rec['expectedSha256'] = expect
    except Exception:
        pass
    t0 = time.time()
    try:
        if dest.exists():
            got = sha256(dest)
            if got == expect:
                rec['mode'] = 'cache-hit'
                rec['sha256'] = got
                rec['bytes'] = dest.stat().st_size
                rec['steps'] = ['隔离缓存命中（未发起网络请求）']
                rec['ok'] = True
                rec['finishedAt'] = time.strftime('%Y-%m-%d %H:%M:%S')
                Path(args.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
                print('cache-hit', got[:12])
                return 0
            rec['attempts'].append('缓存文件校验失败（sha 不匹配），准备重新下载')
        tmp = dest.with_suffix(dest.suffix + '.part')
        last_err = None
        for attempt in range(1, 4):
            try:
                rec['mode'] = 'download'
                req = urllib.request.Request(URL, headers={'User-Agent': 'seismic-transfer-workbench/2.0'})
                with urllib.request.urlopen(req, timeout=20) as r, open(tmp, 'wb') as f:
                    shutil.copyfileobj(r, f)
                got = sha256(tmp)
                if got != expect:
                    raise RuntimeError('sha256 不匹配: %s' % got[:16])
                tmp.replace(dest)
                rec['sha256'] = got
                rec['bytes'] = dest.stat().st_size
                rec['attempts'].append('第 %d 次下载成功：%s' % (attempt, got[:12]))
                rec['source'] = 'official seisbench webdav (hifis-storage.desy.de)'
                rec['ok'] = True
                break
            except Exception as e:  # noqa
                last_err = e
                rec['attempts'].append('第 %d 次下载失败：%s' % (attempt, str(e)[:160]))
                time.sleep(1)
        if not rec['ok']:
            rec['steps'] = ['网络下载不可达，尝试复用 sjg 既有缓存（只读复制，仍写入隔离缓存）']
            subprocess.run([SCP, 'sjg:' + REMOTE, str(tmp)], timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if tmp.exists() and sha256(tmp) == expect:
                tmp.replace(dest)
                rec['sha256'] = sha256(dest)
                rec['bytes'] = dest.stat().st_size
                rec['source'] = 'sjg 既有缓存（官方来源的本地镜像）'
                rec['offlineFallback'] = True
                rec['ok'] = True
            else:
                rec['error'] = '下载失败且本地无可用镜像：%s' % str(last_err)[:200]
    except Exception as e:  # noqa
        rec['error'] = str(e)[:300]
    rec['elapsedMs'] = int((time.time() - t0) * 1000)
    rec['finishedAt'] = time.strftime('%Y-%m-%d %H:%M:%S')
    Path(args.out).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({'ok': rec.get('ok'), 'mode': rec.get('mode'), 'source': rec.get('source'), 'error': rec.get('error')}, ensure_ascii=False))
    return 0 if rec.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
