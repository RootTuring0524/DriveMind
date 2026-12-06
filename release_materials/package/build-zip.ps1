# DriveMind V3 official source ZIP builder (S6 final delivery, v5).
# PowerShell 5.1 compatible. Per handover/s6-delivery-audit.md section 1 at the frozen
# delivery SHA: DIRECT git archive of the approved path list with DriveMind-V3/ prefix.
# Whole-tree-archive-then-delete is FORBIDDEN for the official package.
# Verification runs through release_materials/package/check-zip.py (Python zipfile).
# Publishes only when every check passes. Never prints suspected secret content.

param(
    [Parameter(Mandatory = $true)][string] $RepoDir,
    [Parameter(Mandatory = $true)][string] $Sha,
    [Parameter(Mandatory = $true)][string] $RequiredList,
    [Parameter(Mandatory = $true)][string] $Out,
    [string] $Python = ".venv\Scripts\python.exe"
)
$ErrorActionPreference = "Stop"
$MaxBytes = 200MB
$Prefix = "DriveMind-V3/"
$script:failed = $false
function Fail($msg) { Write-Host "CHECK FAIL: $msg"; $script:failed = $true }

function Read-List($path) {
    if (-not (Test-Path $path)) { Fail "list file missing: $path"; return @() }
    Get-Content $path | ForEach-Object { ($_ -split '#')[0].Trim() } | Where-Object { $_ -ne '' }
}

Push-Location $RepoDir
try {
    # ---- 0. inputs (PS5.1 mishandles non-ASCII cmdlet paths: keep ASCII) --------
    foreach ($p in @($RepoDir, $RequiredList, $Out, $Python)) {
        if ($p -match "[^\x20-\x7E]") { throw "Parameter must be ASCII-only (PS5.1 path limitation): $p" }
    }
    if (-not (Test-Path $RepoDir)) { throw "RepoDir not found" }
    git cat-file -e ("{0}^{{commit}}" -f $Sha)
    if ($LASTEXITCODE -ne 0) { Fail "SHA is not a commit: $Sha" }

    # Codex-approved path list (handover/s6-delivery-audit.md section 1 at frozen SHA).
    $paths = @(
        ".env.example", ".gitignore", ".editorconfig", ".node-version", ".python-version",
        "README.md", "REQUIREMENTS.md", "ARCHITECTURE.md", "HANDOVER.md", "versions.md",
        "pyproject.toml", "requirements.txt", "requirements.lock.txt",
        "drivemind", "evaluation_adapter", "frontend", "tests", "third_party",
        "backend", "benchmark", "configs", "contracts", "mock_data",
        "scripts/setup.sh", "scripts/setup.ps1", "scripts/start-v3.sh", "scripts/start-v3.ps1",
        "scripts/start-v3-dual.sh", "scripts/start-v3-dual.ps1", "scripts/start-v3-dual.py",
        "scripts/generate-v3-contract.py", "scripts/contracts", "scripts/evaluate.py",
        "handover", "reports/evaluation/s5", "reports/evaluation/s4-backend"
    )

    $required = Read-List $RequiredList
    if ($required.Count -eq 0) { Fail "required list empty" }
    if ($script:failed) { throw "Input validation failed." }

    # ---- 1. tracked tree facts -------------------------------------------------
    $entries = & git ls-tree -r $Sha
    if ($LASTEXITCODE -ne 0) { Fail "git ls-tree failed" }
    $symlinks = @($entries | Where-Object { $_ -match '^\d{6} 120000' })
    if ($symlinks.Count -gt 0) { Fail "symlinks present in tree (not allowed): $($symlinks.Count) entries" }
    $tracked = @($entries | ForEach-Object { ($_ -split "`t", 2)[1] })

    # ---- 2. resolve path list (file rules exact; dir rules by prefix) -----------
    $wanted = New-Object System.Collections.Generic.List[string]
    foreach ($rule in $paths) {
        if ($tracked -contains $rule) { $wanted.Add($rule); continue }
        $dirMatches = @($tracked | Where-Object { $_.StartsWith($rule + '/') })
        if ($dirMatches.Count -gt 0) { $dirMatches | ForEach-Object { $wanted.Add($_) } }
        else { Fail "manifest path not in frozen tree: $rule" }
    }
    $wanted = @($wanted | Sort-Object -Unique)
    if ($wanted.Count -eq 0) { Fail "path list produced zero files" }
    Write-Host ("allow-list resolved: {0} files" -f $wanted.Count)

    foreach ($p in $wanted) {
        if ($p -match '(\.\.|^[A-Za-z]:|^/|\\)') { Fail "unsafe path in tree: $p" }
    }

    # ---- 3. direct pathspec archive (BOM-free paths file; NO whole-tree prune) --
    $OutN = $Out.Replace('/', '\')
    $tmpZip = "$OutN.tmp.zip"
    $pathFile = "$OutN.paths.tmp"
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($pathFile, $wanted, $utf8NoBom)
    git archive --format=zip --prefix=$Prefix -o $tmpZip $Sha -- (Get-Content $pathFile)
    if ($LASTEXITCODE -ne 0) { Fail "git archive failed"; throw "archive step failed" }
    Remove-Item $pathFile -Force -ErrorAction SilentlyContinue

    # ---- 4. strict verification via Python zipfile -----------------------------
    $wantedFile = "$OutN.wanted.tmp"
    [System.IO.File]::WriteAllLines($wantedFile, $wanted, $utf8NoBom)
    & $Python (Join-Path $PSScriptRoot "check-zip.py") $tmpZip $wantedFile $RequiredList
    $pyExit = $LASTEXITCODE
    Remove-Item $wantedFile -Force -ErrorAction SilentlyContinue
    if ($pyExit -ne 0) { Fail "python verification failed" }

    $zipSize = (Get-Item $tmpZip).Length
    if ($zipSize -gt $MaxBytes) { Fail ("ZIP exceeds 200MB: " + $zipSize) }

    # ---- 5. publish ------------------------------------------------------------
    if ($script:failed) { Remove-Item $tmpZip -Force -ErrorAction SilentlyContinue; throw "Checks failed - official package NOT published." }
    Move-Item $tmpZip $Out -Force
    $done = Get-Item $Out
    $sha256 = (Get-FileHash $Out -Algorithm SHA256).Hash
    Write-Host ("PUBLISHED: {0}" -f $done.FullName)
    Write-Host ("SIZE: {0:N0} bytes ({1:N2} MB)" -f $done.Length, ($done.Length / 1MB))
    Write-Host ("SHA256: {0}" -f $sha256)
    Write-Host "ALL CHECKS PASS - official package published"
} finally { Pop-Location }
if ($script:failed) { exit 1 }
