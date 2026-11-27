"""Shared helpers for the cross-platform NightHunter scripts."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
IS_WINDOWS = os.name == "nt"


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def venv_bin(name: str) -> Path:
    return VENV / ("Scripts" if IS_WINDOWS else "bin") / (f"{name}.exe" if IS_WINDOWS else name)


def env() -> dict[str, str]:
    values = dict(os.environ)
    values.setdefault("PYTHONUTF8", "1")
    values["PYTHONIOENCODING"] = "utf-8"
    return values


def run(cmd: list[str], *, cwd: Path | None = None, check: bool = True) -> int:
    print(f"$ {' '.join(cmd)}", flush=True)
    result = subprocess.run(cmd, cwd=str(cwd or ROOT), env=env(), check=False)
    if check and result.returncode != 0:
        sys.exit(result.returncode)
    return result.returncode


def python() -> str:
    """The interpreter to use: the project venv once it exists, else this one."""
    candidate = venv_python()
    return str(candidate) if candidate.exists() else sys.executable


def ensure_venv() -> Path:
    if not venv_python().exists():
        base = shutil.which("python") or shutil.which("python3") or sys.executable
        run([base, "-m", "venv", str(VENV)])
    return venv_python()


def install_dependencies(with_dev: bool = True) -> None:
    target = f"{ROOT}[dev]" if with_dev else str(ROOT)
    run([str(ensure_venv()), "-m", "pip", "install", "--upgrade", "pip"])
    run([str(venv_python()), "-m", "pip", "install", "-e", target])


def build_web() -> None:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        print("npm not found - skipping the web build (API still works).")
        return
    if not (ROOT / "web" / "node_modules").exists():
        run([npm, "install"], cwd=ROOT / "web")
    run([npm, "run", "build"], cwd=ROOT / "web")
