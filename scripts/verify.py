"""Run the whole quality gate: lint, types, tests, evals, web build, demo smoke."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import subprocess  # noqa: E402

from _common import ROOT, build_web, env, python, run, venv_bin  # noqa: E402


def demo_smoke() -> int:
    """One offline demo hunt in a throwaway var/ directory."""
    var = Path(tempfile.mkdtemp(prefix="nighthunter-verify-"))
    smoke_env = dict(env())
    smoke_env.update({"NIGHTHUNTER_VAR_DIR": str(var), "MOCK_LLM": "1", "DATABASE_URL": ""})
    print("$ nighthunter demo (isolated temp dir)", flush=True)
    result = subprocess.run([python(), "-m", "nighthunter.cli", "demo"],
                            cwd=str(ROOT), env=smoke_env, check=False)
    return result.returncode


def main() -> int:
    steps = [
        ("ruff", [str(venv_bin("ruff")), "check", "src", "tests"]),
        ("mypy", [str(venv_bin("mypy")), "src"]),
        ("pytest", [str(venv_bin("pytest")), "-q"]),
        ("evals", [python(), "-m", "nighthunter.cli", "eval"]),
    ]
    failures: list[str] = []
    for name, cmd in steps:
        if run(cmd, check=False) != 0:
            failures.append(name)
    build_web()
    if demo_smoke() != 0:
        failures.append("demo")
    print("\n=== verify summary ===")
    print("all checks passed" if not failures else f"FAILED: {', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
