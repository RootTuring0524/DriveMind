# DriveMind V3 source ZIP builder (packaging helper, no product changes).
# Usage: powershell -File build-zip.ps1 -RepoDir <path> -Sha <delivery SHA> -Out <zip path>
# Builds the ZIP from the git delivery tree ONLY (git archive), never the working dir.
# Runs integrity/security checks and prints SHA256. Exclusions are inherent:
# git-tracked files only — .env/.drivemind/node_modules/.venv/caches are untracked by policy.
param(
    [Parameter(Mandatory = $true)][string] $RepoDir,
    [Parameter(Mandatory = $true)][string] $Sha,
    [Parameter(Mandatory = $true)][string] $Out
)
$ErrorActionPreference = "Stop"
Push-Location $RepoDir
try {
    git cat-file -e "$Sha`^{commit}" or $(throw "SHA $Sha is not a commit in this repository.")
    git archive --format=zip -o $Out $Sha
    $zip = Get-Item $Out
    Write-Host ("ZIP: {0} ({1:N0} bytes)" -f $zip.FullName, $zip.Length)

    $sha256 = (Get-FileHash $Out -Algorithm SHA256).Hash
    Write-Host ("SHA256: {0}" -f $sha256)

    # Key scan inside the archive (extract to temp, scan, remove).
    $tmp = Join-Path $env:TEMP ("dm-zip-check-" + [guid]::NewGuid().ToString("N"))
    Expand-Archive -Path $Out -DestinationPath $tmp
    $hits = Get-ChildItem $tmp -Recurse -File |
        Select-String -Pattern "sk-[a-zA-Z0-9]{20}", "AMAP_WEB_KEY=[0-9a-f]{8}", "DEEPSEEK_API_KEY=[a-z0-9]{16}" -ErrorAction SilentlyContinue
    if ($hits) { Write-Host "KEY SCAN: FAIL"; $hits | Select-Object -First 5 Path, Line }
    else { Write-Host "KEY SCAN: PASS (no key material found; empty placeholders in .env.example allowed)" }

    # Forbidden paths check (untracked-by-policy files must not appear).
    $forbidden = @(".env", ".drivemind", "node_modules", ".venv", "__pycache__") |
        ForEach-Object { Join-Path $tmp $_ } | Where-Object { Test-Path $_ }
    if ($forbidden) { Write-Host "FORBIDDEN PATHS: FAIL"; $forbidden } else { Write-Host "FORBIDDEN PATHS: PASS" }

    # Required files check.
    $required = @("requirements.txt", "requirements.lock.txt", ".env.example", "versions.md", "README.md",
        "drivemind\api.py", "scripts\start-v3.ps1", "scripts\start-v3.sh", "frontend\package.json",
        "evaluation_adapter\__init__.py", "third_party\cockpit-agent\LICENSE")
    $missing = $required | Where-Object { -not (Test-Path (Join-Path $tmp $_)) }
    if ($missing) { Write-Host "REQUIRED FILES: FAIL"; $missing } else { Write-Host "REQUIRED FILES: PASS" }

    Remove-Item $tmp -Recurse -Force
    Write-Host "DONE. Record SHA256 and size into handover/s6-windows-package.md"
} finally { Pop-Location }
