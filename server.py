# -*- coding: utf-8 -*-
"""泸定 · 震相工作台 V2 本地服务（仅 127.0.0.1，标准库）。

API 白名单（不含任意命令/任意文件读取）：
  GET  /api/health                  健康检查
  GET  /api/version                 版本与数据版本
  GET  /api/runs                    运行列表（微型训练 + 登记运行）
  GET  /api/runs/<id>[?since=n]     运行状态 / 指标 / 增量日志
  POST /api/runs/<id>/cancel        取消（仅本项目创建且身份匹配的运行）
  POST /api/train/preflight         只读预检（固定字段白名单）
  POST /api/train/submit            提交（mode=micro 本机隔离微型训练；mode=real 需 confirm 且预检通过）
  POST /api/jobs/<type>             type ∈ reparse|envcheck|installtest|fetchweight
  GET  /api/jobs/<id>               作业状态
  POST /api/models/import           上传 state_dict 文件（octet-stream，≤64MB），只读检测、不执行代码
其余为 web/ 静态文件。
"""
import ctypes
import hashlib
import http.server
import json
import os
import re
import shutil
import socketserver
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
V2 = ROOT / 'V2'
STATE = V2 / 'state'
ATTR = ROOT / 'ATTR'
RUNS = STATE / 'runs'
JOBS = STATE / 'jobs'
UPLOADS = STATE / 'uploads'
LOGS = V2 / 'logs'
VERSION = '2.3.0'
for d in (STATE, RUNS, JOBS, UPLOADS, LOGS):
    d.mkdir(parents=True, exist_ok=True)

PY = sys.executable
SSH = shutil.which('ssh') or 'ssh'
SCP = shutil.which('scp') or 'scp'
REMOTE = '/public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230'
REMOTE_PY = '/public/songyc/envs/eqt/bin/python'
REMOTE_ACCEPT = REMOTE + '/accept_runs'
REMOTE_TRAIN = REMOTE + '/train_runs'
IMPORTS_WEB = WEB / 'data' / 'imports'
IMPORTED_FILE = WEB / 'data' / 'imported_models.json'
IDEM_FILE = STATE / 'idem.json'
GPU_VIEW_CACHE = {'t': 0, 'gpus': []}

_JOBS = {}
_LOCK = threading.Lock()


