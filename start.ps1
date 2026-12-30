# 泸定震相迁移工作台 · 一键启动（检查依赖 → 按需同步数据 → 启动 → 打开浏览器）
# 用法： powershell -ExecutionPolicy Bypass -File start.ps1 [-Port 8787] [-NoBrowser] [-Sync]
param(
    [int]$Port = 8787,
    [switch]$NoBrowser,
    [switch]$Sync
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Write-Step($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) -ForegroundColor Cyan }

# 1. 依赖检查（只用标准库；无 pip 依赖）
Write-Step '检查 Python…'
$py = $null
foreach ($cand in @('python', 'python3', 'py')) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    $prevPref = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    $ver = $null
    try { $ver = & $cmd.Source -c "import sys;print(sys.version_info[0]*100+sys.version_info[1])" 2>$null } catch { $ver = $null }
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($code -eq 0 -and ($ver -match '^\d+$') -and [int]$ver -ge 308) { $py = $cmd.Source; break }
}
if (-not $py) { throw '未找到可用的 Python 3.8+。请安装 Python 或确认 python 在 PATH 中。' }
if ($py -match 'WindowsApps') { throw 'PATH 上的 python 只是 Microsoft Store 占位符，请安装真实 Python 3.8+。' }
$pyver = & $py -c "import sys;print(sys.version.split()[0])"
Write-Step "Python $pyver · 依赖：仅标准库（http.server），无需安装"

# 2. 数据检查；缺失或 -Sync 时同步
$need = @('web/data/manifest.json', 'web/data/samples.json', 'web/data/features_phasenet.json',
          'web/data/features_eqtransformer.json', 'web/data/train_acceptance.json', 'web/data/metrics.json',
          'web/data/acceptance.json')
$missing = @($need | Where-Object { -not (Test-Path (Join-Path $Root $_)) })
if ($missing.Count -gt 0 -or $Sync) {
    Write-Step "数据文件缺失 $($missing.Count) 个 或指定了 -Sync，尝试从 sjg 同步…"
    $sync = Join-Path $Root 'sync_from_server.ps1'
    if (Test-Path $sync) { & powershell -ExecutionPolicy Bypass -File $sync }
    else { throw "缺少 $sync，无法同步；请确认交付包完整或手动放入 web/data/。" }
} else {
    Write-Step '数据缓存已存在，跳过同步（第二次启动复用本地缓存）'
}

# 3. 启动服务
Write-Step "启动 127.0.0.1:$Port 上的工作台…"
$url = "http://127.0.0.1:$Port/"
$job = Start-Job -ScriptBlock {
    param($root, $port, $py)
    Set-Location $root
    & $py server.py $port
} -ArgumentList $Root, $Port, $py
Start-Sleep -Milliseconds 900
$ok = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/health" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { $ok = $true; break }
    } catch { Start-Sleep -Milliseconds 300 }
}
if (-not $ok) {
    Receive-Job $job -Keep 2>&1 | ForEach-Object { Write-Host $_ }
    throw '服务未能就绪，请查看上面的日志。'
}
Write-Step "已就绪： $url"
if (-not $NoBrowser) { Start-Process $url | Out-Null }

Write-Host ''
Write-Host '  工作台运行中。按 Ctrl+C 停止；或关闭本窗口。' -ForegroundColor DarkGray
Write-Host "  （服务日志：端口 $Port；仅绑定 127.0.0.1）" -ForegroundColor DarkGray
try {
    while ($true) {
        Start-Sleep -Milliseconds 400
        if ($job.State -eq 'Completed' -or $job.State -eq 'Failed') {
            Receive-Job $job
            break
        }
    }
} finally {
    Stop-Job $job -ErrorAction SilentlyContinue
    Remove-Job $job -Force -ErrorAction SilentlyContinue
}
