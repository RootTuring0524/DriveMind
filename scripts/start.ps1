param([ValidateSet("backend", "frontend")][string] $Service = "backend")
$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    if ($Service -eq "backend") {
        & ".venv/Scripts/python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
    } else {
        npm.cmd --prefix frontend run dev
    }
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
