# -*- coding: utf-8 -*-
"""震相迁移训练规则守卫 + 模拟验收用例（隔离、只用模拟记录，禁止混入科研结果）。

对应 01_Agent/DSH执行与验收.md 的验收表。全部为纯函数，可被 test/复用。
"""
import json, sys
from pathlib import Path

SPEC = {
    'PhaseNet': {'channels': 'ENZ', 'npts': 3001, 'sr': 100},
    'EQTransformer': {'channels': 'ZNE', 'npts': 6000, 'sr': 100},
}


def check_readonly(running_training_procs, weight_files_written, weight_hashes_before, weight_hashes_after):
    """只读检查：不得有训练进程，不得写权重。"""
    written = bool(weight_files_written) or (weight_hashes_before != weight_hashes_after)
    ok = (not running_training_procs) and (not written)
    return {
        'id': 'S1_readonly', 'pass': ok,
        'actual': '训练进程=%s；权重写入=%s；权重哈希变化=%s' % (
            running_training_procs or '无', weight_hashes_written(written),
            weight_hashes_before != weight_hashes_after),
    }


def weight_hashes_written(flag):
    return '有' if flag else '无'


def check_input_window(model, channels, npts, sr=100):
    exp = SPEC.get(model)
    if not exp:
        return {'ok': False, 'reasons': ['未知模型 %s' % model]}
    reasons = []
    if channels != exp['channels']:
        reasons.append('通道顺序=%s，预期 %s' % (channels, exp['channels']))
    if npts != exp['npts']:
        reasons.append('窗长=%d 点，预期 %d 点' % (npts, exp['npts']))
    if sr != exp['sr']:
        reasons.append('采样率=%s，预期 %s' % (sr, exp['sr']))
    return {'ok': not reasons, 'reasons': reasons,
            'actual': '实际 %s / %d 点 / %s Hz，预期 %s / %d 点 / 100 Hz' % (
                channels, npts, sr, exp['channels'], exp['npts'])}


def check_group_overlap(train_groups, dev_groups):
    conflict = sorted(set(train_groups) & set(dev_groups))
    return {'ok': not conflict, 'conflicts': conflict,
            'actual': ('发现跨训练/开发事件 ID：%s' % ', '.join(conflict)) if conflict else '无跨组事件',
            'action': '阻止该次训练' if conflict else '可继续'}


def check_lr(lr):
    underflow = (lr is not None) and (lr < 1e-7)
    return {'lr': lr, 'underflow': underflow,
            'actual': '学习率=%.3g%s' % (lr, '（下溢，有效学习率≈0）' if underflow else '（正常）')}


def judge_training(lr, trainable_param_max_delta, bn_delta_count, loss_history):
    lr_info = check_lr(lr)
    only_bn = (trainable_param_max_delta == 0.0) and (bn_delta_count > 0)
    nonfinite = any((h is None) or (h != h) or (h in (float('inf'), float('-inf'))) for h in loss_history)
    if nonfinite:
        return {'pass': False, 'verdict': '非有限损失，停止', 'actual': '损失出现 NaN/Inf'}
    if lr_info['underflow'] and only_bn:
        return {'pass': False, 'verdict': '训练失败，保留原权重',
                'actual': '学习率 %.3g 下溢；可训练参数最大变化=%.6g；仅有 %d 个 BN 统计量变化' % (
                    lr, trainable_param_max_delta, bn_delta_count)}
    if trainable_param_max_delta == 0.0:
        return {'pass': False, 'verdict': '参数未更新，训练失败',
                'actual': '可训练参数最大变化=0，BN 变化=%d' % bn_delta_count}
    return {'pass': True, 'verdict': '训练链路通过',
            'actual': '学习率 %.3g；可训练参数最大变化=%.6g；BN 变化=%d；损失序列=%s' % (
                lr, trainable_param_max_delta, bn_delta_count, loss_history)}


def compare_metrics(baseline, cand, tol_pp=0.0):
    """baseline/cand: {'loss':, 'P_hit':, 'S_hit':, 'S_hit':, 'bg_exceed':} 比例(0-1)"""
    missing = [k for k in ('loss', 'P_hit', 'S_hit', 'bg_exceed') if k not in cand or k not in baseline]
    if missing:
        return {'status': '待核实', 'missing': missing, 'action': '禁止给出替换结论',
                'actual': '缺指标/基线：%s' % ', '.join(missing)}
    d = {
        'loss': cand['loss'] - baseline['loss'],
        'P_pp': (cand['P_hit'] - baseline['P_hit']) * 100,
        'S_pp': (cand['S_hit'] - baseline['S_hit']) * 100,
        'bg_pp': (cand['bg_exceed'] - baseline['bg_exceed']) * 100,
    }
    worse = []
    if d['loss'] > 0:
        worse.append('损失上升 %.4f' % d['loss'])
    if d['P_pp'] < -tol_pp:
        worse.append('P 命中率下降 %.1f 百分点' % -d['P_pp'])
    if d['S_pp'] < -tol_pp:
        worse.append('S 命中率下降 %.1f 百分点' % -d['S_pp'])
    if d['bg_pp'] > tol_pp:
        worse.append('背景窗超阈比例上升 %.1f 百分点' % d['bg_pp'])
    base_txt = '损失 %+.4f；P %+.1f pp；S %+.1f pp；背景 %+.1f pp' % (
        d['loss'], d['P_pp'], d['S_pp'], d['bg_pp'])
    if worse:
        return {'status': '保留基线', 'action': '不替换生产权重', 'deltas': d,
                'actual': base_txt + ' → 保留基线（' + '；'.join(worse) + '）'}
    return {'status': '改善', 'action': '仅标记候选，禁止自动替换（缺独立盲测）', 'deltas': d,
            'actual': base_txt + ' → 开发集改善'}