def now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def write_json(path, obj):
    tmp = Path(str(path) + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return default


def run_cmd(args, timeout=600, cwd=None, env=None):
    """固定参数模板执行，返回 (code, output)。"""
    try:
        p = subprocess.run(args, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, encoding='utf-8', errors='replace', timeout=timeout)
        return p.returncode, p.stdout or ''
    except FileNotFoundError as e:
        return 127, str(e)
    except subprocess.TimeoutExpired as e:
        return 124, (e.stdout or '') + '\n[timeout] %ss' % timeout



_TORCH_PY = None
TORCH_CANDIDATES = [sys.executable, r'E:\dsh-sd\python310\python.exe']


def torch_python():
    """选一个能 import torch 的解释器运行微型训练（本机项目隔离环境缺失时回退到既有可用环境）。"""
    global _TORCH_PY
    if _TORCH_PY:
        return _TORCH_PY
    for cand in TORCH_CANDIDATES:
        if not Path(cand).exists():
            continue
        code, out = run_cmd([cand, '-c', 'import torch;torch.optim.AdamW([torch.nn.Parameter(torch.zeros(1))],lr=1e-3);print(torch.__version__)'], timeout=180)
        if code == 0:
            _TORCH_PY = cand
            return cand
    _TORCH_PY = sys.executable
    return _TORCH_PY


# ------------------------------------------------------------------ jobs
class Job:
    def __init__(self, jtype, title, payload=None):
        self.id = 'J' + time.strftime('%m%d%H%M%S') + '-' + uuid.uuid4().hex[:4]
        self.type = jtype
        self.title = title
        self.payload = payload or {}
        self.state = 'queued'
        self.startedAt = now()
        self.finishedAt = None
        self.steps = []
        self.result = None
        self.error = None
        self.persist()

    def step(self, msg):
        self.steps.append({'t': time.strftime('%H:%M:%S'), 'msg': str(msg)[-400:]})
        self.steps = self.steps[-60:]
        self.persist()

    def finish(self, state, result=None, error=None):
        self.state = state
        self.result = result
        self.error = error
        self.finishedAt = now()
        self.persist()

    def persist(self):
        write_json(JOBS / (self.id + '.json'), self.__dict__)


def _ssh_py(script, timeout=300):
    """在 sjg 的固定环境下执行内联 Python（脚本为固定模板，不接受外部拼接内容）。"""
    code, out = run_cmd([SSH, 'sjg', REMOTE_PY + ' -'], timeout=timeout)
    return code, out


def job_reparse(job):
    job.state = 'running'; job.persist()
    job.step('连接 sjg，运行 seismic_export.py（结构/激活/热力图）…')
    cmd = ("cd %s && %s seismic_export.py --out export && %s seismic_thresholds.py && echo ALLDONE"
           % (REMOTE, REMOTE_PY, REMOTE_PY))
    code, out = run_cmd([SSH, 'sjg', cmd], timeout=400)
    for line in out.strip().splitlines()[-6:]:
        job.step(line)
    if code != 0 or 'ALLDONE' not in out:
        return job.finish('failed', error='远端导出失败（退出码 %s）' % code)
    job.step('拉取导出结果到 web/data …')
    code, out = run_cmd([SCP, '-r', 'sjg:%s/export/*' % REMOTE, str(WEB / 'data')], timeout=120)
    if code != 0:
        return job.finish('failed', error='scp 失败: ' + out[-300:])
    job.step('完成：结构与阈值数据已更新')
    job.finish('done', result={'files': ['manifest.json', 'arch_*.json', 'features_*.json', 'samples.json', 'thresholds.json']})


def job_envcheck(job):
    job.state = 'running'; job.persist()
    job.step('本机 + sjg 环境检查…')
    code, out = run_cmd([PY, str(ROOT / 'scripts' / 'env_probe.py'), '--out', str(STATE / 'env.json')], timeout=90)
    for line in out.strip().splitlines()[-8:]:
        job.step(line)
    job.finish('done' if code == 0 else 'failed',
               result={'snapshot': str(STATE / 'env.json')} if code == 0 else None,
               error=None if code == 0 else 'env_probe 退出码 %s' % code)


def job_installtest(job):
    job.state = 'running'; job.persist()
    job.step('在隔离 venv 中执行依赖按需安装测试（不触碰系统环境）…')
    code, out = run_cmd([PY, str(ROOT / 'scripts' / 'env_install_test.py'), '--out', str(STATE / 'env_install_test.json')], timeout=240)
    for line in out.strip().splitlines()[-10:]:
        job.step(line)
    res = read_json(STATE / 'env_install_test.json')
    job.finish('done' if code == 0 else 'failed', result=res, error=None if code == 0 else '安装测试失败（见详情）')


def job_fetchweight(job):
    job.state = 'running'; job.persist()
    job.step('在隔离空缓存目录获取官方预训练权重（PhaseNet original）…')
    code, out = run_cmd([PY, str(ROOT / 'scripts' / 'env_fetch_weight.py'), '--out', str(STATE / 'env_fetch_weight.json')], timeout=240)
    for line in out.strip().splitlines()[-10:]:
        job.step(line)
    res = read_json(STATE / 'env_fetch_weight.json')
    job.finish('done' if code == 0 else 'failed', result=res, error=None if code == 0 else '权重获取失败（见详情）')


def import_id_of(sha):
    return 'imp-' + sha[:8]


def job_importbuild(job):
    """导入权重 → 上传 sjg → 真实加载/前向/生成架构与特征 → 拉回工作台数据。"""
    pl = job.payload or {}
    fam = pl.get('family'); sha = pl.get('sha'); up_file = pl.get('file'); name = pl.get('name')
    job.state = 'running'; job.persist()
    if fam not in ('phasenet', 'eqtransformer') or not re.fullmatch(r'[0-9a-f]{64}', sha or '') or not re.fullmatch(r'[A-Za-z0-9_.-]{1,90}', up_file or ''):
        return job.finish('failed', error='导入作业参数不合法')
    iid = import_id_of(sha)
    src = UPLOADS / up_file
    if not src.exists():
        return job.finish('failed', error='上传文件已不在 UPLOADS')
    job.step('上传权重到 sjg（只读挂载到 imports/%s.pt）…' % sha[:8])
    code, out = run_cmd([SCP, str(src), 'sjg:%s/imports/%s.pt' % (REMOTE, sha)], timeout=180)
    if code != 0:
        return job.finish('failed', error='scp 失败: ' + (out or '')[-200:])
    job.step('sjg：加载结构（SeisBench）→ strict load_state_dict → forward hook 提取结构与激活 …')
    code, out = run_cmd([SSH, 'sjg', 'cd %s && %s -u remote_import.py --model %s --weight imports/%s.pt --out export_import/%s'
                         % (REMOTE, REMOTE_PY, fam, sha, iid)], timeout=420)
    tail = (out or '').strip().splitlines()
    job.step('sjg 返回：' + (tail[-1][:300] if tail else '无输出'))
    code2, res_txt = run_cmd([SSH, 'sjg', 'cd %s && cat export_import/%s/import_result.json' % (REMOTE, iid)], timeout=30)
    res = {}
    try:
        res = json.loads(res_txt)
    except Exception:
        res = {'ok': False, 'error': '无法读取远端 import_result.json：' + (res_txt or '')[:200]}
    if not res.get('ok'):
        return job.finish('failed', result=res, error=res.get('error') or '导入解析失败')
    IMPORTS_WEB.mkdir(parents=True, exist_ok=True)
    dest = IMPORTS_WEB / iid
    dest.mkdir(parents=True, exist_ok=True)
    job.step('拉回架构图 / 特征 / 元数据…')
    for fn in ('arch_%s.json' % fam, 'features_%s.json' % fam, 'import_result.json', 'import_model.json'):
        c, o = run_cmd([SCP, 'sjg:%s/export_import/%s/%s' % (REMOTE, iid, fn), str(dest / fn)], timeout=180)
        if c != 0:
            return job.finish('failed', error='scp %s 失败: %s' % (fn, (o or '')[-200:]))
    entry = {'id': iid, 'model': fam, 'name': (pl.get('name') or ('%s 导入' % fam)), 'sha256': sha,
             'bytes': pl.get('bytes'), 'createdAt': now(), 'params': res.get('params'), 'leaves': res.get('leaves'),
             'probMaxDiffVsOriginal': res.get('probMaxDiffVsOriginal'), 'changedTensors': res.get('changedTensors'),
             'source': 'upload（可信本地文件）', 'archFile': 'imports/%s/arch_%s.json' % (iid, fam),
             'featuresFile': 'imports/%s/features_%s.json' % (iid, fam)}
    items = read_json(IMPORTED_FILE) or []
    if not isinstance(items, list):
        items = []
    items = [x for x in items if x.get('id') != iid] + [entry]
    write_json(IMPORTED_FILE, items)
    job.step('导入完成：%s（%s 参数，%s 叶模块）' % (iid, res.get('params'), res.get('leaves')))
    job.finish('done', result=entry)


JOB_RUNNERS = {'reparse': job_reparse, 'envcheck': job_envcheck, 'installtest': job_installtest,
               'fetchweight': job_fetchweight, 'importbuild': job_importbuild}


def start_job(jtype, title, payload=None):
    job = Job(jtype, title, payload)
    _JOBS[job.id] = job

    def target():
        try:
            JOB_RUNNERS[jtype](job)
        except Exception as e:  # noqa
            job.finish('failed', error=str(e))

    threading.Thread(target=target, daemon=True).start()
    return job


# ------------------------------------------------------------------ runs
def load_run(run_id):
    safe = re.fullmatch(r'[A-Za-z0-9_-]{4,40}', run_id or '')
    if not safe:
        return None, None, None
    d = RUNS / run_id
    if not d.is_dir():
        return None, None, None
    job = read_json(d / 'job.json')
    metrics = read_json(d / 'metrics.json')
    log_path = d / 'train.jsonl'
    return d, job, metrics, log_path


def pid_alive(pid):
    try:
        if not pid:
            return False
        if os.name == 'nt':
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
            if not h:
                return False
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def effective_job_state(d, job):
    m = read_json(d / 'metrics.json') or {}
    st = m.get('state') or job.get('state') or 'queued'
    if st in ('queued', 'running') and not m:
        proc = read_json(d / 'proc.json') or {}
        pid = proc.get('pid')
        if pid and not pid_alive(pid):
            st = 'failed'
            job['state'] = 'failed'
            job['error'] = '启动后进程已退出且未写出指标（见运行目录 proc.log）'
    return st


def run_summary(run_id, job):
    d = RUNS / run_id
    m = read_json(d / 'metrics.json') or {}
    return {
        'id': run_id, 'mode': job.get('mode'), 'model': job.get('config', {}).get('model'),
        'createdAt': job.get('createdAt'), 'source': job.get('source'),
        'state': job.get('state', m.get('state', 'unknown')),
        'steps': m.get('step'), 'totalSteps': job.get('config', {}).get('steps') or job.get('steps'),
    }


# ------------------------------------------------------------------ config validation
FIELDS = {
    'model': (str, lambda v: v in ('phasenet', 'eqtransformer'), 'phasenet | eqtransformer'),
    'weight': (str, lambda v: v in ('original', 'candidate'), 'original | candidate'),
    'dataset': (str, lambda v: v == 'official_clean_days', 'official_clean_days'),
    'epochs': (int, lambda v: 1 <= v <= 5, '1–5'),
    'batch': (int, lambda v: 1 <= v <= 64, '1–64'),
    'lr': (float, lambda v: 1e-6 <= v <= 1e-2, '1e-6 – 1e-2'),
    'seed': (int, lambda v: 0 <= v <= 99999, '0–99999'),
    'threads': (int, lambda v: 1 <= v <= 16, '1–16'),
    'pos_w': (float, lambda v: 0 <= v <= 50, '0–50'),
    'det_w': (float, lambda v: 0 <= v <= 5, '0–5'),
    'label': (str, lambda v: v in ('gaussian', 'triangle'), 'gaussian | triangle'),
    'device': (str, lambda v: v in ('cpu', 'sjg-l20'), 'cpu | sjg-l20'),
    'mode': (str, lambda v: v in ('micro', 'real'), 'micro | real'),
    'steps': (int, lambda v: 5 <= v <= 400, '5–400（微型联调）'),
    'freeze': (list, lambda v: len(v) <= 64 and all(isinstance(x, str) and re.fullmatch(r'[A-Za-z0-9_.]{1,40}', x) for x in v), '模块 id 列表'),
    'scenario': (str, lambda v: v in ('normal', 'cancel', 'fail'), 'normal | cancel | fail（微型训练故障演练）'),
    'confirm': (str, lambda v: v in ('', 'SUBMIT-REAL'), ''),
    'accept': (bool, lambda v: isinstance(v, bool), 'true | false（实机联调：≤2 步、隔离小样本）'),
    'gpu': (int, lambda v: -1 <= v <= 7, '-1（自动空闲卡）| 0–7'),
    'bn_policy': (str, lambda v: v in ('update', 'freeze'), 'update | freeze'),
    'preflightDigest': (str, lambda v: v == '' or bool(re.fullmatch(r'[0-9a-f]{16,64}', v)), '预检摘要（hex）'),
    'idemKey': (str, lambda v: v == '' or bool(re.fullmatch(r'[A-Za-z0-9_-]{8,64}', v)), '8–64 字符幂等键'),
}
DEFAULTS = {
    'model': 'eqtransformer', 'weight': 'original', 'dataset': 'official_clean_days',
    'epochs': 1, 'batch': 8, 'lr': 5e-5, 'seed': 42, 'threads': 3, 'pos_w': 12.0, 'det_w': 0.5,
    'label': 'gaussian', 'device': 'sjg-l20', 'mode': 'micro', 'steps': 90, 'freeze': [], 'scenario': 'normal', 'confirm': '',
    'accept': False, 'gpu': -1, 'bn_policy': 'update', 'preflightDigest': '', 'idemKey': '',
}


def validate_config(cfg):
    errors, clean = [], {}
    if not isinstance(cfg, dict):
        return ['config 必须是对象'], {}
    for k, v in cfg.items():
        if k not in FIELDS:
            errors.append('%s: 不在允许字段内（白名单）' % k)
            continue
        typ, pred, hint = FIELDS[k]
        if typ is float and isinstance(v, int) and not isinstance(v, bool):
            v = float(v)
        if typ is int and isinstance(v, bool):
            errors.append('%s: 类型应为 %s（%s）' % (k, typ.__name__, hint)); continue
        if not isinstance(v, typ):
            errors.append('%s: 类型应为 %s（%s）' % (k, typ.__name__, hint)); continue
        try:
            ok = pred(v)
        except Exception:
            ok = False
        if not ok:
            errors.append('%s=%r 超出允许范围或取值（%s）' % (k, v, hint)); continue
        clean[k] = v
    for k, v in DEFAULTS.items():
        clean.setdefault(k, v)
    return errors, clean


def config_digest(clean):
    """预检摘要：仅覆盖影响执行结果的配置字段（不含 confirm / digest / idemKey）。"""
    keys = ['model', 'weight', 'dataset', 'epochs', 'batch', 'lr', 'seed', 'threads', 'pos_w', 'det_w', 'label',
            'device', 'mode', 'steps', 'freeze', 'scenario', 'accept', 'gpu', 'bn_policy']
    payload = {k: clean.get(k) for k in keys}
    payload['accept'] = bool(payload.get('accept'))
    payload['freeze'] = sorted(payload.get('freeze') or [])
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def ssh_quote(x):
    return "'" + str(x).replace("'", "'\"'\"'") + "'"


def remote_preflight(model, weight, accept):
    code, out = run_cmd([SSH, 'sjg', 'cd %s && %s remote_preflight.py --model %s --weight %s --accept %d'
                         % (REMOTE, REMOTE_PY, model, weight, 1 if accept else 0)], timeout=40)
    for line in reversed(out.strip().splitlines()):
        line = line.strip()
        if line.startswith('{'):
            try:
                return json.loads(line)
            except Exception:
                continue
    return {'ok': False, 'errors': ['远端预检无输出（ssh 退出码 %s）：%s' % (code, (out or '')[-200:])], 'checks': [], 'warnings': []}


def real_command_preview(clean, run_id='<run_id>'):
    acc = bool(clean.get('accept'))
    base = 'accept_runs' if acc else 'train_runs'
    args = (('--run-id %s --model %s --weight %s --out %s/%s --epochs %d --batch %d --lr %g --seed %d '
             '--pos-w %g --det-w %g --label %s --threads %d --freeze %s --bn-policy %s --gpu %d --accept %d --max-steps %d')
            % (run_id, clean['model'], clean['weight'], base, run_id,
               clean['epochs'], clean['batch'], clean['lr'], clean['seed'], clean['pos_w'], clean['det_w'],
               clean['label'], clean['threads'], ','.join(clean.get('freeze') or []), clean['bn_policy'],
               clean['gpu'], 1 if acc else 0, 2 if acc else 0))
    return "ssh sjg 'cd %s && mkdir -p %s/%s && %s -u remote_train.py %s'" % (REMOTE, base, run_id, REMOTE_PY, args)


def preflight(cfg):
    errors, clean = validate_config(cfg)
    warnings, checks = [], []
    manifest = read_json(WEB / 'data' / 'manifest.json') or {}
    ds = manifest.get('dataset', {})
    if not manifest:
        errors.append('manifest: 缺少 web/data/manifest.json，请先同步或重新解析')
    model = clean.get('model')
    weights = manifest.get('models', [])
    if manifest and not any(m.get('id') == model for m in weights):
        errors.append('模型：manifest 中不存在 %s（导入模型请先完成解析）' % model)
    trainable = None
    try:
        arch = read_json(WEB / 'data' / ('arch_%s.json' % model)) or {}
        total = 0
        for mm in manifest.get('models', []):
            if mm.get('id') == model:
                total = mm.get('weights', {}).get('original', {}).get('totalParams', 0)
        frozen = sum(b.get('params', 0) for b in arch.get('blocks', []) if b.get('id') in (clean.get('freeze') or []))
        trainable = {'total': total, 'frozen': frozen, 'ratio': round((total - frozen) / total, 4) if total else None,
                     'frozenBlocks': [b.get('label') for b in arch.get('blocks', []) if b.get('id') in (clean.get('freeze') or [])]}
    except Exception:
        pass
    rs_holder = {}
    if clean.get('mode') == 'real':
        if clean.get('device') != 'sjg-l20':
            warnings.append('真实训练固定使用 sjg GPU（device 字段仅记录）')
        rs = remote_preflight(model, clean.get('weight', 'original'), bool(clean.get('accept')))
        rs_holder['remote'] = rs
        for e in rs.get('errors', []):
            errors.append('sjg: ' + e)
        for w in rs.get('warnings', []):
            warnings.append('sjg: ' + w)
        checks.extend(rs.get('checks', []))
        checks.append('输出根目录：%s/%s（独立 run_id 子目录，不覆盖历史 run1）'
                      % (REMOTE, 'accept_runs' if clean.get('accept') else 'train_runs'))
        checks.append('数据与权重在 sjg 就地读取，仅回传指标/日志/权重摘要，不复制原始波形')
        if clean.get('accept'):
            checks.append('验收联调模式：服务端硬限制 ≤2 个优化步、16 训练窗 / 32 验证窗（仅验收，不作为科研结果）')
            if clean.get('epochs') != 1:
                warnings.append('验收联调强制 epochs=1')
            if clean.get('model') == 'phasenet':
                checks.append('PhaseNet 适配：SeisBench PyTorch · ENZ 3001 点（自 60 s 窗偏移 500 裁窗）· softmax N/P/S 软交叉熵')
            else:
                checks.append('EQTransformer：SeisBench PyTorch · ZNE 6000 点 · offfix 损失语义（σ=10 高斯 + 检测段 + pos_w/det_w）')
        if rs.get('gpuPick'):
            checks.append('本预检将使用 GPU%s（自动选空闲卡，可由 gpu 字段指定）' % rs['gpuPick']['index'])
        if rs.get('data'):
            dd = rs['data']
            checks.append('数据校验：sha256 %s… · %s · 训练 %d / 开发 %d' % ((dd.get('sha256') or '')[:12], dd.get('shape'), dd.get('trainCount', 0), dd.get('devCount', 650)))
        if rs.get('running'):
            warnings.append('sjg 上已有 remote_train.py 进程：%s' % rs['running'][0][:120])
    else:
        checks.append('数据：official_clean_days.npz 训练 %s / 开发 %s' % (ds.get('train'), ds.get('dev')))
        if ds.get('overlap_groups') not in (None, 0):
            errors.append('数据：训练/开发存在跨组事件')
        checks.append('微型训练：本机 torch CPU 合成数据（隔离目录 V2/state/runs），不读取科研数据')
    if clean.get('lr', 0) < 1e-6:
        errors.append('lr: 低于 1e-6，按规则判学习率下溢风险')
    if clean.get('mode') == 'real' and clean.get('confirm') != 'SUBMIT-REAL':
        warnings.append('正式/验收提交需在界面确认摘要（服务端校验 confirm 与预检摘要）')
    cmd_real = real_command_preview(clean)
    cmd_micro = ('python micro_train.py --run-dir RUNS/<run_id> --steps %d --seed %d --lr %g --batch %d --mode %s'
                 % (clean.get('steps', 90), clean.get('seed', 42), 1e-3, min(64, clean.get('batch', 16)),
                    'fail' if clean.get('scenario') == 'fail' else 'normal'))
    out = {
        'ok': not errors, 'errors': errors, 'warnings': warnings, 'checks': checks, 'config': clean,
        'command': cmd_real if clean.get('mode') == 'real' else cmd_micro,
        'trainable': trainable,
        'weights': {m.get('id'): {k: (v.get('file') or {}).get('sha256', '')[:16] for k, v in m.get('weights', {}).items()}
                    for m in weights},
        'dataSha256': ds.get('sha256', '')[:16],
        'digest': config_digest(clean),
        'mode': clean.get('mode'),
    }
    if rs_holder.get('remote'):
        rs = rs_holder['remote']
        out['remote'] = {'gpuPick': rs.get('gpuPick'), 'gpus': rs.get('gpus'), 'data': rs.get('data'),
                         'weights': rs.get('weights'), 'disk': rs.get('disk'), 'running': rs.get('running'),
                         'entry': rs.get('entry'), 'host': rs.get('host'), 'torch': rs.get('torch'),
                         'seisbench': rs.get('seisbench'), 'python': rs.get('python')}
    return out


def submit(cfg):
    errors, clean = validate_config(cfg)
    if errors:
        return {'ok': False, 'code': 'INVALID_CONFIG', 'errors': errors}
    if clean['mode'] == 'micro':
        pf = preflight(clean)
        if not pf['ok']:
            return {'ok': False, 'errors': pf['errors'], 'preflight': pf}
        run_id = 'run-' + time.strftime('%m%d%H%M%S') + '-' + uuid.uuid4().hex[:5]
        rd = RUNS / run_id
        rd.mkdir(parents=True, exist_ok=False)
        job = {'id': run_id, 'mode': 'micro', 'accept': False, 'source': 'micro-test', 'createdAt': now(),
               'state': 'queued', 'config': clean, 'steps': clean.get('steps', 90), 'owner': os.getpid()}
        write_json(rd / 'job.json', job)
        args = [torch_python(), str(ROOT / 'scripts' / 'micro_train.py'), '--run-dir', str(rd),
                '--steps', str(clean.get('steps', 90)), '--seed', str(clean.get('seed', 42)),
                '--batch', str(min(64, clean.get('batch', 16))), '--mode', clean.get('scenario', 'normal')]
        logf = open(rd / 'proc.log', 'w', encoding='utf-8')
        proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, cwd=str(ROOT))
        write_json(rd / 'proc.json', {'pid': proc.pid, 'startedAt': now()})
        return {'ok': True, 'runId': run_id, 'mode': 'micro', 'state': 'running', 'pid': proc.pid,
                'message': '微型训练已在隔离运行目录启动'}
    # ---------------- real / acceptance run (sjg) ----------------
    digest = config_digest(clean)
    if clean.get('preflightDigest') != digest:
        return {'ok': False, 'code': 'PREFLIGHT_MISMATCH',
                'errors': ['预检摘要与当前配置不一致（配置在预检后被修改），请重新预检后再确认提交'],
                'expectedDigest': digest}
    if clean.get('confirm') != 'SUBMIT-REAL':
        return {'ok': False, 'code': 'CONFIRM_REQUIRED',
                'errors': ['缺少界面确认：提交正式/验收训练必须在弹窗中明确勾选确认（confirm=SUBMIT-REAL），服务端不会自动填入']}
    idem = clean.get('idemKey') or ''
    idem_map = read_json(IDEM_FILE) or {}
    if idem and idem in idem_map:
        rid = idem_map[idem]
        job = read_json(RUNS / rid / 'job.json') or {}
        if job:
            return {'ok': True, 'runId': rid, 'reused': True, 'mode': 'real', 'accept': bool(job.get('accept')),
                    'state': job.get('state'), 'message': '幂等键命中：返回同一 run_id，未重复启动'}
    pf = preflight(clean)
    if not pf['ok']:
        return {'ok': False, 'code': 'PREFLIGHT_FAILED', 'errors': pf['errors'], 'preflight': pf}
    accept = bool(clean.get('accept'))
    if accept:
        clean = dict(clean); clean['epochs'] = 1; clean['batch'] = min(clean.get('batch', 8), 8)
    max_steps = 2 if accept else 0
    run_id = ('acc-' if accept else 'run-') + time.strftime('%m%d%H%M%S') + '-' + uuid.uuid4().hex[:5]
    base = 'accept_runs' if accept else 'train_runs'
    out_rel = base + '/' + run_id
    rd = RUNS / run_id
    rd.mkdir(parents=True, exist_ok=False)
    args = ['--run-id=' + run_id, '--model=' + clean['model'], '--weight=' + clean['weight'], '--out=' + out_rel,
            '--epochs=' + str(clean['epochs']), '--batch=' + str(clean['batch']), '--lr=' + repr(float(clean['lr'])),
            '--seed=' + str(clean['seed']), '--pos-w=' + repr(float(clean['pos_w'])), '--det-w=' + repr(float(clean['det_w'])),
            '--label=' + clean['label'], '--threads=' + str(clean['threads']),
            '--freeze=' + ','.join(clean.get('freeze') or []),
            '--bn-policy=' + clean['bn_policy'], '--gpu=' + str(clean['gpu']), '--accept=' + ('1' if accept else '0'),
            '--max-steps=' + str(max_steps)]
    cmd = 'cd %s && mkdir -p %s && nohup %s -u remote_train.py %s > %s/train.log 2>&1 & echo PID=$!' % (
        REMOTE, out_rel, REMOTE_PY, ' '.join(args), out_rel)
    code, out = run_cmd([SSH, 'sjg', cmd], timeout=30)
    m = re.search(r'PID=(\d+)', out or '')
    if code != 0 or not m:
        return {'ok': False, 'code': 'REMOTE_LAUNCH_FAILED', 'errors': ['sjg 启动失败（退出码 %s）：%s' % (code, (out or '')[-300:])],
                'command': pf['command']}
    pid = int(m.group(1))
    job = {'id': run_id, 'mode': 'real', 'accept': accept, 'source': 'acceptance-run' if accept else 'real-train',
           'createdAt': now(), 'state': 'queued', 'config': clean, 'steps': max_steps or None, 'totalSteps': None,
           'owner': os.getpid(), 'idemKey': idem, 'preflightDigest': digest,
           'remote': {'host': 'sjg', 'out': out_rel, 'absOut': REMOTE + '/' + out_rel, 'pid': pid, 'launchedAt': now()},
           'command': pf['command'], 'entry': (pf.get('remote') or {}).get('entry', {}).get('sha256', '')}
    write_json(rd / 'job.json', job)
    if idem:
        idem_map[idem] = run_id
        write_json(IDEM_FILE, idem_map)
    return {'ok': True, 'runId': run_id, 'mode': 'real', 'accept': accept, 'pid': pid, 'out': out_rel,
            'state': 'running', 'message': '已通过 sjg 执行器启动（%s）' % ('验收联调 ≤2 步' if accept else '正式训练')}


