param(
    [int]$Port = 8773,
    [string]$Mode = "",
    [switch]$NoBrowser,
    [switch]$Install
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$LogDir = Join-Path $Root "logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$PidFile = Join-Path $LogDir "server.pid"

function Fail([string]$Message) {
    Write-Host ""
    Write-Host "启动失败：$Message" -ForegroundColor Red
    Write-Host "请查看 $LogDir 下的日志；首次运行需要联网安装 Python 依赖。" -ForegroundColor Yellow
    exit 1
}

# 1. Locate Python 3.12 (venv first, then py launcher, then python on PATH).
$Python = $env:DRIVEMIND_PYTHON
if ($Python -and -not (Test-Path $Python)) { $Python = $null }
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not $Python) {
    if (Test-Path $VenvPython) {
        $Python = $VenvPython
    } else {
        $py = Get-Command py -ErrorAction SilentlyContinue
        if ($py) {
            $oldEap = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            & py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info[:2]==(3,12) else 1)" 2>$null
            $pyOk = ($LASTEXITCODE -eq 0)
            if ($pyOk) {
                & py -3.12 -m venv (Join-Path $Root ".venv")
                if ($LASTEXITCODE -ne 0) { $pyOk = $false }
                else { $Python = $VenvPython }
            }
            $ErrorActionPreference = $oldEap
            if (-not $pyOk -and -not $Python) { Fail "无法创建 Python 虚拟环境（py -3.12 -m venv）" }
        }
        if (-not $Python) {
            $candidate = Get-Command python -ErrorAction SilentlyContinue
            if ($candidate) {
                & $candidate.Source -c "import sys; raise SystemExit(0 if sys.version_info[:2]==(3,12) else 1)" 2>$null
                if ($LASTEXITCODE -eq 0) {
                    & $candidate.Source -m venv (Join-Path $Root ".venv")
                    if ($LASTEXITCODE -eq 0) { $Python = $VenvPython }
                }
            }
        }
    }
}
if (-not $Python -or -not (Test-Path $Python)) {
    Fail "未找到 Python 3.12。请安装 Python 3.12（勾选 py launcher），或在 .env 前设置 DRIVEMIND_PYTHON 为 python.exe 绝对路径。"
}

# 2. Install/verify Python dependencies. Never print .env values.
$oldEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
$needInstall = [bool]$Install -or ($env:DRIVEMIND_FORCE_INSTALL -eq "1")
if (-not $needInstall) {
    & $Python -c "import fastapi, uvicorn, httpx, dotenv" 2>$null
    if ($LASTEXITCODE -ne 0) { $needInstall = $true }
}
if ($needInstall) {
    & $Python -m pip install --disable-pip-version-check -r (Join-Path $Root "requirements.txt") 2>&1 | Tee-Object -FilePath (Join-Path $LogDir "pip-install.log")
    if ($LASTEXITCODE -ne 0) {
        $ErrorActionPreference = $oldEap
        Fail "Python 依赖安装失败；请检查网络或 PIP_INDEX_URL。"
    }
}
$ErrorActionPreference = $oldEap

# 3. Prebuilt frontend is normal for the judge ZIP. Build only if it is missing.
$DistIndex = Join-Path $Root "frontend\dist\index.html"
if (-not (Test-Path $DistIndex)) {
    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npm) { $npm = Get-Command npm -ErrorAction SilentlyContinue }
    if (-not $npm) {
        Fail "源码包缺少 frontend/dist，且未安装 Node.js/npm。请使用包含预构建前端的评委包，或安装 Node.js 24 后重试。"
    }
    Push-Location (Join-Path $Root "frontend")
    try {
        & $npm.Source ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { Fail "前端依赖安装失败；请检查网络或 npm 镜像。" }
        & $npm.Source run build
        if ($LASTEXITCODE -ne 0) { Fail "前端构建失败。" }
    } finally { Pop-Location }
}

# 4. Load the root .env via drivemind.config.Settings. If absent, create a safe
#    empty template; never print its contents.
$EnvFile = Join-Path $Root ".env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item (Join-Path $Root ".env.example") $EnvFile
    Write-Host "未找到 .env，已复制 .env.example；当前没有真实 API 凭证，请在 .env 中填写或使用离线演示脚本。" -ForegroundColor Yellow
}

# 5. Pick a free loopback port. Explicit -Port wins; otherwise auto-increment.
function Test-FreePort([int]$p) {
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $p)
        $listener.Start(); $listener.Stop(); return $true
    } catch { return $false }
}
$chosen = 0
for ($p = $Port; $p -lt ($Port + 20); $p++) {
    if (Test-FreePort $p) { $chosen = $p; break }
}
if ($chosen -eq 0) { Fail "端口 $Port 至 $($Port+19) 均被占用。" }

$Ledger = Join-Path $Root ".drivemind\judge-ledger.jsonl"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Ledger) | Out-Null
$env:DRIVEMIND_CATALOG = "all10"
$env:DRIVEMIND_LEDGER = $Ledger
if ($Mode) { $env:DRIVEMIND_MODE = $Mode }

$StdOut = Join-Path $LogDir "server.stdout.log"
$StdErr = Join-Path $LogDir "server.stderr.log"
$arguments = @("-m", "uvicorn", "drivemind.api:create_app", "--factory",
               "--host", "127.0.0.1", "--port", "$chosen", "--no-access-log")
$worker = Start-Process -FilePath $Python -ArgumentList $arguments -WorkingDirectory $Root `
    -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr -PassThru -WindowStyle Hidden
$listener = Get-NetTCPConnection -LocalPort $chosen -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($listener) { Set-Content -Path $PidFile -Value $listener.OwningProcess -Encoding ascii }
else { Set-Content -Path $PidFile -Value $worker.Id -Encoding ascii }

$url = "http://127.0.0.1:$chosen/"
$expectedMode = if ($Mode) { $Mode } else { $null }
$healthy = $false
for ($i = 0; $i -lt 900; $i++) {
    if ($worker.HasExited) { break }
    try {
        $health = Invoke-RestMethod -Uri ($url + "api/v3/health") -TimeoutSec 1
        if ($health.status -eq "ok" -and ($null -eq $expectedMode -or $health.mode -eq $expectedMode) -and $health.catalog -eq "all10") {
            $healthy = $true; break
        }
    } catch { }
    Start-Sleep -Milliseconds 200
}
if (-not $healthy) {
    if (-not $worker.HasExited) { Stop-Process -Id $worker.Id -Force -ErrorAction SilentlyContinue }
    Write-Host "最近的服务日志（不包含 .env 内容）：" -ForegroundColor Yellow
    if (Test-Path $StdErr) { Get-Content $StdErr -Tail 20 }
    Fail "后端健康检查未通过（90 秒）。"
}

Write-Host ""
Write-Host "DriveMind 已启动：$url" -ForegroundColor Green
Write-Host "模式：$($health.mode) · 目录：$($health.catalog) · 模型/地图/定位/语音配置：$($health.configured | ConvertTo-Json -Compress)" -ForegroundColor Green
Write-Host "停止：双击根目录的 停止.bat（或终止 PID $($worker.Id)）。" -ForegroundColor Gray
Write-Host "真实 API 调用可能产生费用；模拟车辆、音乐和赛事 Mock 业务会明确标注。" -ForegroundColor Yellow
if (-not $NoBrowser) {
    try { Start-Process $url | Out-Null } catch { Write-Host "请手动打开：$url" }
}
exit 0