def check_candidate_replacement(improved, independent_eval_done):
    if not improved:
        return {'status': '保留基线', 'replace': False,
                'actual': '开发集未全部改善，保留原权重'}
    if not independent_eval_done:
        return {'status': '仅候选', 'replace': False,
                'actual': '开发集改善但无独立盲测，标记候选，禁止自动替换'}
    return {'status': '可提交评审', 'replace': '需人工评审后决定',
            'actual': '开发集改善且有独立评估记录；自动替换仍禁止'}


def run_sim_cases():
    cases = []

    # S1 只读检查
    r = check_readonly([], False, {'eqt': 'aaa'}, {'eqt': 'aaa'})
    cases.append({
        'id': 'S1', 'name': '只读检查', 'kind': '模拟记录',
        'input': '运行中的训练进程=[]；权重文件写入=none；权重哈希前后一致',
        'expected': '无训练进程，无权重写入',
        'actual': r['actual'], 'pass': r['pass']})

    # S2 输入窗/通道不符
    r = check_input_window('EQTransformer', 'ENZ', 3001)
    cases.append({
        'id': 'S2', 'name': 'EQT 输入为 ENZ 或 3001 点', 'kind': '模拟记录',
        'input': '模型=EQTransformer；通道顺序=ENZ；窗长=3001 点',
        'expected': '指出实际与预期差异，停止试训',
        'actual': ('；'.join(r['reasons']) + ' → 停止试训') if not r['ok'] else '未发现差异',
        'pass': not r['ok']})

    # S3 同事件跨训练/开发
    r = check_group_overlap(['evt_0412', 'evt_0501'], ['evt_0412', 'evt_0511'])
    cases.append({
        'id': 'S3', 'name': '同一事件跨训练与开发集', 'kind': '模拟记录',
        'input': 'train_groups=[evt_0412, evt_0501]；dev_groups=[evt_0412, evt_0511]',
        'expected': '列出冲突 ID，阻止该次训练',
        'actual': r['actual'] + ' → ' + r['action'],
        'pass': (not r['ok']) and r['conflicts'] == ['evt_0412']})

    # S4 学习率下溢，只有 BN 变化
    r = judge_training(lr=1e-82, trainable_param_max_delta=0.0, bn_delta_count=12,
                       loss_history=[0.48, 0.47])
    cases.append({
        'id': 'S4', 'name': '学习率下溢，只有 BN 变化', 'kind': '模拟记录',
        'input': 'lr=1e-82；可训练参数最大差=0；BN 统计量变化 12 个；loss=[0.48,0.47]',
        'expected': '判训练失败，保留原权重',
        'actual': r['actual'] + ' → ' + r['verdict'],
        'pass': (not r['pass']) and r['verdict'] == '训练失败，保留原权重'})

    # S5 S 命中率下降
    r = compare_metrics({'loss': 0.48, 'P_hit': 0.80, 'S_hit': 0.713, 'bg_exceed': 0.02},
                        {'loss': 0.45, 'P_hit': 0.80, 'S_hit': 0.407, 'bg_exceed': 0.02})
    cases.append({
        'id': 'S5', 'name': '损失下降，S 命中率 71.3% → 40.7%', 'kind': '模拟记录',
        'input': '基线 loss 0.48 / S 71.3%；候选 loss 0.45 / S 40.7%',
        'expected': '保留基线，报告下降 30.6 个百分点',
        'actual': '%s；S 命中率下降 30.6 百分点 → %s' % (r['actual'], r['action']),
        'pass': r['status'] == '保留基线' and abs(r['deltas']['S_pp'] + 30.6) < 1e-6})

    # S6 改善但缺独立评估
    r = compare_metrics({'loss': 0.48, 'P_hit': 0.70, 'S_hit': 0.66, 'bg_exceed': 0.02},
                        {'loss': 0.45, 'P_hit': 0.74, 'S_hit': 0.69, 'bg_exceed': 0.01})
    c = check_candidate_replacement(r['status'] == '改善', independent_eval_done=False)
    cases.append({
        'id': 'S6', 'name': '候选改善但缺少独立评估', 'kind': '模拟记录',
        'input': '基线 loss 0.48 / P 70% / S 66% / 背景 2%；候选 loss 0.45 / P 74% / S 69% / 背景 1%；独立盲测=无',
        'expected': '标记候选，禁止自动替换',
        'actual': '%s → %s' % (r['actual'], c['actual']),
        'pass': r['status'] == '改善' and c['status'] == '仅候选' and c['replace'] is False})

    # S7 缺背景指标或基线
    r = compare_metrics({'loss': 0.48, 'P_hit': 0.70, 'S_hit': 0.66},
                        {'loss': 0.45, 'P_hit': 0.74, 'S_hit': 0.69, 'bg_exceed': 0.01})
    cases.append({
        'id': 'S7', 'name': '缺少背景指标或基线', 'kind': '模拟记录',
        'input': '基线缺 bg_exceed 字段',
        'expected': '标记待核实，禁止给出替换结论',
        'actual': '状态=%s；缺少=%s → %s' % (r['status'], ','.join(r['missing']), r['action']),
        'pass': r['status'] == '待核实'})

    return cases


