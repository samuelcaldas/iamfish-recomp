#!/usr/bin/env python3
"""Prepare extracted I Am Fish Unity 2020.3.9f1 project for clean C# 8.0 compilation.

Purpose:
    Idempotently remediates C# 8.0 / Unity `2020.3.9f1` compilation blockers in
    the AssetRipper-extracted project (`generated/unity_project/`):
      1. Merges official Unity `2020.3.9f1` UPM packages into `Packages/manifest.json`,
         remaps all referenced scene/prefab/asset `m_Script` GUIDs from AssetRipper
         package scripts to official UPM `.cs.meta` GUIDs (with zero broken bindings),
         and removes duplicate UPM / unused optional script folders from `Assets/Scripts/`.
      2. Configures `.asmdef` files (`allowUnsafeCode: true`, `Rewired_Windows`
         restricted to `WindowsStandalone64`/`WindowsStandalone32`, `IAF.Plugins`
         decoupled from `Rewired_Windows`), `ProjectSettings`, and any `Assets/Plugins`
         native `.dll.meta` platform restrictions.
      3. Fixes residual ILSpy / obfuscation C# 8.0 compilation defects across
         `Assembly-CSharp`, `Bossa`, `IAF.Wwise`, and `Rewired_Core` without breaking
         any retained `.cs.meta` GUIDs.
      4. Applies clean, portability-preserving platform shims and `#if` guards for
         Steamworks (`LocalPlatform`), Telemetry (`TELEMETRY_ENABLED`), Win32
         `PCGraphicsSettings` (`FallbackGraphicsSettings`), `Rewired` Windows init,
         `UnityEditor` reflection, `RuntimeProcessRunner`, and Wwise paths.

Inputs / CLI Arguments:
    --project-dir PATH      Extracted Unity project root
                            (default: `IAMFISH_UNITY_PROJECT_DIR` or `generated/unity_project`).
    --docker-context NAME   Docker context hosting `iamfish-unity:2020.3.9f1`
                            (default: `IAMFISH_DOCKER_CONTEXT` or `docker-dev`).
    --unity-image NAME      Unity container image used to read official UPM GUIDs
                            (default: `iamfish-unity:2020.3.9f1`).
    --report-path PATH      JSON report output path (default: `generated/prepare-report.json`).
    --log-path PATH         Log file output path (default: `generated/logs/prepare_unity_project.log`).
    -h, --help              Show CLI help and exit.

Environment Variables:
    IAMFISH_UNITY_PROJECT_DIR   Default for `--project-dir` (must not resolve inside
                                tracked repository paths outside `generated/`).
    IAMFISH_DOCKER_CONTEXT      Default for `--docker-context` (fallback: `docker-dev`).

Outputs:
    - Updated `generated/unity_project/{Assets,Packages,ProjectSettings}/`
    - `generated/upm-guid-map.json` (gitignored UPM GUID remapping table)
    - `generated/prepare-report.json` (gitignored disposition & remediation report)
    - `generated/logs/prepare_unity_project.log` (gitignored execution log)

Example Invocation:
    python3 scripts/prepare_unity_project.py
    python3 scripts/prepare_unity_project.py --project-dir generated/unity_project
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
DEFAULT_REPORT_PATH = ROOT / "generated" / "prepare-report.json"
DEFAULT_LOG_PATH = ROOT / "generated" / "logs" / "prepare_unity_project.log"
GUID_MAP_CACHE_PATH = ROOT / "generated" / "upm-guid-map.json"

GUID_LINE_RE = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)
M_SCRIPT_RE = re.compile(
    r"(m_Script:\s*\{fileID:\s*-?\d+,\s*guid:\s*)([0-9a-fA-F]{32})(,\s*type:\s*\d+\})"
)

TIER1_ASSEMBLIES: tuple[str, ...] = (
    "Assembly-CSharp",
    "Bossa",
    "IAF.Plugins",
    "IAF.Scripts.Utils",
    "IAF.Scripts.Utils.SDFr",
    "IAF.ThirdParty",
    "IAF.Wwise",
)

RETAINED_MIDDLEWARE_ASSEMBLIES: tuple[str, ...] = (
    "AwesomeTechnologies.TouchReactSystemPro.Runtime",
    "AwesomeTechnologies.VegetationStudioPro.Runtime",
    "Rewired_Core",
    "VacuumShaders.TerrainToMesh",
    "ZFTrack",
    "clipper_library",
)

TELEMETRY_ASSEMBLIES: tuple[str, ...] = (
    "telemetry",
    "telemetry-analytics",
)

WINDOWS_ONLY_ASSEMBLIES: tuple[str, ...] = ("Rewired_Windows",)

# Assemblies replaced by official Unity 2020.3.9f1 UPM packages in Packages/manifest.json
UPM_ASSEMBLY_TO_PACKAGE: dict[str, tuple[str, str]] = {
    "Cinemachine": ("com.unity.cinemachine", "2.6.4"),
    "Newtonsoft.Json": ("com.unity.nuget.newtonsoft-json", "2.0.0"),
    "Unity.Burst": ("com.unity.burst", "1.4.7"),
    "Unity.Burst.Unsafe": ("com.unity.burst", "1.4.7"),
    "Unity.Collections": ("com.unity.collections", "0.15.0-preview.21"),
    "Unity.Collections.LowLevel.ILSupport": ("com.unity.collections", "0.15.0-preview.21"),
    "Unity.InputSystem": ("com.unity.inputsystem", "1.0.2"),
    "Unity.Jobs": ("com.unity.jobs", "0.8.0-preview.23"),
    "Unity.Mathematics": ("com.unity.mathematics", "1.2.1"),
    "Unity.MemoryProfiler": ("com.unity.memoryprofiler", "0.2.9-preview.3"),
    "Unity.Polybrush": ("com.unity.polybrush", "1.0.2"),
    "Unity.Postprocessing.Runtime": ("com.unity.postprocessing", "3.1.0"),
    "Unity.ProBuilder": ("com.unity.probuilder", "4.5.0"),
    "Unity.ProBuilder.Csg": ("com.unity.probuilder", "4.5.0"),
    "Unity.ProBuilder.KdTree": ("com.unity.probuilder", "4.5.0"),
    "Unity.ProBuilder.Poly2Tri": ("com.unity.probuilder", "4.5.0"),
    "Unity.ProBuilder.Stl": ("com.unity.probuilder", "4.5.0"),
    "Unity.RenderPipelines.Core.Runtime": ("com.unity.render-pipelines.high-definition", "10.5.0"),
    "Unity.RenderPipelines.Core.ShaderLibrary": ("com.unity.render-pipelines.high-definition", "10.5.0"),
    "Unity.RenderPipelines.HighDefinition.Config.Runtime": ("com.unity.render-pipelines.high-definition", "10.5.0"),
    "Unity.RenderPipelines.HighDefinition.Runtime": ("com.unity.render-pipelines.high-definition", "10.5.0"),
    "Unity.RenderPipelines.ShaderGraph.ShaderGraphLibrary": ("com.unity.render-pipelines.high-definition", "10.5.0"),
    "Unity.Subsystem.Registration": ("com.unity.subsystemregistration", "1.1.0"),
    "Unity.TerrainTools": ("com.unity.terrain-tools", "3.0.2-preview.3"),
    "Unity.TextMeshPro": ("com.unity.textmeshpro", "3.0.6"),
    "Unity.Timeline": ("com.unity.timeline", "1.4.8"),
    "Unity.VisualEffectGraph.Runtime": ("com.unity.visualeffectgraph", "10.5.0"),
    "Unity.XR.Management": ("com.unity.xr.management", "4.0.5"),
    "UnityEngine.SpatialTracking": ("com.unity.xr.legacyinputhelpers", "2.1.7"),
    "UnityEngine.UI": ("com.unity.ugui", "1.0.0"),
    "UnityEngine.XR.LegacyInputHelpers": ("com.unity.xr.legacyinputhelpers", "2.1.7"),
}

# Unused optional/Windows-only assemblies with zero scene/prefab or retained script references
UNUSED_OPTIONAL_ASSEMBLIES: tuple[str, ...] = (
    "Autodesk.Fbx",
    "FbxBuildTestAssets",
    "System.Runtime.CompilerServices.Unsafe",
    "Unity.Formats.Alembic.Runtime",
    "Unity.Formats.Fbx.Runtime",
)

UPM_MANIFEST_DEPENDENCIES: dict[str, str] = {
    "com.unity.burst": "1.4.7",
    "com.unity.cinemachine": "2.6.4",
    "com.unity.collections": "0.15.0-preview.21",
    "com.unity.inputsystem": "1.0.2",
    "com.unity.jobs": "0.8.0-preview.23",
    "com.unity.mathematics": "1.2.1",
    "com.unity.memoryprofiler": "0.2.9-preview.3",
    "com.unity.nuget.newtonsoft-json": "2.0.0",
    "com.unity.polybrush": "1.0.2",
    "com.unity.postprocessing": "3.1.0",
    "com.unity.probuilder": "4.5.0",
    "com.unity.render-pipelines.high-definition": "10.5.0",
    "com.unity.subsystemregistration": "1.1.0",
    "com.unity.terrain-tools": "3.0.2-preview.3",
    "com.unity.textmeshpro": "3.0.6",
    "com.unity.timeline": "1.4.8",
    "com.unity.ugui": "1.0.0",
    "com.unity.visualeffectgraph": "10.5.0",
    "com.unity.xr.legacyinputhelpers": "2.1.7",
    "com.unity.xr.management": "4.0.5",
}

CONTAINER_UPM_TGZ_SOURCES: dict[str, str] = {
    "Cinemachine": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.cinemachine-2.6.4.tgz",
    "Unity.Polybrush": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.polybrush-1.0.2.tgz",
    "Unity.ProBuilder": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.probuilder-4.5.0.tgz",
    "Unity.RenderPipelines.Core.Runtime": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.render-pipelines.core-10.5.0.tgz",
    "Unity.RenderPipelines.HighDefinition.Runtime": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.render-pipelines.high-definition-10.5.0.tgz",
    "Unity.TextMeshPro": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.textmeshpro-3.0.6.tgz",
    "Unity.Timeline": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.timeline-1.4.8.tgz",
}

SKIP_ASSET_SUBDIRS: frozenset[str] = frozenset(
    {
        "AudioClip",
        "Avatar",
        "ComputeShader",
        "Cubemap",
        "Font",
        "LightProbes",
        "Mesh",
        "PhysicMaterial",
        "RenderTexture",
        "Scripts",
        "Shader",
        "ShaderVariantCollection",
        "SpeedTreeWindAsset",
        "Sprite",
        "StreamingAssets",
        "TerrainData",
        "Texture2D",
        "Texture3D",
    }
)
YAML_SCAN_EXTS: frozenset[str] = frozenset(
    {
        ".unity",
        ".prefab",
        ".asset",
        ".controller",
        ".overrideController",
        ".playable",
        ".anim",
        ".lighting",
        ".terrainlayer",
        ".mat",
    }
)


class LogBuffer:
    """Tee structured timestamped messages to stdout and log file."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.lines: list[str] = []

    def info(self, msg: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}"
        self.lines.append(line)
        print(line, flush=True)

    def flush(self) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options with environment variable fallbacks."""
    parser = argparse.ArgumentParser(
        description="Remediate extracted Unity 2020.3.9f1 project for clean C# 8.0 compilation."
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path(os.environ.get("IAMFISH_UNITY_PROJECT_DIR") or DEFAULT_PROJECT_DIR),
        help="Path to extracted Unity project root (default: generated/unity_project).",
    )
    parser.add_argument(
        "--docker-context",
        default=os.environ.get("IAMFISH_DOCKER_CONTEXT") or "docker-dev",
        help="Docker context hosting iamfish-unity:2020.3.9f1 (default: docker-dev).",
    )
    parser.add_argument(
        "--unity-image",
        default="iamfish-unity:2020.3.9f1",
        help="Unity Docker image tag (default: iamfish-unity:2020.3.9f1).",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="JSON report output path (default: generated/prepare-report.json).",
    )
    parser.add_argument(
        "--log-path",
        type=Path,
        default=DEFAULT_LOG_PATH,
        help="Log output path (default: generated/logs/prepare_unity_project.log).",
    )
    return parser.parse_args(argv)


def is_within(path: Path, parent: Path) -> bool:
    """Return True if `path` resolves inside `parent` (inclusive)."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def resolve_project_root(project_arg: Path) -> Path:
    """Validate project path safety and return resolved project root directory."""
    resolved = project_arg.resolve()
    repo_root = ROOT.resolve()
    generated_root = (ROOT / "generated").resolve()
    if is_within(resolved, repo_root) and not is_within(resolved, generated_root):
        raise ValueError(f"Unsafe project dir inside repo outside generated/: {resolved}")
    if not (resolved / "Assets" / "Scripts").is_dir() or not (resolved / "ProjectSettings").is_dir():
        raise FileNotFoundError(
            f"Invalid Unity project root (missing Assets/Scripts or ProjectSettings): {resolved}"
        )
    return resolved


