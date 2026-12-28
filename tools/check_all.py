#!/usr/bin/env python3
"""Run all static verification checks."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    checks = [
        [sys.executable, "-m", "unittest", "tests.test_unity_storage"],
        [sys.executable, str(ROOT / "tools" / "check_platform_header.py")],
        [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"),
         "-p", "test_urp_*.py"],
        [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests"),
         "-p", "test_switch*.py"],
    ]
    for cmd in checks:
        subprocess.run(cmd, check=True)
    print("[check_all] ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