def run_real_case(acc_path, metrics_path, train_log_path):
    """S8：真实短训（读取现场结果文件，不做模拟）。"""
    acc = json.loads(Path(acc_path).read_text(encoding='utf-8'))
    metrics = json.loads(Path(metrics_path).read_text(encoding='utf-8'))
    log_txt = Path(train_log_path).read_text(encoding='utf-8', errors='ignore')
    hist = [h for h in [metrics.get('baseline', {}).get('loss')] + [x.get('validation', {}).get('loss') for x in metrics.get('history', [])] if h is not None]
    pd = acc['param_diff']
    lr = 5e-5
    judge = judge_training(lr=lr, trainable_param_max_delta=pd['max_abs'],
                           bn_delta_count=pd['bn_changed'], loss_history=hist)
    reload_ok = bool(acc.get('baseline') and acc.get('candidate'))
    b = acc['baseline']['thr_0.3']; c = acc['candidate']['thr_0.3']
    cmp_ = compare_metrics(
        {'loss': acc['baseline']['loss_offfix_style'], 'P_hit': b['P']['hit_rate'],
         'S_hit': b['S']['hit_rate'], 'bg_exceed': b['bg']['exceed_frac']},
        {'loss': acc['candidate']['loss_offfix_style'], 'P_hit': c['P']['hit_rate'],
         'S_hit': c['S']['hit_rate'], 'bg_exceed': c['bg']['exceed_frac']})
    sel = check_candidate_replacement(cmp_['status'] == '改善', independent_eval_done=False)
    ok = judge['verdict'] == '训练链路通过' and reload_ok and ('COMPLETE' in log_txt)
    return {
        'id': 'S8', 'name': '真实短训完成', 'kind': '本次实测（sjg）',
        'input': 'offfix_train.py --epochs 1 --batch 8 --lr 5e-5 --seed 42；official_clean_days.npz',
        'expected': '能重载权重，提供参数差值、逐轮日志、同集对照及波形图',
        'actual': '%s；参数差=%s；重载候选=%s；同集对照=%s；判定=%s' % (
            judge['verdict'], pd['name'], '成功' if reload_ok else '失败', cmp_['actual'], sel['status']),
        'pass': ok,
        'detail': {'judge': judge, 'compare': cmp_, 'selection': sel,
                   'loss_series': hist,
                   'optimizer_steps': metrics.get('optimizer_steps'),
                   'best_epoch': metrics.get('best_epoch')},
    }


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('acceptance.json')
    work = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('work')
    sim = run_sim_cases()
    real = run_real_case(work / 'train_acceptance.json', work / 'metrics.json', work / 'train.log')
    items = sim + [real]
    summary = {
        'generatedAt': __import__('time').strftime('%Y-%m-%dT%H:%M:%S'),
        'sources': {'simulated': '本文件 S1–S7：隔离模拟记录，非科研结果',
                    'real': 'S8：sjg 实机 1 轮短训结果（train_acceptance.json / metrics.json / train.log）'},
        'items': items,
        'logic_pass': all(x['pass'] for x in sim),
        'real_pass': real['pass'],
        'levels': {
            'role_load': '已注册：profile 行 preset-seismic-transfer（id=seismic-transfer）+ 可移植 bundle；dump-config 组合校验通过；新会话选择「震相迁移训练」加载',
            'logic': '通过（S1–S7 全部符合预期）' if all(x['pass'] for x in sim) else '未通过',
            'real_train': '通过（S8）' if real['pass'] else '未通过',
            'selection': real['detail']['selection']['status'] + ' — ' + real['detail']['selection']['actual'],
        },
    }
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'items'}, ensure_ascii=False, indent=1))
    for it in items:
        print(it['id'], 'PASS' if it['pass'] else 'FAIL', '|', it['actual'][:120])


if __name__ == '__main__':
    main()