# ------------------------------------------------------------------ remote run sync
_SYNC_CACHE = {}


def sync_real_run(run_id, job, force=False):
    """从 sjg 拉取真实运行的 status/metrics/train.jsonl/train.log 镜像到本地运行目录。"""
    rd = RUNS / run_id
    rem = (job or {}).get('remote') or {}
    out_rel = rem.get('out')
    pid = int(rem.get('pid') or 0)
    if not out_rel or not re.fullmatch(r'(accept_runs|train_runs)/[A-Za-z0-9_.-]+', out_rel):
        return None
    now_ts = time.time()
    last = _SYNC_CACHE.get(run_id)
    if not force and last and now_ts - last[0] < 1.0:
        return last[1]
    cmd = ("cd %s && O=%s; echo '@@S'; [ -f $O/status.json ] && cat $O/status.json || echo '{}'; "
           "echo '@@M'; [ -f $O/metrics.json ] && cat $O/metrics.json || true; "
           "echo '@@L'; [ -f $O/train.jsonl ] && cat $O/train.jsonl || true; "
           "echo '@@G'; [ -f $O/train.log ] && tail -n 120 $O/train.log || true; "
           "echo '@@P'; kill -0 %d 2>/dev/null && echo alive || echo dead") % (REMOTE, out_rel, pid)
    code, out = run_cmd([SSH, 'sjg', cmd], timeout=25)
    if code != 0:
        _SYNC_CACHE[run_id] = (now_ts, {'error': (out or '')[-200:]})
        return _SYNC_CACHE[run_id][1]
    parts = re.split(r'@@[SMLGP]\n?', '\n' + out)
    try:
        status = json.loads((parts[1] if len(parts) > 1 else '').strip() or '{}')
    except Exception:
        status = {}
    metrics = None
    if len(parts) > 2 and parts[2].strip():
        try:
            metrics = json.loads(parts[2])
        except Exception:
            metrics = None
    lines = parts[3] if len(parts) > 3 else ''
    logtext = parts[4] if len(parts) > 4 else ''
    alive = 'alive' in (parts[5] if len(parts) > 5 else '')
    if lines.strip():
        (rd / 'train.jsonl').write_text(lines.strip('\n') + '\n', encoding='utf-8')
    if logtext.strip():
        (rd / 'proc.log').write_text(logtext, encoding='utf-8')
    stt = status.get('state')
    err = status.get('error')
    if not stt:
        if alive:
            stt = 'running'
        else:
            tail = [x for x in logtext.strip().splitlines() if x.strip()]
            stt = 'failed'
            if not err and tail:
                err = tail[-1][:300]
    merged = dict(metrics or {})
    for k in ('step', 'totalSteps', 'loss', 'lr', 'gradNorm', 'gpu', 'elapsed', 'eta', 'throughput', 'epoch', 'phase'):
        if status.get(k) is not None and k not in merged:
            merged[k] = status[k]
    if err and not merged.get('error'):
        merged['error'] = err
    merged['state'] = stt
    if status.get('updatedAt'):
        merged['updatedAt'] = status['updatedAt']
    if stt:
        job['state'] = stt
        job['pid'] = status.get('pid') or pid
        write_json(rd / 'job.json', job)
        write_json(rd / 'metrics.json', merged)
    res = {'status': status, 'metrics': merged, 'seq': len(lines.splitlines()) if lines.strip() else 0}
    _SYNC_CACHE[run_id] = (now_ts, res)
    return res


