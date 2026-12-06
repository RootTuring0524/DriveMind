param(
    [ValidateRange(1024, 65535)][int] $LivePort = 8773,
    [ValidateRange(1024, 65535)][int] $ContestPort = 8774,
    [switch] $Install,
    [switch] $NoBrowser
)
$ErrorActionPreference = "Stop"
$arguments = @("--live-port", "$LivePort", "--contest-port", "$ContestPort")
if ($Install) { $arguments += "--install" }
if ($NoBrowser) { $arguments += "--no-browser" }
& py -3.12 (Join-Path $PSScriptRoot "start-v3-dual.py") @arguments
exit $LASTEXITCODE
