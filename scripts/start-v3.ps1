param(
    [ValidateRange(1024, 65535)][int] $Port = 8773,
    [ValidateSet("live", "contest", "dev")][string] $Mode = "live",
    [switch] $Install,
    [switch] $NoBrowser
)
$ErrorActionPreference = "Stop"
$arguments = @("--port", "$Port", "--mode", $Mode.ToLowerInvariant())
if ($Install) { $arguments += "--install" }
if ($NoBrowser) { $arguments += "--no-browser" }
& py -3.12 (Join-Path $PSScriptRoot "start-v3.py") @arguments
exit $LASTEXITCODE
