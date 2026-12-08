#!/usr/bin/env python3
"""Build and run the Linux desktop validation harness (-DIAMFISH_DESKTOP_TEST)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = ROOT / "build" / "desktop"


def main() -> int:
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "cmake",
            "-S", str(ROOT / "runtime"),
            "-B", str(BUILD_DIR),
            "-DIAMFISH_DESKTOP_TEST=ON",
        ],
        check=True,
    )
    subprocess.run(["cmake", "--build", str(BUILD_DIR), "--parallel"], check=True)
    exe = BUILD_DIR / "iamfish_test"
    subprocess.run([str(exe)], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
