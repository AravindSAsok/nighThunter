# Dev server with auto-reload; rebuilds the UI first (use -SkipWeb to skip).
param([switch]$SkipWeb)
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $SkipWeb) {
    Push-Location web
    if (-not (Test-Path "node_modules")) { npm install }
    npm run build
    Pop-Location
}
& (Join-Path $root ".venv\Scripts\python.exe") -m nighthunter.cli serve --reload --port 8765
