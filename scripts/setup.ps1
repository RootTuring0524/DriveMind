$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    py -3.12 -c "import sys; print(sys.version.split()[0])"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    node -e "if (process.versions.node.split('.')[0] !== '24') { console.error('DriveMind requires Node.js 24'); process.exit(1) }"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    if (-not (Test-Path ".venv/Scripts/python.exe")) {
        py -3.12 -m venv .venv
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    & ".venv/Scripts/python.exe" -m pip install --disable-pip-version-check --require-hashes -r requirements.lock.txt
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    npm.cmd --prefix frontend ci --no-fund --no-audit
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
