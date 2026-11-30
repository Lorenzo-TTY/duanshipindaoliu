# Stop the background server started by agent_deploy.ps1
$Root = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $Root '.run\server.pid'
if (-not (Test-Path $PidFile)) {
    Write-Host '[LIVEFLOW] 未找到 .run\server.pid'
    exit 0
}
$pidValue = (Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
if ($pidValue -and (Get-Process -Id ([int]$pidValue) -ErrorAction SilentlyContinue)) {
    Stop-Process -Id ([int]$pidValue) -Force -ErrorAction SilentlyContinue
    Write-Host "[LIVEFLOW] 已停止 PID=$pidValue"
} else {
    Write-Host '[LIVEFLOW] 进程不存在（可能已停止）'
}
Remove-Item $PidFile -ErrorAction SilentlyContinue
