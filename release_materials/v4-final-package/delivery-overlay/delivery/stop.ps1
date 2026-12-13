$Root = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $Root "logs\server.pid"
if (-not (Test-Path $PidFile)) {
    Write-Host "没有发现由本包启动的服务 PID 文件。"
    exit 0
}
$processId = [int](Get-Content $PidFile -Encoding ascii)
$p = Get-Process -Id $processId -ErrorAction SilentlyContinue
if ($p) {
    Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
    Write-Host "已停止 DriveMind 服务（PID $processId）。"
} else {
    Write-Host "PID $processId 已不存在。"
}
Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
exit 0
