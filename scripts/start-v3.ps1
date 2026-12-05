param(
    [ValidateRange(1024, 65535)][int] $Port = 8773,
    [switch] $Install,
    [switch] $NoBrowser
)
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
$server = $null
try {
    if ($Install -or !(Test-Path ".venv/Scripts/python.exe") -or !(Test-Path "frontend/node_modules")) {
        & (Join-Path $PSScriptRoot "setup.ps1")
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    npm.cmd --prefix frontend run build
    if ($LASTEXITCODE) { exit $LASTEXITCODE }

    $python = (Resolve-Path ".venv/Scripts/python.exe").Path
    $server = Start-Process -FilePath $python -NoNewWindow -PassThru -ArgumentList @(
        "-m", "uvicorn", "drivemind.api:create_app", "--factory", "--host", "127.0.0.1",
        "--port", "$Port", "--no-access-log"
    )
    $appUrl = "http://127.0.0.1:$Port"
    $ready = $false
    for ($i = 0; $i -lt 30 -and !$ready; $i++) {
        Start-Sleep -Milliseconds 300
        $server.Refresh()
        if ($server.HasExited) { throw "DriveMind exited before startup (code $($server.ExitCode))." }
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri "$appUrl/api/v3/health" -TimeoutSec 1
            $ready = $response.StatusCode -eq 200
        } catch {
            # Retry while Uvicorn starts.
        }
    }
    if (!$ready) { throw "DriveMind did not respond to the health check." }
    if (!$NoBrowser) { Start-Process $appUrl }
    Write-Host "DriveMind: $appUrl"
    $server.WaitForExit()
    exit $server.ExitCode
} finally {
    if ($server -and !$server.HasExited) { Stop-Process -InputObject $server }
    Pop-Location
}
