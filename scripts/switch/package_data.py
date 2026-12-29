#!/usr/bin/env python3
"""Turn an Android APK and its OBB into the Switch data tree (sdmc:/switch/iamfish).

Output: `lib/*.so` from the APK's arm64-v8a libraries (libmain.so is dropped), the whole APK as `base.apk`,
the whole OBB as `obb/main.<code>.<package>.obb` (Unity reads both as zip archives), and `package.txt` with the
version and build id Unity checks.
Files over 4 GiB - 64 KiB are split into `NAME.partNNN` pieces. `manifest.json` lists every
file with its size and SHA-256. The archives are untrusted: unsafe names, symlinks, duplicates,
case collisions, Zip64 entries under 4 GiB, non-AArch64 libraries and size mismatches are refused.

Args:
  --apk PATH      Android APK (zip) to read. Required.
  --obb PATH      Expansion file (zip) to read. Optional.
  --out DIR       Output tree to create. Must not exist. Its parent must exist.
  --dry-run       Check and plan only; write nothing except the report.
  --report PATH   JSON report (default: <repo>/outputs/package_data/<timestamp>.json).
Env: none.
Output: JSON report at --report; its path is printed last.
Exit: 0 written or dry-run; 2 refused (invalid input, untrusted archive, not enough space).
Example:
  .venv/bin/python scripts/switch/package_data.py --apk app.apk --obb main.obb --out /tmp/iamfish-sdmc/switch/iamfish --dry-run
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from switch_package import layout  # noqa: E402
from switch_package.archive_guard import ArchiveRefused, check_archive  # noqa: E402
from switch_package.layout import PlannedFile, plan_files, total_bytes  # noqa: E402
from switch_package.manifest_axml import read_identity  # noqa: E402
from switch_package.writer import ensure_free_space, write_package  # noqa: E402


MANIFEST_ENTRY = "AndroidManifest.xml"


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the Switch sdmc data tree from an APK and OBB.")
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--obb", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", type=Path)
    return parser.parse_args(argv)


def validate_inputs(apk: Path, obb: Path | None, out_dir: Path) -> None:
    """Fail before any archive is opened or byte written."""
    if not apk.is_file() or not zipfile.is_zipfile(apk):
        raise ArchiveRefused(f"APK is missing or not a zip: {apk.name}")
    if obb is not None and (not obb.is_file() or not zipfile.is_zipfile(obb)):
        raise ArchiveRefused(f"OBB is missing or not a zip: {obb.name}")
    if out_dir.exists():
        raise ArchiveRefused(f"output already exists, refusing to replace it: {out_dir}")
    if not out_dir.parent.is_dir():
        raise ArchiveRefused(f"output parent does not exist: {out_dir.parent}")


def _planned_summary(planned: list[PlannedFile]) -> list[dict[str, Any]]:
    return [
        {"target": item.target, "source": item.source.name, "size": item.size,
         "pieces": len(layout.piece_names(item.target, item.size))}
        for item in planned
    ]


def run_package(apk: Path, obb: Path | None, out_dir: Path, dry_run: bool, stamp: str) -> dict[str, Any]:
    """Validate, plan and (unless dry-run) write the package. Returns the report dict."""
    validate_inputs(apk, obb, out_dir)
    if obb is not None:
        with zipfile.ZipFile(obb) as expansion:
            check_archive(expansion.infolist())
    with zipfile.ZipFile(apk) as archive:
        check_archive(archive.infolist())
        if MANIFEST_ENTRY not in archive.namelist():
            raise ArchiveRefused("the APK has no AndroidManifest.xml")
        identity = read_identity(archive.read(MANIFEST_ENTRY))
        planned = plan_files(apk, archive.infolist(), obb, identity.expansion_name())
        required = total_bytes(planned)
        report = _base_report(apk, obb, out_dir, dry_run, stamp, planned, required)
        report["identity"] = identity._asdict()
        if dry_run:
            report["status"] = "dry-run"
            return report
        ensure_free_space(out_dir.parent, required)
        write_package(archive, planned, identity.as_text(), out_dir, stamp)
        report["status"] = "written"
    return report


def _base_report(apk: Path, obb: Path | None, out_dir: Path, dry_run: bool, stamp: str,
                 planned: list[PlannedFile], required: int) -> dict[str, Any]:
    return {
        "status": "planned",
        "stamp": stamp,
        "dry_run": dry_run,
        "apk": apk.name,
        "obb": obb.name if obb else None,
        "out_dir": str(out_dir),
        "required_bytes": required,
        "split_limit_bytes": layout.SPLIT_LIMIT,
        "planned": _planned_summary(planned),
        "refusal": None,
    }


def main(argv: list[str] | None = None) -> int:
    """Run the packager and always write a JSON report, including for refusals."""
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    report_path = args.report or REPO / "outputs" / "package_data" / f"{stamp}.json"
    try:
        report = run_package(args.apk, args.obb, args.out, args.dry_run, stamp)
        code = 0
    except (ArchiveRefused, zipfile.BadZipFile, OSError) as error:
        report = {"status": "refused", "stamp": stamp, "dry_run": args.dry_run, "refusal": str(error)}
        code = 2
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if code != 0:
        print(f"refused: {report['refusal']}", file=sys.stderr)
    print(report_path)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
