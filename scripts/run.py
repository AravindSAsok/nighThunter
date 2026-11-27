"""Start the API + built UI in the foreground (Ctrl+C to stop)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import python, run  # noqa: E402


def main() -> int:
    args = sys.argv[1:]
    host = "127.0.0.1"
    port = "8765"
    if "--host" in args:
        host = args[args.index("--host") + 1]
    if "--port" in args:
        port = args[args.index("--port") + 1]
    return run([python(), "-m", "nighthunter.cli", "serve", "--host", host, "--port", port])


if __name__ == "__main__":
    sys.exit(main())
