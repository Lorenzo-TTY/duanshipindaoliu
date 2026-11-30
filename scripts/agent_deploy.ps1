# LIVEFLOW Quant Studio - Agent deploy (Windows PowerShell)
# Usage: powershell -ExecutionPolicy Bypass -File .\scripts\agent_deploy.ps1 -Port 8787
# Starts the local server in background, waits for health, runs smoke tests.
# Optional: $env:DEEPSEEK_API_KEY = "sk-..." (process only, never written to disk)
param(
    [int]$Port = 8787
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$RunDir = Join-Path $Root '.run'
$PidFile = Join-Path $RunDir 'server.pid'
$LogFile = Join-Path $RunDir 'server.log'
New-Item -ItemType Directory -Force -Path $RunDir | Out-Null

# --- locate Python 3.10+ ---
$PythonExe = $null
$PythonArgs = @()
if ($env:PRODUCT_PYTHON -and (Test-Path $env:PRODUCT_PYTHON)) {
    $PythonExe = $env:PRODUCT_PYTHON
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $PythonExe = (Get-Command py).Source
    $PythonArgs = @('-3')
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    $PythonExe = (Get-Command python).Source
} elseif (Get-Command python3 -ErrorAction SilentlyContinue) {
    $PythonExe = (Get-Command python3).Source
}
if (-not $PythonExe) {
    Write-Error '[LIVEFLOW] 未找到 Python，请安装 Python 3.10+ 或设置 PRODUCT_PYTHON'
    exit 1
}
& $PythonExe @PythonArgs -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Error "[LIVEFLOW] Python 版本过低（需要 3.10+）：$(& $PythonExe @PythonArgs --version 2>&1)"
    exit 1
}

if (Test-Path $PidFile) {
    $oldPid = (Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($oldPid -and (Get-Process -Id ([int]$oldPid) -ErrorAction SilentlyContinue)) {
        Write-Error "[LIVEFLOW] 已有服务在运行 PID=$oldPid；先运行 scripts\stop_server.ps1"
        exit 3
    }
}

if ($env:DEEPSEEK_API_KEY) {
    Write-Host '[LIVEFLOW] 检测到 DEEPSEEK_API_KEY（仅本进程使用，不落盘）'
} else {
    Write-Host '[LIVEFLOW] 未设置 DEEPSEEK_API_KEY：使用离线基础评估（功能可用，建议质量低于 LLM）'
}

$ProductDir = Join-Path $Root 'product'
& $PythonExe @PythonArgs (Join-Path $Root 'scripts\launch_server.py') --port $Port
if ($LASTEXITCODE -ne 0) {
    Write-Error '[LIVEFLOW] 后台服务启动失败；查看 .run/server.log'
    exit 1
}
$serverPid = (Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
if (-not $serverPid) {
    Write-Error '[LIVEFLOW] 未拿到服务 PID；查看 .run/server.log'
    exit 1
}

Write-Host "[LIVEFLOW] 已启动 PID=$serverPid，等待 http://127.0.0.1:$Port/api/health ..."
& $PythonExe @PythonArgs (Join-Path $Root 'scripts\wait_health.py') --base "http://127.0.0.1:$Port" --timeout 40
if ($LASTEXITCODE -ne 0) {
    Write-Host '[LIVEFLOW] 健康检查失败，最近日志：' -ForegroundColor Red
    Get-Content $LogFile -ErrorAction SilentlyContinue | Select-Object -Last 40
    Get-Content "$LogFile.err" -ErrorAction SilentlyContinue | Select-Object -Last 40
    Stop-Process -Id ([int]$serverPid) -Force -ErrorAction SilentlyContinue
    Remove-Item $PidFile -ErrorAction SilentlyContinue
    exit 1
}

Write-Host '[LIVEFLOW] 运行冒烟测试 ...'
& $PythonExe @PythonArgs (Join-Path $Root 'scripts\smoke.py') --base "http://127.0.0.1:$Port"
if ($LASTEXITCODE -ne 0) {
    Write-Error ("[LIVEFLOW] 冒烟测试失败；服务仍保留，日志：" + $LogFile)
    exit 1
}

Write-Host ''
Write-Host '[LIVEFLOW] 部署完成'
Write-Host "  URL   : http://127.0.0.1:$Port"
Write-Host "  PID   : $serverPid"
Write-Host "  Log   : $LogFile"
Write-Host "  Stop  : powershell -ExecutionPolicy Bypass -File .\scripts\stop_server.ps1"
