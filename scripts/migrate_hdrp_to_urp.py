#!/usr/bin/env python3
"""Migrate reconstructed Unity 2020.3.9f1 project from HDRP to URP (OpenGLES3/EGL).

Purpose:
    Replaces HDRP with com.unity.render-pipelines.universal@10.5.0 in manifest.json,
    guards HDRP C# references behind #if UNITY_PIPELINE_HDRP, and strips HDRP-only
    component markers from YAML scenes/prefabs/assets.
Inputs/Args:
    --project-dir PATH   Unity project root (default: generated/unity_project)
    --audit-report PATH  Input audit JSON (default: generated/urp-audit-report.json)
    --report PATH        Output JSON report (default: generated/urp-migration-report.json)
Env Vars:
    IAMFISH_UNITY_PROJECT_DIR  Override default project directory
Output Location:
    generated/urp-migration-report.json
Example Invocation:
    python3 scripts/migrate_hdrp_to_urp.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
DEFAULT_AUDIT = ROOT / "generated" / "urp-audit-report.json"
DEFAULT_REPORT = ROOT / "generated" / "urp-migration-report.json"

YAML_STRIP_RE = re.compile(
    r"^[^\n]*(?:HDAdditionalCameraData|HDAdditionalLightData|HDRISky|VisualEnvironment|HDShadowSettings)[^\n]*\n?",
    re.MULTILINE,
)


def migrate_manifest(project_dir: Path) -> dict:
    manifest_path = project_dir / "Packages" / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    deps = data.get("dependencies", {})
    removed = deps.pop("com.unity.render-pipelines.high-definition", None)
    deps["com.unity.render-pipelines.universal"] = "10.5.0"
    data["dependencies"] = dict(sorted(deps.items()))
    manifest_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return {"removed_hdrp": removed, "added_urp": "10.5.0"}


def guard_cs_files(assets_dir: Path, cs_entries: list[dict]) -> int:
    updated = 0
    for entry in cs_entries:
        path = assets_dir / entry["file"]
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if "UNITY_PIPELINE_HDRP" in text:
            continue
        new_text = "#if UNITY_PIPELINE_HDRP\n" + text + "\n#endif\n"
        path.write_text(new_text, encoding="utf-8")
        updated += 1
    return updated


def strip_yaml_hdrp(assets_dir: Path, yaml_entries: list[dict]) -> int:
    updated = 0
    for entry in yaml_entries:
        path = assets_dir / entry["file"]
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        new_text, n = YAML_STRIP_RE.subn("", text)
        if n > 0:
            path.write_text(new_text, encoding="utf-8")
            updated += 1
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate Unity project from HDRP to URP.")
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR", DEFAULT_PROJECT_DIR)),
    )
    parser.add_argument("--audit-report", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    if not args.audit_report.is_file():
        print(f"Audit report not found: {args.audit_report}. Run audit_urp_migration.py first.", file=sys.stderr)
        return 1

    audit = json.loads(args.audit_report.read_text(encoding="utf-8"))
    assets_dir = args.project_dir / "Assets"

    manifest_res = migrate_manifest(args.project_dir)
    cs_updated = guard_cs_files(assets_dir, audit.get("cs_hdrp_files", []))
    yaml_updated = strip_yaml_hdrp(assets_dir, audit.get("yaml_hdrp_files", []))

    report = {
        "project_dir": str(args.project_dir),
        "manifest": manifest_res,
        "cs_files_guarded": cs_updated,
        "yaml_files_cleaned": yaml_updated,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[migrate_hdrp_to_urp] cs={cs_updated} yaml={yaml_updated} -> {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
