# 从 sjg 拉取工作台数据（复现导出）。需要 ~/.ssh/config 中已有 sjg 条目（本机 172.19.133.159）。
# 用法： powershell -ExecutionPolicy Bypass -File sync_from_server.ps1 [-SkipExport]
param([switch]$SkipExport)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$RRoot = '/public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230'
$RPy = '/public/songyc/envs/eqt/bin/python'

function Log($m) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $m) -ForegroundColor Cyan }
function Retry([scriptblock]$sb, $n = 3) {
    for ($i = 1; $i -le $n; $i++) {
        try { & $sb; return } catch {
            Write-Host ("  第 {0} 次失败：{1}" -f $i, $_.Exception.Message) -ForegroundColor Yellow
            if ($i -eq $n) { throw }
            Start-Sleep -Seconds 2
        }
    }
}

if (-not $SkipExport) {
    Log '在 sjg 上重跑导出（forward hook 结构/激活 + 验收评估）…'
    $script = @'
set -e
cd /public/songyc/projects/seismology/eqt_work/tl_luding/transfer_bench_20261230
PY=/public/songyc/envs/eqt/bin/python
$PY seismic_export.py --out export
$PY seismic_eval.py --out train_acceptance.json
'@
    $script | ssh sjg "tr -d '\r' | bash -s"
}

New-Item -ItemType Directory -Force -Path (Join-Path $Root 'web\data'), (Join-Path $Root 'work') | Out-Null
Log '拉取导出数据…'
Retry { scp -q -r "sjg:$RRoot/export/*" (Join-Path $Root 'web\data') }
Retry { scp -q "sjg:$RRoot/train_acceptance.json" (Join-Path $Root 'work\train_acceptance.json') }
Retry { scp -q "sjg:$RRoot/run1/metrics.json" (Join-Path $Root 'work\metrics.json') }
Retry { scp -q "sjg:$RRoot/run1/train.log" (Join-Path $Root 'work\train.log') }
Copy-Item (Join-Path $Root 'work\train_acceptance.json') (Join-Path $Root 'web\data\train_acceptance.json') -Force
Copy-Item (Join-Path $Root 'work\metrics.json') (Join-Path $Root 'web\data\metrics.json') -Force
Copy-Item (Join-Path $Root 'work\train.log') (Join-Path $Root 'web\data\train.log') -Force

Log '生成验收汇总（本地规则守卫 + 模拟用例）…'
$py = $null
foreach ($cand in @('python', 'python3', 'py')) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    $prevPref = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $v = $null
    try { $v = & $cmd.Source -c "import sys;print(sys.version_info[1])" 2>$null } catch { $v = $null }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($code -eq 0 -and $v -match '^\d+$' -and [int]$v -ge 8) { $py = $cmd.Source; break }
}
if (-not $py) { throw '未找到可用的 Python 3.8+（验收汇总脚本需要）' }
& $py (Join-Path $Root 'scripts\acceptance_guard.py') (Join-Path $Root 'web\data\acceptance.json') (Join-Path $Root 'work')
if ($LASTEXITCODE -ne 0) { throw 'acceptance_guard.py 失败' }
Log '同步完成。'