def cancel_real_run(run_id, job):
    rem = (job or {}).get('remote') or {}
    out_rel = rem.get('out') or ''
    pid = int(rem.get('pid') or 0)
    if not re.fullmatch(r'(accept_runs|train_runs)/[A-Za-z0-9_.-]+', out_rel) or pid <= 0:
        return {'ok': False, 'error': '缺少远端运行身份'}
    cmd = ("cd %s && O=%s; touch $O/cancel.flag; sleep 1; "
           "if kill -0 %d 2>/dev/null; then A=$(tr '\0' ' ' < /proc/%d/cmdline 2>/dev/null); "
           "case \"$A\" in *remote_train.py*%s*) kill -TERM %d; echo killed;; *) echo pid-mismatch;; esac; "
           "else echo exited; fi") % (REMOTE, out_rel, pid, pid, run_id, pid)
    code, out = run_cmd([SSH, 'sjg', cmd], timeout=30)
    (RUNS / run_id / 'cancel.flag').write_text(now(), encoding='utf-8')
    return {'ok': code == 0, 'result': (out or '').strip()[-120:]}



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


# ------------------------------------------------------------------ HTTP
def request_guard(handler, allow_without_header=False):
    if handler.headers.get('X-Workbench-Request') != 'v2':
        handler.send_json(403, {'ok': False, 'error': '缺少 X-Workbench-Request 头'})
        return False
    host = (handler.headers.get('Host') or '').split(':')[0]
    if host not in ('127.0.0.1', 'localhost'):
        handler.send_json(403, {'ok': False, 'error': '仅允许本机回环来源'})
        return False
    org = handler.headers.get('Origin') or ''
    if org and not re.match(r'^http://(127\.0\.0\.1|localhost)(:\d+)?$', org):
        handler.send_json(403, {'ok': False, 'error': '跨源请求被拒绝'})
        return False
    return True


