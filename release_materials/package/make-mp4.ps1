# Convert Playwright webm recording to the deliverable MP4 and print metrics.
param(
    [Parameter(Mandatory = $true)][string] $WebM,
    [Parameter(Mandatory = $true)][string] $Out
)
$ErrorActionPreference = "Stop"
$ffmpeg = Join-Path $env:LOCALAPPDATA "ms-playwright\ffmpeg-1013\ffmpeg-win64.exe"
if (-not (Test-Path $ffmpeg)) { $ffmpeg = Join-Path $env:LOCALAPPDATA "ms-playwright\ffmpeg-1011\ffmpeg-win64.exe" }
& $ffmpeg -y -i $WebM -c:v libx264 -crf 26 -preset veryfast -pix_fmt yuv420p -movflags +faststart -an $Out 2>&1 |
    Select-String -Pattern "Duration|Video:" | ForEach-Object { $_.Line.Trim() }
$mp4 = Get-Item $Out
$sha = (Get-FileHash $Out -Algorithm SHA256).Hash
Write-Host ("MP4: {0}" -f $mp4.FullName)
Write-Host ("Size: {0:N0} bytes ({1:N2} MB)" -f $mp4.Length, ($mp4.Length / 1MB))
Write-Host ("SHA256: {0}" -f $sha)
