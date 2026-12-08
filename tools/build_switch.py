#!/usr/bin/env python3
"""Build Nintendo Switch homebrew .nro using devkitPro/libnx."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    if not os.environ.get("DEVKITPRO"):
        print("DEVKITPRO is not set. Run inside devkitpro/devkita64 or export DEVKITPRO.", file=sys.stderr)
        return 1

    subprocess.run(["make", "-C", str(ROOT / "switch")], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
