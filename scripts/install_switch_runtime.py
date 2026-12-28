#!/usr/bin/env python3
"""Install or check the Switch C# runtime and the LocalPlatform save bridge in the Unity project.

Default `--check` only reads the project. `--apply` copies scripts/switch_runtime/*.cs into
Assets/Scripts/IAF.Switch/ (with .meta) and patches five save calls in LocalPlatform.cs. Both
are behaviour-neutral unless IAMFISH_SWITCH_SHIM is defined. Run `--apply` after
scripts/prepare_unity_project.py, which can regenerate LocalPlatform.cs.

Args:
  --project PATH  Unity project root (default: <repo>/generated/unity_project).
  --check         Only read the project (default).
  --apply         Write the fixes.
  --output PATH   JSON report (default: <repo>/generated/switch-runtime-install.json).
Env: none (IAMFISH_SWITCH_SHIM is a build define, not read here).
Output: JSON report at --output; its path is printed last.
Exit: 0 all fixes in place; 1 pending (check mode); 2 anchor missing, conflict or invalid project.
Example:
  .venv/bin/python scripts/install_switch_runtime.py --check
Never run --apply on the real project from a test; tests use a synthetic copy in a temp folder.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from switch_install.installer import exit_code, install_switch_runtime  # noqa: E402


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check or apply the Switch runtime fixes.")
    parser.add_argument("--project", type=Path, default=REPO / "generated" / "unity_project")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="only read the project (default)")
    mode.add_argument("--apply", action="store_true", help="write the fixes")
    parser.add_argument("--output", type=Path, default=REPO / "generated" / "switch-runtime-install.json")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the check or apply mode and write the JSON report."""
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    try:
        report = install_switch_runtime(args.project.resolve(), apply=args.apply)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for fix in report["fixes"]:
        print(f"{fix['status']:>14}  {fix['fix_id']}")
    print(args.output)
    return exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())
