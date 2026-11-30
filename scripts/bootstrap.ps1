# LIVEFLOW Quant Studio - foreground launcher (Windows PowerShell)
# Usage: powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap.ps1 [-Port 8787] [-NoOpen]
param(
    [int]$Port = 8787,
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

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

Write-Host "[LIVEFLOW] Python: $PythonExe $($PythonArgs -join ' ')"
if ($env:DEEPSEEK_API_KEY) {
    Write-Host '[LIVEFLOW] 已检测 DEEPSEEK_API_KEY（仅进程内使用）'
} else {
    Write-Host '[LIVEFLOW] 未设置 DEEPSEEK_API_KEY：离线基础评估模式'
}
Write-Host "[LIVEFLOW] 服务地址：http://127.0.0.1:$Port （Ctrl+C 停止）"

if (-not $NoOpen) {
    Start-Job -ScriptBlock {
        param($Url)
        Start-Sleep -Seconds 3
        try { Start-Process $Url } catch { }
    } -ArgumentList "http://127.0.0.1:$Port" | Out-Null
}

$ProductDir = Join-Path $Root 'product'
Push-Location $ProductDir
try {
    & $PythonExe @PythonArgs app/server.py --port $Port --no-open
} finally {
    Pop-Location
}
