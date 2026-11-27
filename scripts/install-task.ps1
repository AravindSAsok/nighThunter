# Register the Night Shift as a Windows Scheduled Task (runs once a day).
param([string]$Time = "02:30", [string]$TaskName = "NightHunter Night Shift")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Run scripts\setup.ps1 first (no .venv found)." }

$action = New-ScheduledTaskAction -Execute $python -Argument "-m nighthunter.cli daemon --once" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Description "NightHunter overnight hunt and Morning Briefing" -Force | Out-Null
Write-Host "Registered '$TaskName' daily at $Time. Remove with: Unregister-ScheduledTask -TaskName '$TaskName'"
