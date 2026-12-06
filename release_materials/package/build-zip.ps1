# DriveMind V3 source ZIP builder v4 (S6 dual-mode delivery).
# PowerShell 5.1 compatible. Builds from a frozen delivery SHA:
#   1. git archive the WHOLE tree (with DriveMind-V3/ prefix) into a TEMP copy
#   2. delete every path that is not on the Codex-approved list (temp copy only)
#   3. run integrity/security/required checks on the pruned copy
#   4. zip the pruned copy with .NET (H.264-free, no MP4/ZIP/PDF inside)
# The repo and its .git are never modified. Publishes only if ALL checks pass.
# PS5.1 cmdlets mishandle non-ASCII paths: all script paths must be ASCII; the caller
# moves the finished package to its localized delivery name.
#
# Usage:
#   powershell -File build-zip.ps1 -RepoDir <path> -Sha <delivery SHA> `
#              -RequiredList <required.txt> -Out <ascii zip path>

param(
    [Parameter(Mandatory = $true)][string] $RepoDir,
    [Parameter(Mandatory = $true)][string] $Sha,
    [Parameter(Mandatory = $true)][string] $RequiredList,
    [Parameter(Mandatory = $true)][string] $Out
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
    # ---- 0. inputs -------------------------------------------------------------
    foreach ($p in @($RepoDir, $RequiredList, $Out)) {
        if ($p -match "[^\x20-\x7E]") { throw "Parameter must be ASCII-only (PS5.1 path limitation): $p" }
    }
    if (-not (Test-Path $RepoDir)) { throw "RepoDir not found" }
    git cat-file -e ("{0}^{{commit}}" -f $Sha)
    if ($LASTEXITCODE -ne 0) { Fail "SHA is not a commit: $Sha" }

    # Codex-approved path list (S6_EXPERIENCE_TASKS / s6-delivery-audit.md section 1).
    $allowedDirs = @("drivemind", "evaluation_adapter", "frontend", "tests", "third_party",
        "backend", "benchmark", "configs", "contracts", "mock_data",
        "scripts/setup.sh", "scripts/setup.ps1", "scripts/start-v3.sh", "scripts/start-v3.ps1",
        "scripts/start-v3-dual.sh", "scripts/start-v3-dual.ps1", "scripts/start-v3-dual.py",
        "scripts/generate-v3-contract.py", "scripts/contracts", "scripts/evaluate.py",
        "handover", "reports/evaluation/s5", "reports/evaluation/s4-backend")
    $allowedFiles = @(".env.example", ".gitignore", ".editorconfig", ".node-version",
        ".python-version", "README.md", "REQUIREMENTS.md", "ARCHITECTURE.md", "HANDOVER.md",
        "versions.md", "pyproject.toml", "requirements.txt", "requirements.lock.txt")

    $required = Read-List $RequiredList
    if ($required.Count -eq 0) { Fail "required list empty" }
    if ($script:failed) { throw "Input validation failed." }

    # ---- 1. tracked tree facts -------------------------------------------------
    $entries = & git ls-tree -r $Sha
    if ($LASTEXITCODE -ne 0) { Fail "git ls-tree failed" }
    $symlinks = @($entries | Where-Object { $_ -match '^\d{6} 120000' })
    if ($symlinks.Count -gt 0) { Fail "symlinks present in tree (not allowed): $($symlinks.Count) entries" }
    $tracked = @($entries | ForEach-Object { ($_ -split "`t", 2)[1] })

    # ---- 2. resolve allowed set ------------------------------------------------
    $wanted = New-Object System.Collections.Generic.List[string]
    foreach ($rule in ($allowedDirs + $allowedFiles)) {
        if ($tracked -contains $rule) { $wanted.Add($rule); continue }
        $dirMatches = @($tracked | Where-Object { $_.StartsWith($rule + '/') })
        if ($dirMatches.Count -gt 0) { $dirMatches | ForEach-Object { $wanted.Add($_) } }
        else { Fail "manifest path not in frozen tree: $rule" }
    }
    $wanted = @($wanted | Sort-Object -Unique)
    if ($wanted.Count -eq 0) { Fail "allowed set is empty" }
    Write-Host ("allowed files: {0}" -f $wanted.Count)

    # ---- 3. path safety --------------------------------------------------------
    foreach ($p in $wanted) {
        if ($p -match '(\.\.|^[A-Za-z]:|^/|\\)') { Fail "unsafe path in tree: $p" }
    }
    $case = @{}
    foreach ($p in $wanted) {
        $k = $p.ToLowerInvariant()
        if ($case.ContainsKey($k)) { Fail "case collision: $($case[$k]) vs $p" }
        $case[$k] = $p
    }

    # ---- 4. forbidden segments at ALL levels -----------------------------------
    $forbiddenNames = @('.env', '.drivemind', 'node_modules', '.venv', '__pycache__',
        '.pytest_cache', 'test-results', 'playwright-report')
    foreach ($p in $wanted) {
        foreach ($seg in $p -split '/') {
            if ($forbiddenNames -contains $seg) { Fail "forbidden segment '$seg' in: $p" }
        }
        if ($p -match '\.(mp4|zip|pdf)$') { Fail "packaging material inside source zip: $p" }
    }

    # ---- 5. required files -----------------------------------------------------
    foreach ($r in $required) {
        if ($wanted -notcontains $r) { Fail "required file missing from allowed set: $r" }
    }

    # ---- 6. whole-tree archive into temp, then prune ---------------------------
    $work = Join-Path ([System.IO.Path]::GetTempPath()) ("dm-build-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $work | Out-Null
    try {
        $rawZip = Join-Path $work "raw.zip"
        git archive --format=zip --prefix=$Prefix -o $rawZip $Sha
        if ($LASTEXITCODE -ne 0) { Fail "git archive failed"; throw "archive step failed" }

        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [System.IO.Compression.ZipFile]::ExtractToDirectory($rawZip, (Join-Path $work "extract"))
        if (-not (Test-Path (Join-Path $work "extract\$Prefix"))) { Fail "prefix directory missing after extract"; throw "extract failed" }

        # Prune: delete every file not on the allowed list (temp copy only).
        $root = (Join-Path $work "extract\$Prefix").TrimEnd('\')
        Get-ChildItem $root -Recurse -File | ForEach-Object {
            $rel = $_.FullName.Substring($root.Length + 1).Replace('\', '/')
            if ($wanted -notcontains $rel) { Remove-Item $_.FullName -Force }
        }
        # Remove now-empty directories (deepest first, materialized; tolerate races).
        $dirs = @(Get-ChildItem $root -Recurse -Directory | Sort-Object { $_.FullName.Length } -Descending)
        foreach ($d in $dirs) {
            if (Test-Path $d.FullName) {
                $remaining = @(Get-ChildItem $d.FullName -Force -ErrorAction SilentlyContinue)
                if ($remaining.Count -eq 0) { Remove-Item $d.FullName -Force -ErrorAction SilentlyContinue }
            }
        }

        # ---- 7. checks on the pruned copy --------------------------------------
        foreach ($r in $required) {
            if (-not (Test-Path (Join-Path $root $r))) { Fail "required file missing after prune: $r" }
        }
        $kept = @(Get-ChildItem $root -Recurse -File)
        Write-Host ("files in package: {0}" -f $kept.Count)
        if ($kept.Count -eq 0) { Fail "package has zero files" }

        $secretHits = 0
        Get-ChildItem $root -Recurse -File | ForEach-Object {
            # sk- material scans every file; KEY=value scans only non-.py config files
            # (Python test code assigns env vars legitimately; .env is excluded by policy).
            $patterns = @('sk-[a-zA-Z0-9]{20}')
            if ($_.Extension -ne '.py') { $patterns += '(AMAP_WEB_KEY|DEEPSEEK_API_KEY|DASHSCOPE_API_KEY|AMAP_JS_KEY|AMAP_JS_SECURITY_CODE)=\S+' }
            $m = Select-String -Path $_.FullName -Pattern $patterns -ErrorAction SilentlyContinue
            if ($m) { $secretHits += $m.Count; Write-Host ("secret-pattern in: " + $_.FullName.Substring($root.Length + 1)) }
        }
        if ($secretHits -gt 0) { Fail "secret-like content found ($secretHits hits); files listed above" }

        # ---- 8. zip the pruned copy --------------------------------------------
        $tmpZip = Join-Path $work "package.zip"
        [System.IO.Compression.ZipFile]::CreateFromDirectory($root, $tmpZip,
            [System.IO.Compression.CompressionLevel]::Optimal, $true)  # include the prefix dir
        $zipSize = (Get-Item $tmpZip).Length
        if ($zipSize -gt $MaxBytes) { Fail ("ZIP exceeds 200MB: " + $zipSize) }

        # ---- 9. publish ---------------------------------------------------------
        if ($script:failed) { throw "Checks failed - official package NOT published." }
        Move-Item $tmpZip $Out -Force
        $done = Get-Item $Out
        $sha256 = (Get-FileHash $Out -Algorithm SHA256).Hash
        Write-Host ("PUBLISHED: {0}" -f $done.FullName)
        Write-Host ("SIZE: {0:N0} bytes ({1:N2} MB)" -f $done.Length, ($done.Length / 1MB))
        Write-Host ("SHA256: {0}" -f $sha256)
        Write-Host "ALL CHECKS PASS"
    } finally {
        Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
    }
} finally { Pop-Location }
if ($script:failed) { exit 1 }
