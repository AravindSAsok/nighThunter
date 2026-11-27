# NightHunter setup (Windows PowerShell 5.1+). No API keys needed for the demo.
$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$python = "python"
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) { $python = "py -3" }

if (-not (Test-Path ".venv")) { & $python -m venv .venv }
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -e "$root[dev]"

if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location web
    if (-not (Test-Path "node_modules")) { npm install }
    npm run build
    Pop-Location
} else {
    Write-Host "npm not found - skipping the web build (API still works)."
}

foreach ($pair in @(@(".env.example", ".env"), @("nighthunter.example.yaml", "nighthunter.yaml"))) {
    if ((Test-Path $pair[0]) -and -not (Test-Path $pair[1])) {
        Copy-Item $pair[0] $pair[1]
        Write-Host "created $($pair[1]) (gitignored)"
    }
}

& $venvPython -m nighthunter.cli doctor
Write-Host "`nNext: .\scripts\run.ps1  ->  http://127.0.0.1:8765"
