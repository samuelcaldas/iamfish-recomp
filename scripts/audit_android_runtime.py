#!/usr/bin/env python3
"""Static audit of the reconstructed Unity project for Android runtime readiness.

Reports P/Invoke libraries that Android cannot load, IL2CPP-unsafe code,
reflection that needs link.xml, desktop-only platform branches, StreamingAssets
file access, GPU features GLES3 lacks, and the `#if` regions that compile
differently on Android than on the Linux player.

Read-only. Nothing in the project is modified.

Args:
  --project PATH   Unity project root (default: <repo>/generated/unity_project).
  --original PATH  Original plugin folder, names only (default:
                   <repo>/original/I Am Fish/IAmFish_Data/Plugins/x86_64).
  --output PATH    JSON report (default: <repo>/generated/android-runtime-audit.json).
Env: none.
Output: JSON report at --output; its path is printed last.
Example:
  .venv/bin/python scripts/audit_android_runtime.py --project /path/to/unity_project
Exit: 0 when the report was written, 2 when the project layout is invalid.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from android_runtime.audit import run_audit  # noqa: E402


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--project", type=Path, default=REPO / "generated" / "unity_project")
    parser.add_argument("--original", type=Path,
                        default=REPO / "original" / "I Am Fish" / "IAmFish_Data" / "Plugins" / "x86_64")
    parser.add_argument("--output", type=Path, default=REPO / "generated" / "android-runtime-audit.json")
    return parser.parse_args(argv)


def _validate_project(project: Path) -> str | None:
    if not (project / "Assets" / "Scripts").is_dir():
        return f"not a Unity project (missing Assets/Scripts): {project}"
    if not (project / "ProjectSettings" / "ProjectSettings.asset").is_file():
        return f"missing ProjectSettings/ProjectSettings.asset: {project}"
    return None


def main(argv: list[str] | None = None) -> int:
    """Run the audit and write the JSON report."""
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    error = _validate_project(args.project.resolve())
    if error is not None:
        print(f"error: {error}", file=sys.stderr)
        return 2
    report = run_audit(args.project.resolve(), args.original)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"blockers={len(report['blockers'])} findings={sum(report['findings_by_severity'].values())}")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