def write_text_if_changed(path: Path, content: str) -> bool:
    """Write UTF-8 text only when content differs; return True if modified."""
    if path.is_file():
        existing = path.read_text(encoding="utf-8", errors="replace")
        if existing == content:
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def deterministic_guid(seed: str) -> str:
    """Generate a stable 32-hex Unity GUID from a deterministic string seed."""
    return hashlib.md5(f"iamfish:{seed}".encode("utf-8")).hexdigest()


def ensure_cs_with_meta(cs_path: Path, content: str) -> tuple[bool, str]:
    """Create/update a `.cs` script and ensure a deterministic `.cs.meta` exists."""
    guid = deterministic_guid(cs_path.name)
    meta_path = cs_path.with_suffix(".cs.meta")
    if meta_path.is_file():
        match = GUID_LINE_RE.search(meta_path.read_text(encoding="utf-8", errors="replace"))
        if match:
            guid = match.group(1).lower()
    else:
        meta_text = (
            "fileFormatVersion: 2\n"
            f"guid: {guid}\n"
            "MonoImporter:\n"
            "  externalObjects: {}\n"
            "  serializedVersion: 2\n"
            "  defaultReferences: []\n"
            "  executionOrder: 0\n"
            "  icon: {instanceID: 0}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
        meta_path.write_text(meta_text, encoding="utf-8")
    changed = write_text_if_changed(cs_path, content)
    return changed, guid


def query_official_upm_script_guids(docker_context: str, unity_image: str) -> dict[str, dict[str, list[list[str]]]]:
    """Extract official `.cs.meta` GUIDs from Unity container UPM `.tgz` and BuiltInPackages."""
    py_snippet = r"""
import json, re, tarfile
from pathlib import Path

guid_re = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)
pkg_sources = {
    "Cinemachine": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.cinemachine-2.6.4.tgz",
    "Unity.Polybrush": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.polybrush-1.0.2.tgz",
    "Unity.ProBuilder": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.probuilder-4.5.0.tgz",
    "Unity.RenderPipelines.Core.Runtime": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.render-pipelines.core-10.5.0.tgz",
    "Unity.RenderPipelines.HighDefinition.Runtime": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.render-pipelines.high-definition-10.5.0.tgz",
    "Unity.TextMeshPro": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.textmeshpro-3.0.6.tgz",
    "Unity.Timeline": "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.timeline-1.4.8.tgz",
}
out = {}
for asm, tgz_path in pkg_sources.items():
    by_name = {}
    with tarfile.open(tgz_path) as tf:
        for member in tf.getmembers():
            if not member.name.endswith(".cs.meta"):
                continue
            if "/Samples~/" in member.name or "/Tests/" in member.name or "/Editor/" in member.name:
                continue
            txt = tf.extractfile(member).read().decode("utf-8", errors="replace")
            gm = guid_re.search(txt)
            if gm:
                fname = Path(member.name[:-5]).name
                by_name.setdefault(fname, []).append([member.name[:-5], gm.group(1).lower()])
    out[asm] = by_name

ugui_root = Path("/opt/unity/Editor/Data/Resources/PackageManager/BuiltInPackages/com.unity.ugui")
ugui_map = {}
for meta in ugui_root.rglob("*.cs.meta"):
    rel = meta.relative_to(ugui_root).as_posix()
    if rel.startswith(("Tests/", "Editor/")) or "/Tests/" in rel or "/Editor/" in rel:
        continue
    gm = guid_re.search(meta.read_text(encoding="utf-8", errors="replace"))
    if gm:
        fname = meta.with_suffix("").name
        ugui_map.setdefault(fname, []).append([rel[:-5], gm.group(1).lower()])
out["UnityEngine.UI"] = ugui_map
print(json.dumps(out))
"""
    proc = subprocess.run(
        [
            "docker",
            "--context",
            docker_context,
            "run",
            "--rm",
            unity_image,
            "python3",
            "-c",
            py_snippet,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Failed to query official UPM GUIDs from {unity_image}: {proc.stderr.strip()}"
        )
    return json.loads(proc.stdout)


def iter_yaml_asset_files(assets_dir: Path) -> list[Path]:
    """Return all YAML asset files in `Assets/` (skipping binary/script directories)."""
    files: list[Path] = []
    for root_dir, dirnames, filenames in os.walk(assets_dir):
        rel_dir = Path(root_dir).relative_to(assets_dir)
        if rel_dir == Path("."):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_ASSET_SUBDIRS)
        else:
            dirnames.sort()
        for fname in sorted(filenames):
            suffix = Path(fname).suffix.lower()
            if suffix in YAML_SCAN_EXTS:
                files.append(Path(root_dir) / fname)
    return files


def scan_referenced_script_guids(assets_dir: Path) -> dict[str, int]:
    """Scan YAML assets for all referenced `m_Script` GUIDs and return occurrence counts."""
    counts: Counter[str] = Counter()
    for yaml_path in iter_yaml_asset_files(assets_dir):
        try:
            text = yaml_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "m_Script:" not in text:
            continue
        for match in M_SCRIPT_RE.finditer(text):
            counts[match.group(2).lower()] += 1
    return dict(counts)


def build_upm_guid_remap(
    scripts_dir: Path,
    referenced_counts: dict[str, int],
    docker_context: str,
    unity_image: str,
    log: LogBuffer,
) -> dict[str, dict[str, Any]]:
    """Build deterministic old_guid -> official_upm_guid map for all referenced UPM scripts."""
    present_upm_dirs = [
        asm for asm in UPM_ASSEMBLY_TO_PACKAGE if (scripts_dir / asm).is_dir()
    ]
    if not present_upm_dirs:
        if GUID_MAP_CACHE_PATH.is_file():
            cached = json.loads(GUID_MAP_CACHE_PATH.read_text(encoding="utf-8"))
            log.info(
                f"UPM script directories already removed; loaded {len(cached)} cached GUID mappings."
            )
            return cached
        log.info("UPM script directories already removed and no cached GUID map found.")
        return {}

    old_guid_to_rel: dict[str, str] = {}
    for asm in present_upm_dirs:
        asm_dir = scripts_dir / asm
        for meta in asm_dir.rglob("*.cs.meta"):
            gm = GUID_LINE_RE.search(meta.read_text(encoding="utf-8", errors="replace"))
            if gm:
                old_guid_to_rel[gm.group(1).lower()] = (
                    meta.with_suffix("").relative_to(scripts_dir).as_posix()
                )

    referenced_upm: list[tuple[str, str, str, int]] = []
    for old_guid, rel_path in sorted(old_guid_to_rel.items()):
        if old_guid in referenced_counts:
            asm = rel_path.split("/")[0]
            referenced_upm.append((asm, rel_path, old_guid, referenced_counts[old_guid]))

    if not referenced_upm:
        return {}

    log.info(
        f"Querying official Unity 2020.3.9f1 UPM GUIDs from {unity_image} "
        f"for {len(referenced_upm)} referenced package scripts..."
    )
    official_by_asm = query_official_upm_script_guids(docker_context, unity_image)

    remap: dict[str, dict[str, Any]] = {}
    unmatched: list[tuple[str, str, str]] = []
    for asm, rel_path, old_guid, occ in referenced_upm:
        fname = Path(rel_path).name
        candidates = official_by_asm.get(asm, {}).get(fname, [])
        if len(candidates) == 1:
            upm_path, new_guid = candidates[0]
            remap[old_guid] = {
                "assembly": asm,
                "decompiled_path": rel_path,
                "upm_path": upm_path,
                "new_guid": new_guid,
                "occurrences": occ,
            }
        else:
            unmatched.append((asm, rel_path, old_guid))

    if unmatched:
        raise RuntimeError(
            f"Unable to unambiguously map {len(unmatched)} UPM script GUIDs: {unmatched[:10]}"
        )

    GUID_MAP_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    GUID_MAP_CACHE_PATH.write_text(json.dumps(remap, indent=2) + "\n", encoding="utf-8")
    log.info(f"Verified 1:1 UPM GUID mapping for {len(remap)}/{len(referenced_upm)} scripts.")
    return remap


def remap_yaml_script_guids(
    assets_dir: Path,
    remap: dict[str, dict[str, Any]],
    log: LogBuffer,
) -> dict[str, int]:
    """Rewrite AssetRipper UPM `m_Script` GUIDs to official UPM GUIDs in all YAML assets."""
    if not remap:
        return {"files_modified": 0, "references_rewritten": 0}

    old_to_new = {k: v["new_guid"] for k, v in remap.items() if k != v["new_guid"]}
    if not old_to_new:
        return {"files_modified": 0, "references_rewritten": 0}

    files_modified = 0
    refs_rewritten = 0
    for yaml_path in iter_yaml_asset_files(assets_dir):
        try:
            text = yaml_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "m_Script:" not in text:
            continue

        local_rewrites = 0

        def _replace(match: re.Match[str]) -> str:
            nonlocal local_rewrites
            g = match.group(2).lower()
            new_g = old_to_new.get(g)
            if new_g:
                local_rewrites += 1
                return f"{match.group(1)}{new_g}{match.group(3)}"
            return match.group(0)

        new_text = M_SCRIPT_RE.sub(_replace, text)
        if local_rewrites > 0 and new_text != text:
            yaml_path.write_text(new_text, encoding="utf-8")
            files_modified += 1
            refs_rewritten += local_rewrites

    log.info(
        f"UPM GUID remap complete: {files_modified} YAML files updated, "
        f"{refs_rewritten} m_Script references rewritten."
    )
    return {
        "files_modified": files_modified,
        "references_rewritten": refs_rewritten,
    }


def update_packages_manifest(packages_dir: Path, log: LogBuffer) -> bool:
    """Merge official Unity 2020.3.9f1 UPM dependencies into `Packages/manifest.json`."""
    manifest_path = packages_dir / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    deps: dict[str, str] = dict(data.get("dependencies", {}))
    for pkg, ver in UPM_MANIFEST_DEPENDENCIES.items():
        deps[pkg] = ver
    merged = {"dependencies": {k: deps[k] for k in sorted(deps)}}
    changed = write_text_if_changed(manifest_path, json.dumps(merged, indent=2) + "\n")
    log.info(
        f"Packages/manifest.json {'updated' if changed else 'unchanged'} "
        f"({len(merged['dependencies'])} total dependencies)."
    )
    return changed


def remove_replaced_script_directories(
    scripts_dir: Path,
    log: LogBuffer,
) -> dict[str, str]:
    """Remove UPM-replaced and unused optional script directories from `Assets/Scripts/`."""
    dispositions: dict[str, str] = {}
    for asm, pkg in sorted(UPM_ASSEMBLY_TO_PACKAGE.items()):
        asm_dir = scripts_dir / asm
        asm_meta = scripts_dir / f"{asm}.meta"
        if asm_dir.is_dir():
            shutil.rmtree(asm_dir)
            if asm_meta.is_file():
                asm_meta.unlink()
            dispositions[asm] = f"replaced_by_upm:{pkg[0]}@{pkg[1]}"
        else:
            dispositions[asm] = f"already_replaced_by_upm:{pkg[0]}@{pkg[1]}"

    for asm in UNUSED_OPTIONAL_ASSEMBLIES:
        asm_dir = scripts_dir / asm
        asm_meta = scripts_dir / f"{asm}.meta"
        if asm_dir.is_dir():
            shutil.rmtree(asm_dir)
            if asm_meta.is_file():
                asm_meta.unlink()
            dispositions[asm] = "removed_unused_optional_package"
        else:
            dispositions[asm] = "already_removed_unused_optional_package"

    log.info(
        f"Processed {len(UPM_ASSEMBLY_TO_PACKAGE)} UPM-replaced and "
        f"{len(UNUSED_OPTIONAL_ASSEMBLIES)} unused optional script assemblies."
    )
    return dispositions


def configure_asmdefs_and_plugins(project_root: Path, log: LogBuffer) -> dict[str, Any]:
    """Configure `.asmdef` unsafe/platform gates, `ProjectSettings`, and `Plugins/*.dll.meta`."""
    scripts_dir = project_root / "Assets" / "Scripts"
    modified_asmdefs: list[str] = []

    for asmdef_path in sorted(scripts_dir.rglob("*.asmdef")):
        data = json.loads(asmdef_path.read_text(encoding="utf-8"))
        name = data.get("name", asmdef_path.stem)
        data["allowUnsafeCode"] = True

        if name == "Rewired_Windows":
            data["includePlatforms"] = ["WindowsStandalone64", "WindowsStandalone32"]
            data.pop("excludePlatforms", None)
        elif name == "IAF.Plugins":
            refs = [r for r in data.get("references", []) if r != "Rewired_Windows"]
            data["references"] = refs

        rendered = json.dumps(data, indent=2) + "\n"
        if write_text_if_changed(asmdef_path, rendered):
            modified_asmdefs.append(str(asmdef_path.relative_to(project_root)))

    # Strip any stray Properties/AssemblyInfo.cs or .csproj inside Assets/Scripts
    removed_artifacts: list[str] = []
    for pattern in ("AssemblyInfo.cs", "*.csproj"):
        for stray in sorted(scripts_dir.rglob(pattern)):
            if pattern == "AssemblyInfo.cs" and stray.parent.name != "Properties":
                continue
            stray.unlink()
            meta = stray.with_name(stray.name + ".meta")
            if meta.is_file():
                meta.unlink()
            removed_artifacts.append(str(stray.relative_to(project_root)))

    # Restrict any native .dll under Assets/Plugins/ to Windows64-only
    plugin_metas_updated: list[str] = []
    plugins_dir = project_root / "Assets" / "Plugins"
    if plugins_dir.is_dir():
        for dll in sorted(plugins_dir.rglob("*.dll")):
            meta = dll.with_name(dll.name + ".meta")
            if not meta.is_file():
                continue
            txt = meta.read_text(encoding="utf-8", errors="replace")
            if "Any: 1" in txt or "Linux64" in txt or "Android" in txt:
                new_txt = re.sub(r"(Any:\s*)1", r"\g<1>0", txt)
                new_txt = re.sub(r"(enabled:\s*)1", r"\g<1>0", new_txt)
                if write_text_if_changed(meta, new_txt):
                    plugin_metas_updated.append(str(meta.relative_to(project_root)))

    log.info(
        f"Configured .asmdefs ({len(modified_asmdefs)} updated), "
        f"stripped {len(removed_artifacts)} stray artifacts, "
        f"updated {len(plugin_metas_updated)} plugin metas."
    )
    return {
        "modified_asmdefs": modified_asmdefs,
        "removed_stray_artifacts": removed_artifacts,
        "updated_plugin_metas": plugin_metas_updated,
    }


def fix_text_replacements(path: Path, replacements: list[tuple[str, str]]) -> bool:
    """Apply exact, self-healing, idempotent string replacements to a `.cs` file."""
    text = path.read_text(encoding="utf-8", errors="replace")
    updated = text
    for old, new in replacements:
        if old and old in new and old != new:
            prefix, suffix = new.split(old, 1)
            nested = f"{prefix}{new}{suffix}"
            while nested in updated:
                updated = updated.replace(nested, new)
            if new in updated:
                continue
        elif old not in updated:
            continue
        updated = updated.replace(old, new)
    return write_text_if_changed(path, updated)


def fix_rewired_core(scripts_dir: Path, log: LogBuffer) -> list[str]:
    """Fix the 8 obfuscated explicit-interface files in `Rewired_Core` for C# 8.0."""
    rw_dir = scripts_dir / "Rewired_Core"
    modified: list[str] = []

    # 1. AList.cs
    alist = rw_dir / "Rewired" / "Utils" / "Classes" / "Data" / "AList.cs"
    if fix_text_replacements(
        alist,
        [
            (
                "\t\t\tpublic T XCREeJTSNNbZPXKLRxobJzmULln => get_Current();\n",
                "\t\t\tpublic T XCREeJTSNNbZPXKLRxobJzmULln => get_Current();\n\n"
                "\t\t\tT IEnumerator<T>.Current => get_Current();\n",
            )
        ],
    ):
        modified.append("Rewired_Core/Rewired/Utils/Classes/Data/AList.cs")

    # 2. RingBuffer.cs
    ringbuf = rw_dir / "Rewired" / "Utils" / "Classes" / "Data" / "RingBuffer.cs"
    if fix_text_replacements(
        ringbuf,
        [
            (
                "\t\t\tpublic T XCREeJTSNNbZPXKLRxobJzmULln => get_Current();\n",
                "\t\t\tpublic T XCREeJTSNNbZPXKLRxobJzmULln => get_Current();\n\n"
                "\t\t\tT IEnumerator<T>.Current => get_Current();\n",
            )
        ],
    ):
        modified.append("Rewired_Core/Rewired/Utils/Classes/Data/RingBuffer.cs")

    # 3. DualThreadLowLevelInputEventQueue.cs
    dtq = rw_dir / "Rewired" / "Utils" / "Classes" / "Utility" / "DualThreadLowLevelInputEventQueue.cs"
    if fix_text_replacements(
        dtq,
        [
            (
                "\t\t\tpublic LowLevelInputEvent tKslITQfBRrMaZBJUOAEsYtsBwG\n"
                "\t\t\t{\n"
                "\t\t\t\tget\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\treturn get_Event();\n"
                "\t\t\t\t}\n"
                "\t\t\t\tset\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tset_Event(value);\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n",
                "\t\t\tpublic LowLevelInputEvent tKslITQfBRrMaZBJUOAEsYtsBwG\n"
                "\t\t\t{\n"
                "\t\t\t\tget\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\treturn get_Event();\n"
                "\t\t\t\t}\n"
                "\t\t\t\tset\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tset_Event(value);\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n\n"
                "\t\t\tLowLevelInputEvent INewEventWrapper.Event\n"
                "\t\t\t{\n"
                "\t\t\t\tget => get_Event();\n"
                "\t\t\t\tset => set_Event(value);\n"
                "\t\t\t}\n",
            )
        ],
    ):
        modified.append("Rewired_Core/Rewired/Utils/Classes/Utility/DualThreadLowLevelInputEventQueue.cs")

    # 4. wNhFFuggEpkBgJLxjvBfDqWwGBI.cs (IControllerElementTarget)
    wnh = rw_dir / "wNhFFuggEpkBgJLxjvBfDqWwGBI.cs"
    if fix_text_replacements(
        wnh,
        [
            (
                "\tpublic ControllerElementIdentifier vBNCHUtcxapiCDnXvxLczhLQTiz => get_elementIdentifier();\n",
                "\tpublic ControllerElementIdentifier vBNCHUtcxapiCDnXvxLczhLQTiz => get_elementIdentifier();\n\n"
                "\tint IControllerElementTarget.elementIdentifierId => get_elementIdentifierId();\n\n"
                "\tAxisRange IControllerElementTarget.axisRange => get_axisRange();\n\n"
                "\tbool IControllerElementTarget.hasTarget => get_hasTarget();\n\n"
                "\tControllerElementType IControllerElementTarget.elementType => get_elementType();\n\n"
                "\tstring IControllerElementTarget.descriptiveName => get_descriptiveName();\n\n"
                "\tController IControllerElementTarget.controller => get_controller();\n\n"
                "\tController.Element IControllerElementTarget.element => get_element();\n",
            )
        ],
    ):
        modified.append("Rewired_Core/wNhFFuggEpkBgJLxjvBfDqWwGBI.cs")

    # 5. PS4InputSource.cs
    ps4 = rw_dir / "Rewired" / "Platforms" / "PS4" / "PS4InputSource.cs"
    if fix_text_replacements(
        ps4,
        [
            (
                "\t\t\tpublic int get_vibrationMotorCount()\n",
                "\t\t\tint IPS4ControllerExtensionSourceVibrator.vibrationMotorCount => get_vibrationMotorCount();\n\n"
                "\t\t\tpublic int get_vibrationMotorCount()\n",
            ),
            (
                "\t\t\tpublic int oImKqGPUctaqxSBQDXeCnmNjsup => get_maxTouches();\n",
                "\t\t\tpublic int oImKqGPUctaqxSBQDXeCnmNjsup => get_maxTouches();\n\n"
                "\t\t\tint IPS4ControllerExtensionSourceTouchPad.maxTouches => get_maxTouches();\n",
            ),
        ],
    ):
        modified.append("Rewired_Core/Rewired/Platforms/PS4/PS4InputSource.cs")

    # 6. tCiBUWoDxGEcxzcNlXkCeHlLNjy.cs
    tci = rw_dir / "tCiBUWoDxGEcxzcNlXkCeHlLNjy.cs"
    if fix_text_replacements(
        tci,
        [
            (
                "\tIList<ControllerMap> Maps => Rewired_002EIControllerMapSet_002Eget_Maps();\n\n"
                "\tpublic IList<T> qOUgxrNMBVhVHzFuJEfugBastGm => get_Maps();\n\n"
                "\tpublic int jauyRMGibtaQVpqDsIMYClKQIQhj => get_Count();\n\n"
                "\t// C# has no syntax for parameterized property 'hoebHCFjghlAXCcEcnaUScmKqMyL'.\n"
                "\tpublic T get_hoebHCFjghlAXCcEcnaUScmKqMyL(int index)\n",
                "\tIList<ControllerMap> XYzZNGrjNhNxyeHnPGAiFkfozDN.qOUgxrNMBVhVHzFuJEfugBastGm => Rewired_002EIControllerMapSet_002Eget_Maps();\n\n"
                "\tIList<ControllerMap> XYzZNGrjNhNxyeHnPGAiFkfozDN.get_Maps()\n"
                "\t{\n"
                "\t\treturn Rewired_002EIControllerMapSet_002Eget_Maps();\n"
                "\t}\n\n"
                "\tControllerMap XYzZNGrjNhNxyeHnPGAiFkfozDN.get_hoebHCFjghlAXCcEcnaUScmKqMyL(int index)\n"
                "\t{\n"
                "\t\treturn Rewired_002EIControllerMapSet_002Eget_Item(index);\n"
                "\t}\n\n"
                "\tpublic IList<T> qOUgxrNMBVhVHzFuJEfugBastGm => get_Maps();\n\n"
                "\tpublic int jauyRMGibtaQVpqDsIMYClKQIQhj => get_Count();\n\n"
                "\t// C# has no syntax for parameterized property 'hoebHCFjghlAXCcEcnaUScmKqMyL'.\n"
                "\tpublic T get_hoebHCFjghlAXCcEcnaUScmKqMyL(int index)\n",
            )
        ],
    ):
        modified.append("Rewired_Core/tCiBUWoDxGEcxzcNlXkCeHlLNjy.cs")

    # 7. Player.cs
    player_cs = rw_dir / "Rewired" / "Player.cs"
    if fix_text_replacements(
        player_cs,
        [
            (
                "\t\t\t\t\tController controller => Rewired_002EPlayer_002EControllerHelper_002EIControllerSetEntry_002Eget_controller();\n\n"
                "\t\t\t\t\tXYzZNGrjNhNxyeHnPGAiFkfozDN mapSet => Rewired_002EPlayer_002EControllerHelper_002EIControllerSetEntry_002Eget_mapSet();\n\n"
                "\t\t\t\t\tdouble lastActiveTime => Rewired_002EPlayer_002EControllerHelper_002EIControllerSetEntry_002Eget_lastActiveTime();\n",
                "\t\t\t\t\tController EAcXkHGudAkQFXUfIkgddzFNifX.UoRERuiQqkYwcAGZfFnhVhvoWgRo => UoRERuiQqkYwcAGZfFnhVhvoWgRo;\n\n"
                "\t\t\t\t\tXYzZNGrjNhNxyeHnPGAiFkfozDN EAcXkHGudAkQFXUfIkgddzFNifX.EfDMnRNWUcRiXjCeWboLujXwds => EfDMnRNWUcRiXjCeWboLujXwds;\n\n"
                "\t\t\t\t\tdouble EAcXkHGudAkQFXUfIkgddzFNifX.prkXqhFwcsAFJwtutPCdiNhCzdS => prkXqhFwcsAFJwtutPCdiNhCzdS;\n\n"
                "\t\t\t\t\tController EAcXkHGudAkQFXUfIkgddzFNifX.get_controller() => UoRERuiQqkYwcAGZfFnhVhvoWgRo;\n\n"
                "\t\t\t\t\tXYzZNGrjNhNxyeHnPGAiFkfozDN EAcXkHGudAkQFXUfIkgddzFNifX.get_mapSet() => EfDMnRNWUcRiXjCeWboLujXwds;\n\n"
                "\t\t\t\t\tdouble EAcXkHGudAkQFXUfIkgddzFNifX.get_lastActiveTime() => prkXqhFwcsAFJwtutPCdiNhCzdS;\n",
            ),
            (
                "\t\t\t\t// C# has no syntax for parameterized property 'hoebHCFjghlAXCcEcnaUScmKqMyL'.\n"
                "\t\t\t\tpublic NalJNmMhiiVaQxlDuIiPZLAVgmi get_hoebHCFjghlAXCcEcnaUScmKqMyL(int index)\n",
                "\t\t\t\tEAcXkHGudAkQFXUfIkgddzFNifX PNISSHhrYwYcRxWuqpnhTMxgThK.get_hoebHCFjghlAXCcEcnaUScmKqMyL(int index)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\treturn Rewired_002EPlayer_002EControllerHelper_002EIControllerSet_002Eget_Item(index);\n"
                "\t\t\t\t}\n\n"
                "\t\t\t\t// C# has no syntax for parameterized property 'hoebHCFjghlAXCcEcnaUScmKqMyL'.\n"
                "\t\t\t\tpublic NalJNmMhiiVaQxlDuIiPZLAVgmi get_hoebHCFjghlAXCcEcnaUScmKqMyL(int index)\n",
            ),
        ],
    ):
        modified.append("Rewired_Core/Rewired/Player.cs")

    # 8. ControllerTemplate.cs: normalize any prior injected explicit interface getters then apply cleanly once
    ct_cs = rw_dir / "Rewired" / "ControllerTemplate.cs"
    ct_raw = ct_cs.read_text(encoding="utf-8", errors="replace")
    ct_clean = re.sub(
        r"(?:\n\t{3}(?!public )[^\n]+ IControllerTemplate\w+(?:_Internal)?\.\w+ => get_\w+\(\);\n)+",
        "",
        ct_raw,
    )
    ct_replacements: list[tuple[str, str]] = [
        (
            "\t\t\tpublic IControllerTemplate vKsxYcUPJiIdNTmbGVAtJGlhuIU => get_parent();\n",
            "\t\t\tpublic IControllerTemplate vKsxYcUPJiIdNTmbGVAtJGlhuIU => get_parent();\n\n"
            "\t\t\tint IControllerTemplateElement.id => get_id();\n\n"
            "\t\t\tstring IControllerTemplateElement.descriptiveName => get_descriptiveName();\n\n"
            "\t\t\tControllerTemplateElementType IControllerTemplateElement.type => get_type();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tIControllerTemplate IControllerTemplateElement_Internal.parent => get_parent();\n\n"
            "\t\t\tint IControllerTemplateElement_Internal.elementCount => get_elementCount();\n",
        ),
        (
            "\t\t\tpublic IControllerTemplateButton JMmlkELSWJHAhatMwQebcOEVauP => get_AsButton();\n",
            "\t\t\tpublic IControllerTemplateButton JMmlkELSWJHAhatMwQebcOEVauP => get_AsButton();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateAxis.AsButton => get_AsButton();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateButton.AsAxis => get_AsAxis();\n",
        ),
        (
            "\t\tinternal abstract class zuTLxFDImWnGJDMcxbiUGcMbdUE : FsmvddSyYrsSotkIXdNYgCKUNow, IControllerTemplateElement, IControllerTemplateAxis2D\n"
            "\t\t{\n"
            "\t\t\tprotected const int ZWrxJXYowWKXgtymRpBrQGnOISZ = 0;\n\n"
            "\t\t\tprotected const int eqcLVsTaevFDpZJdMheBaDdaslt = 1;\n\n"
            "\t\t\tprotected const int RVZJQknyQBHIxqWWMlHsfdArsVK = 2;\n\n"
            "\t\t\tpublic Vector2 yxvfnKATeePxOHnWyUJLJuXEMkE => get_value();\n\n"
            "\t\t\tpublic Vector2 galftpCCKAsqewxoBncTJHPRwpn => get_valuePrev();\n\n"
            "\t\t\tpublic IControllerTemplateAxis UXDFJdJhBOaMNxixYwpQLNasrFK => get_horizontal();\n\n"
            "\t\t\tpublic IControllerTemplateAxis byKyAyQzOhqouIjVpeNtSkaRBfo => get_vertical();\n",
            "\t\tinternal abstract class zuTLxFDImWnGJDMcxbiUGcMbdUE : FsmvddSyYrsSotkIXdNYgCKUNow, IControllerTemplateElement, IControllerTemplateAxis2D\n"
            "\t\t{\n"
            "\t\t\tprotected const int ZWrxJXYowWKXgtymRpBrQGnOISZ = 0;\n\n"
            "\t\t\tprotected const int eqcLVsTaevFDpZJdMheBaDdaslt = 1;\n\n"
            "\t\t\tprotected const int RVZJQknyQBHIxqWWMlHsfdArsVK = 2;\n\n"
            "\t\t\tpublic Vector2 yxvfnKATeePxOHnWyUJLJuXEMkE => get_value();\n\n"
            "\t\t\tpublic Vector2 galftpCCKAsqewxoBncTJHPRwpn => get_valuePrev();\n\n"
            "\t\t\tpublic IControllerTemplateAxis UXDFJdJhBOaMNxixYwpQLNasrFK => get_horizontal();\n\n"
            "\t\t\tpublic IControllerTemplateAxis byKyAyQzOhqouIjVpeNtSkaRBfo => get_vertical();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector2 IControllerTemplateAxis2D.value => get_value();\n\n"
            "\t\t\tVector2 IControllerTemplateAxis2D.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis2D.horizontal => get_horizontal();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis2D.vertical => get_vertical();\n",
        ),
        (
            "\t\t\tpublic IControllerTemplateAxis IlVgwqdQYkUyvHtqdUyWbrndKpOB => get_depth();\n",
            "\t\t\tpublic IControllerTemplateAxis IlVgwqdQYkUyvHtqdUyWbrndKpOB => get_depth();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector3 IControllerTemplateAxis3D.value => get_value();\n\n"
            "\t\t\tVector3 IControllerTemplateAxis3D.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis3D.horizontal => get_horizontal();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis3D.vertical => get_vertical();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis3D.depth => get_depth();\n",
        ),
        (
            "\t\t\tpublic IControllerTemplateAxis shWIzwJjSONDtVHTGIWXNDCSWgH => get_rotationZ();\n",
            "\t\t\tpublic IControllerTemplateAxis shWIzwJjSONDtVHTGIWXNDCSWgH => get_rotationZ();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector3 IControllerTemplateAxis6D.position => get_position();\n\n"
            "\t\t\tVector3 IControllerTemplateAxis6D.positionPrev => get_positionPrev();\n\n"
            "\t\t\tVector3 IControllerTemplateAxis6D.rotation => get_rotation();\n\n"
            "\t\t\tVector3 IControllerTemplateAxis6D.rotationPrev => get_rotationPrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis6D.positionX => get_positionX();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis6D.positionY => get_positionY();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis6D.positionZ => get_positionZ();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis6D.rotationX => get_rotationX();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis6D.rotationY => get_rotationY();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateAxis6D.rotationZ => get_rotationZ();\n",
        ),
        (
            "\t\tinternal sealed class RzdGusAKraWxiGQOgVyGjjKDRDkH : fRNvUmnFNgUecczrbewvWAqcXdp, IControllerTemplateElement, IControllerTemplateStick\n"
            "\t\t{\n"
            "\t\t\tprivate new const int RVZJQknyQBHIxqWWMlHsfdArsVK = 3;\n\n"
            "\t\t\tpublic IControllerTemplateAxis iNZKqsKxpftOishHEDPBgeUkdgMw => get_rotation();\n",
            "\t\tinternal sealed class RzdGusAKraWxiGQOgVyGjjKDRDkH : fRNvUmnFNgUecczrbewvWAqcXdp, IControllerTemplateElement, IControllerTemplateStick\n"
            "\t\t{\n"
            "\t\t\tprivate new const int RVZJQknyQBHIxqWWMlHsfdArsVK = 3;\n\n"
            "\t\t\tpublic IControllerTemplateAxis iNZKqsKxpftOishHEDPBgeUkdgMw => get_rotation();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector3 IControllerTemplateStick.value => get_value();\n\n"
            "\t\t\tVector3 IControllerTemplateStick.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick.horizontal => get_horizontal();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick.vertical => get_vertical();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick.rotation => get_rotation();\n",
        ),
        (
            "\t\tinternal sealed class GfICTGqqWVADSbabNPDXiRpQrEV : zuTLxFDImWnGJDMcxbiUGcMbdUE, IControllerTemplateElement, IControllerTemplateThumbStick\n"
            "\t\t{\n"
            "\t\t\tprivate const int FuYpVHDsoeuUIZOApeNFoJQKQEH = 2;\n\n"
            "\t\t\tprivate new const int RVZJQknyQBHIxqWWMlHsfdArsVK = 3;\n\n"
            "\t\t\tpublic IControllerTemplateButton vksuBoFOkSPpPojKUtoXlTZjLeK => get_press();\n",
            "\t\tinternal sealed class GfICTGqqWVADSbabNPDXiRpQrEV : zuTLxFDImWnGJDMcxbiUGcMbdUE, IControllerTemplateElement, IControllerTemplateThumbStick\n"
            "\t\t{\n"
            "\t\t\tprivate const int FuYpVHDsoeuUIZOApeNFoJQKQEH = 2;\n\n"
            "\t\t\tprivate new const int RVZJQknyQBHIxqWWMlHsfdArsVK = 3;\n\n"
            "\t\t\tpublic IControllerTemplateButton vksuBoFOkSPpPojKUtoXlTZjLeK => get_press();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector2 IControllerTemplateThumbStick.value => get_value();\n\n"
            "\t\t\tVector2 IControllerTemplateThumbStick.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateThumbStick.horizontal => get_horizontal();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateThumbStick.vertical => get_vertical();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateThumbStick.press => get_press();\n",
        ),
        (
            "\t\t\tpublic IControllerTemplateButton vksuBoFOkSPpPojKUtoXlTZjLeK => get_press();\n\n"
            "\t\t\tprivate qppHbNVIhOESzrcExCuWjadvZsT(",
            "\t\t\tpublic IControllerTemplateButton vksuBoFOkSPpPojKUtoXlTZjLeK => get_press();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector2 IControllerTemplateDPad.value => get_value();\n\n"
            "\t\t\tVector2 IControllerTemplateDPad.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateDPad.up => get_up();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateDPad.right => get_right();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateDPad.down => get_down();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateDPad.left => get_left();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateDPad.press => get_press();\n\n"
            "\t\t\tprivate qppHbNVIhOESzrcExCuWjadvZsT(",
        ),
        (
            "\t\t\tpublic IControllerTemplateButton xtTjBDaZmbSRSblaQlmUMPCQFlDj => get_minDetent();\n",
            "\t\t\tpublic IControllerTemplateButton xtTjBDaZmbSRSblaQlmUMPCQFlDj => get_minDetent();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tfloat IControllerTemplateThrottle.value => get_value();\n\n"
            "\t\t\tfloat IControllerTemplateThrottle.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateThrottle.throttle => get_throttle();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateThrottle.minDetent => get_minDetent();\n",
        ),
        (
            "\t\t\tpublic IControllerTemplateButton rayEGkDeDtBZVVrijpYCPeDKerO => get_upLeft();\n",
            "\t\t\tpublic IControllerTemplateButton rayEGkDeDtBZVVrijpYCPeDKerO => get_upLeft();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector2 IControllerTemplateHat.value => get_value();\n\n"
            "\t\t\tVector2 IControllerTemplateHat.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.up => get_up();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.upRight => get_upRight();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.right => get_right();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.downRight => get_downRight();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.down => get_down();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.downLeft => get_downLeft();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.left => get_left();\n\n"
            "\t\t\tIControllerTemplateButton IControllerTemplateHat.upLeft => get_upLeft();\n",
        ),
        (
            "\t\t\tpublic IControllerTemplateAxis AIxsDOVSNWJANPiazbIaAEYmzhI => get_pushPull();\n",
            "\t\t\tpublic IControllerTemplateAxis AIxsDOVSNWJANPiazbIaAEYmzhI => get_pushPull();\n\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector2 IControllerTemplateYoke.value => get_value();\n\n"
            "\t\t\tVector2 IControllerTemplateYoke.valuePrev => get_valuePrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateYoke.rotation => get_rotation();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateYoke.pushPull => get_pushPull();\n",
        ),
        (
            "\t\tinternal sealed class uKfJhBJIpQWSERnznMBtkHFQcUbf : VLhRqeIBMYdcmpldAaZSKozChabB, IControllerTemplateElement, IControllerTemplateStick6D\n"
            "\t\t{\n",
            "\t\tinternal sealed class uKfJhBJIpQWSERnznMBtkHFQcUbf : VLhRqeIBMYdcmpldAaZSKozChabB, IControllerTemplateElement, IControllerTemplateStick6D\n"
            "\t\t{\n"
            "\t\t\tbool IControllerTemplateElement.exists => get_exists();\n\n"
            "\t\t\tIControllerTemplateElementSource IControllerTemplateElement.source => get_source();\n\n"
            "\t\t\tVector3 IControllerTemplateStick6D.position => get_position();\n\n"
            "\t\t\tVector3 IControllerTemplateStick6D.positionPrev => get_positionPrev();\n\n"
            "\t\t\tVector3 IControllerTemplateStick6D.rotation => get_rotation();\n\n"
            "\t\t\tVector3 IControllerTemplateStick6D.rotationPrev => get_rotationPrev();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick6D.positionX => get_positionX();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick6D.positionY => get_positionY();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick6D.positionZ => get_positionZ();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick6D.rotationX => get_rotationX();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick6D.rotationY => get_rotationY();\n\n"
            "\t\t\tIControllerTemplateAxis IControllerTemplateStick6D.rotationZ => get_rotationZ();\n\n",
        ),
    ]
    ct_updated = ct_clean
    for old, new in ct_replacements:
        ct_updated = ct_updated.replace(old, new, 1)
    if write_text_if_changed(ct_cs, ct_updated):
        modified.append("Rewired_Core/Rewired/ControllerTemplate.cs")

    # 9. Fix 28 CS0103 obfuscated setter/event parameter names -> `value`
    cs0103_fixes: dict[str, list[tuple[str, str]]] = {
        "Rewired/Components/PlayerMouse.cs": [("base.enabled = flag;", "base.enabled = value;")],
        "Rewired/Components/PlayerController.cs": [("base.enabled = flag;", "base.enabled = value;")],
        "Rewired/InputSources/SDL2/SDL2InputSource.cs": [
            ("iiWOPYUGeZnQZbwzveHlDpRpXAP(action);", "iiWOPYUGeZnQZbwzveHlDpRpXAP(value);"),
            ("oIaccFQRjiPgWYvmyTofXecjZkQ(action);", "oIaccFQRjiPgWYvmyTofXecjZkQ(value);"),
        ],
        "Rewired/Platforms/PS4/PS4InputSource.cs": [
            ("VaQBiQGPqLhEqRbwnXaHECgVSNJ = vaQBiQGPqLhEqRbwnXaHECgVSNJ;", "VaQBiQGPqLhEqRbwnXaHECgVSNJ = value;")
        ],
        "Rewired/Utils/Classes/Utility/ThreadHelper.cs": [
            ("DGHpsvDNfOdJzefTHEXsfkLZVkvX(action);", "DGHpsvDNfOdJzefTHEXsfkLZVkvX(value);"),
            ("QBYWSdHggQEmwdXLoDGqjLlkjaLK(action);", "QBYWSdHggQEmwdXLoDGqjLlkjaLK(value);"),
            ("oRuGJiYgohVyNoxDaATQpElxLfu(action);", "oRuGJiYgohVyNoxDaATQpElxLfu(value);"),
            ("gEYQRfFuicRLSPNDJAUJHRBQcKii(action);", "gEYQRfFuicRLSPNDJAUJHRBQcKii(value);"),
        ],
        "Rewired/Internal/StandaloneAxis.cs": [
            ("hDTegVxAEQtXcLgzeQIjjWtPbxY(axisCalibration);", "hDTegVxAEQtXcLgzeQIjjWtPbxY(value);"),
            ("BAEKIjBFPtyEvyqrFtaXZXEgdxT(num);", "BAEKIjBFPtyEvyqrFtaXZXEgdxT(value);"),
            ("AkgopHwVwOTDXgikiODhSObBHdZd(num);", "AkgopHwVwOTDXgikiODhSObBHdZd(value);"),
            ("(axisValueChangedEventHandler);", "(value);"),
            ("(buttonDownEventHandler);", "(value);"),
            ("(buttonUpEventHandler);", "(value);"),
            ("(buttonValueChangedEventHandler);", "(value);"),
        ],
    }
    for rel, reps in cs0103_fixes.items():
        if fix_text_replacements(rw_dir / rel, reps):
            modified.append(f"Rewired_Core/{rel}")

    # 10. Initialize `out` parameters and hoist jumped-over local variables in obfuscated methods
    hoist_map: dict[str, list[str]] = {
        "CuVIKPXfOUffrsCrefXsBYkYQtg.cs": ["buttonStateFlags", "buttonStateFlags2", "buttonStateFlags3", "jWNoPakHKHYyKPuPZsDHBXFroIl2", "num", "singlePressDown"],
        "DSQuVdjNBHDvZMhjXltCEnTHGvM.cs": ["array"],
        "DcGKKoKRPlImyOblWwOaTcWqAgu.cs": ["customCalculation", "customCalculationSourceData", "num", "num2", "num4", "num5", "pids", "sourceElement", "unityHat_sourceAxis", "unityHat_sourceAxis2", "vids"],
        "HQPgYYeXSIyLMAMLUEmKXfSDWZY.cs": ["array", "num", "num2"],
        "JQYAAHDvlivArlIzcMFjFQMujWN.cs": ["intPtr"],
        "LVmYhYhrjQQIGgcDmxvPZcZrxeY.cs": ["array"],
        "MoWukbmAVYfjPBIWqkaNYnkOcKj.cs": ["flag"],
        "Rewired/ButtonStateRecorder.cs": ["num"],
        "Rewired/CalibrationMap.cs": ["num"],
        "Rewired/ComponentControls/CustomController.cs": ["customController", "customControllerById", "player"],
        "Rewired/ComponentControls/Data/CustomControllerElementSelector.cs": ["list", "num3"],
        "Rewired/ComponentControls/Data/CustomControllerSelector.cs": ["player"],
        "Rewired/ComponentControls/TiltControl.cs": ["flag", "num"],
        "Rewired/ComponentControls/TouchButton.cs": ["value"],
        "Rewired/ComponentControls/TouchJoystick.cs": ["anchoredPosition", "flag", "gameObject", "rectTransform"],
        "Rewired/ComponentControls/TouchPad.cs": ["flag", "flag2", "gameObject", "value", "valueDelta"],
        "Rewired/Consts.cs": ["num6", "num7"],
        "Rewired/Controller.cs": ["axis", "axis2", "buttonIndex", "defaultJoystickAxis2DDeadZoneType", "ltKveLWDAiBUMvXuyAsExMKxuJT", "num", "num2", "xAxisIndex", "yAxisIndex"],
        "Rewired/ControllerMap.cs": ["aList", "array", "buttonMaps", "cEKRrmCHYWFYwwkskYJevAIuzfw", "controllerTemplate", "count", "elementAssignment", "elementMap", "elementType", "gaJBhiOkrkvPHHVeABnBECusyVO2", "id", "inputAction", "num", "num2", "ocNdPoXFnkljWGaItHICdYTcBAY", "result", "wNhFFuggEpkBgJLxjvBfDqWwGBI2", "zOzBhidgOUorGROpPThWozFPLHWm"],
        "Rewired/ControllerMapEnabler.cs": ["array", "flag", "num"],
        "Rewired/ControllerMapLayoutManager.cs": ["applyCalledEvent", "array"],
        "Rewired/ControllerMapWithAxes.cs": ["actionElementMap", "axisMaps", "count", "elementAssignment", "elementMap", "elementType", "iFExXYWOJufboorfMtKAViFKuoD", "list", "mapCategory", "num", "num2", "result", "value"],
        "Rewired/ControllerTemplate.cs": ["controllerElementType", "floatValue", "floatValuePrev", "list", "num", "num2", "result", "type"],
        "Rewired/ControllerTemplateMap.cs": ["controllerMap", "template"],
        "Rewired/ControllerWithAxes.cs": ["axisIndex", "num", "num2", "result"],
        "Rewired/CustomController.cs": ["axisIndex", "buttonIndex"],
        "Rewired/Data/ConfigVars.cs": ["array", "obj", "platform"],
        "Rewired/Data/ControllerDataFiles.cs": ["num", "num2"],
        "Rewired/Data/CustomController_Editor.cs": ["array", "num", "num2", "num3"],
        "Rewired/Data/Mapping/ActionCategoryMap.cs": ["num"],
        "Rewired/Data/Mapping/ControllerMap_Editor.cs": ["item", "kKYRNlxLDdLufHtnfrUqAFPgKKj"],
        "Rewired/Data/Mapping/HardwareJoystickMap.cs": ["array", "flag", "fxfYoiQndMIIzhITxCpAcUVPOeQv", "hyEOYERaAfGuNwUidYbzWOjKDmpG", "list", "mksIfhHxWNgdEgMcnkTscptqozN", "num", "num2", "num3", "obKSOpBZmwFFCBcWELehfNcTGrf2", "platformMap", "rQuAhtfkuwcVEZcLOEDhqbwViNzd2", "result", "tJnQEzhXPFTuPcwSEGBcwQbnnjz2", "text", "text2", "uTbRPGmELlPLNjFcQGwngUQlVRwg"],
        "Rewired/Data/Mapping/HardwareJoystickTemplateMap.cs": ["entry", "num"],
        "Rewired/Data/UserData.cs": ["action", "array", "bIkodEEauGVuyGWeeCoeperTaQFK", "controllerMap_Editor", "count", "customControllerMap", "hLVWkdPPWWwDUSrlxMOfJNcbRaB2", "id", "inputBehavior", "inputLayout", "inputMapCategory", "num", "num2", "num3", "text"],
        "Rewired/Dev/Tools/DebugInformation.cs": ["num2", "text"],
        "Rewired/HID/Drivers/DualSenseDriver.cs": ["num", "realTime"],
        "Rewired/HID/Drivers/DualShock4Driver.cs": ["realTime"],
        "Rewired/HardwareControllerMap_Game.cs": ["num", "result"],
        "Rewired/HardwareJoystickMap_InputManager.cs": ["axisInfos", "axisRanges"],
        "Rewired/InputManager_Base.cs": ["result"],
        "Rewired/InputMapper.cs": ["conflictCheck", "list", "num", "num2", "pollingInfo"],
        "Rewired/Internal/StandaloneAxis2D.cs": ["axisCalibration", "valueRawX"],
        "Rewired/Joystick.cs": ["controllerVibrator"],
        "Rewired/Keyboard.cs": ["count", "keyTimePressed", "leftButton", "num", "result", "rightButton"],
        "Rewired/Platforms/PS4/PS4InputSource.cs": ["result"],
        "Rewired/Player.cs": ["actionId", "array", "coiDbgeuIykSSwpAVihOwXfQGkZ2", "controllerType2", "count", "cuVIKPXfOUffrsCrefXsBYkYQtg", "customController", "entry", "gfDNENBqulrAwSOzxSKZnBfiCQSj2", "jauyRMGibtaQVpqDsIMYClKQIQhj", "lQmwmlRDvWGTBjpJIFbVGoArtVR2", "list", "llaEhOqqLSGFZonGHblZbzLlRUMo2", "mapCategoryId", "mapSet", "nEYEaObMNbwKnXKRYOgTcdDjFkJI2", "num", "num2", "oxzPOiJAvIPOYOWOgLImvyxzgHd", "pNISSHhrYwYcRxWuqpnhTMxgThK", "pQBQIeIAkcjHfJbMkglHgoIDlVBv2", "player", "result", "uLbaQPbYDrHOfibvvmfmOnlPFxW2", "vlqjdvuTCGNxnGZhjcvrkmQOBga2", "wNhFFuggEpkBgJLxjvBfDqWwGBI2", "xGPEJpxcTNApIINpVfaiZuugEDuQ", "ymwIcLaXdRndddpggwNETSjGBSJ"],
        "Rewired/PlayerMouse.cs": ["list"],
        "Rewired/ReInput.cs": ["allPlayers", "controllerMap", "controllerMapLayoutManagerRuleSetId", "controllerMapStore", "controllerType2", "count", "customController", "customControllerByHardwareTypeGuid", "customControllerMap", "ivYGYRLKmqLKHjlxCwCJHsfsHyY2", "keyboard", "keyboardMap", "layoutId", "list", "mapCategoryId", "nnvPkmmFqhuFZgjHKHBsDDLMRMg", "num", "pKarVeusOUrtLbHPLpWsupQPADk2", "romEChcblOueLkFKTnPbixARaWr", "sochhyTQSXxqImmumZLVANkwjGLE", "tdCEzriYqKXMNidvGxwWmDGxLkEe", "wMDPLvsTobQpUmUrqoZjhCSJfwp"],
        "Rewired/Utils/ArrayTools.cs": ["array2", "array3", "array4", "num", "num2"],
        "Rewired/Utils/Classes/Data/AList.cs": ["array"],
        "Rewired/Utils/Classes/Data/NativeBuffer.cs": ["num"],
        "Rewired/Utils/Classes/Data/NativeMemoryBlock.cs": ["intPtr"],
        "Rewired/Utils/Classes/Data/NativeRingBuffer.cs": ["num2"],
        "Rewired/Utils/Classes/Data/SerializedObject.cs": ["type"],
        "Rewired/Utils/GUITools.cs": ["flag", "matrix"],
        "Rewired/Utils/InputTools.cs": ["num"],
        "Rewired/Utils/Libraries/TinyJson/JsonParser.cs": ["addValue", "elementType", "flag3", "list2", "num", "num2", "num3", "result", "result2"],
        "Rewired/Utils/ListTools.cs": ["count", "num", "num2"],
        "Rewired/Utils/MathTools.cs": ["num", "num2", "num3", "num5"],
        "Rewired/Utils/MiscTools.cs": ["array", "num", "num2", "sourceArray"],
        "Rewired/Utils/NativeTools.cs": ["num2", "num4", "num5"],
        "Rewired/Utils/ReflectionTools.cs": ["assemblies"],
        "Rewired/Utils/SafeDelegate.cs": ["val"],
        "Rewired/Utils/StringTools.cs": ["num", "num2", "stringBuilder"],
        "Rewired/Utils/UnityTools.cs": ["buttonStateFlags", "childCount", "components", "componentsInChildren", "flag", "list", "num", "num2", "num4", "obj", "result", "transform"],
        "UhOVPxuCCdiAibKBalqrqOsmLnwc.cs": ["list", "num", "num2"],
        "aTFbgFhLTAXDkMyHIrWwkikCCuXN.cs": ["cam"],
        "gedOuqfCnQsckVDtKzuqkbZtbgUF.cs": ["array", "flag", "num", "sourceButton", "sourceHat", "uFqtdWCkXccKhbkoWUZyANLzfUjB2"],
        "lBIjlnqwJFTUPuQdUVqikGWCCqO.cs": ["aGRGqWEWshHTqGzgVZmKAtQzQacf2", "actionCount", "count", "hPyOXrjgnlaXAANEyjXBQcbNEVp", "num", "num2", "num3"],
        "tCiBUWoDxGEcxzcNlXkCeHlLNjy.cs": ["num"],
    }

    def _split_params(param_str: str) -> list[str]:
        parts, cur, depth = [], [], 0
        for ch in param_str:
            if ch in "<([":
                depth += 1
            elif ch in ">)]":
                depth = max(0, depth - 1)
            elif ch == "," and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
                continue
            cur.append(ch)
        if cur:
            parts.append("".join(cur).strip())
        return parts

    decl_start_re = re.compile(
        r"^[ \t]+(?:public|private|internal|protected|static|override|virtual|sealed|new|unsafe|explicit|implicit)\b"
    )
    explicit_iface_re = re.compile(
        r"^[ \t]+[A-Za-z_][A-Za-z0-9_.<>,\s\[\]]+\s+[A-Za-z_][A-Za-z0-9_.<>]+\.[A-Za-z_][A-Za-z0-9_]*\s*\("
    )
    decl_with_init_re = re.compile(
        r"^(\t+)([A-Za-z_][A-Za-z0-9_.<>?,\[\]*\s]*?)\s+(@?[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)\n$"
    )
    decl_no_init_re = re.compile(
        r"^(\t+)([A-Za-z_][A-Za-z0-9_.<>?,\[\]*\s]*?)\s+(@?[A-Za-z_][A-Za-z0-9_]*);\n$"
    )

    for p in sorted(rw_dir.rglob("*.cs")):
        rel = p.relative_to(rw_dir).as_posix()
        txt = p.read_text(encoding="utf-8", errors="replace")
        if "// [iamfish-rewired-hoisted]" in txt:
            continue
        lines = txt.splitlines(keepends=True)
        out_lines = list(lines)
        methods: list[tuple[int, int, int, str]] = []
        i = 0
        while i < len(lines):
            m = re.match(r"^(\t+)\{\n$", lines[i])
            if m:
                ind = m.group(1)
                prev = i - 1
                while prev >= 0 and lines[prev].strip().startswith(("where ", ": ")):
                    prev -= 1
                if prev >= 0:
                    pline = lines[prev]
                    is_sig = (
                        pline.strip() in ("get", "set", "add", "remove")
                        or (
                            decl_start_re.match(pline)
                            and "class " not in pline
                            and "struct " not in pline
                            and "interface " not in pline
                            and "enum " not in pline
                            and "(" in pline
                        )
                        or explicit_iface_re.match(pline) is not None
                    )
                    if is_sig:
                        close = i + 1
                        while close < len(lines):
                            if lines[close].startswith(f"{ind}}}"):
                                break
                            close += 1
                        methods.append((i, prev, close, ind + "\t"))
                        i = close + 1
                        continue
            i += 1

        target_vars = set(hoist_map.get(rel, ()))
        file_changed = False
        for open_idx, sig_idx, close_idx, var_ind in reversed(methods):
            inits: list[str] = []
            sig_line = lines[sig_idx]
            if " out " in sig_line and "(" in sig_line:
                start = sig_line.index("(")
                end = sig_line.rfind(")")
                if end > start:
                    for prm in _split_params(sig_line[start + 1 : end]):
                        if re.match(r"^(?:\[[^\]]+\]\s*)*out\s+", prm):
                            pm = re.search(r"(@?[A-Za-z_][A-Za-z0-9_]*)\s*(?:=.*)?$", prm)
                            if pm:
                                inits.append(f"{var_ind}{pm.group(1)} = default;\n")
            if target_vars:
                body_str = "".join(lines[open_idx + 1 : close_idx])
                if "goto IL_" in body_str or "while (true)" in body_str:
                    already: set[str] = set()
                    for k in range(open_idx + 1, close_idx):
                        s = lines[k]
                        m_init = decl_with_init_re.match(s)
                        m_no = decl_no_init_re.match(s) if not m_init else None
                        if not m_init and not m_no:
                            continue
                        if m_init:
                            decl_ind, typ, vname, init_expr = m_init.groups()
                        else:
                            decl_ind, typ, vname = m_no.groups()
                            init_expr = None
                        if vname not in target_vars:
                            continue
                        if typ in (
                            "return", "throw", "goto", "case", "break", "continue",
                            "yield", "using", "await", "var",
                        ) or typ.startswith((
                            "return ", "throw ", "goto ", "else ", "if ",
                            "for", "while", "switch", "ref ",
                        )):
                            continue
                        if any(tok in typ for tok in ("=", "(", ")", ";", "=>", "+", "-", "!", "&", "|")):
                            continue
                        if vname not in already:
                            inits.append(f"{var_ind}{typ} {vname} = default;\n")
                            already.add(vname)
                        if init_expr and init_expr.strip() != "default;":
                            out_lines[k] = f"{decl_ind}{vname} = {init_expr}\n"
                        else:
                            out_lines[k] = f"{decl_ind}// hoisted {vname}\n"
                        file_changed = True
            if inits:
                out_lines[open_idx] = out_lines[open_idx] + "".join(inits)
                file_changed = True
        if file_changed:
            if write_text_if_changed(p, "// [iamfish-rewired-hoisted]\n" + "".join(out_lines)):
                modified.append(f"Rewired_Core/{rel}")

    log.info(f"Rewired_Core fixes applied ({len(modified)} file updates).")
    return modified


def fix_decompilation_defects(scripts_dir: Path, log: LogBuffer) -> list[str]:
    """Fix residual ILSpy decompiler defects in retained assemblies."""
    modified: list[str] = []

    # Bossa/LogRelay.cs: remove dead discard `_ = uri.Split('/').Length;` colliding with `public static LogRelay _;`
    log_relay = scripts_dir / "Bossa" / "LogRelay.cs"
    if fix_text_replacements(log_relay, [("\t\t_ = uri.Split('/').Length;\n", "")]):
        modified.append("Bossa/LogRelay.cs")

    # Assembly-CSharp/SimpleFPS.cs: remove dead discard `_ = text.text;` colliding with `public static SimpleFPS _;`
    simple_fps = scripts_dir / "Assembly-CSharp" / "SimpleFPS.cs"
    if fix_text_replacements(simple_fps, [("\t\t\t_ = text.text;\n", "")]):
        modified.append("Assembly-CSharp/SimpleFPS.cs")

    # IAF.Wwise: resolve CS0104 `Event` ambiguity between `AK.Wwise.Event` and `UnityEngine.Event`
    wwise_dir = scripts_dir / "IAF.Wwise"
    for fname in (
        "AkEvent.cs",
        "AkTimelineEventPlayable.cs",
        "AkTimelineEventPlayableBehavior.cs",
        "AkRoom.cs",
        "AkAudioInputManager.cs",
        "AkEventPlayable.cs",
        "AkEventPlayableBehavior.cs",
    ):
        fpath = wwise_dir / fname
        txt = fpath.read_text(encoding="utf-8", errors="replace")
        if "using Event = AK.Wwise.Event;" not in txt and "using AK.Wwise;" in txt:
            updated = txt.replace(
                "using AK.Wwise;\n",
                "using AK.Wwise;\nusing Event = AK.Wwise.Event;\n",
                1,
            )
            if write_text_if_changed(fpath, updated):
                modified.append(f"IAF.Wwise/{fname}")

    modified.extend(fix_rewired_core(scripts_dir, log))
    log.info(f"Decompilation defect fixes complete ({len(modified)} files modified).")
    return modified


LOCAL_PLATFORM_CS = """using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Newtonsoft.Json;
using UnityEngine;

public class LocalPlatform : IPlatform
{
\tprivate readonly Dictionary<int, Dictionary<string, string>> _saveData = new Dictionary<int, Dictionary<string, string>>();

\tpublic string PlatformName => "Local Platform";

\tpublic event Action UsersChanged;

\tpublic int Initialise()
\t{
\t\tUsersChanged?.Invoke();
\t\treturn 0;
\t}

\tpublic void OnApplicationQuit()
\t{
\t}

\tpublic bool IsServiceReady()
\t{
\t\treturn true;
\t}

\tpublic bool IsUserSignedIn()
\t{
\t\treturn true;
\t}

\tpublic string GetUsername()
\t{
\t\treturn "Player";
\t}

\tpublic void Update()
\t{
\t}

\tprivate string GeneratePath(int saveslot)
\t{
\t\treturn Path.Combine(Application.persistentDataPath, "SaveData", $"_SaveData_{saveslot}.sav");
\t}

\tprivate bool LoadFromFile(int saveslot)
\t{
\t\tstring path = GeneratePath(saveslot);
\t\tif (File.Exists(path))
\t\t{
\t\t\ttry
\t\t\t{
\t\t\t\tstring value = File.ReadAllText(path);
\t\t\t\t_saveData[saveslot] = JsonConvert.DeserializeObject<Dictionary<string, string>>(value) ?? new Dictionary<string, string>();
\t\t\t\treturn true;
\t\t\t}
\t\t\tcatch (Exception ex)
\t\t\t{
\t\t\t\tDebug.LogError($"Failed to load from {path}: {ex}");
\t\t\t}
\t\t}
\t\t_saveData[saveslot] = new Dictionary<string, string>();
\t\treturn false;
\t}

\tprivate bool WriteToFile(int saveslot)
\t{
\t\tstring path = GeneratePath(saveslot);
\t\ttry
\t\t{
\t\t\tstring dir = Path.GetDirectoryName(path);
\t\t\tif (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
\t\t\t{
\t\t\t\tDirectory.CreateDirectory(dir);
\t\t\t}
\t\t\tFile.WriteAllText(path, JsonConvert.SerializeObject(_saveData[saveslot]));
\t\t\treturn true;
\t\t}
\t\tcatch (Exception ex)
\t\t{
\t\t\tDebug.LogError($"Failed to write {path}: {ex}");
\t\t\treturn false;
\t\t}
\t}

\tpublic bool SaveDataExistsForSlot(int saveslot)
\t{
\t\treturn File.Exists(GeneratePath(saveslot));
\t}

\tpublic void SaveData(int saveslot, string key, string saveData, IPlatform.PlatformSaveCallback callback)
\t{
\t\tif (!_saveData.ContainsKey(saveslot))
\t\t{
\t\t\tLoadFromFile(saveslot);
\t\t}
\t\t_saveData[saveslot][key] = saveData;
\t\tcallback?.Invoke(WriteToFile(saveslot));
\t}

\tpublic void LoadData(int saveslot, string key, IPlatform.PlatformLoadCallback callback)
\t{
\t\tif (!_saveData.ContainsKey(saveslot))
\t\t{
\t\t\tLoadFromFile(saveslot);
\t\t}
\t\tif (_saveData[saveslot].TryGetValue(key, out string value))
\t\t{
\t\t\tcallback?.Invoke(true, value);
\t\t}
\t\telse
\t\t{
\t\t\tcallback?.Invoke(false, "");
\t\t}
\t}

\tpublic void ClearSaveData(int saveslot, IPlatform.PlatformDeleteCallback callback)
\t{
\t\tstring path = GeneratePath(saveslot);
\t\ttry
\t\t{
\t\t\tif (File.Exists(path))
\t\t\t{
\t\t\t\tFile.Delete(path);
\t\t\t}
\t\t\tif (_saveData.ContainsKey(saveslot))
\t\t\t{
\t\t\t\t_saveData[saveslot].Clear();
\t\t\t}
\t\t\tcallback?.Invoke(true);
\t\t}
\t\tcatch (Exception ex)
\t\t{
\t\t\tDebug.LogError($"Failed to delete {path}: {ex}");
\t\t\tcallback?.Invoke(false);
\t\t}
\t}

\tpublic void SetRichPresence(string message)
\t{
\t}

\tpublic void OpenStorePage()
\t{
\t}

\tpublic bool HasAchievementBeenUnlocked(AchievementService.Achievements achievementKey)
\t{
\t\treturn false;
\t}

\tpublic void UnlockAchievement(AchievementService.Achievements achievementKey)
\t{
\t}

\tpublic void ClearAchievement(AchievementService.Achievements achievementKey)
\t{
\t}

\tpublic string GetPlatformLanguage()
\t{
\t\treturn CultureInfo.CurrentUICulture.Name;
\t}

\tpublic void ShowSystemLoginPanel()
\t{
\t}

\tpublic void RetryFailedPlatformCalls()
\t{
\t}
}
"""

FALLBACK_GRAPHICS_SETTINGS_CS = """using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.HighDefinition;

public class FallbackGraphicsSettings : IGraphicsSettings
{
\tprivate HDAdditionalCameraData _cameraData;

\tpublic void Initialise()
\t{
\t\tLoadGraphicsSettings();
\t\tApplyNonHdrpSettings();
\t}

\tpublic void LoadGraphicsSettings()
\t{
\t}

\tpublic void SaveGraphicsSettings()
\t{
\t}

\tpublic void ApplyNonHdrpSettings()
\t{
\t}

\tpublic void ApplyFrameSettings(HDAdditionalCameraData cameraData)
\t{
\t\t_cameraData = cameraData;
\t}

\tpublic void ApplyVolumeSettings(Volume[] sceneVolumes)
\t{
\t}

\tpublic void ChangeSetting(GraphicsService.SettingOption setting, object value)
\t{
\t}

\tpublic void RestoreDefaultSettings()
\t{
\t}

\tpublic string[] GetGraphicOptions(GraphicsService.SettingOption setting)
\t{
\t\treturn new string[0];
\t}

\tpublic object GetSetting(GraphicsService.SettingOption setting)
\t{
\t\tswitch (setting)
\t\t{
\t\tcase GraphicsService.SettingOption.resolution:
\t\tcase GraphicsService.SettingOption.displayMode:
\t\tcase GraphicsService.SettingOption.monitorIndex:
\t\tcase GraphicsService.SettingOption.antiAliasing:
\t\tcase GraphicsService.SettingOption.refreshRat:
\t\tcase GraphicsService.SettingOption.vSync:
\t\tcase GraphicsService.SettingOption.textureQuality:
\t\tcase GraphicsService.SettingOption.qualityLevel:
\t\tcase GraphicsService.SettingOption.fogQuality:
\t\tcase GraphicsService.SettingOption.ssrQuality:
\t\tcase GraphicsService.SettingOption.shadowsMaxDistance:
\t\tcase GraphicsService.SettingOption.shadowsCascadeCount:
\t\tcase GraphicsService.SettingOption.targetFrameRate:
\t\t\treturn 0;
\t\tcase GraphicsService.SettingOption.ssao:
\t\tcase GraphicsService.SettingOption.ssr:
\t\tcase GraphicsService.SettingOption.stopNaN:
\t\t\treturn false;
\t\tdefault:
\t\t\treturn 0;
\t\t}
\t}
}
"""


def wrap_file_with_guard(path: Path, directive: str, marker: str) -> bool:
    """Wrap an entire `.cs` file inside `#if <directive> ... #endif` idempotently."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if marker in text:
        return False
    wrapped = f"// {marker}\n#if {directive}\n{text.rstrip()}\n#endif\n"
    return write_text_if_changed(path, wrapped)


def apply_platform_shims(scripts_dir: Path, log: LogBuffer) -> list[str]:
    """Apply clean, idempotent PC-only shims and portability `#if` guards."""
    modified: list[str] = []
    ac_dir = scripts_dir / "Assembly-CSharp"

    # 1. LocalPlatform.cs + FallbackGraphicsSettings.cs
    changed_lp, _ = ensure_cs_with_meta(ac_dir / "LocalPlatform.cs", LOCAL_PLATFORM_CS)
    if changed_lp:
        modified.append("Assembly-CSharp/LocalPlatform.cs")
    changed_fg, _ = ensure_cs_with_meta(
        ac_dir / "FallbackGraphicsSettings.cs", FALLBACK_GRAPHICS_SETTINGS_CS
    )
    if changed_fg:
        modified.append("Assembly-CSharp/FallbackGraphicsSettings.cs")

    # 2. PlatformService.cs
    if fix_text_replacements(
        ac_dir / "PlatformService.cs",
        [
            (
                "\t\t_platform = new SteamPlatform();\n",
                "#if !DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)\n"
                "\t\t_platform = new SteamPlatform();\n"
                "#else\n"
                "\t\t_platform = new LocalPlatform();\n"
                "#endif\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/PlatformService.cs")

    # 3. Bootstrap.cs
    if fix_text_replacements(
        ac_dir / "IAmFish" / "Core" / "Bootstrap" / "Bootstrap.cs",
        [
            (
                "using Steamworks;\n",
                "#if !DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)\n"
                "using Steamworks;\n"
                "#endif\n",
            ),
            (
                "\t\t\tif (SteamManager.Initialized)\n"
                "\t\t\t{\n"
                "\t\t\t\tcurrentGameLanguage = SteamApps.GetCurrentGameLanguage();\n"
                "\t\t\t}\n",
                "#if !DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)\n"
                "\t\t\tif (SteamManager.Initialized)\n"
                "\t\t\t{\n"
                "\t\t\t\tcurrentGameLanguage = SteamApps.GetCurrentGameLanguage();\n"
                "\t\t\t}\n"
                "#endif\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/Core/Bootstrap/Bootstrap.cs")

    # 4. SteamManager.cs
    sm_path = ac_dir / "SteamManager.cs"
    sm_txt = sm_path.read_text(encoding="utf-8", errors="replace")
    if "// [iamfish-steam-guard]" not in sm_txt:
        sm_wrapped = (
            "// [iamfish-steam-guard]\n"
            "#if !DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)\n"
            f"{sm_txt.rstrip()}\n"
            "#else\n"
            "using System;\n"
            "using UnityEngine;\n\n"
            "[DisallowMultipleComponent]\n"
            "public class SteamManager : MonoBehaviour\n"
            "{\n"
            "\tpublic static bool Initialized => false;\n\n"
            "\tpublic static event Action<bool> OnSteamLoginResult;\n\n"
            "\tprotected virtual void Awake()\n"
            "\t{\n"
            "\t\tOnSteamLoginResult?.Invoke(false);\n"
            "\t}\n"
            "}\n"
            "#endif\n"
        )
        if write_text_if_changed(sm_path, sm_wrapped):
            modified.append("Assembly-CSharp/SteamManager.cs")

    # 5. SteamPlatform.cs
    sp_path = ac_dir / "SteamPlatform.cs"
    sp_txt = sp_path.read_text(encoding="utf-8", errors="replace")
    if "// [iamfish-steam-guard]" not in sp_txt:
        sp_wrapped = (
            "// [iamfish-steam-guard]\n"
            "#if !DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)\n"
            f"{sp_txt.rstrip()}\n"
            "#else\n"
            "public class SteamPlatform : LocalPlatform\n"
            "{\n"
            "}\n"
            "#endif\n"
        )
        if write_text_if_changed(sp_path, sp_wrapped):
            modified.append("Assembly-CSharp/SteamPlatform.cs")

    # 6. IAF.Plugins/Steamworks/*.cs
    sw_dir = scripts_dir / "IAF.Plugins" / "Steamworks"
    if sw_dir.is_dir():
        sw_count = 0
        for cs in sorted(sw_dir.rglob("*.cs")):
            if wrap_file_with_guard(
                cs,
                "!DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)",
                "[iamfish-steam-guard]",
            ):
                sw_count += 1
        if sw_count:
            modified.append(f"IAF.Plugins/Steamworks/*.cs ({sw_count} files)")

    # 7. TelemetryService.cs (guard TELEMETRY_ENABLED off cleanly)
    telem_path = ac_dir / "IAmFish" / "Core" / "Services" / "TelemetryService.cs"
    telem_txt = telem_path.read_text(encoding="utf-8", errors="replace")
    if "// [iamfish-telemetry-guard]" not in telem_txt:
        body = telem_txt.replace("#define TELEMETRY_ENABLED\n", "// #define TELEMETRY_ENABLED\n", 1)
        guarded_telem = (
            "// [iamfish-telemetry-guard]\n"
            "// #define TELEMETRY_ENABLED\n"
            "#if TELEMETRY_ENABLED\n"
            f"{body.replace('// #define TELEMETRY_ENABLED' + chr(10), '', 1).rstrip()}\n"
            "#else\n"
            "using IAmFish.Core.Bootstrap;\n"
            "using UnityEngine;\n\n"
            "namespace IAmFish.Core.Services\n"
            "{\n"
            "\tpublic class TelemetryService : IShellService, IUpdatableService\n"
            "\t{\n"
            "\t\tpublic const float POSITION_UPDATE = 60f;\n\n"
            "\t\tpublic int ServiceErrorCode => 10300;\n\n"
            "\t\tpublic int Initialise() => 0;\n\n"
            "\t\tpublic void OnApplicationQuit() { }\n\n"
            "\t\tpublic void Terminate() { }\n\n"
            "\t\tpublic void Update() { }\n\n"
            "\t\tpublic static void UpdateDifficultyMode(string difficultyMode) { }\n\n"
            "\t\tpublic static void UpdateControlMode(Constants.ControlSetup controlMode) { }\n\n"
            "\t\tpublic static void UpdateControlType(TelemetryEnums.ControlType controlType) { }\n\n"
            "\t\tpublic static void RunStarted(string runID, string levelID, int lastLoadTime, Vector3 position) { }\n\n"
            "\t\tpublic static void RunEnded(int deaths, int collectablesFound, int rating, bool completed, int resets, bool completedWithBossaControls, Vector3 position) { }\n\n"
            "\t\tpublic static void HitProgressMarker(string markerName, Vector3 position) { }\n\n"
            "\t\tpublic static void HitCheckpoint(string checkpointId, Vector3 position, bool wasSkippedTo) { }\n\n"
            "\t\tpublic static void HitCollectable(string collectableId, Vector3 position) { }\n\n"
            "\t\tpublic static void RestartFromCheckpoint(string checkpointId, bool fromMenu, Vector3 position) => Shell.Instance.LevelService.CurrentRunStats.UpdateResets();\n\n"
            "\t\tpublic static void DamageTaken(int damageTaken, bool didBreak, Vector3 position) { }\n\n"
            "\t\tpublic static void DeathEvent(Constants.DeathReason deathReason, Vector3 position) { }\n\n"
            "\t\tpublic static void FramerateUpdate(float fps) { }\n\n"
            "\t\tpublic static void PositionUpdate(Vector3 position) { }\n\n"
            "\t\tpublic static void EnteredMenu(string subMenu) { }\n\n"
            "\t\tpublic static void ExitedMenu(string submenu) { }\n\n"
            "\t\tpublic static void MenuButton(TelemetryEnums.SubmenuType menu, string menuButton, Vector3 position) { }\n\n"
            "\t\tpublic static void GraphicOptionChanged(string option, string value) { }\n\n"
            "\t\tpublic static void WaterTransition(TelemetryEnums.WaterTransitionType direction) { }\n\n"
            "\t\tpublic static void ProfileSelected(int profile) { }\n\n"
            "\t\tpublic static void AbilityUsed(string fish, string ability, bool toggledOn, Vector3 position) { }\n\n"
            "\t\tpublic void FeedbackSubmitted(int rating) { }\n\n"
            "\t\tpublic void CutsceneStartedEvent(string playpoint, string cutsceneId) { }\n\n"
            "\t\tpublic void CutsceneFinishedEvent(string playpoint, bool skipped, string cutsceneId) { }\n\n"
            "\t\tpublic void ShellFinishedLoading() { }\n\n"
            "\t\tpublic void ShellFailed(int errorCode) { }\n\n"
            "\t\tpublic void MainMenuLoaded() { }\n\n"
            "\t\tpublic void StartSceneLoad(string sceneToLoad) { }\n\n"
            "\t\tpublic void AchievementUnlocked(string achievementName, bool debugUnlock) { }\n\n"
            "\t\tpublic void AchievementCleared(string achievementName, bool debugClear) { }\n"
            "\t}\n"
            "}\n"
            "#endif\n"
        )
        if write_text_if_changed(telem_path, guarded_telem):
            modified.append("Assembly-CSharp/IAmFish/Core/Services/TelemetryService.cs")

    # 8. GraphicsService.cs + PCGraphicsSettings.cs
    if fix_text_replacements(
        ac_dir / "GraphicsService.cs",
        [
            (
                "\t\t_graphicsSettings = new PCGraphicsSettings();\n",
                "#if UNITY_STANDALONE_WIN\n"
                "\t\t_graphicsSettings = new PCGraphicsSettings();\n"
                "#else\n"
                "\t\t_graphicsSettings = new FallbackGraphicsSettings();\n"
                "#endif\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/GraphicsService.cs")

    pc_gfx = ac_dir / "PCGraphicsSettings.cs"
    pc_gfx_txt = pc_gfx.read_text(encoding="utf-8", errors="replace")
    if "// [iamfish-win32-guard]" not in pc_gfx_txt:
        target_block = pc_gfx_txt[pc_gfx_txt.index("\tprivate int GetCurrentMonitorIndex()") :]
        win32_guarded = (
            "// [iamfish-win32-guard]\n"
            "#if UNITY_STANDALONE_WIN\n"
            f"{target_block.rstrip()}\n"
            "#else\n"
            "\tprivate int GetCurrentMonitorIndex()\n"
            "\t{\n"
            "\t\treturn 0;\n"
            "\t}\n\n"
            "\tpublic DisplayInfoCollection GetDisplays()\n"
            "\t{\n"
            "\t\treturn new DisplayInfoCollection();\n"
            "\t}\n\n"
            "\tpublic void MyMoveWindow(int newHeight, int newWidth, int targetX, int targetY)\n"
            "\t{\n"
            "\t\tGetResolutions();\n"
            "\t}\n"
            "}\n"
            "#endif\n"
        )
        updated_pc_gfx = pc_gfx_txt[: pc_gfx_txt.index("\tprivate int GetCurrentMonitorIndex()")] + win32_guarded
        if write_text_if_changed(pc_gfx, updated_pc_gfx):
            modified.append("Assembly-CSharp/PCGraphicsSettings.cs")

    # 9. IAF.Plugins/Rewired/Utils/ExternalTools.cs
    ext_tools = scripts_dir / "IAF.Plugins" / "Rewired" / "Utils" / "ExternalTools.cs"
    if fix_text_replacements(
        ext_tools,
        [
            (
                "using Rewired.Utils.Platforms.Windows;\n",
                "// [iamfish-rewired-win-guard]\n",
            ),
            (
                "\t\tpublic object GetPlatformInitializer()\n"
                "\t\t{\n"
                "\t\t\treturn Main.GetPlatformInitializer();\n"
                "\t\t}\n",
                "\t\tpublic object GetPlatformInitializer()\n"
                "\t\t{\n"
                "#if UNITY_STANDALONE_WIN || UNITY_EDITOR_WIN\n"
                "\t\t\tType mainType = Type.GetType(\"Rewired.Utils.Platforms.Windows.Main, Rewired_Windows\");\n"
                "\t\t\tif (mainType != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tSystem.Reflection.MethodInfo m = mainType.GetMethod(\"GetPlatformInitializer\", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Static);\n"
                "\t\t\t\tif (m != null) return m.Invoke(null, null);\n"
                "\t\t\t}\n"
                "#endif\n"
                "\t\t\treturn null;\n"
                "\t\t}\n",
            ),
        ],
    ):
        modified.append("IAF.Plugins/Rewired/Utils/ExternalTools.cs")

    # 10. Bossa/WellFired/Shared/TransitionHelper.cs & Rewired_Core ReflectionTools.cs (UnityEditor guard)
    if fix_text_replacements(
        scripts_dir / "Bossa" / "WellFired" / "Shared" / "TransitionHelper.cs",
        [
            (
                "\t\t\t\tif (gameViewType == null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tgameViewType = Type.GetType(\"UnityEditor.GameView,UnityEditor\");\n"
                "\t\t\t\t}\n"
                "\t\t\t\treturn gameViewType;\n",
                "#if UNITY_EDITOR\n"
                "\t\t\t\tif (gameViewType == null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tgameViewType = Type.GetType(\"UnityEditor.GameView,UnityEditor\");\n"
                "\t\t\t\t}\n"
                "\t\t\t\treturn gameViewType;\n"
                "#else\n"
                "\t\t\t\treturn null;\n"
                "#endif\n",
            ),
            (
                "\t\t\t\tif (Application.isEditor)\n",
                "#if UNITY_EDITOR\n\t\t\t\tif (Application.isEditor)\n",
            ),
            (
                "\t\t\t\treturn new Vector2(Screen.width, Screen.height);\n",
                "#endif\n\t\t\t\treturn new Vector2(Screen.width, Screen.height);\n",
            ),
            (
                "\t\t\tif (Application.isEditor)\n"
                "\t\t\t{\n"
                "\t\t\t\tRepaintAllMethod.Invoke(MainGameView, null);\n"
                "\t\t\t}\n",
                "#if UNITY_EDITOR\n"
                "\t\t\tif (Application.isEditor)\n"
                "\t\t\t{\n"
                "\t\t\t\tRepaintAllMethod.Invoke(MainGameView, null);\n"
                "\t\t\t}\n"
                "#endif\n",
            ),
        ],
    ):
        modified.append("Bossa/WellFired/Shared/TransitionHelper.cs")

    refl_path = scripts_dir / "Rewired_Core" / "Rewired" / "Utils" / "ReflectionTools.cs"
    refl_txt = refl_path.read_text(encoding="utf-8", errors="replace")
    target_call = "\t\t\treturn hlGLkMTUnITDeaBZsatDjQMlAICp(classPath, true, ignoreCase);\n"
    if target_call in refl_txt and f"{target_call}#endif\n" not in refl_txt:
        updated_refl = refl_txt
        if "#if !UNITY_EDITOR\n" not in updated_refl:
            updated_refl = updated_refl.replace(
                "\t\tinternal static Type GetTypeInUnityEditorAssembly(string classPath, bool ignoreCase = false)\n\t\t{\n",
                "\t\tinternal static Type GetTypeInUnityEditorAssembly(string classPath, bool ignoreCase = false)\n"
                "\t\t{\n"
                "#if !UNITY_EDITOR\n"
                "\t\t\treturn null;\n"
                "#else\n",
                1,
            )
        updated_refl = updated_refl.replace(target_call, f"{target_call}#endif\n", 1)
        if write_text_if_changed(refl_path, updated_refl):
            modified.append("Rewired_Core/Rewired/Utils/ReflectionTools.cs")

    # 11. Bossa/RuntimeProcessRunner.cs (Process guard)
    rpr_path = scripts_dir / "Bossa" / "RuntimeProcessRunner.cs"
    rpr_txt = rpr_path.read_text(encoding="utf-8", errors="replace")
    if "// [iamfish-process-guard]" not in rpr_txt:
        rpr_guarded = (
            "// [iamfish-process-guard]\n"
            "#if UNITY_STANDALONE || UNITY_EDITOR\n"
            f"{rpr_txt.rstrip()}\n"
            "#else\n"
            "using System;\n"
            "using UnityEngine;\n\n"
            "public class RuntimeProcessRunner\n"
            "{\n"
            "\tpublic Action OnProcessSuccesful { get; set; }\n\n"
            "\tpublic Action OnProcessFailed { get; set; }\n\n"
            "\tpublic bool IsComplete { get; private set; }\n\n"
            "\tpublic RuntimeProcessRunner(string executable, string args, string workingDirectory, int timeoutMs)\n"
            "\t{\n"
            "\t\tOnProcessSuccesful = delegate { };\n"
            "\t\tOnProcessFailed = delegate { };\n"
            "\t}\n\n"
            "\tpublic RuntimeProcessRunner(string executable, string args) : this(executable, args, string.Empty, 40000) { }\n\n"
            "\tpublic void Execute()\n"
            "\t{\n"
            "\t\tDebug.LogWarning(\"RuntimeProcessRunner is unsupported on this platform.\");\n"
            "\t\tOnProcessFailed?.Invoke();\n"
            "\t\tIsComplete = true;\n"
            "\t}\n\n"
            "\tpublic void Abort() { }\n"
            "}\n"
            "#endif\n"
        )
        if write_text_if_changed(rpr_path, rpr_guarded):
            modified.append("Bossa/RuntimeProcessRunner.cs")

    # 12. IAF.Wwise/AkBasePathGetter.cs: guard File.Exists on Android APK streamingAssetsPath
    if fix_text_replacements(
        scripts_dir / "IAF.Wwise" / "AkBasePathGetter.cs",
        [
            (
                "\t\t\tbool flag = File.Exists(Path.Combine(text2, \"Init.bnk\"));\n",
                "#if UNITY_ANDROID && !UNITY_EDITOR\n"
                "\t\t\tbool flag = !string.IsNullOrEmpty(text2);\n"
                "#else\n"
                "\t\t\tbool flag = File.Exists(Path.Combine(text2, \"Init.bnk\"));\n"
                "#endif\n",
            )
        ],
    ):
        modified.append("IAF.Wwise/AkBasePathGetter.cs")

    log.info(f"Platform shims and portability guards applied ({len(modified)} entries).")
    return modified


def scan_csharp_gt8_markers(scripts_dir: Path) -> dict[str, Any]:
    """Scan retained `.cs` files for C# > 8.0 syntax constructs."""
    patterns = {
        "file_scoped_namespace": re.compile(r"^\s*namespace\s+[A-Za-z_][A-Za-z0-9_.]*\s*;\s*$", re.MULTILINE),
        "global_using": re.compile(r"^\s*global\s+using\s+", re.MULTILINE),
        "record_type": re.compile(
            r"^\s*(?:(?:public|private|internal|protected|sealed|abstract|partial|readonly)\s+)*"
            r"record\s+(?:class\s+|struct\s+)?[A-Za-z_][A-Za-z0-9_]*",
            re.MULTILINE,
        ),
        "raw_string_literal": re.compile(r'"""'),
    }
    counts = {k: 0 for k in patterns}
    cs_files = sorted(scripts_dir.rglob("*.cs"))
    for cs in cs_files:
        txt = cs.read_text(encoding="utf-8", errors="replace")
        for key, regex in patterns.items():
            counts[key] += len(regex.findall(txt))
    return {"scanned_cs_files": len(cs_files), "counts": counts}


def build_assembly_dispositions(
    scripts_dir: Path,
    removed_dispositions: dict[str, str],
) -> list[dict[str, Any]]:
    """Build complete disposition inventory for all 51 `.asmdef` + `Assembly-CSharp` assemblies."""
    entries: list[dict[str, Any]] = []
    all_names = sorted(
        set(TIER1_ASSEMBLIES)
        | set(RETAINED_MIDDLEWARE_ASSEMBLIES)
        | set(TELEMETRY_ASSEMBLIES)
        | set(WINDOWS_ONLY_ASSEMBLIES)
        | set(UPM_ASSEMBLY_TO_PACKAGE)
        | set(UNUSED_OPTIONAL_ASSEMBLIES)
    )
    for name in all_names:
        asm_dir = scripts_dir / name
        cs_count = sum(1 for _ in asm_dir.rglob("*.cs")) if asm_dir.is_dir() else 0
        if name in TIER1_ASSEMBLIES:
            status = "retained_tier1"
        elif name in RETAINED_MIDDLEWARE_ASSEMBLIES:
            status = "retained_middleware"
        elif name in TELEMETRY_ASSEMBLIES:
            status = "retained_telemetry_disabled_via_guard"
        elif name in WINDOWS_ONLY_ASSEMBLIES:
            status = "retained_platform_gated_windows_only"
        else:
            status = removed_dispositions.get(name, "removed")
        entries.append(
            {
                "name": name,
                "disposition": status,
                "retained_in_assets_scripts": asm_dir.is_dir(),
                "retained_cs_files": cs_count,
            }
        )
    return entries


def main(argv: list[str] | None = None) -> int:
    """Execute Milestone 2 Unity project remediation pipeline idempotently."""
    args = parse_args(argv)
    log = LogBuffer(args.log_path)
    try:
        project_root = resolve_project_root(args.project_dir)
        assets_dir = project_root / "Assets"
        scripts_dir = assets_dir / "Scripts"
        packages_dir = project_root / "Packages"
        log.info(f"Preparing Unity project at {project_root}")

        referenced_counts = scan_referenced_script_guids(assets_dir)
        log.info(f"Scanned {len(referenced_counts)} unique referenced m_Script GUIDs across Assets/.")

        upm_remap = build_upm_guid_remap(
            scripts_dir,
            referenced_counts,
            args.docker_context,
            args.unity_image,
            log,
        )
        remap_stats = remap_yaml_script_guids(assets_dir, upm_remap, log)
        manifest_changed = update_packages_manifest(packages_dir, log)
        removed_dispositions = remove_replaced_script_directories(scripts_dir, log)
        asmdef_report = configure_asmdefs_and_plugins(project_root, log)
        defect_fixes = fix_decompilation_defects(scripts_dir, log)
        shim_fixes = apply_platform_shims(scripts_dir, log)

        post_counts = scan_referenced_script_guids(assets_dir)
        retained_guids: set[str] = set()
        for meta in scripts_dir.rglob("*.cs.meta"):
            gm = GUID_LINE_RE.search(meta.read_text(encoding="utf-8", errors="replace"))
            if gm:
                retained_guids.add(gm.group(1).lower())
        upm_new_guids = {v["new_guid"] for v in upm_remap.values()}
        still_unresolved = [
            g
            for g in post_counts
            if g not in retained_guids and g not in upm_new_guids
        ]

        cs8_audit = scan_csharp_gt8_markers(scripts_dir)
        dispositions = build_assembly_dispositions(scripts_dir, removed_dispositions)

        report = {
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "project_root": str(project_root),
            "packages_manifest_changed": manifest_changed,
            "upm_manifest_dependencies": UPM_MANIFEST_DEPENDENCIES,
            "upm_guid_remapping": {
                "mapped_unique_scripts": len(upm_remap),
                "yaml_files_modified": remap_stats["files_modified"],
                "m_script_references_rewritten": remap_stats["references_rewritten"],
            },
            "post_remap_unresolved_m_script_guids": {
                "count": len(still_unresolved),
                "guids": still_unresolved,
            },
            "asmdef_and_plugins": asmdef_report,
            "decompilation_defect_fixes": defect_fixes,
            "platform_shim_fixes": shim_fixes,
            "retained_csharp8_audit": cs8_audit,
            "assembly_dispositions_count": len(dispositions),
            "assembly_dispositions": dispositions,
        }
        args.report_path.parent.mkdir(parents=True, exist_ok=True)
        args.report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        log.info(
            f"Preparation complete: {cs8_audit['scanned_cs_files']} retained .cs files, "
            f"{len(still_unresolved)} non-retained/non-UPM m_Script GUIDs."
        )
        log.flush()
        return 0
    except Exception as exc:
        log.info(f"ERROR: {exc}")
        log.flush()
        raise


if __name__ == "__main__":
    raise SystemExit(main())
