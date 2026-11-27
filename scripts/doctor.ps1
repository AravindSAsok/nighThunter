# Health check for Python, database, providers, sources and ports.
param([switch]$LiveSources)
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$args2 = @()
if ($LiveSources) { $args2 += "--live-sources" }
& (Join-Path $root ".venv\Scripts\python.exe") -m nighthunter.cli doctor @args2
