# Windows setup (PowerShell)

Target: Windows 10/11, PowerShell 5.1 or 7+, no Docker, no WSL, no admin rights required.
NightHunter installs everything inside the repository (`\.venv`, `\web\node_modules`) and keeps
your data in `\var`.

## 1. Prerequisites

| Tool | Version | Check | Install |
|------|---------|-------|---------|
| Python | 3.11+ (3.12 recommended) | `python --version` | <https://www.python.org/downloads/windows/> — tick "Add python.exe to PATH" |
| Node.js | 18+ (22 LTS recommended) | `node --version` | <https://nodejs.org/> |
| Git | any | `git --version` | <https://git-scm.com/download/win> |

If you only want the API and not the UI, Node is optional (NightHunter skips the web build).

## 2. Get the code

```powershell
git clone https://github.com/AravindSAsok/nighThunter.git
cd nighThunter
```

## 3. One-command setup

```powershell
.\scripts\setup.ps1
```

It creates `.venv`, installs the package with dev tools, builds the UI into `web\dist`, copies
`.env.example` → `.env` and `nighthunter.example.yaml` → `nighthunter.yaml` (both gitignored),
then runs `doctor` and prints a health table.

If PowerShell blocks the script for this session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup.ps1
```

Prefer no PowerShell? Everything has a Python twin:

```powershell
python scripts\setup.py
```

## 4. Run it

```powershell
.\scripts\run.ps1              # or: python scripts\run.py
```

Open <http://127.0.0.1:8765>. Click **Run demo hunt** — no keys, no network. To stop, press
Ctrl+C in that window.

Bind elsewhere (e.g. phone on the same Wi-Fi) at your own risk:

```powershell
.\scripts\run.ps1 -BindHost 0.0.0.0 -Port 8765
```

Set `API_TOKEN` in `.env` first; the API then requires `Authorization: Bearer <token>`.

## 5. Development

```powershell
.\scripts\dev.ps1              # rebuild UI + uvicorn --reload
.\scripts\dev.ps1 -SkipWeb     # backend only
```

## 6. Add free model keys (optional)

Edit `.env`:

```ini
GOOGLE_API_KEY=...
MOCK_LLM=0
```

Then:

```powershell
.\scripts\doctor.ps1           # pings providers, lists models
.\scripts\doctor.ps1 -LiveSources   # also checks real job sources
```

See [PROVIDERS.md](PROVIDERS.md) and [SOURCES.md](SOURCES.md).

## 7. Night Shift (optional)

Run once now:

```powershell
.\.venv\Scripts\python.exe -m nighthunter.cli daemon --once
```

Register a daily task at 02:30:

```powershell
.\scripts\install-task.ps1 -Time 02:30
```

Remove it:

```powershell
Unregister-ScheduledTask -TaskName "NightHunter Night Shift"
```

The task runs the same `daemon --once` in the repo directory, so the Morning Briefing is ready
when you wake up.

## 8. Verify the install

```powershell
.\scripts\verify.ps1
```

Runs ruff, mypy, the full test suite, evals, the web build and a demo hunt in a temporary data
directory. Expect a final `all checks passed`.

## 9. Troubleshooting

| Symptom | Fix |
|---------|-----|
| `python` opens the Microsoft Store | Install Python from python.org and disable the app aliases, or use `py -3` |
| `running scripts is disabled` | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `npm` not found | Install Node.js LTS; until then the API runs and the UI is skipped |
| Port 8765 in use | `.\scripts\run.ps1 -Port 8770` or stop the other process (`Get-NetTCPConnection -LocalPort 8765`) |
| UI shows stale build | `cd web; npm run build` or use `.\scripts\dev.ps1` |
| `doctor` says no database | Run any command once (`nighthunter demo`); `var\nighthunter.db` is created on first use |
| Antivirus slows installs | Exclude the repo folder from real-time scanning |
