"""Environment and provider health check (wraps `nighthunter doctor`)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import python, run  # noqa: E402


def main() -> int:
    extra = [a for a in sys.argv[1:] if a in {"--live-sources"}]
    return run([python(), "-m", "nighthunter.cli", "doctor", *extra], check=False)


if __name__ == "__main__":
    sys.exit(main())
