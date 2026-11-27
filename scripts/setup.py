"""Create the virtualenv, install NightHunter, build the UI, run doctor.

Usage: python scripts/setup.py [--no-web]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import ROOT, build_web, install_dependencies, run, venv_python  # noqa: E402


def main() -> int:
    print("NightHunter setup - no API keys required to run the demo.\n")
    install_dependencies(with_dev=True)
    build_web()
    for example, target in ((".env.example", ".env"),
                            ("nighthunter.example.yaml", "nighthunter.yaml")):
        source = ROOT / example
        destination = ROOT / target
        if source.exists() and not destination.exists():
            destination.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            print(f"created {target} (gitignored)")
    run([str(venv_python()), "-m", "nighthunter.cli", "doctor"], check=False)
    print("\nNext: python scripts/run.py  ->  http://127.0.0.1:8765")
    return 0


if __name__ == "__main__":
    sys.exit(main())
