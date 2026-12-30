# -*- coding: utf-8 -*-
"""sjg：从 official_clean_days.npz 抽取授权开发集 650 窗（float32，只读）做本机属性计算镜像。"""
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

SRC = Path('/public/songyc/projects/seismology/eqt_work/tl_luding/datasets/official_clean_days.npz')


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def main():
    out = Path(sys.argv[1])
    d = np.load(SRC)
    x = d['x']
    val = d['val'].astype(bool)
    rows = np.flatnonzero(val)
    meta = {'source': str(SRC), 'sourceSha256': sha256(SRC), 'sourceBytes': SRC.stat().st_size,
            'shape': [int(v) for v in x.shape], 'dtype': str(x.dtype), 'rows': int(len(rows)),
            'generatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'sr': 100, 'channels': 'Z,N,E'}
    np.savez_compressed(out, x=x[rows].astype(np.float32), arrivals=d['arrivals'][rows].astype(np.int32),
                        rows=rows.astype(np.int32), stations=d['stations'][rows],
                        groups=d['groups'][rows], meta=np.array(json.dumps(meta, ensure_ascii=False)))
    m = {'ok': True, 'out': str(out), 'bytes': out.stat().st_size, 'rows': len(rows),
         'meta': meta, 'devP': int((d['arrivals'][rows, 0] >= 0).sum()), 'devS': int((d['arrivals'][rows, 1] >= 0).sum())}
    print(json.dumps(m, ensure_ascii=False))


if __name__ == '__main__':
    main()
