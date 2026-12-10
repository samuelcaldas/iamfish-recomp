#!/usr/bin/env python3
"""Audit Unity project for remaining HDRP dependencies (Gate URP/EGL).

Purpose:
    Scans generated/unity_project/ for C# HDRP references, HDRP scene/prefab
    components, HDRP shader materials, and Packages/manifest.json pipeline state.
Inputs/Args:
    --project-dir PATH   Unity project root (default: generated/unity_project)
    --report PATH        Output JSON report (default: generated/urp-audit-report.json)
    --strict             Exit non-zero if any HDRP blockers remain
Env Vars:
    IAMFISH_UNITY_PROJECT_DIR  Override default project directory
Output Location:
    generated/urp-audit-report.json
Example Invocation:
    python3 scripts/audit_urp_migration.py --report generated/urp-audit-report.json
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
DEFAULT_REPORT = ROOT / "generated" / "urp-audit-report.json"

CS_HDRP_RE = re.compile(
    r"\b(UnityEngine\.Rendering\.HighDefinition|HDAdditionalCameraData|HDAdditionalLightData|HDRenderPipelineAsset|HDRenderPipeline)\b"
)
MAT_HDRP_RE = re.compile(r"(HDRP/|HighDefinition)", re.IGNORECASE)
MAT_SHADER_GUID_RE = re.compile(r"m_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})")
YAML_HDRP_RE = re.compile(r"(HDAdditionalCameraData|HDAdditionalLightData|HDRISky|VisualEnvironment|HDShadowSettings)")
BUILTIN_SHADER_GUIDS = {
    "0000000000000000f000000000000000",  # Unity built-in default
}


def scan_cs_files(assets_dir: Path) -> list[dict]:
    hits = []
    for path in sorted(assets_dir.rglob("*.cs")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        matches = sorted(set(CS_HDRP_RE.findall(text)))
        if matches:
            hits.append({"file": str(path.relative_to(assets_dir)), "symbols": matches})
    return hits


def scan_yaml_files(assets_dir: Path) -> list[dict]:
    hits = []
    for ext in ("*.unity", "*.prefab", "*.asset"):
        for path in sorted(assets_dir.rglob(ext)):
            text = path.read_text(encoding="utf-8", errors="ignore")
            matches = sorted(set(YAML_HDRP_RE.findall(text)))
            if matches:
                hits.append({"file": str(path.relative_to(assets_dir)), "components": matches})
    return hits


def collect_valid_shader_guids(project_dir: Path) -> set[str]:
    guids = set(BUILTIN_SHADER_GUIDS)
    search_roots = [project_dir / "Assets"]
    pkg_cache = project_dir / "Library" / "PackageCache"
    if pkg_cache.is_dir():
        for pkg in pkg_cache.iterdir():
            if pkg.is_dir() and "high-definition" not in pkg.name.lower():
                search_roots.append(pkg)
    guid_re = re.compile(r"^guid:\s*([0-9a-fA-F]{32})", re.MULTILINE)
    for root in search_roots:
        for meta in root.rglob("*.meta"):
            name = meta.name[:-5].lower()
            if name.endswith((".shader", ".shadergraph", ".shadersubgraph")):
                m = guid_re.search(meta.read_text(encoding="utf-8", errors="ignore"))
                if m:
                    guids.add(m.group(1).lower())
    return guids


def scan_materials(assets_dir: Path, valid_shader_guids: set[str]) -> list[str]:
    hits = []
    for path in sorted(assets_dir.rglob("*.mat")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        if MAT_HDRP_RE.search(text):
            hits.append(str(path.relative_to(assets_dir)))
            continue
        m = MAT_SHADER_GUID_RE.search(text)
        if m and m.group(1).lower() not in valid_shader_guids:
            hits.append(str(path.relative_to(assets_dir)))
            continue
        if (
            ("- _BaseColorMap:" in text and "- _BaseMap:" not in text)
            or ("- _NormalMap:" in text and "- _BumpMap:" not in text)
            or ("- _SurfaceType:" in text and "- _Surface:" not in text)
            or ("- _AlphaCutoffEnable:" in text and "- _AlphaClip:" not in text)
        ):
            hits.append(str(path.relative_to(assets_dir)))
    return hits


def check_manifest(project_dir: Path) -> dict:
    manifest_path = project_dir / "Packages" / "manifest.json"
    if not manifest_path.is_file():
        return {"has_hdrp": False, "has_urp": False, "error": "manifest.json missing"}
    deps = json.loads(manifest_path.read_text(encoding="utf-8")).get("dependencies", {})
    return {
        "has_hdrp": "com.unity.render-pipelines.high-definition" in deps,
        "has_urp": "com.unity.render-pipelines.universal" in deps,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Unity project for HDRP -> URP/EGL readiness.")
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR", DEFAULT_PROJECT_DIR)),
    )
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--strict", action="store_true", help="Exit 1 if HDRP blockers remain")
    args = parser.parse_args()

    assets_dir = args.project_dir / "Assets"
    if not assets_dir.is_dir():
        print(f"Assets directory not found: {assets_dir}", file=sys.stderr)
        return 1

    cs_hits = scan_cs_files(assets_dir)
    yaml_hits = scan_yaml_files(assets_dir)
    valid_shader_guids = collect_valid_shader_guids(args.project_dir)
    mat_hits = scan_materials(assets_dir, valid_shader_guids)
    manifest = check_manifest(args.project_dir)

    total_blockers = len(cs_hits) + len(yaml_hits) + len(mat_hits) + (1 if manifest.get("has_hdrp") else 0)
    report = {
        "project_dir": str(args.project_dir),
        "manifest": manifest,
        "cs_hdrp_files_count": len(cs_hits),
        "yaml_hdrp_files_count": len(yaml_hits),
        "mat_hdrp_files_count": len(mat_hits),
        "total_blockers": total_blockers,
        "gate_urp_egl_passed": total_blockers == 0 and manifest.get("has_urp", False),
        "cs_hdrp_files": cs_hits[:50],
        "yaml_hdrp_files": yaml_hits[:50],
        "mat_hdrp_files": mat_hits[:50],
    }

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"[audit_urp_migration] cs={len(cs_hits)} yaml={len(yaml_hits)} mat={len(mat_hits)} "
        f"has_hdrp={manifest.get('has_hdrp')} has_urp={manifest.get('has_urp')} -> {args.report}"
    )
    if args.strict and not report["gate_urp_egl_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