class Handler(http.server.SimpleHTTPRequestHandler):
    server_version = 'SeismicWorkbench/' + VERSION

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    # ---- helpers
    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def body_json(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 1_000_000:
            return None
        try:
            return json.loads(self.rfile.read(n).decode('utf-8')) if n else {}
        except Exception:
            return None

    def list_directory(self, path):
        self.send_error(403, 'Directory listing disabled')
        return None

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    # ---- GET
    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/api/attr/windows':
            try:
                return self.send_json(200, attr_api().windows())
            except Exception as e:  # noqa
                return self.send_json(500, {'ok': False, 'error': str(e)})
        if path == '/api/attr/meta':
            try:
                return self.send_json(200, attr_api().meta())
            except Exception as e:  # noqa
                return self.send_json(500, {'ok': False, 'error': str(e)})
        if path == '/api/health':
            data = read_json(WEB / 'data' / 'manifest.json') or {}
            v = read_json(V2 / 'version.json') or {}
            return self.send_json(200, {'ok': True, 'root': str(WEB), 'version': VERSION,
                                        'time': now(), 'pid': os.getpid(), 'project': str(ROOT),
                                        'dataVersion': v.get('dataVersion') or data.get('generatedAt'),
                                        'versionFile': v})
        if path == '/api/version':
            cur = read_json(ATTR / 'version.json') if (ATTR / 'version.json').exists() else None
            if cur:
                cur = dict(cur); cur.setdefault('version', VERSION); cur['v2'] = read_json(V2 / 'version.json')
                return self.send_json(200, cur)
            return self.send_json(200, read_json(V2 / 'version.json') or {'version': VERSION})
        if path == '/api/runs':
            items = []
            for d in sorted(RUNS.iterdir()) if RUNS.is_dir() else []:
                job = read_json(d / 'job.json')
                if job:
                    job = dict(job)
                    if job.get('mode') == 'real' and job.get('state') in ('queued', 'running', None):
                        try:
                            sync_real_run(d.name, job)
                        except Exception:
                            pass
                    job['state'] = effective_job_state(d, job)
                    items.append(run_summary(d.name, job))
            items.sort(key=lambda x: x.get('createdAt') or '', reverse=True)
            hist = read_json(V2 / 'state' / 'history_runs.json') or []
            return self.send_json(200, {'ok': True, 'runs': items, 'history': hist})
        if path.startswith('/api/runs/'):
            parts = path[len('/api/runs/'):].split('/')
            run_id = parts[0]
            d, job, metrics, log_path = load_run(run_id)
            if not job:
                return self.send_json(404, {'ok': False, 'error': '未知运行 ID'})
            if len(parts) > 1 and parts[1] == 'cancel':
                return self.send_json(405, {'ok': False})
            if len(parts) > 1 and parts[1] == 'log':
                if job.get('mode') == 'real':
                    rem = job.get('remote') or {}
                    code, out = run_cmd([SSH, 'sjg', 'cd %s && cat %s/train.log 2>/dev/null | tail -n 3000' % (REMOTE, rem.get('out'))], timeout=30)
                    text = out if code == 0 else ('（获取远端日志失败）' + out[-200:])
                else:
                    p = (d / 'proc.log')
                    text = p.read_text(encoding='utf-8', errors='replace') if p.exists() else '（无日志）'
                body = text.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Disposition', 'attachment; filename="%s.log"' % run_id)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if len(parts) > 1 and parts[1] == 'weights':
                if job.get('mode') != 'real':
                    return self.send_json(400, {'ok': False, 'error': '仅真实运行有权重产物'})
                rem = job.get('remote') or {}
                code, out = run_cmd([SSH, 'sjg', 'cd %s && ls -l --time-style=+%%Y-%%m-%%d_%%H:%%M %s 2>/dev/null | tail -n 20' % (REMOTE, rem.get('out'))], timeout=25)
                files = []
                for line in (out or '').splitlines():
                    p2 = line.split()
                    if len(p2) >= 7 and p2[-1].endswith('.pt'):
                        files.append({'file': p2[-1], 'bytes': int(p2[4]) if p2[4].isdigit() else None, 'mtime': p2[5]})
                return self.send_json(200, {'ok': True, 'runId': run_id, 'remoteDir': rem.get('absOut'), 'files': files})
            if job.get('mode') == 'real':
                try:
                    sync_real_run(run_id, job)
                    d, job, metrics, log_path = load_run(run_id)
                    job = dict(job or {})
                except Exception:
                    pass
            since = 0
            if '?' in self.path:
                q = dict(x.split('=') for x in self.path.split('?', 1)[1].split('&') if '=' in x)
                try:
                    since = int(q.get('since', '0'))
                except Exception:
                    since = 0
            lines, seq = [], 0
            if log_path.exists():
                all_lines = log_path.read_text(encoding='utf-8', errors='replace').splitlines()
                seq = len(all_lines)
                lines = all_lines[since:since + 200]
            job = dict(job or {})
            job['state'] = effective_job_state(d, job)
            return self.send_json(200, {'ok': True, 'id': run_id, 'job': job, 'metrics': metrics,
                                        'since': since, 'seq': seq, 'lines': lines})
        if path == '/api/thresholds':
            return self.send_json(200, read_json(WEB / 'data' / 'thresholds.json') or {'ok': False, 'error': '缺少 thresholds.json'})
        if path == '/api/imports':
            return self.send_json(200, {'ok': True, 'imports': read_json(IMPORTED_FILE) or []})
        if path == '/api/gpu':
            if time.time() - GPU_VIEW_CACHE['t'] > 5:
                code, out = run_cmd([SSH, 'sjg', 'nvidia-smi --query-gpu=index,name,memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits'], timeout=12)
                gpus = []
                if code == 0:
                    for line in out.strip().splitlines():
                        p2 = [x.strip() for x in line.split(',')]
                        if len(p2) >= 5:
                            gpus.append({'index': int(p2[0]), 'name': p2[1], 'usedMB': int(p2[2]), 'totalMB': int(p2[3]), 'utilPct': int(p2[4])})
                GPU_VIEW_CACHE['t'] = time.time(); GPU_VIEW_CACHE['gpus'] = gpus
            return self.send_json(200, {'ok': True, 'gpus': GPU_VIEW_CACHE['gpus'], 'at': int(GPU_VIEW_CACHE['t'])})
        if path == '/api/env':
            return self.send_json(200, read_json(STATE / 'env.json') or {'ok': False, 'error': '尚未检查'})
        if path == '/api/acceptance':
            return self.send_json(200, read_json(WEB / 'data' / 'acceptance.json') or {'ok': False})
        if path.startswith('/api/jobs/'):
            jid = path[len('/api/jobs/'):]
            j = read_json(JOBS / (jid + '.json'))
            if not j:
                return self.send_json(404, {'ok': False, 'error': '未知作业'})
            return self.send_json(200, j)
        if path.startswith('/api/'):
            return self.send_json(404, {'ok': False, 'error': '未知接口'})
        return super().do_GET()

    # ---- POST
    def do_POST(self):
        path = self.path.split('?')[0]
        if path == '/api/models/import':
            return self.handle_import()
        if not request_guard(self):
            return
        body = self.body_json()
        if body is None:
            return self.send_json(400, {'ok': False, 'error': '请求体不是合法 JSON 或过大'})
        if path.startswith('/api/attr/'):
            name = path[len('/api/attr/'):]
            try:
                fnname = {'compute': 'compute', 'scan': 'scan', 'search': 'search', 'csv': 'export_csv'}.get(name)
                fn = getattr(attr_api(), fnname, None) if fnname else None
                if fn is None:
                    return self.send_json(404, {'ok': False, 'error': '未知属性接口'})
                return self.send_json(200, fn(body))
            except ValueError as e:
                return self.send_json(200, {'ok': False, 'status': 'invalid', 'error': str(e), 'metrics': {}, 'panels': [], 'notes': [str(e)]})
            except Exception as e:  # noqa
                return self.send_json(500, {'ok': False, 'error': '%s: %s' % (type(e).__name__, e)})
        if path == '/api/train/preflight':
            return self.send_json(200, preflight(body))
        if path == '/api/train/submit':
            return self.send_json(200, submit(body))
        if path.startswith('/api/runs/') and path.endswith('/cancel'):
            run_id = path[len('/api/runs/'):-len('/cancel')]
            d, job = load_run(run_id)[:2]
            if not job:
                return self.send_json(404, {'ok': False, 'error': '未知运行 ID'})
            if job.get('mode') == 'real':
                if job.get('owner') != os.getpid():
                    return self.send_json(403, {'ok': False, 'error': '仅允许取消本项目创建的运行'})
                res = cancel_real_run(run_id, job)
                return self.send_json(200 if res.get('ok') else 502, {'ok': bool(res.get('ok')),
                                   'message': '已请求取消（远端核对 run_id 与 pid 后发送 cancel.flag/TERM）：' + str(res.get('result', ''))})
            if job.get('mode') != 'micro' or job.get('owner') != os.getpid():
                return self.send_json(403, {'ok': False, 'error': '只允许取消本项目创建且归属匹配的微型训练'})
            (d / 'cancel.flag').write_text(now())
            return self.send_json(200, {'ok': True, 'message': '已发送取消标记'})
        if path.startswith('/api/jobs/'):
            jtype = path[len('/api/jobs/'):]
            if jtype not in JOB_RUNNERS:
                return self.send_json(400, {'ok': False, 'error': '不支持的作业类型'})
            job = start_job(jtype, jtype)
            return self.send_json(200, {'ok': True, 'jobId': job.id, 'type': jtype})
        return self.send_json(404, {'ok': False, 'error': '未知接口'})

    def handle_import(self):
        if not request_guard(self):
            return
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > 64 * 1024 * 1024:
            return self.send_json(400, {'ok': False, 'error': '文件大小需在 1B–64MB'})
        raw = self.rfile.read(n)
        name = re.sub(r'[^A-Za-z0-9_.-]', '_', self.headers.get('X-Filename') or 'upload.bin')[:80]
        out = UPLOADS / (time.strftime('%m%d%H%M%S') + '-' + name)
        out.write_bytes(raw)
        sha = hashlib.sha256(raw).hexdigest()
        info = {'file': out.name, 'bytes': len(raw), 'sha256': sha}
        if raw[:4] == b'PK\x03\x04':
            info['format'] = 'torch-zip state_dict（HDF5 之外）'
            try:
                z = zipfile.ZipFile(out)
                names = z.namelist()
                hit = None
                for nm in names:
                    if nm.endswith('data.pkl'):
                        data = z.read(nm)[:4 * 1024 * 1024]
                        for fam, pat in (('phasenet', b'down_branch'), ('eqtransformer', b'encoder')):
                            if pat in data:
                                hit = fam
                        break
                arch = (self.headers.get('X-Arch') or '').lower()
                if arch in ('phasenet', 'eqtransformer'):
                    hit = arch
                info['family'] = hit
                info['ok'] = hit in ('phasenet', 'eqtransformer')
                info['message'] = ('识别为 %s 权重（仅只读检测，未执行任何代码；形状与激活需 sjg 提取）' % hit) if hit else \
                    '仅有 state_dict 且未识别到架构定义：请选择架构（PhaseNet / EQTransformer）或提供模型配置；不会执行该文件'
            except Exception as e:
                info['ok'] = False
                info['message'] = '无法读取 zip 目录: %s' % e
        elif raw[:8] == b'\x89HDF\r\n\x1a\n':
            info['format'] = 'HDF5（TensorFlow/Keras 历史权重）'
            info['ok'] = False
            info['message'] = '检测到 TensorFlow/Keras HDF5 权重；本工作台当前只支持 PyTorch state_dict，未静默转换'
        elif raw[:1] in (b'{', b'['):
            info['format'] = 'JSON'
            info['ok'] = False
            info['message'] = 'JSON 文件不视为模型权重'
        else:
            info['format'] = '未知二进制'
            info['ok'] = False
            info['message'] = '无法识别格式；未执行任何内容'
        if info.get('ok') and info.get('family'):
            payload = {'file': out.name, 'sha': sha, 'family': info['family'], 'bytes': len(raw), 'name': name}
            job = start_job('importbuild', '导入权重 ' + name, payload)
            info['jobId'] = job.id
            info['importId'] = import_id_of(sha)
            info['message'] += '；已启动 sjg 解析作业（加载/前向/架构图/特征）'
        return self.send_json(200, info)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8787
    httpd = Server(('127.0.0.1', port), Handler)
    sys.stdout.write('泸定 · 震相工作台 V%s 已启动: http://127.0.0.1:%d\n' % (VERSION, port))
    sys.stdout.write('数据目录: %s\n' % WEB)
    sys.stdout.flush()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
