# Full quality gate: ruff, mypy, pytest, evals, web build, demo smoke.
$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
$failures = @()

& (Join-Path $root ".venv\Scripts\ruff.exe") check src tests
if ($LASTEXITCODE -ne 0) { $failures += "ruff" }

& (Join-Path $root ".venv\Scripts\mypy.exe") src
if ($LASTEXITCODE -ne 0) { $failures += "mypy" }

& $python -m pytest -q
if ($LASTEXITCODE -ne 0) { $failures += "pytest" }

& $python -m nighthunter.cli eval
if ($LASTEXITCODE -ne 0) { $failures += "evals" }

Push-Location web
npm run build
if ($LASTEXITCODE -ne 0) { $failures += "web" }
Pop-Location

$oldVar = $env:NIGHTHUNTER_VAR_DIR
$env:NIGHTHUNTER_VAR_DIR = Join-Path $env:TEMP ("nighthunter-verify-" + [guid]::NewGuid())
$env:MOCK_LLM = "1"
& $python -m nighthunter.cli demo
if ($LASTEXITCODE -ne 0) { $failures += "demo" }
$env:NIGHTHUNTER_VAR_DIR = $oldVar

Write-Host "`n=== verify summary ==="
if ($failures.Count -eq 0) { Write-Host "all checks passed" } else { Write-Host "FAILED: $($failures -join ', ')" }
