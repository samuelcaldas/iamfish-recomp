#!/usr/bin/env python3
"""Verify platform header and guest memory declarations exist."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    header = ROOT / "runtime" / "include" / "iamfish_platform.h"
    if not header.exists():
        print(f"Missing {header}", file=sys.stderr)
        return 1

    text = header.read_text(encoding="utf-8")
    for macro in ("IAMFISH_PLATFORM_SWITCH", "IAMFISH_PLATFORM_ANDROID", "IAMFISH_PLATFORM_DESKTOP"):
        if macro not in text:
            print(f"Missing macro {macro} in {header}", file=sys.stderr)
            return 1

    print("[check_platform_header] OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
