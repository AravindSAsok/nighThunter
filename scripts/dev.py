"""Development server with auto-reload (rebuild the UI first if you changed it)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import build_web, python, run  # noqa: E402


def main() -> int:
    if "--skip-web" not in sys.argv:
        build_web()
    return run([python(), "-m", "nighthunter.cli", "serve", "--reload", "--port", "8765"])


if __name__ == "__main__":
    sys.exit(main())
