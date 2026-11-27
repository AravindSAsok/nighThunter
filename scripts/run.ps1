# Start the API + UI in this window (Ctrl+C to stop).
param([string]$BindHost = "127.0.0.1", [int]$Port = 8765)
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
& (Join-Path $root ".venv\Scripts\python.exe") -m nighthunter.cli serve --host $BindHost --port $Port
