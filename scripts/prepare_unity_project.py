#!/usr/bin/env python3
"""Prepare extracted I Am Fish Unity 2020.3.9f1 project for clean C# 8.0 compilation.

Purpose:
    Idempotently remediates C# 8.0 / Unity `2020.3.9f1` compilation blockers in
    the AssetRipper-extracted project (`generated/unity_project/`):
      1. Merges official Unity `2020.3.9f1` UPM packages into `Packages/manifest.json`,
         remaps all referenced scene/prefab/asset `m_Script` GUIDs from AssetRipper
         package scripts to official UPM `.cs.meta` GUIDs (with zero broken bindings),
         removes the unreferenced embedded HDRP package for the URP target, and removes
         duplicate UPM / unused optional script folders from `Assets/Scripts/`.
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
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from urp_tmp import DYNAMIC
from urp_io import configure_manifest, write_changed
from urp_camera_masks import restore_main_camera_volume_masks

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
    return write_changed(path, content)


def deterministic_guid(seed: str) -> str:
    """Generate a stable 32-hex Unity GUID from a deterministic string seed."""
    return hashlib.md5(f"iamfish:{seed}".encode("utf-8")).hexdigest()


def ensure_folder_meta(folder_path: Path, seed: str | None = None) -> bool:
    """Ensure a Unity folder `.meta` file exists with a deterministic GUID."""
    folder_path.mkdir(parents=True, exist_ok=True)
    meta_path = folder_path.parent / f"{folder_path.name}.meta"
    if meta_path.is_file():
        return False
    guid = deterministic_guid(seed or f"folder:{folder_path.name}")
    meta_text = (
        "fileFormatVersion: 2\n"
        f"guid: {guid}\n"
        "folderAsset: yes\n"
        "DefaultImporter:\n"
        "  externalObjects: {}\n"
        "  userData: \n"
        "  assetBundleName: \n"
        "  assetBundleVariant: \n"
    )
    write_changed(meta_path, meta_text)
    return True


def ensure_cs_with_meta(cs_path: Path, content: str) -> tuple[bool, str]:
    """Create/update a `.cs` script and ensure a deterministic `.cs.meta` exists."""
    cs_path.parent.mkdir(parents=True, exist_ok=True)
    guid = deterministic_guid(cs_path.name)
    meta_path = cs_path.with_suffix(".cs.meta")
    meta_created = False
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
        write_changed(meta_path, meta_text)
        meta_created = True
    changed = write_text_if_changed(cs_path, content)
    return (changed or meta_created), guid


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
            write_changed(yaml_path, new_text)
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
    merged = configure_manifest(data, UPM_MANIFEST_DEPENDENCIES)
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


def patch_graphics_settings_options(path: Path) -> bool:
    """Hide unsupported graphics rows and make option navigation safe for empty lists."""
    text = path.read_text(encoding="utf-8", errors="replace")
    marker = "// [iamfish-safe-graphics-options]"
    if marker not in text:
        setup_start = text.find("\tpublic void Setup(int value, UnityAction<int> callback, string[] options)")
        selected_start = text.find("\n\tprivate void SetSelected(int value)", setup_start)
        if setup_start < 0 or selected_start < 0:
            raise RuntimeError(f"Could not locate graphics option setup methods in {path}")
        setup = """\t// [iamfish-safe-graphics-options]
\tpublic void Setup(int value, UnityAction<int> callback, string[] options)
\t{
\t\t_callback = callback;
\t\t_options = options ?? new string[0];
\t\tfor (int i = 0; i < _options.Length; i++)
\t\t{
\t\t\tLeanTranslation translation = LeanLocalization.GetTranslation(_options[i]);
\t\t\tif (translation != null && !string.IsNullOrEmpty((string)translation.Data))
\t\t\t\t_options[i] = (string)translation.Data;
\t\t}
\t\tbool available = _options.Length > 0;
\t\tif (_prevBtn != null) _prevBtn.interactable = available;
\t\tif (_nextBtn != null) _nextBtn.interactable = available;
\t\tinteractable = available;
\t\t_initialised = available;
\t\tif (gameObject.activeSelf != available) gameObject.SetActive(available);
\t\tSetSelected(value);
\t}
"""
        text = text[:setup_start] + setup + text[selected_start:]

        selected_start = text.find("\tprivate void SetSelected(int value)")
        enable_start = text.find("\n\tprotected override void OnEnable()", selected_start)
        if selected_start < 0 or enable_start < 0:
            raise RuntimeError(f"Could not locate graphics option selection method in {path}")
        selected = """\tprivate void SetSelected(int value)
\t{
\t\tif (_options == null || _options.Length == 0)
\t\t{
\t\t\t_selectedIndex = -1;
\t\t\tif (_label != null) _label.text = string.Empty;
\t\t\treturn;
\t\t}
\t\t_selectedIndex = Mathf.Clamp(value, 0, _options.Length - 1);
\t\tif (_label != null) _label.text = _options[_selectedIndex];
\t}
"""
        text = text[:selected_start] + selected + text[enable_start:]

    for method_name in ("SelectPrevious", "SelectNext"):
        method_start = text.find(f"\tprivate void {method_name}()")
        if method_start < 0:
            raise RuntimeError(f"Could not locate {method_name} in {path}")
        brace = text.find("\n\t{\n", method_start)
        if brace < 0:
            raise RuntimeError(f"Could not locate {method_name} body in {path}")
        insertion = brace + len("\n\t{\n")
        empty_guard = "\t\tif (_options == null || _options.Length == 0) return;\n"
        if not text.startswith(empty_guard, insertion):
            text = text[:insertion] + empty_guard + text[insertion:]

    text = text.replace(
        "\t\t_prevBtn.onClick.AddListener(SelectPrevious);",
        "\t\tif (_prevBtn != null) _prevBtn.onClick.AddListener(SelectPrevious);",
    )
    text = text.replace(
        "\t\t_nextBtn.onClick.AddListener(SelectNext);",
        "\t\tif (_nextBtn != null) _nextBtn.onClick.AddListener(SelectNext);",
    )
    text = text.replace(
        "\t\t_prevBtn.onClick.RemoveAllListeners();",
        "\t\tif (_prevBtn != null) _prevBtn.onClick.RemoveAllListeners();",
    )
    text = text.replace(
        "\t\t_nextBtn.onClick.RemoveAllListeners();",
        "\t\tif (_nextBtn != null) _nextBtn.onClick.RemoveAllListeners();",
    )
    text = text.replace(
        "\t\t_label.text = _options[_selectedIndex];",
        "\t\tif (_label != null) _label.text = _options[_selectedIndex];",
    )
    text = text.replace("\t\t_label.text = text;", "\t\tif (_label != null) _label.text = text;")

    return write_text_if_changed(path, text)


PANEL_SELECTION_CHECK = (
    "\t\t/// <summary>A panel left visible behind a dialog must not keep the selection, or Enter presses its button again.</summary>\n"
    "\t\tprivate static bool IsBehindPanelOf(GameObject selectable)\n"
    "\t\t{\n"
    "\t\t\taPanel panel = selectable != null ? selectable.GetComponentInParent<aPanel>() : null;\n"
    "\t\t\treturn panel != null && !EventSystem.current.currentSelectedGameObject.transform.IsChildOf(panel.transform);\n"
    "\t\t}\n\n"
)


def patch_player_input_selection(path: Path) -> bool:
    """Keep keyboard navigation usable when Rewired classifies keyboard as MouseKeyboard."""
    return fix_text_replacements(
        path,
        [
            (
                "\t\t\t\tif (EventSystem.current != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tEventSystem.current.SetSelectedGameObject(null);\n"
                "\t\t\t\t}\n",
                "\t\t\t\tif (EventSystem.current != null && EventSystem.current.currentSelectedGameObject == null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tif (Shell.Instance.UIService.IsServiceReady())\n"
                "\t\t\t\t\t{\n"
                "\t\t\t\t\t\tResetSelectedGameobject();\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t\telse\n"
                "\t\t\t\t\t{\n"
                "\t\t\t\t\t\tResetSelectedGameobject(null);\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t}\n",
            ),
            (
                "\t\t\tif (CurrentControllerType != ControllerGeneralization.MouseKeyboard && EventSystem.current != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(selectable);\n"
                "\t\t\t}\n",
                "\t\t\tif (EventSystem.current != null &&\n"
                "\t\t\t\t(CurrentControllerType != ControllerGeneralization.MouseKeyboard ||\n"
                "\t\t\t\t EventSystem.current.currentSelectedGameObject == null ||\n"
                "\t\t\t\t !EventSystem.current.currentSelectedGameObject.activeInHierarchy ||\n"
                "\t\t\t\t IsBehindPanelOf(selectable)))\n"
                "\t\t\t{\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(selectable);\n"
                "\t\t\t}\n",
            ),
            (  # projects prepared before the panel check
                "\t\t\t\t !EventSystem.current.currentSelectedGameObject.activeInHierarchy))\n",
                "\t\t\t\t !EventSystem.current.currentSelectedGameObject.activeInHierarchy ||\n"
                "\t\t\t\t IsBehindPanelOf(selectable)))\n",
            ),
            (
                "\t\tpublic void SetDefaultSelectableGameobjectForScene(GameObject selectable)\n",
                PANEL_SELECTION_CHECK + "\t\tpublic void SetDefaultSelectableGameobjectForScene(GameObject selectable)\n",
            ),
        ],
    )


def patch_cutscene_pause_keyboard_selection(path: Path) -> bool:
    """Select the cutscene Skip button when the pause panel opens on keyboard."""
    return fix_text_replacements(
        path,
        [
            (
                "using UnityEngine;\n",
                "using UnityEngine;\nusing UnityEngine.EventSystems;\n",
            ),
            (
                "\t\tpublic override Constants.SceneType AllowedScenes => Constants.SceneType.Level | Constants.SceneType.Cutscene;\n\n"
                "\t\tprotected new void Start()\n",
                "\t\tpublic override Constants.SceneType AllowedScenes => Constants.SceneType.Level | Constants.SceneType.Cutscene;\n\n"
                "\t\tpublic override void Show(int panelInstanceID)\n"
                "\t\t{\n"
                "\t\t\tbase.Show(panelInstanceID);\n"
                "\t\t\tSelectSkipButton();\n"
                "\t\t}\n\n"
                "\t\tprotected override void FrameAfterShown()\n"
                "\t\t{\n"
                "\t\t\tbase.FrameAfterShown();\n"
                "\t\t\tSelectSkipButton();\n"
                "\t\t}\n\n"
                "\t\tprivate void SelectSkipButton()\n"
                "\t\t{\n"
                "\t\t\tif (_skipButton == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn;\n"
                "\t\t\t}\n"
                "\t\t\tShell.Instance.InputService.SetDefaultSelectableGameobjectForPanel(TypeAsString, _skipButton.gameObject);\n"
                "\t\t\tif (EventSystem.current != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(_skipButton.gameObject);\n"
                "\t\t\t}\n"
                "#if UNITY_EDITOR || DEVELOPMENT_BUILD\n"
                "\t\t\tDebug.Log($\"[CutScenePauseSelectionTrace] selected={_skipButton.gameObject.name} active={_skipButton.gameObject.activeInHierarchy}\");\n"
                "\t\t\tstring capturePath = Application.dataPath + \"/../cutscene-pause-runtime-\" + GetInstanceID() + \".png\";\n"
                "\t\t\tScreenCapture.CaptureScreenshot(capturePath);\n"
                "\t\t\tDebug.Log($\"[UIPanelCaptureTrace] panel={Type} path={capturePath} frame={Time.frameCount}\");\n"
                "#endif\n"
                "\t\t}\n\n"
                "\t\tprotected new void Start()\n",
            ),
        ],
    )


def patch_cutscene_model_destroyed_reference_guards(path: Path) -> bool:
    """Skip destroyed gameplay objects while a cutscene is cleaned up during shutdown."""
    return fix_text_replacements(
        path,
        [
            (
                "\t\t\tforeach (GameObject item in _gameplayObjectsToHide)\n"
                "\t\t\t{\n"
                "\t\t\t\titem.SetActive(value: false);\n"
                "\t\t\t}\n",
                "\t\t\tforeach (GameObject item in _gameplayObjectsToHide)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (item != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\titem.SetActive(value: false);\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n",
            ),
            (
                "\t\t\tforeach (GameObject item in _gameplayObjectsToHide)\n"
                "\t\t\t{\n"
                "\t\t\t\titem.SetActive(value: true);\n"
                "\t\t\t}\n",
                "\t\t\tforeach (GameObject item in _gameplayObjectsToHide)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (item != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\titem.SetActive(value: true);\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n",
            ),
            (
                "\t\t\tforeach (KeyValuePair<ParentConstraint, Transform> constrainedObjectsOriginalTransform in _constrainedObjectsOriginalTransforms)\n"
                "\t\t\t{\n"
                "\t\t\t\tTransform obj = constrainedObjectsOriginalTransform.Key.transform;\n"
                "\t\t\t\tTransform transform = constrainedObjectsOriginalTransform.Value.transform;\n"
                "\t\t\t\tobj.position = transform.position;\n"
                "\t\t\t\tobj.rotation = transform.rotation;\n"
                "\t\t\t\tobj.localScale = transform.localScale;\n"
                "\t\t\t}\n",
                "\t\t\tforeach (KeyValuePair<ParentConstraint, Transform> constrainedObjectsOriginalTransform in _constrainedObjectsOriginalTransforms)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (constrainedObjectsOriginalTransform.Key == null || constrainedObjectsOriginalTransform.Value == null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tcontinue;\n"
                "\t\t\t\t}\n"
                "\t\t\t\tTransform obj = constrainedObjectsOriginalTransform.Key.transform;\n"
                "\t\t\t\tTransform transform = constrainedObjectsOriginalTransform.Value.transform;\n"
                "\t\t\t\tobj.position = transform.position;\n"
                "\t\t\t\tobj.rotation = transform.rotation;\n"
                "\t\t\t\tobj.localScale = transform.localScale;\n"
                "\t\t\t}\n",
            ),
        ],
    )


def patch_ui_service_reload_after_preloader(path: Path) -> bool:
    """Keep global UI roots alive and reload additive UI if a preloader removed them."""
    return fix_text_replacements(
        path,
        [
            (
                '\t\tprivate const string UI_PANEL_GAMEOBJECT = "UI_Panels";\n',
                '\t\tprivate const string UI_PANEL_GAMEOBJECT = "UI_Panels";\n\n'
                '\t\tprivate const string UI_SCENE_NAME = "UIPanels";\n',
            ),
            (
                '\t\tprivate const string UI_HUD_GAMEOBJECT = "UI_Hud";\n',
                '\t\tprivate const string UI_HUD_GAMEOBJECT = "UI_Hud";\n\n'
                '\t\tprivate const string EVENT_SYSTEM_GAMEOBJECT = "EventSystem";\n\n'
                '\t\tprivate const string WATERMARK_ROOT_GAMEOBJECT = "WatermarkCanvas";\n',
            ),
            (
                "\t\tprivate Watermark _watermark;\n",
                "\t\tprivate Watermark _watermark;\n\n"
                "\t\tprivate bool _autoShowAfterSceneChange;\n\n"
                "\t\tprivate Constants.SceneType _sceneTypeToShow;\n",
            ),
            (
                "\t\t\telse\n"
                "\t\t\t{\n"
                "\t\t\t\t_panelManager?.Update();\n"
                "\t\t\t}\n"
                "\t\t}\n\n"
                "\t\tprivate bool ConfigureUI()\n",
                "\t\t\telse\n"
                "\t\t\t{\n"
                "\t\t\t\t_panelManager?.Update();\n"
                "\t\t\t}\n"
                "\t\t\tif (_serviceReady && _autoShowAfterSceneChange)\n"
                "\t\t\t{\n"
                "\t\t\t\t_hudManager.AutoShowOnSceneChange(_sceneTypeToShow);\n"
                "\t\t\t\t_autoShowAfterSceneChange = false;\n"
                "\t\t\t}\n"
                "\t\t}\n\n"
                "\t\tprivate bool ConfigureUI()\n",
            ),
            (
                "\t\t\t_watermark = Object.FindObjectOfType<Watermark>();\n",
                "\t\t\tPreserveGlobalUIRoots();\n"
                "\t\t\t_watermark = Object.FindObjectOfType<Watermark>();\n",
            ),
            (
                "\t\tprivate bool FindPanels()\n",
                "\t\tprivate void PreserveGlobalUIRoots()\n"
                "\t\t{\n"
                "\t\t\tPreserveGlobalUIRoot(UI_PANEL_GAMEOBJECT);\n"
                "\t\t\tPreserveGlobalUIRoot(UI_HUD_GAMEOBJECT);\n"
                "\t\t\tPreserveGlobalUIRoot(EVENT_SYSTEM_GAMEOBJECT);\n"
                "\t\t\tPreserveGlobalUIRoot(WATERMARK_ROOT_GAMEOBJECT);\n"
                "\t\t}\n\n"
                "\t\tprivate static void PreserveGlobalUIRoot(string gameObjectName)\n"
                "\t\t{\n"
                "\t\t\tGameObject root = GameObject.Find(gameObjectName);\n"
                "\t\t\tif (root != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tObject.DontDestroyOnLoad(root);\n"
                "\t\t\t}\n"
                "\t\t}\n\n"
                "\t\tprivate bool FindPanels()\n",
            ),
            (
                "\t\tpublic void SceneChange(IAFSceneManager.SceneLoadState state, Constants.SceneType sceneType)\n"
                "\t\t{\n"
                "\t\t\tswitch (state)\n"
                "\t\t\t{\n"
                "\t\t\tcase IAFSceneManager.SceneLoadState.LoadingTargetScene:\n"
                "\t\t\t\t_panelManager?.HideAllPanels();\n"
                "\t\t\t\t_hudManager?.HideAll();\n"
                "\t\t\t\tbreak;\n"
                "\t\t\tcase IAFSceneManager.SceneLoadState.Finished:\n"
                "\t\t\t\t_hudManager.AutoShowOnSceneChange(sceneType);\n"
                "\t\t\t\tbreak;\n"
                "\t\t\t}\n"
                "\t\t}\n",
                "\t\tpublic void SceneChange(IAFSceneManager.SceneLoadState state, Constants.SceneType sceneType)\n"
                "\t\t{\n"
                "\t\t\tswitch (state)\n"
                "\t\t\t{\n"
                "\t\t\tcase IAFSceneManager.SceneLoadState.LoadingPreloader:\n"
                "\t\t\t\t_panelManager?.HideAllPanels();\n"
                "\t\t\t\t_hudManager?.HideAll();\n"
                "\t\t\t\t_autoShowAfterSceneChange = false;\n"
                "\t\t\t\tbreak;\n"
                "\t\t\tcase IAFSceneManager.SceneLoadState.LoadingTargetScene:\n"
                "\t\t\t\tif (_serviceReady && _hudManager != null && _hudManager.IsRootAlive)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tbreak;\n"
                "\t\t\t\t}\n"
                "\t\t\t\t_panelManager = null;\n"
                "\t\t\t\t_hudManager = null;\n"
                "\t\t\t\t_watermark = null;\n"
                "\t\t\t\t_serviceReady = false;\n"
                "\t\t\t\t_uiSceneLoaded = false;\n"
                "\t\t\t\t_loadUIPanelOperation = SceneManager.LoadSceneAsync(UI_SCENE_NAME, LoadSceneMode.Additive);\n"
                "\t\t\t\tbreak;\n"
                "\t\t\tcase IAFSceneManager.SceneLoadState.Finished:\n"
                "\t\t\t\tif (_serviceReady)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_hudManager.AutoShowOnSceneChange(sceneType);\n"
                "\t\t\t\t}\n"
                "\t\t\t\telse\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_sceneTypeToShow = sceneType;\n"
                "\t\t\t\t\t_autoShowAfterSceneChange = true;\n"
                "\t\t\t\t}\n"
                "\t\t\t\tbreak;\n"
                "\t\t\t}\n"
                "\t\t}\n",
            ),
            (
                "\t\t\tcase IAFSceneManager.SceneLoadState.LoadingTargetScene:\n"
                "\t\t\t\t_panelManager = null;\n"
                "\t\t\t\t_hudManager = null;\n"
                "\t\t\t\t_watermark = null;\n"
                "\t\t\t\t_serviceReady = false;\n"
                "\t\t\t\t_uiSceneLoaded = false;\n"
                "\t\t\t\t_loadUIPanelOperation = SceneManager.LoadSceneAsync(UI_SCENE_NAME, LoadSceneMode.Additive);\n"
                "\t\t\t\tbreak;\n",
                "\t\t\tcase IAFSceneManager.SceneLoadState.LoadingTargetScene:\n"
                "\t\t\t\tif (_serviceReady && _hudManager != null && _hudManager.IsRootAlive)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tbreak;\n"
                "\t\t\t\t}\n"
                "\t\t\t\t_panelManager = null;\n"
                "\t\t\t\t_hudManager = null;\n"
                "\t\t\t\t_watermark = null;\n"
                "\t\t\t\t_serviceReady = false;\n"
                "\t\t\t\t_uiSceneLoaded = false;\n"
                "\t\t\t\t_loadUIPanelOperation = SceneManager.LoadSceneAsync(UI_SCENE_NAME, LoadSceneMode.Additive);\n"
                "\t\t\t\tbreak;\n",
            ),
        ],
    )


def patch_ui_hud_manager_root_liveness(path: Path) -> bool:
    """Expose whether the cached Unity HUD root has survived a scene change."""
    return fix_text_replacements(
        path,
        [
            (
                "\tprivate GameObject _hudParent;\n",
                "\tprivate GameObject _hudParent;\n\n"
                "\tpublic bool IsRootAlive => _hudParent != null;\n",
            )
        ],
    )


def _serialized_input_mapping_section(scene_text: str, section_name: str) -> tuple[int, int]:
    """Find one top-level Rewired UserData section in a serialized scene."""
    section = re.search(rf"(?m)^    {re.escape(section_name)}:[^\n]*\n", scene_text)
    if section is None:
        raise ValueError(f"serialized Rewired section {section_name!r} is missing")
    following = re.search(r"(?m)^    [A-Za-z_][A-Za-z0-9_]*:", scene_text[section.end():])
    end = section.end() + following.start() if following else len(scene_text)
    return section.start(), end


def restore_map_scene_input_mappings(assets_dir: Path) -> dict[str, Any]:
    """Restore MapScene's missing Rewired keyboard/mouse maps from Bootstrap."""
    bootstrap_path = assets_dir / "Scenes" / "Game" / "Bootstrap.unity"
    map_scene_path = assets_dir / "Scenes" / "Game" / "Menus" / "MapScene.unity"
    if not bootstrap_path.is_file() or not map_scene_path.is_file():
        raise FileNotFoundError(
            "Rewired input-map source or MapScene is missing: "
            f"{bootstrap_path} / {map_scene_path}"
        )

    bootstrap_text = bootstrap_path.read_text(encoding="utf-8", errors="replace")
    map_scene_text = map_scene_path.read_text(encoding="utf-8", errors="replace")
    if bootstrap_text.count("m_Name: Rewired Input Manager") != 1:
        raise ValueError(f"expected one Rewired Input Manager in {bootstrap_path}")
    if map_scene_text.count("m_Name: Rewired Input Manager") != 1:
        raise ValueError(f"expected one Rewired Input Manager in {map_scene_path}")

    updated = map_scene_text
    restored_sections: list[str] = []
    for section_name in ("keyboardMaps", "mouseMaps"):
        source_start, source_end = _serialized_input_mapping_section(bootstrap_text, section_name)
        target_start, target_end = _serialized_input_mapping_section(updated, section_name)
        source_section = bootstrap_text[source_start:source_end]
        if updated[target_start:target_end] != source_section:
            updated = updated[:target_start] + source_section + updated[target_end:]
            restored_sections.append(section_name)

    changed = write_text_if_changed(map_scene_path, updated)
    return {
        "source_scene": str(bootstrap_path.relative_to(assets_dir)),
        "target_scene": str(map_scene_path.relative_to(assets_dir)),
        "sections_restored": restored_sections,
        "files_modified": int(changed),
    }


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

    # 11. Hoist block-level `Type var = default;` declarations placed after used `IL_xxxx:` labels
    # (prevents `goto IL_xxxx;` from re-zeroing state-machine locals, e.g. ADictionary infinite loop).
    il_def_re = re.compile(
        r"^(\t+)([A-Za-z_][A-Za-z0-9_.<>?,\[\]*\s]*?)\s+(@?[A-Za-z_][A-Za-z0-9_]*)\s*=\s*default;\n$"
    )
    il_lbl_re = re.compile(r"^(\t+)(IL_[0-9a-fA-F]+):\s*\n$")
    skip_kw = {
        "return", "throw", "goto", "yield", "using", "await",
        "else", "case", "break", "continue", "new", "ref", "out", "in", "as", "is",
    }
    for p in sorted(rw_dir.rglob("*.cs")):
        rel = p.relative_to(rw_dir).as_posix()
        txt = p.read_text(encoding="utf-8", errors="replace")
        if "// [iamfish-rewired-il-hoisted]" in txt or "goto IL_" not in txt:
            continue
        lines = txt.splitlines(keepends=True)
        out_lines = list(lines)
        stack: list[tuple[int, str]] = []
        blocks: list[tuple[int, int, str]] = []
        for idx, line in enumerate(lines):
            if re.match(r"^\t+\{\n$", line):
                stack.append((idx, line[:-2]))
            elif re.match(r"^\t+\}", line) and stack:
                open_i, encl_ind = stack.pop()
                if open_i > 0 and lines[open_i - 1].strip().startswith(
                    ("namespace ", "class ", "struct ", "interface ", "enum ")
                ):
                    continue
                blocks.append((open_i, idx, encl_ind + "\t"))

        file_changed = False
        for open_i, close_i, body_ind in reversed(blocks):
            seen_used_lbl = False
            already_top: set[str] = set()
            candidates: list[tuple[int, str, str]] = []
            for k in range(open_i + 1, close_i):
                lk = out_lines[k]
                lm = il_lbl_re.match(lk)
                if lm and lm.group(1) == body_ind and f"goto {lm.group(2)};" in txt:
                    seen_used_lbl = True
                    continue
                dm = il_def_re.match(lk)
                if dm and dm.group(1) == body_ind:
                    typ, vname = dm.group(2), dm.group(3)
                    if typ.split()[0] in skip_kw or any(
                        tok in typ for tok in ("=", "(", ")", "=>", "+", "-", "!", "&", "|")
                    ):
                        continue
                    if seen_used_lbl:
                        candidates.append((k, typ, vname))
                    else:
                        already_top.add(vname)
            if not candidates:
                continue
            cand_indices = {c[0] for c in candidates}
            inits: list[str] = []
            for k, typ, vname in candidates:
                coll = False
                for m_idx in range(open_i + 1, close_i):
                    if m_idx == k or m_idx in cand_indices:
                        continue
                    m_decl = re.match(
                        r"^\t+([A-Za-z_][A-Za-z0-9_.<>?,\[\]*\s]*?)\s+"
                        + re.escape(vname)
                        + r"\b\s*(?:=|;)",
                        out_lines[m_idx],
                    )
                    if m_decl:
                        t0 = m_decl.group(1).strip().split()[0]
                        if t0 not in skip_kw and not any(
                            tok in m_decl.group(1) for tok in ("=", "(", ")", "=>", "+", "-", "!", "&", "|")
                        ):
                            coll = True
                            break
                if coll:
                    continue
                if vname not in already_top:
                    inits.append(f"{body_ind}{typ} {vname} = default;\n")
                    already_top.add(vname)
                out_lines[k] = f"{body_ind}// il-hoisted {vname}\n"
                file_changed = True
            if inits:
                out_lines[open_i] = out_lines[open_i] + "".join(inits)

        if file_changed:
            if write_text_if_changed(p, "// [iamfish-rewired-il-hoisted]\n" + "".join(out_lines)):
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


def remediate_urp_shared_components(scripts_dir: Path, log: LogBuffer) -> list[str]:
    """Keep serialized gameplay components available in URP and use URP lights."""
    modified: list[str] = []

    light_script = scripts_dir / "Assembly-CSharp" / "SetLightIntensityDistance.cs"
    light_source = '''using IAmFish.Core.Bootstrap;
using IAmFish.Fish;
using UnityEngine;

public class SetLightIntensityDistance : MonoBehaviour
{
    [SerializeField] private float _minIntensity;
    [SerializeField] private float _maxIntensity;
    [SerializeField] private float _minDistance;
    [SerializeField] private float _maxDistance;

    private float _distance;
    private float _intensityValue;
    private float _intensityDiff;
    private Light _light;
    private Transform _fish;

    private void Awake()
    {
        _light = GetComponent<Light>();
        if (_light == null)
        {
            Debug.LogWarning("SetLightIntensityDistance requires a Light component on " + gameObject.name);
            enabled = false;
            return;
        }

        _intensityDiff = _maxIntensity - _minIntensity;
        _fish = ResolveFishTransform();
        if (_fish != null)
        {
            CheckDistance();
        }
        else
        {
            _intensityValue = _minIntensity;
        }
        SetLightIntensity();
    }

    private void Update()
    {
        if (_light == null)
        {
            return;
        }
        if (_fish == null)
        {
            _fish = ResolveFishTransform();
        }
        if (_fish == null)
        {
            return;
        }

        CheckDistance();
        SetLightIntensity();
    }

    private Transform ResolveFishTransform()
    {
        Shell shell = Shell.Instance;
        if (shell == null || shell.LevelService == null)
        {
            return null;
        }
        FishController fish = shell.LevelService.CurrentFish;
        return fish != null ? fish.transform : null;
    }

    private void CheckDistance()
    {
        _distance = new Vector2(transform.position.x - _fish.position.x, transform.position.z - _fish.position.z).magnitude;
        if (_distance <= _minDistance)
        {
            _intensityValue = _minIntensity;
        }
        else if (_distance >= _maxDistance)
        {
            _intensityValue = _maxIntensity;
        }
        else
        {
            float t = Mathf.InverseLerp(_minDistance, _maxDistance, _distance);
            _intensityValue = _minIntensity + _intensityDiff * t;
        }
    }

    private void SetLightIntensity()
    {
        _light.intensity = _intensityValue;
    }
}
'''
    if light_script.is_file() and write_text_if_changed(light_script, light_source):
        modified.append("Assembly-CSharp/SetLightIntensityDistance.cs")

    translucent_script = scripts_dir / "Assembly-CSharp" / "TranslucentShadowRenderer.cs"
    translucent_source = '''using System;
using UnityEngine;
#if UNITY_PIPELINE_HDRP
using Unity.Mathematics;
using UnityEngine.Rendering.HighDefinition;
#endif

[ExecuteInEditMode]
public class TranslucentShadowRenderer : MonoBehaviour
{
    [Serializable]
    public struct RendererConfig
    {
        public Renderer Renderer;
        public SubRendererConfig[] SubRendererConfigs;
    }

    [Serializable]
    public struct SubRendererConfig
    {
        public bool ArbitraryWater;
        public bool RenderToColorBuffer;
        public float MinLight;
        public float CausticsMultiplier;
        public float CausticsPower;
    }

#if UNITY_PIPELINE_HDRP
    public float3 Center;
    public float3 LightSpaceMin { get; set; }
    public float3 LightSpaceMax { get; set; }
    public OrientedBBox OrientedBBox { get; set; }
#else
    public Vector3 Center;
#endif
    public float Radius;
    public RendererConfig[] RendererConfigs;
    public bool ShadowIsVisible { get; set; }

    private void OnEnable()
    {
#if UNITY_PIPELINE_HDRP
        TranslucentShadowManager.Instance?.Add(this);
#endif
    }

    private void OnDisable()
    {
#if UNITY_PIPELINE_HDRP
        TranslucentShadowManager.Instance?.Remove(this);
#endif
    }

    private void OnValidate()
    {
#if UNITY_PIPELINE_HDRP
        TranslucentShadowManager.Instance?.MarkDirty();
#endif
    }

    private void OnDrawGizmos()
    {
#if UNITY_PIPELINE_HDRP
        Gizmos.DrawWireSphere(transform.TransformPoint((Vector3)Center), Radius);
#else
        Gizmos.DrawWireSphere(transform.TransformPoint(Center), Radius);
#endif
    }
}
'''
    if translucent_script.is_file() and write_text_if_changed(translucent_script, translucent_source):
        modified.append("Assembly-CSharp/TranslucentShadowRenderer.cs")

    pipe_camera_script = scripts_dir / "Assembly-CSharp" / "PipeCamFollowSpline.cs"
    if pipe_camera_script.is_file():
        pipe_source = pipe_camera_script.read_text(encoding="utf-8", errors="replace")
        set_trigger_method = '''\tprivate void SetTriggerPositions()
\t{
\t\tCurvySplineSegment firstPoint = _pipeSpline != null ? _pipeSpline.FirstVisibleControlPoint : null;
\t\tCurvySplineSegment lastPoint = _pipeSpline != null ? _pipeSpline.LastVisibleControlPoint : null;
\t\tif (_startTrigger == null || _endTrigger == null || firstPoint == null || lastPoint == null)
\t\t{
\t\t\tDebug.LogWarning("PipeCamFollowSpline cannot auto-place triggers because its spline or trigger references are missing on " + gameObject.name);
\t\t\treturn;
\t\t}
\t\t_startTrigger.transform.position = firstPoint.transform.position;
\t\t_endTrigger.transform.position = lastPoint.transform.position;
\t}'''
        method_pattern = re.compile(r"(?ms)^\tprivate void SetTriggerPositions\(\)\n\t\{.*?^\t\}")
        updated_pipe_source, replacements = method_pattern.subn(lambda _match: set_trigger_method, pipe_source, count=1)
        if replacements and write_text_if_changed(pipe_camera_script, updated_pipe_source):
            modified.append("Assembly-CSharp/PipeCamFollowSpline.cs")

    log.info(f"URP shared gameplay component ports applied ({len(modified)} files modified).")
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
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
#if UNITY_PIPELINE_HDRP
using UnityEngine.Rendering.HighDefinition;
#endif

public class FallbackGraphicsSettings : IGraphicsSettings
{
\tprivate const string Prefix = "iamfish.urp.graphics.";
\tprivate static readonly string[] DisplayModeOptions = { "fish.settings.screen.fullscreen", "fish.settings.screen.windowed" };
\tprivate static readonly string[] TextureQualityOptions = { "fish.settings.display.graphics.high", "fish.settings.display.graphics.mid", "fish.settings.display.graphics.low" };
\tprivate static readonly string[] FrameRateOptions = { "30", "60", "90", "120" };
\tprivate static readonly string[] ShadowOptions = { "fish.settings.display.graphics.low", "fish.settings.display.graphics.mid", "fish.settings.display.graphics.high" };
\tprivate Resolution[] _resolutions = new Resolution[0];
\tprivate string[] _resolutionOptions = new string[0];
\tprivate string[] _qualityOptions = new string[0];

\tpublic void Initialise()
\t{
\t\tRefreshOptions();
\t\tLoadGraphicsSettings();
\t\tApplyNonHdrpSettings();
\t}

\tprivate void RefreshOptions()
\t{
\t\tResolution[] available = Screen.resolutions;
\t\tvar resolutions = new List<Resolution>();
\t\tif (available != null)
\t\t{
\t\t\tforeach (Resolution resolution in available)
\t\t\t{
\t\t\t\tif (resolution.width >= 1280 && resolution.height >= 720 &&
\t\t\t\t\t!resolutions.Exists(item => item.width == resolution.width && item.height == resolution.height))
\t\t\t\t\tresolutions.Add(resolution);
\t\t\t}
\t\t}
\t\tif (resolutions.Count == 0)
\t\t\tresolutions.Add(Screen.currentResolution);
\t\t_resolutions = resolutions.ToArray();
\t\t_resolutionOptions = new string[_resolutions.Length];
\t\tfor (int i = 0; i < _resolutions.Length; i++)
\t\t\t_resolutionOptions[i] = _resolutions[i].width + " x " + _resolutions[i].height;

\t\t_qualityOptions = QualitySettings.names;
\t\tif (_qualityOptions == null || _qualityOptions.Length == 0)
\t\t\t_qualityOptions = new[] { "Default" };
\t}

\tpublic void LoadGraphicsSettings()
\t{
\t\tif (PlayerPrefs.HasKey(Prefix + "quality"))
\t\t\tQualitySettings.SetQualityLevel(Mathf.Clamp(PlayerPrefs.GetInt(Prefix + "quality"), 0, _qualityOptions.Length - 1), true);
\t\tif (PlayerPrefs.HasKey(Prefix + "texture"))
\t\t\tQualitySettings.masterTextureLimit = Mathf.Clamp(PlayerPrefs.GetInt(Prefix + "texture"), 0, TextureQualityOptions.Length - 1);
\t\tif (PlayerPrefs.HasKey(Prefix + "vsync"))
\t\t\tQualitySettings.vSyncCount = Mathf.Clamp(PlayerPrefs.GetInt(Prefix + "vsync"), 0, 1);
\t\tif (PlayerPrefs.HasKey(Prefix + "fps"))
\t\t\tApplication.targetFrameRate = Mathf.Clamp(PlayerPrefs.GetInt(Prefix + "fps"), 30, 120);
\t\telse if (Application.targetFrameRate < 30)
\t\t\tApplication.targetFrameRate = 60;
\t\tif (PlayerPrefs.HasKey(Prefix + "shadows"))
\t\t\tQualitySettings.shadowCascades = new[] { 0, 2, 4 }[Mathf.Clamp(PlayerPrefs.GetInt(Prefix + "shadows"), 0, 2)];
\t\tif (PlayerPrefs.HasKey(Prefix + "mode"))
\t\t\tScreen.fullScreenMode = PlayerPrefs.GetInt(Prefix + "mode") == 0 ? FullScreenMode.FullScreenWindow : FullScreenMode.Windowed;
\t\tif (PlayerPrefs.HasKey(Prefix + "resolution"))
\t\t\tSetResolution(PlayerPrefs.GetInt(Prefix + "resolution"));
\t}

\tpublic void SaveGraphicsSettings()
\t{
\t\tPlayerPrefs.SetInt(Prefix + "quality", QualitySettings.GetQualityLevel());
\t\tPlayerPrefs.SetInt(Prefix + "texture", QualitySettings.masterTextureLimit);
\t\tPlayerPrefs.SetInt(Prefix + "vsync", QualitySettings.vSyncCount);
\t\tPlayerPrefs.SetInt(Prefix + "fps", Application.targetFrameRate);
\t\tPlayerPrefs.SetInt(Prefix + "shadows", CascadeIndex(QualitySettings.shadowCascades));
\t\tPlayerPrefs.SetInt(Prefix + "mode", Screen.fullScreenMode == FullScreenMode.Windowed ? 1 : 0);
\t\tPlayerPrefs.SetInt(Prefix + "resolution", CurrentResolutionIndex());
\t\tPlayerPrefs.Save();
\t}

\tpublic void ApplyNonHdrpSettings() { }

\tpublic void ApplyFrameSettings(HDAdditionalCameraData cameraData) { }

\tpublic void ApplyVolumeSettings(Volume[] sceneVolumes) { }

\tpublic bool IsSettingSupported(GraphicsService.SettingOption setting)
\t{
\t\tswitch (setting)
\t\t{
\t\tcase GraphicsService.SettingOption.resolution:
\t\tcase GraphicsService.SettingOption.displayMode:
\t\tcase GraphicsService.SettingOption.vSync:
\t\tcase GraphicsService.SettingOption.targetFrameRate:
\t\tcase GraphicsService.SettingOption.textureQuality:
\t\tcase GraphicsService.SettingOption.qualityLevel:
\t\tcase GraphicsService.SettingOption.shadowsCascadeCount:
\t\t\treturn true;
\t\tdefault:
\t\t\treturn false;
\t\t}
\t}

\tpublic void ChangeSetting(GraphicsService.SettingOption setting, object value)
\t{
\t\tswitch (setting)
\t\t{
\t\tcase GraphicsService.SettingOption.resolution:
\t\t\tSetResolution((int)value);
\t\t\tbreak;
\t\tcase GraphicsService.SettingOption.displayMode:
\t\t\tScreen.fullScreenMode = (int)value == 0 ? FullScreenMode.FullScreenWindow : FullScreenMode.Windowed;
\t\t\tbreak;
\t\tcase GraphicsService.SettingOption.vSync:
\t\t\tQualitySettings.vSyncCount = Mathf.Clamp(Convert.ToInt32(value), 0, 1);
\t\t\tbreak;
\t\tcase GraphicsService.SettingOption.targetFrameRate:
\t\t\tApplication.targetFrameRate = Mathf.Clamp((int)value, 30, 120);
\t\t\tbreak;
\t\tcase GraphicsService.SettingOption.textureQuality:
\t\t\tQualitySettings.masterTextureLimit = Mathf.Clamp((int)value, 0, TextureQualityOptions.Length - 1);
\t\t\tbreak;
\t\tcase GraphicsService.SettingOption.qualityLevel:
\t\t\tQualitySettings.SetQualityLevel(Mathf.Clamp((int)value, 0, _qualityOptions.Length - 1), true);
\t\t\tbreak;
\t\tcase GraphicsService.SettingOption.shadowsCascadeCount:
\t\t\tQualitySettings.shadowCascades = new[] { 0, 2, 4 }[Mathf.Clamp((int)value, 0, 2)];
\t\t\tbreak;
\t\tdefault:
\t\t\treturn;
\t\t}
\t\tSaveGraphicsSettings();
\t}

\tprivate void SetResolution(int index)
\t{
\t\tif (_resolutions == null || _resolutions.Length == 0)
\t\t\tRefreshOptions();
\t\tindex = Mathf.Clamp(index, 0, _resolutions.Length - 1);
\t\tResolution resolution = _resolutions[index];
\t\tScreen.SetResolution(resolution.width, resolution.height, Screen.fullScreenMode, resolution.refreshRate);
\t}

\tprivate int CurrentResolutionIndex()
\t{
\t\tint width = Screen.width;
\t\tint height = Screen.height;
\t\tfor (int i = 0; i < _resolutions.Length; i++)
\t\t\tif (_resolutions[i].width == width && _resolutions[i].height == height) return i;
\t\treturn 0;
\t}

\tprivate static int CascadeIndex(int cascades)
\t{
\t\treturn cascades >= 4 ? 2 : cascades >= 2 ? 1 : 0;
\t}

\tpublic void RestoreDefaultSettings()
\t{
\t\tPlayerPrefs.DeleteKey(Prefix + "quality");
\t\tPlayerPrefs.DeleteKey(Prefix + "texture");
\t\tPlayerPrefs.DeleteKey(Prefix + "vsync");
\t\tPlayerPrefs.DeleteKey(Prefix + "fps");
\t\tPlayerPrefs.DeleteKey(Prefix + "shadows");
\t\tPlayerPrefs.DeleteKey(Prefix + "mode");
\t\tPlayerPrefs.DeleteKey(Prefix + "resolution");
\t\tQualitySettings.SetQualityLevel(Mathf.Clamp(1, 0, _qualityOptions.Length - 1), true);
\t\tQualitySettings.masterTextureLimit = 0;
\t\tQualitySettings.vSyncCount = 0;
\t\tApplication.targetFrameRate = 60;
\t\tQualitySettings.shadowCascades = 2;
\t\tScreen.fullScreenMode = FullScreenMode.FullScreenWindow;
\t\tSetResolution(CurrentResolutionIndex());
\t\tSaveGraphicsSettings();
\t}

\tpublic string[] GetGraphicOptions(GraphicsService.SettingOption setting)
\t{
\t\tswitch (setting)
\t\t{
\t\tcase GraphicsService.SettingOption.resolution: return _resolutionOptions;
\t\tcase GraphicsService.SettingOption.displayMode: return DisplayModeOptions;
\t\tcase GraphicsService.SettingOption.qualityLevel: return _qualityOptions;
\t\tcase GraphicsService.SettingOption.textureQuality: return TextureQualityOptions;
\t\tcase GraphicsService.SettingOption.targetFrameRate: return FrameRateOptions;
\t\tcase GraphicsService.SettingOption.shadowsCascadeCount: return ShadowOptions;
\t\tdefault: return new string[0];
\t\t}
\t}

\tpublic object GetSetting(GraphicsService.SettingOption setting)
\t{
\t\tswitch (setting)
\t\t{
\t\tcase GraphicsService.SettingOption.resolution: return CurrentResolutionIndex();
\t\tcase GraphicsService.SettingOption.displayMode: return Screen.fullScreenMode == FullScreenMode.Windowed ? 1 : 0;
\t\tcase GraphicsService.SettingOption.vSync: return QualitySettings.vSyncCount;
\t\tcase GraphicsService.SettingOption.targetFrameRate: return Application.targetFrameRate;
\t\tcase GraphicsService.SettingOption.textureQuality: return Mathf.Clamp(QualitySettings.masterTextureLimit, 0, TextureQualityOptions.Length - 1);
\t\tcase GraphicsService.SettingOption.qualityLevel: return Mathf.Clamp(QualitySettings.GetQualityLevel(), 0, _qualityOptions.Length - 1);
\t\tcase GraphicsService.SettingOption.shadowsCascadeCount: return CascadeIndex(QualitySettings.shadowCascades);
\t\tcase GraphicsService.SettingOption.ssao:
\t\tcase GraphicsService.SettingOption.ssr:
\t\tcase GraphicsService.SettingOption.stopNaN: return false;
\t\tdefault: return 0;
\t\t}
\t}
}
"""


OLD_STEAMWORKS_GUARD = "!DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)"
STEAMWORKS_GUARD = "!DISABLESTEAMWORKS && (UNITY_STANDALONE_WIN || UNITY_EDITOR_WIN || STEAMWORKS_NET)"
WWISE_NATIVE_GUARD = "!UNITY_STANDALONE_LINUX && !UNITY_EDITOR_LINUX && (UNITY_STANDALONE_WIN || UNITY_ANDROID || UNITY_SWITCH)"

IAMFISH_URP_SETUP_CS = """// [iamfish-urp-editor-helper]
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text.RegularExpressions;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;

public static class IamFishUrpSetup
{
\tprivate const string PipelinePath = "Assets/Settings/URP_PipelineAsset.asset";
\tprivate const string RendererPath = "Assets/Settings/URP_ForwardRenderer.asset";
\tprivate const string PackageRendererPath = "Packages/com.unity.render-pipelines.universal/Runtime/Data/ForwardRendererData.asset";

\t[MenuItem("I Am Fish/Rendering/Configure URP")]
\tpublic static void ConfigureUrp()
\t{
\t\tDirectory.CreateDirectory("Assets/Settings");
\t\tInitializeMaterialUpgradeVersion();

\t\tvar rendererData = AssetDatabase.LoadAssetAtPath<ForwardRendererData>(RendererPath);
\t\tif (rendererData == null)
\t\t{
\t\t\tvar packageTemplate = AssetDatabase.LoadAssetAtPath<ForwardRendererData>(PackageRendererPath);
\t\t\trendererData = ScriptableObject.CreateInstance<ForwardRendererData>();
\t\t\tif (packageTemplate != null)
\t\t\t{
\t\t\t\tEditorUtility.CopySerialized(packageTemplate, rendererData);
\t\t\t}
\t\t\trendererData.name = "URP_ForwardRenderer";
\t\t\tAssetDatabase.CreateAsset(rendererData, RendererPath);
\t\t}
\t\tInstallEnvironment(rendererData);
\t\tReloadRendererResources(rendererData);

\t\tvar pipelineAsset = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>(PipelinePath);
\t\tif (pipelineAsset == null)
\t\t{
\t\t\tpipelineAsset = UniversalRenderPipelineAsset.Create(rendererData);
\t\t\tpipelineAsset.name = "URP_PipelineAsset";
\t\t\tAssetDatabase.CreateAsset(pipelineAsset, PipelinePath);
\t\t}
\t\tConfigurePipelineAsset(pipelineAsset, rendererData);
\t\tif (GraphicsSettings.defaultRenderPipeline != pipelineAsset) GraphicsSettings.defaultRenderPipeline = pipelineAsset;

\t\tint originalQuality = QualitySettings.GetQualityLevel();
\t\tstring[] qualityLevels = QualitySettings.names;
\t\tfor (int index = 0; index < qualityLevels.Length; index++)
\t\t{
\t\t\tQualitySettings.SetQualityLevel(index, false);
\t\t\tif (QualitySettings.renderPipeline != pipelineAsset) QualitySettings.renderPipeline = pipelineAsset;
\t\t}
\t\tif (qualityLevels.Length > 0)
\t\t{
\t\t\tQualitySettings.SetQualityLevel(Mathf.Clamp(originalQuality, 0, qualityLevels.Length - 1), false);
\t\t}

\t\tConfigureSceneCameras();

\t\tAssetDatabase.SaveAssets();
\t\tDebug.Log("[IamFishUrpSetup] Configured URP pipeline, renderer resources, migrated camera data, quality levels, and material upgrade version.");
\t}


    private static void InstallEnvironment(ForwardRendererData renderer)
    {
        const string folder = "Assets/IamFish/ExperimentalFog/";
        Shader shader = AssetDatabase.LoadAssetAtPath<Shader>(folder + "IamFishHeightFog.shader");
        if (shader == null) throw new InvalidOperationException("Missing environment shader");
        var feature = renderer.rendererFeatures.Find(f => f is IamFish.Rendering.IamFishHeightFogFeature);
        if (feature == null)
        {
            foreach (var item in AssetDatabase.LoadAllAssetsAtPath(RendererPath))
                if (item is IamFish.Rendering.IamFishHeightFogFeature existing) feature = existing;
            if (feature == null)
            {
                feature = ScriptableObject.CreateInstance<IamFish.Rendering.IamFishHeightFogFeature>();
                feature.name = "IamFishHeightFog";
                AssetDatabase.AddObjectToAsset(feature, renderer);
            }
            renderer.rendererFeatures.Add(feature);
            EditorUtility.SetDirty(renderer);
        }
        var serialized = new SerializedObject(feature);
        var prop = serialized.FindProperty("shader");
        if (prop.objectReferenceValue != shader)
        {
            prop.objectReferenceValue = shader;
            serialized.ApplyModifiedPropertiesWithoutUndo();
        }
        if (!feature.isActive)
        {
            feature.SetActive(true);
            EditorUtility.SetDirty(feature);
        }
        InstallUpperLayers(renderer);
    }

    // On OpenGL ES the layered shader draws its upper layers in a second pass (scripts/urp_opaque.py). All of them are
    // drawn together, after the opaque objects, because changing the program for each object is slow.
    private static void InstallUpperLayers(ForwardRendererData renderer)
    {
        const string name = "IamFishUpperLayers";
        var feature = renderer.rendererFeatures.Find(f => f != null && f.name == name) as UnityEngine.Experimental.Rendering.Universal.RenderObjects;
        if (feature == null)
        {
            feature = ScriptableObject.CreateInstance<UnityEngine.Experimental.Rendering.Universal.RenderObjects>();
            feature.name = name;
            AssetDatabase.AddObjectToAsset(feature, renderer);
            renderer.rendererFeatures.Add(feature);
        }
        feature.settings.passTag = name;
        feature.settings.Event = RenderPassEvent.AfterRenderingOpaques;
        feature.settings.filterSettings.RenderQueueType = UnityEngine.Experimental.Rendering.Universal.RenderQueueType.Opaque;
        feature.settings.filterSettings.LayerMask = -1;
        feature.settings.filterSettings.PassNames = new[] { name };
        feature.Create();
        EditorUtility.SetDirty(feature);
        EditorUtility.SetDirty(renderer);
    }

    private sealed class CameraVolumeMaskIndex
    {
        public readonly Dictionary<long, int> ByLocalFileId = new Dictionary<long, int>();
        public readonly Dictionary<string, int> ByUniqueName = new Dictionary<string, int>();
        public readonly Dictionary<string, HashSet<int>> MasksByName = new Dictionary<string, HashSet<int>>();
        public readonly HashSet<string> NamesWithHdrpData = new HashSet<string>();
    }

    private static void ConfigureSceneCameras()
    {
        string originalScenePath = SceneManager.GetActiveScene().path;
        string projectRoot = Directory.GetParent(Application.dataPath).FullName;
        int configuredCameras = 0;
        int enabledPostProcessing = 0;
        int preservedVolumeMasks = 0;
        int defaultVolumeMasks = 0;
        int removedHdrpCameraComponents = 0;
        int removedMissingHdrpComponents = 0;
        int unresolvedMissingComponents = 0;
        foreach (EditorBuildSettingsScene buildScene in EditorBuildSettings.scenes)
        {
            string sceneFilePath = Path.Combine(projectRoot, buildScene.path);
            if (!buildScene.enabled || string.IsNullOrEmpty(buildScene.path) || !File.Exists(sceneFilePath))
            {
                continue;
            }

            string yaml = File.ReadAllText(sceneFilePath);
            // The structural pass already validates every linked camera-data mask.
            if (!yaml.Contains("guid: 23c1ce4fb46143f46bc5cb5224c934f6") &&
                !yaml.Contains("m_RenderPostProcessing: 0") &&
                (!yaml.Contains("m_TagString: MainCamera") || yaml.Contains("guid: a79441f348de89743a2939f4d699eac1")))
                continue;
            CameraVolumeMaskIndex masks = ReadCameraVolumeMasks(yaml);
            Scene scene = EditorSceneManager.OpenScene(buildScene.path, OpenSceneMode.Single);
            bool sceneChanged = false;
            foreach (Camera camera in UnityEngine.Object.FindObjectsOfType<Camera>(true))
            {
                if (camera == null || camera.gameObject.scene != scene)
                {
                    continue;
                }

                GlobalObjectId globalId = GlobalObjectId.GetGlobalObjectIdSlow(camera.gameObject);
                long localFileId = unchecked((long)globalId.targetObjectId);
                bool isMainCamera = camera.CompareTag("MainCamera");
                bool hasHdrpCameraData = masks.ByLocalFileId.ContainsKey(localFileId)
                    || masks.NamesWithHdrpData.Contains(camera.gameObject.name);
                int missingComponents = 0;
                var hdrpCameraComponents = new List<Component>();
                foreach (Component component in camera.gameObject.GetComponents<Component>())
                {
                    if (component == null)
                    {
                        missingComponents++;
                    }
                    else if (component.GetType().Name == "HDAdditionalCameraData")
                    {
                        hdrpCameraComponents.Add(component);
                        hasHdrpCameraData = true;
                    }
                }
                if (!isMainCamera && !hasHdrpCameraData)
                {
                    continue;
                }

                UniversalAdditionalCameraData existingCameraData = camera.GetComponent<UniversalAdditionalCameraData>();
                UniversalAdditionalCameraData cameraData = existingCameraData != null
                    ? existingCameraData
                    : camera.GetUniversalAdditionalCameraData();
                bool hasVolumeMask = masks.ByLocalFileId.TryGetValue(localFileId, out int volumeMask);
                if (!hasVolumeMask && masks.ByUniqueName.TryGetValue(camera.gameObject.name, out volumeMask))
                {
                    hasVolumeMask = true;
                }
                if (!hasVolumeMask && existingCameraData != null)
                {
                    volumeMask = existingCameraData.volumeLayerMask.value;
                    hasVolumeMask = true;
                }
                if (hasVolumeMask)
                {
                    preservedVolumeMasks++;
                }
                else
                {
                    volumeMask = 1; // URP's Default-layer mask.
                    defaultVolumeMasks++;
                    Debug.LogWarning("[IamFishUrpSetup] No serialized HDRP/URP volume mask found for camera " + camera.name + " in " + buildScene.path + "; using Default layer.");
                }
                if (existingCameraData == null || cameraData.volumeLayerMask.value != volumeMask || !cameraData.renderPostProcessing)
                {
                    cameraData.volumeLayerMask = volumeMask;
                    cameraData.renderPostProcessing = true;
                    EditorUtility.SetDirty(cameraData);
                    sceneChanged = true;
                }
                configuredCameras++;
                enabledPostProcessing++;

                foreach (Component component in hdrpCameraComponents)
                {
                    UnityEngine.Object.DestroyImmediate(component, true);
                    removedHdrpCameraComponents++;
                    sceneChanged = true;
                }
                if (hasHdrpCameraData && missingComponents > 0)
                {
                    unresolvedMissingComponents += missingComponents;
                    Debug.LogWarning("[IamFishUrpSetup] Kept " + missingComponents + " missing component(s) on migrated camera " + camera.name + " in " + buildScene.path + " to avoid removing unrelated scripts.");
                }
            }

            if (sceneChanged)
            {
                EditorSceneManager.MarkSceneDirty(scene);
                EditorSceneManager.SaveScene(scene);
            }
        }

        if (!string.IsNullOrEmpty(originalScenePath) && File.Exists(Path.Combine(projectRoot, originalScenePath)))
        {
            EditorSceneManager.OpenScene(originalScenePath, OpenSceneMode.Single);
        }
        Debug.Log("[IamFishUrpSetup] Configured " + configuredCameras + " URP camera(s), enabled post-processing on " + enabledPostProcessing + ", preserved " + preservedVolumeMasks + " Volume mask(s), used Default for " + defaultVolumeMasks + ", removed " + removedHdrpCameraComponents + " HDRP camera component(s) and " + removedMissingHdrpComponents + " isolated missing component(s); unresolved missing components=" + unresolvedMissingComponents + ".");
    }

    private static CameraVolumeMaskIndex ReadCameraVolumeMasks(string yaml)
    {
        var result = new CameraVolumeMaskIndex();
        var namesById = new Dictionary<string, string>();
        var gameObjectPattern = new Regex("(?ms)^--- !u!1 &(?<id>-?\\\\d+)\\\\nGameObject:\\\\n(?<body>.*?)(?=^--- !u!|\\\\z)");
        foreach (Match match in gameObjectPattern.Matches(yaml))
        {
            string body = match.Groups["body"].Value;
            Match name = Regex.Match(body, "(?m)^  m_Name: (.*)$");
            if (name.Success)
            {
                namesById[match.Groups["id"].Value] = name.Groups[1].Value.Trim();
            }
        }

        var componentPattern = new Regex("(?ms)^--- !u!114 &-?\\\\d+\\\\nMonoBehaviour:\\\\n(?<body>.*?)(?=^--- !u!|\\\\z)");
        foreach (Match match in componentPattern.Matches(yaml))
        {
            string body = match.Groups["body"].Value;
            bool isHdrpCameraData = body.Contains("guid: 23c1ce4fb46143f46bc5cb5224c934f6");
            bool isUrpCameraData = body.Contains("guid: a79441f348de89743a2939f4d699eac1");
            if (!isHdrpCameraData && !isUrpCameraData)
            {
                continue;
            }
            Match gameObject = Regex.Match(body, "(?m)^  m_GameObject: \\\\{fileID: (-?\\\\d+)\\\\}$");
            if (!gameObject.Success || !namesById.TryGetValue(gameObject.Groups[1].Value, out string cameraName))
            {
                continue;
            }
            if (isHdrpCameraData)
            {
                result.NamesWithHdrpData.Add(cameraName);
            }
            Match bits = Regex.Match(body, "(?ms)^  (?:m_)?[vV]olumeLayerMask:\\\\s*\\\\n\\\\s*serializedVersion: \\\\d+\\\\s*\\\\n\\\\s*m_Bits: (\\\\d+)");
            if (!bits.Success)
            {
                continue;
            }

            long localFileId = long.Parse(gameObject.Groups[1].Value);
            int volumeMask = int.Parse(bits.Groups[1].Value);
            result.ByLocalFileId[localFileId] = volumeMask;
            if (!result.MasksByName.TryGetValue(cameraName, out HashSet<int> nameMasks))
            {
                nameMasks = new HashSet<int>();
                result.MasksByName[cameraName] = nameMasks;
            }
            nameMasks.Add(volumeMask);
        }
        foreach (KeyValuePair<string, HashSet<int>> pair in result.MasksByName)
        {
            if (pair.Value.Count == 1)
            {
                foreach (int mask in pair.Value)
                {
                    result.ByUniqueName[pair.Key] = mask;
                }
            }
        }
        return result;
    }

\tprivate static void ConfigurePipelineAsset(UniversalRenderPipelineAsset pipelineAsset, ForwardRendererData rendererData)
\t{
\t\tvar serialized = new SerializedObject(pipelineAsset);
\t\tSetBool(serialized, "m_RequireDepthTexture", true);
\t\tSetBool(serialized, "m_RequireOpaqueTexture", true);
\t\tSetBool(serialized, "m_SupportsHDR", true);
\t\t// HDRP grades before tonemapping. The low range mode clips first, and the tone pass needs HDR values.
\t\tvar grading = serialized.FindProperty("m_ColorGradingMode");
\t\tif (grading != null) grading.intValue = (int)ColorGradingMode.HighDynamicRange;
\t\tvar rendererList = serialized.FindProperty("m_RendererDataList");
\t\tif (rendererList != null && rendererList.isArray && rendererList.arraySize == 0)
\t\t{
\t\t\trendererList.arraySize = 1;
\t\t\trendererList.GetArrayElementAtIndex(0).objectReferenceValue = rendererData;
\t\t\tvar defaultIndex = serialized.FindProperty("m_DefaultRendererIndex");
\t\t\tif (defaultIndex != null) defaultIndex.intValue = 0;
\t\t}
\t\tserialized.ApplyModifiedPropertiesWithoutUndo();
\t\t
\t}

\tprivate static void SetBool(SerializedObject serialized, string propertyName, bool value)
\t{
\t\tvar property = serialized.FindProperty(propertyName);
\t\tif (property != null && property.propertyType == SerializedPropertyType.Boolean && property.boolValue != value)
\t\t{
\t\t\tproperty.boolValue = value;
\t\t}
\t}

\tprivate static void ReloadRendererResources(ForwardRendererData rendererData)
\t{
\t\tvar method = typeof(ScriptableRendererData).GetMethod("InternalCreateRenderer", BindingFlags.Instance | BindingFlags.NonPublic);
\t\tif (method == null)
\t\t{
\t\t\tthrow new InvalidOperationException("URP ScriptableRendererData.InternalCreateRenderer was not found.");
\t\t}
\t\tstring before = EditorJsonUtility.ToJson(rendererData);
\t\tmethod.Invoke(rendererData, null);
\t\tif (before != EditorJsonUtility.ToJson(rendererData)) EditorUtility.SetDirty(rendererData);
\t}

\tprivate static void InitializeMaterialUpgradeVersion()
\t{
\t\tType settingsType = null;
\t\tType postprocessorType = null;
\t\tforeach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
\t\t{
\t\t\tsettingsType = assembly.GetType("UnityEditor.Rendering.Universal.UniversalProjectSettings", false);
\t\t\tpostprocessorType = assembly.GetType("UnityEditor.Rendering.Universal.MaterialPostprocessor", false);
\t\t\tif (settingsType != null && postprocessorType != null) break;
\t\t}
\t\tif (settingsType == null || postprocessorType == null)
\t\t{
\t\t\tthrow new InvalidOperationException("URP material-upgrader types were not found in the loaded editor assemblies.");
\t\t}

\t\tvar upgraders = postprocessorType.GetField("k_Upgraders", BindingFlags.Static | BindingFlags.NonPublic);
\t\tvar version = settingsType.GetProperty("materialVersionForUpgrade", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
\t\tvar save = settingsType.GetMethod("Save", BindingFlags.Static | BindingFlags.NonPublic);
\t\tvar upgraderArray = upgraders == null ? null : upgraders.GetValue(null) as Array;
\t\tif (upgraderArray == null || version == null || save == null)
\t\t{
\t\t\tthrow new InvalidOperationException("URP material-upgrader settings API was incomplete.");
\t\t}
\t\tif ((int)version.GetValue(null, null) >= upgraderArray.Length) return;
\t\tversion.SetValue(null, upgraderArray.Length, null);
\t\tsave.Invoke(null, null);
\t}
}
"""


IAMFISH_LINUX_BUILD_CS = """using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEngine;
using UnityEngine.Rendering;

public static class IamFishLinuxBuild
{
\tpublic static void BuildLinuxPlayer()
\t{
\t\ttry
\t\t{
\t\t\tstring[] args = Environment.GetCommandLineArgs();
\t\t\tstring outputPath = null;
\t\t\tbool development = true;
\t\t\tbool disableBurst = false;
\t\t\tstring scenesFilter = null;

\t\t\tfor (int i = 0; i < args.Length; i++)
\t\t\t{
\t\t\t\tif (args[i] == "-iamfishBuildOutput" && i + 1 < args.Length)
\t\t\t\t{
\t\t\t\t\toutputPath = Path.GetFullPath(args[++i]);
\t\t\t\t}
\t\t\t\telse if (args[i] == "-iamfishDevelopment")
\t\t\t\t{
\t\t\t\t\tdevelopment = true;
\t\t\t\t}
\t\t\t\telse if (args[i] == "-iamfishRelease")
\t\t\t\t{
\t\t\t\t\tdevelopment = false;
\t\t\t\t}
\t\t\t\telse if (args[i] == "-iamfishDisableBurst")
\t\t\t\t{
\t\t\t\t\tdisableBurst = true;
\t\t\t\t}
\t\t\t\telse if (args[i] == "-iamfishBuildScenes" && i + 1 < args.Length)
\t\t\t\t{
\t\t\t\t\tscenesFilter = args[++i];
\t\t\t\t}
\t\t\t}

\t\t\tif (outputPath != "/work/build_out/IAmFish.x86_64")
\t\t\t{
\t\t\t\tthrow new InvalidOperationException("Use the managed Linux build wrapper.");
\t\t\t}
\t\t\tstring outputDir = Path.GetDirectoryName(outputPath);
\t\t\tif (!string.IsNullOrEmpty(outputDir))
\t\t\t{
\t\t\t\tDirectory.CreateDirectory(outputDir);
\t\t\t}

\t\t\tvar allScenes = new List<string>();
\t\t\tforeach (EditorBuildSettingsScene scene in EditorBuildSettings.scenes)
\t\t\t{
\t\t\t\tif (scene != null && scene.enabled && !string.IsNullOrEmpty(scene.path))
\t\t\t\t{
\t\t\t\t\tallScenes.Add(scene.path);
\t\t\t\t}
\t\t\t}
\t\t\tvar scenes = new List<string>();
\t\t\tif (string.IsNullOrWhiteSpace(scenesFilter) || string.Equals(scenesFilter.Trim(), "all", StringComparison.OrdinalIgnoreCase))
\t\t\t{
\t\t\t\tscenes.AddRange(allScenes);
\t\t\t}
\t\t\telse
\t\t\t{
\t\t\t\tforeach (string tok in scenesFilter.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries))
\t\t\t\t{
\t\t\t\t\tif (int.TryParse(tok.Trim(), out int idx) && idx >= 0 && idx < allScenes.Count)
\t\t\t\t\t{
\t\t\t\t\t\tscenes.Add(allScenes[idx]);
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}
\t\t\tif (scenes.Count == 0)
\t\t\t{
\t\t\t\tDebug.LogError("[IamFishLinuxBuild] No enabled scenes in EditorBuildSettings.scenes.");
\t\t\t\tEditorApplication.Exit(1);
\t\t\t\treturn;
\t\t\t}

\t\t\tIamFishUrpSetup.ConfigureUrp();

\t\t\tif (EditorUserBuildSettings.activeBuildTarget != BuildTarget.StandaloneLinux64)
\t\t\t{
\t\t\t\tEditorUserBuildSettings.SwitchActiveBuildTarget(BuildTargetGroup.Standalone, BuildTarget.StandaloneLinux64);
\t\t\t}

\t\t\tif (PlayerSettings.GetScriptingBackend(BuildTargetGroup.Standalone) != ScriptingImplementation.Mono2x)
\t\t\t{
\t\t\t\tPlayerSettings.SetScriptingBackend(BuildTargetGroup.Standalone, ScriptingImplementation.Mono2x);
\t\t\t}
\t\t\tif (PlayerSettings.GetApiCompatibilityLevel(BuildTargetGroup.Standalone) != ApiCompatibilityLevel.NET_4_6)
\t\t\t{
\t\t\t\tPlayerSettings.SetApiCompatibilityLevel(BuildTargetGroup.Standalone, ApiCompatibilityLevel.NET_4_6);
\t\t\t}
\t\t\tif (PlayerSettings.GetUseDefaultGraphicsAPIs(BuildTarget.StandaloneLinux64))
\t\t\t{
\t\t\t\tPlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.StandaloneLinux64, false);
\t\t\t}
\t\t\tGraphicsDeviceType[] currentApis = PlayerSettings.GetGraphicsAPIs(BuildTarget.StandaloneLinux64);
\t\t\tif (currentApis == null || currentApis.Length != 1 || currentApis[0] != GraphicsDeviceType.Vulkan)
\t\t\t{
\t\t\t\tPlayerSettings.SetGraphicsAPIs(BuildTarget.StandaloneLinux64, new[] { GraphicsDeviceType.Vulkan });
\t\t\t}

\t\t\tif (disableBurst)
\t\t\t{
\t\t\t\tDebug.Log("[IamFishLinuxBuild] Burst AOT disable requested via -iamfishDisableBurst.");
\t\t\t}

\t\t\tDebug.Log($"[IamFishLinuxBuild] Building StandaloneLinux64 -> {outputPath} (scenes={scenes.Count}, development={development})");

\t\t\tvar options = new BuildPlayerOptions
\t\t\t{
\t\t\t\tscenes = scenes.ToArray(),
\t\t\t\tlocationPathName = outputPath,
\t\t\t\ttarget = BuildTarget.StandaloneLinux64,
\t\t\t\ttargetGroup = BuildTargetGroup.Standalone,
\t\t\t\toptions = development ? BuildOptions.Development : BuildOptions.None,
\t\t\t\textraScriptingDefines = new[] { "DISABLESTEAMWORKS" }
\t\t\t};

\t\t\tBuildReport report = BuildPipeline.BuildPlayer(options);
\t\t\tBuildSummary summary = report.summary;
\t\t\tDebug.Log($"[IamFishLinuxBuild] BuildSummary result={summary.result} totalErrors={summary.totalErrors} totalWarnings={summary.totalWarnings} totalSize={summary.totalSize} outputPath={summary.outputPath}");
\t\t\tif (summary.totalErrors > 0 && report.steps != null)
\t\t\t{
\t\t\t\tforeach (BuildStep step in report.steps)
\t\t\t\t{
\t\t\t\t\tif (step.messages == null)
\t\t\t\t\t{
\t\t\t\t\t\tcontinue;
\t\t\t\t\t}
\t\t\t\t\tforeach (BuildStepMessage msg in step.messages)
\t\t\t\t\t{
\t\t\t\t\t\tif (msg.type == LogType.Error || msg.type == LogType.Exception || msg.type == LogType.Assert)
\t\t\t\t\t\t{
\t\t\t\t\t\t\tif (summary.result == BuildResult.Succeeded)
\t\t\t\t\t\t\t{
\t\t\t\t\t\t\t\tDebug.LogWarning($"[IamFishLinuxBuild] BuildStepDiagnostic step={step.name} type={msg.type}: {msg.content}");
\t\t\t\t\t\t\t}
\t\t\t\t\t\t\telse
\t\t\t\t\t\t\t{
\t\t\t\t\t\t\t\tDebug.LogError($"[IamFishLinuxBuild] BuildStepError step={step.name} type={msg.type}: {msg.content}");
\t\t\t\t\t\t\t}
\t\t\t\t\t\t}
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}

\t\t\tint exitCode = summary.result == BuildResult.Succeeded ? 0 : 1;
\t\t\tEditorApplication.Exit(exitCode);
\t\t}
\t\tcatch (Exception ex)
\t\t{
\t\t\tDebug.LogError($"[IamFishLinuxBuild] Unhandled build exception: {ex}");
\t\t\tEditorApplication.Exit(1);
\t\t}
\t}
}
"""

LINUX_SMOKE_TEST_RUNNER_CS = """using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using IAmFish.Core.Services;
using IAmFish.Input;
using Rewired;
using TMPro;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;

namespace IAmFish.Core.Bootstrap
{
\tpublic class LinuxSmokeTestRunner : MonoBehaviour
\t{
\t\tprivate const float BootTimeoutSeconds = 300f;
\t\tprivate const int MaxExceptionSamples = 25;

\t\tprivate static LinuxSmokeTestRunner _instance;
\t\tprivate static string _scenesSpec = "all";

\t\tpublic static bool IsSmokeTestActive => _instance != null;
\t\tpublic static bool IsSceneTraversalActive { get; private set; }

\t\tprivate static int _dllNotFoundCount;
\t\tprivate static int _nullReferenceCount;
\t\tprivate static int _exceptionsCount;
\t\tprivate static readonly List<string> _exceptionSamples = new List<string>();
\t\tprivate static readonly HashSet<int> _observedBootSceneIndices = new HashSet<int>();
\t\tprivate static readonly HashSet<string> _observedBootSceneNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
\t\tprivate static readonly HashSet<int> _observedStepSceneIndices = new HashSet<int>();

\t\t[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
\t\tprivate static void InitOnCommandLine()
\t\t{
\t\t\tstring[] args = Environment.GetCommandLineArgs();
\t\t\tbool enabled = false;
\t\t\tbool uiTest = false;
\t\t\t_scenesSpec = "all";

\t\t\tfor (int i = 0; i < args.Length; i++)
\t\t\t{
\t\t\t\tif (args[i] == "-iamfish-smoke-test")
\t\t\t\t{
\t\t\t\t\tenabled = true;
\t\t\t\t}
\t\t\t\telse if (args[i] == "-iamfish-ui-test")
\t\t\t\t{
\t\t\t\t\tuiTest = true;
\t\t\t\t}
\t\t\t\telse if (args[i].StartsWith("-iamfish-smoke-scenes=", StringComparison.Ordinal))
\t\t\t\t{
\t\t\t\t\t_scenesSpec = args[i].Substring("-iamfish-smoke-scenes=".Length);
\t\t\t\t}
\t\t\t\telse if (args[i] == "-iamfish-smoke-scenes" && i + 1 < args.Length)
\t\t\t\t{
\t\t\t\t\t_scenesSpec = args[++i];
\t\t\t\t}
\t\t\t}

\t\t\tif (uiTest)
\t\t\t{
\t\t\t\tApplication.backgroundLoadingPriority = UnityEngine.ThreadPriority.High;
\t\t\t\tDebug.Log("[UIFlowTest] Background loading priority=High");
\t\t\t}

\t\t\tif (!enabled || _instance != null)
\t\t\t{
\t\t\t\treturn;
\t\t\t}

\t\t\t_dllNotFoundCount = 0;
\t\t\t_nullReferenceCount = 0;
\t\t\t_exceptionsCount = 0;
\t\t\t_exceptionSamples.Clear();
\t\t\t_observedBootSceneIndices.Clear();
\t\t\t_observedBootSceneNames.Clear();
\t\t\t_observedStepSceneIndices.Clear();

\t\t\tApplication.logMessageReceived += HandleLogMessage;
\t\t\tSceneManager.sceneLoaded += HandleSceneLoaded;

\t\t\tvar go = new GameObject("LinuxSmokeTestRunner");
\t\t\tDontDestroyOnLoad(go);
\t\t\t_instance = go.AddComponent<LinuxSmokeTestRunner>();
\t\t}

\t\tprivate static void HandleLogMessage(string condition, string stackTrace, LogType type)
\t\t{
\t\t\tstring combined = string.IsNullOrEmpty(stackTrace) ? condition : (condition + "\\n" + stackTrace);
\t\t\tbool isDllNotFound = combined.IndexOf("DllNotFoundException", StringComparison.OrdinalIgnoreCase) >= 0;
\t\t\tbool isNullRef = combined.IndexOf("NullReferenceException", StringComparison.OrdinalIgnoreCase) >= 0;

\t\t\tif (isDllNotFound)
\t\t\t{
\t\t\t\t_dllNotFoundCount++;
\t\t\t}
\t\t\tif (isNullRef)
\t\t\t{
\t\t\t\t_nullReferenceCount++;
\t\t\t}
\t\t\tif (type == LogType.Exception)
\t\t\t{
\t\t\t\t_exceptionsCount++;
\t\t\t}

\t\t\tif ((type == LogType.Exception || isDllNotFound || isNullRef) && _exceptionSamples.Count < MaxExceptionSamples)
\t\t\t{
\t\t\t\t_exceptionSamples.Add($"[{type}] {condition}");
\t\t\t}
\t\t}

\t\tprivate static void HandleSceneLoaded(Scene scene, LoadSceneMode mode)
\t\t{
\t\t\tif (scene.buildIndex >= 0)
\t\t\t{
\t\t\t\t_observedBootSceneIndices.Add(scene.buildIndex);
\t\t\t\t_observedStepSceneIndices.Add(scene.buildIndex);
\t\t\t}
\t\t\tif (!string.IsNullOrEmpty(scene.name))
\t\t\t{
\t\t\t\t_observedBootSceneNames.Add(scene.name);
\t\t\t}
\t\t}

\t\tprivate void Start()
\t\t{
\t\t\tStartCoroutine(RunSmokeSuite());
\t\t}

\t\tprivate void OnDestroy()
\t\t{
\t\t\tif (_instance == this)
\t\t\t{
\t\t\t\tApplication.logMessageReceived -= HandleLogMessage;
\t\t\t\tSceneManager.sceneLoaded -= HandleSceneLoaded;
\t\t\t\t_instance = null;
\t\t\t}
\t\t}

\t\tprivate IEnumerator RunSmokeSuite()
\t\t{
\t\t\tApplication.backgroundLoadingPriority = UnityEngine.ThreadPriority.High;
\t\t\tQualitySettings.vSyncCount = 0;
\t\t\tDebug.Log($"[SmokeTest] START scenes={_scenesSpec}");

\t\t\tfloat startTime = Time.realtimeSinceStartup;
\t\t\tbool bootReady = false;
\t\t\twhile (Time.realtimeSinceStartup - startTime < BootTimeoutSeconds)
\t\t\t{
\t\t\t\tif (IsBootReady())
\t\t\t\t{
\t\t\t\t\tbootReady = true;
\t\t\t\t\tbreak;
\t\t\t\t}
\t\t\t\tyield return null;
\t\t\t}

\t\t\t// Allow a couple of frames and wait for DefaultLoadingScreen / IAFSceneManager async unload to finish cleanly.
\t\t\tfor (int i = 0; i < 5; i++)
\t\t\t{
\t\t\t\tyield return null;
\t\t\t}
\t\t\tyield return WaitForSceneTransitionsToSettle(30f);

\t\t\tstring rpName = GraphicsSettings.currentRenderPipeline != null ? GraphicsSettings.currentRenderPipeline.GetType().Name : "None";
\t\t\tDebug.Log($"[SmokeTest] GRAPHICS deviceType={SystemInfo.graphicsDeviceType} deviceName={SystemInfo.graphicsDeviceName} vendor={SystemInfo.graphicsDeviceVendor} version={SystemInfo.graphicsDeviceVersion} rp={rpName}");

\t\t\tGraphicsDeviceType expectedDevice = Application.platform == RuntimePlatform.Android
\t\t\t\t? GraphicsDeviceType.OpenGLES3 : GraphicsDeviceType.Vulkan;
\t\t\tbool graphicsOk = SystemInfo.graphicsDeviceType == expectedDevice
\t\t\t\t&& !string.IsNullOrEmpty(SystemInfo.graphicsDeviceName)
\t\t\t\t&& SystemInfo.graphicsDeviceName.IndexOf("llvmpipe", StringComparison.OrdinalIgnoreCase) < 0
\t\t\t\t&& SystemInfo.graphicsDeviceName.IndexOf("null", StringComparison.OrdinalIgnoreCase) < 0
\t\t\t\t&& rpName == "UniversalRenderPipelineAsset";
\t\t\tforeach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
\t\t\t{
\t\t\t\tif (assembly.GetName().Name.StartsWith("Unity.RenderPipelines.HighDefinition", StringComparison.Ordinal))
\t\t\t\t\tDebug.LogWarning("[SmokeTest] HDRP_DEPENDENCY " + assembly.GetName().Name);
\t\t\t}

\t\t\tTransitionProbe.Run(Environment.GetEnvironmentVariable("IAMFISH_CAPTURE_DIR"));
\t\t\tbool localPlatformOk = CheckLocalPlatform();
\t\t\tbool telemetryOk = CheckTelemetryService();
\t\t\tbool fallbackGfxOk = CheckFallbackGraphicsSettings();
\t\t\tbool rewiredOk = CheckRewired();
\t\t\tbool tmpFontsOk = CheckTmpFonts();

\t\t\tDebug.Log($"[SmokeTest] SHIM LocalPlatform={(localPlatformOk ? "OK" : "FAIL")}");
\t\t\tDebug.Log($"[SmokeTest] SHIM TelemetryService={(telemetryOk ? "OK" : "FAIL")}");
\t\t\tDebug.Log($"[SmokeTest] SHIM FallbackGraphicsSettings={(fallbackGfxOk ? "OK" : "FAIL")}");
\t\t\tDebug.Log($"[SmokeTest] SHIM Rewired={(rewiredOk ? "OK" : "FAIL")} isReady={ReInput.isReady}");

\t\t\tbool shimsOk = localPlatformOk && telemetryOk && fallbackGfxOk && rewiredOk;

\t\t\tint totalScenes = SceneManager.sceneCountInBuildSettings;
\t\t\tList<int> requestedIndices = ResolveRequestedScenes(_scenesSpec, totalScenes);
\t\t\tvar verifiedIndices = new HashSet<int>();

\t\t\t// Verify boot-managed scenes (0=Bootstrap, 3=UIPanels, 4=DefaultLoadingScreen, 1=MainMenuEnvironment) without reloading Bootstrap.
\t\t\tforeach (int idx in requestedIndices)
\t\t\t{
\t\t\t\tif (idx == 0 || idx == 1 || idx == 3 || idx == 4)
\t\t\t\t{
\t\t\t\t\tstring sceneName = GetBuildSceneName(idx);
\t\t\t\t\tbool seen = _observedBootSceneIndices.Contains(idx) || _observedBootSceneNames.Contains(sceneName) || SceneManager.GetSceneByBuildIndex(idx).isLoaded;
\t\t\t\t\tif (idx == 3 && !seen && Shell.Instance != null && Shell.Instance.UIService != null)
\t\t\t\t\t{
\t\t\t\t\t\tseen = Shell.Instance.UIService.IsServiceReady();
\t\t\t\t\t}
\t\t\t\t\tif (seen)
\t\t\t\t\t{
\t\t\t\t\t\tverifiedIndices.Add(idx);
\t\t\t\t\t\tDebug.Log($"[SmokeTest] SCENE_LOADED index={idx} name={sceneName} mode=boot");
\t\t\t\t\t\tyield return SceneProbe.Capture(sceneName);
\t\t\t\t\t}
\t\t\t\t\telse
\t\t\t\t\t{
\t\t\t\t\t\tDebug.LogError($"[SmokeTest] SCENE_FAILED index={idx} name={sceneName} reason=not_observed_at_boot");
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}

\t\t\t// Sequentially load remaining requested build scenes.
\t\t\tIsSceneTraversalActive = true;
\t\t\tforeach (int idx in requestedIndices)
\t\t\t{
\t\t\t\tif (idx == 0 || idx == 1 || idx == 3 || idx == 4)
\t\t\t\t{
\t\t\t\t\tcontinue;
\t\t\t\t}

\t\t\t\tstring sceneName = GetBuildSceneName(idx);
\t\t\t\tyield return WaitForSceneTransitionsToSettle(30f);
\t\t\t\t_observedStepSceneIndices.Clear();
\t\t\t\tTime.timeScale = 1f;
\t\t\t\tAsyncOperation op = SceneManager.LoadSceneAsync(idx, LoadSceneMode.Single);
\t\t\t\tif (op == null)
\t\t\t\t{
\t\t\t\t\tDebug.LogError($"[SmokeTest] SCENE_FAILED index={idx} name={sceneName} reason=null_async_op");
\t\t\t\t\tcontinue;
\t\t\t\t}

\t\t\t\top.priority = 100;
\t\t\t\tDebug.Log($"[SmokeTest] SCENE_LOADING index={idx} name={sceneName}");
\t\t\t\twhile (!op.isDone)
\t\t\t\t{
\t\t\t\t\tyield return null;
\t\t\t\t}

\t\t\t\tTime.timeScale = 1f;
\t\t\t\tfor (int f = 0; f < 5; f++)
\t\t\t\t{
\t\t\t\t\tyield return null;
\t\t\t\t}

\t\t\t\tScene loadedScene = SceneManager.GetSceneByBuildIndex(idx);
\t\t\t\tif (loadedScene.isLoaded || _observedStepSceneIndices.Contains(idx))
\t\t\t\t{
\t\t\t\t\tverifiedIndices.Add(idx);
\t\t\t\t\tDebug.Log($"[SmokeTest] SCENE_LOADED index={idx} name={sceneName} mode=single");
\t\t\t\t\tyield return SceneProbe.Capture(sceneName);
\t\t\t\t\t// Scene-specific UI and its fallback fonts can differ from boot.
\t\t\t\t\tbool sceneFontsOk = CheckTmpFonts();
\t\t\t\t\ttmpFontsOk = tmpFontsOk && sceneFontsOk;
\t\t\t\t\tDebug.Log($"[SmokeTest] SCENE_TMP index={idx} name={sceneName} status={(sceneFontsOk ? "OK" : "FAIL")}");
\t\t\t\t}
\t\t\t\telse
\t\t\t\t{
\t\t\t\t\tDebug.LogError($"[SmokeTest] SCENE_FAILED index={idx} name={sceneName} reason=not_loaded_after_async");
\t\t\t\t}

\t\t\t\tyield return WaitForSceneTransitionsToSettle(30f);
\t\t\t\tyield return Resources.UnloadUnusedAssets();
\t\t\t\tGC.Collect();
\t\t\t}
\t\t\tIsSceneTraversalActive = false;

\t\t\tbool scenesOk = requestedIndices.Count > 0 && verifiedIndices.Count == requestedIndices.Count;
\t\t\tbool passed = bootReady && graphicsOk && shimsOk && tmpFontsOk && scenesOk
\t\t\t\t&& _dllNotFoundCount == 0 && _nullReferenceCount == 0 && _exceptionsCount == 0;

\t\t\tDebug.Log($"[SmokeTest] SUMMARY status={(passed ? "PASSED" : "FAILED")} bootReady={bootReady} graphicsOk={graphicsOk} shimsOk={shimsOk} tmpFontsOk={tmpFontsOk} scenesLoaded={verifiedIndices.Count}/{requestedIndices.Count} dllNotFound={_dllNotFoundCount} nullRef={_nullReferenceCount} exceptions={_exceptionsCount}");

\t\t\tfor (int i = 0; i < _exceptionSamples.Count; i++)
\t\t\t{
\t\t\t\tDebug.LogError($"[SmokeTest] EXCEPTION_SAMPLE[{i}] {_exceptionSamples[i]}");
\t\t\t}

\t\t\tint exitCode = passed ? 0 : 1;
\t\t\tyield return new WaitForSecondsRealtime(ReadHoldSeconds());
\t\t\tApplication.Quit(exitCode);
\t\t\tyield return null;
\t\t}

\t\tprivate static IEnumerator WaitForSceneTransitionsToSettle(float timeoutSeconds)
\t\t{
\t\t\tfloat waitStart = Time.realtimeSinceStartup;
\t\t\twhile (Time.realtimeSinceStartup - waitStart < timeoutSeconds)
\t\t\t{
\t\t\t\tbool loadingScreenLoaded = SceneManager.GetSceneByName("DefaultLoadingScreen").isLoaded;
\t\t\t\tbool shellLoading = Shell.Instance != null && Shell.Instance.SceneManager != null && Shell.Instance.SceneManager.IsSceneLoading;
\t\t\t\tif (!loadingScreenLoaded && !shellLoading)
\t\t\t\t{
\t\t\t\t\tyield break;
\t\t\t\t}
\t\t\t\tyield return null;
\t\t\t}
\t\t}

\t\tprivate static bool IsBootReady()
\t\t{
\t\t\tif (Shell.Instance == null || !Shell.Instance.IsInitialised)
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (Shell.Instance.UIService == null || !Shell.Instance.UIService.IsServiceReady())
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (Shell.Instance.GraphicsService == null || !Shell.Instance.GraphicsService.IsServiceReady())
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (Shell.Instance.SceneManager == null || Shell.Instance.SceneManager.IsSceneLoading)
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tScene mainMenu = SceneManager.GetSceneByName("MainMenuEnvironment");
\t\t\tif (!mainMenu.isLoaded)
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\treturn Time.timeScale > 0f;
\t\t}

\t\tprivate static bool CheckLocalPlatform()
\t\t{
\t\t\tif (Shell.Instance == null || Shell.Instance.PlatformService == null || !Shell.Instance.PlatformService.IsServiceReady())
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tFieldInfo field = typeof(PlatformService).GetField("_platform", BindingFlags.NonPublic | BindingFlags.Instance);
\t\t\tobject impl = field != null ? field.GetValue(Shell.Instance.PlatformService) : null;
\t\t\treturn impl is LocalPlatform lp && lp.PlatformName == "Local Platform" && Shell.Instance.PlatformService.GetUsername() == "Player";
\t\t}

\t\tprivate static bool CheckTelemetryService()
\t\t{
\t\t\tif (Shell.Instance == null || Shell.Instance.TelemetryService == null)
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tbool isStub = typeof(TelemetryService).GetField("_telemetry", BindingFlags.NonPublic | BindingFlags.Static) == null;
\t\t\treturn isStub && Shell.Instance.TelemetryService.ServiceErrorCode == 10300;
\t\t}

\t\tprivate static bool CheckFallbackGraphicsSettings()
\t\t{
\t\t\tif (Shell.Instance == null || Shell.Instance.GraphicsService == null || !Shell.Instance.GraphicsService.IsServiceReady())
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tFieldInfo field = typeof(GraphicsService).GetField("_graphicsSettings", BindingFlags.NonPublic | BindingFlags.Instance);
\t\t\tobject impl = field != null ? field.GetValue(Shell.Instance.GraphicsService) : null;
\t\t\t// Android and Switch have their own settings and input classes, installed after this file (hence the names).
\t\t\tbool known = impl is FallbackGraphicsSettings || (impl != null && impl.GetType().Name == "HandheldGraphicsSettings");
\t\t\tif (!known || Shell.Instance.GraphicsService.GetPCSettings() != null)
\t\t\t{
\t\t\t\treturn false;
\t\t\t}
\t\t\tGraphicsService.SettingOption[] dropdownSettings =
\t\t\t{
\t\t\t\tGraphicsService.SettingOption.resolution,
\t\t\t\tGraphicsService.SettingOption.displayMode,
\t\t\t\tGraphicsService.SettingOption.targetFrameRate,
\t\t\t\tGraphicsService.SettingOption.textureQuality,
\t\t\t\tGraphicsService.SettingOption.qualityLevel,
\t\t\t\tGraphicsService.SettingOption.shadowsCascadeCount
\t\t\t};
\t\t\tint supported = 0;
\t\t\tforeach (GraphicsService.SettingOption setting in dropdownSettings)
\t\t\t{
\t\t\t\tif (!Shell.Instance.GraphicsService.IsSettingSupported(setting)) continue;
\t\t\t\tsupported++;
\t\t\t\tstring[] options = Shell.Instance.GraphicsService.GetGraphicOptions(setting);
\t\t\t\tif (options == null || options.Length == 0)
\t\t\t\t{
\t\t\t\t\tDebug.LogError("[SmokeTest] GRAPHICS_OPTION_EMPTY " + setting);
\t\t\t\t\treturn false;
\t\t\t\t}
\t\t\t}
\t\t\tbool navigationOk = CheckGraphicsOptionNavigation();
\t\t\tDebug.Log("[SmokeTest] GRAPHICS_OPTIONS supportedDropdowns=" + supported + " navigation=" + (navigationOk ? "OK" : "FAIL"));
\t\t\treturn navigationOk;
\t\t}

\t\tprivate static bool CheckGraphicsOptionNavigation()
\t\t{
\t\t\tGameObject host = new GameObject("Linux graphics option navigation probe");
\t\t\thost.SetActive(false);
\t\t\ttry
\t\t\t{
\t\t\t\tGameSettingsOptions option = host.AddComponent<GameSettingsOptions>();
\t\t\t\tMethodInfo previous = typeof(GameSettingsOptions).GetMethod("SelectPrevious", BindingFlags.Instance | BindingFlags.NonPublic);
\t\t\t\tMethodInfo next = typeof(GameSettingsOptions).GetMethod("SelectNext", BindingFlags.Instance | BindingFlags.NonPublic);
\t\t\t\tif (previous == null || next == null) return false;

\t\t\t\toption.Setup(0, null, null);
\t\t\t\tprevious.Invoke(option, null);
\t\t\t\tnext.Invoke(option, null);
\t\t\t\tif (option.Value != -1) return false;

\t\t\t\toption.Setup(0, null, new string[0]);
\t\t\t\tprevious.Invoke(option, null);
\t\t\t\tnext.Invoke(option, null);
\t\t\t\tif (option.Value != -1) return false;

\t\t\t\toption.Setup(int.MaxValue, null, new[] { "only" });
\t\t\t\tif (option.Value != 0) return false;
\t\t\t\tprevious.Invoke(option, null);
\t\t\t\tnext.Invoke(option, null);
\t\t\t\tif (option.Value != 0) return false;

\t\t\t\toption.Setup(int.MaxValue, null, new[] { "low", "medium", "high" });
\t\t\t\tif (option.Value != 2) return false;
\t\t\t\tprevious.Invoke(option, null);
\t\t\t\tif (option.Value != 1) return false;
\t\t\t\tnext.Invoke(option, null);
\t\t\t\tnext.Invoke(option, null);
\t\t\t\tif (option.Value != 0) return false;
\t\t\t\treturn true;
\t\t\t}
\t\t\tcatch (Exception ex)
\t\t\t{
\t\t\t\tDebug.LogError("[SmokeTest] GRAPHICS_OPTION_NAVIGATION_EXCEPTION " + ex);
\t\t\t\treturn false;
\t\t\t}
\t\t\tfinally
\t\t\t{
\t\t\t\tUnityEngine.Object.Destroy(host);
\t\t\t}
\t\t}

\t\tprivate static bool CheckRewired()
\t\t{
\t\t\treturn ReInput.isReady
\t\t\t\t&& ReInput.players != null
\t\t\t\t&& ReInput.players.GetPlayer(0) != null
\t\t\t\t&& Shell.Instance != null
\t\t\t\t&& Shell.Instance.InputService != null
\t\t\t\t&& IsKnownInput(Shell.Instance.InputService.InputSystem);
\t\t}

\t\t// The touch controls stand in front of Rewired on Android and Switch.
\t\tprivate static bool IsKnownInput(object input) =>
\t\t\tinput is RewiredInputSystem || (input != null && input.GetType().Name == "TouchInputSystem");

\t\tprivate static bool IsValidTmpFontAsset(TMP_FontAsset fontAsset, out string reason)
\t\t{
\t\t\tif (fontAsset == null)
\t\t\t{
\t\t\t\treason = "null_font_asset";
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (fontAsset.material == null)
\t\t\t{
\t\t\t\treason = $"missing_material:{fontAsset.name}";
\t\t\t\treturn false;
\t\t\t}
\t\t\tShader sh = fontAsset.material.shader;
\t\t\tif (sh == null || !sh.isSupported || sh.name == "Hidden/InternalErrorShader")
\t\t\t{
\t\t\t\treason = $"invalid_shader:{fontAsset.name}:{(sh != null ? sh.name : "null")}";
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (fontAsset.material.renderQueue < 3000)
\t\t\t{
\t\t\t\treason = $"opaque_render_queue:{fontAsset.name}:queue={fontAsset.material.renderQueue}:shader={sh.name}";
\t\t\t\treturn false;
\t\t\t}
\t\t\t// TMP 3 clears dynamic atlas textures to 0x0 before a build. Verify
\t\t\t// that the source font can populate an atlas in the actual player.
\t\t\tif (fontAsset.atlasPopulationMode == AtlasPopulationMode.Dynamic)
\t\t\t{
\t\t\t\tFont source = fontAsset.sourceFontFile;
\t\t\t\tif (source == null)
\t\t\t\t{
\t\t\t\t\treason = $"missing_dynamic_source:{fontAsset.name}";
\t\t\t\t\treturn false;
\t\t\t\t}
\t\t\t\tif (fontAsset.atlasTexture == null)
\t\t\t\t{
\t\t\t\t\treason = $"missing_dynamic_atlas:{fontAsset.name}";
\t\t\t\t\treturn false;
\t\t\t\t}
\t\t\t\t// Probe a character present in the source, including non-Latin fonts.
\t\t\t\tconst string probes = "A0あ中가Жאاก";
\t\t\t\tchar probe = (char)0;
\t\t\t\tforeach (char candidate in probes)
\t\t\t\t{
\t\t\t\t\tif (source.HasCharacter(candidate)) { probe = candidate; break; }
\t\t\t\t}
\t\t\t\tif (probe == (char)0)
\t\t\t\t{
\t\t\t\t\treason = $"dynamic_font_no_probe_glyph:{fontAsset.name}";
\t\t\t\t\treturn false;
\t\t\t\t}
\t\t\t\tif (!fontAsset.HasCharacter(probe) && !fontAsset.TryAddCharacters(probe.ToString()))
\t\t\t\t{
\t\t\t\t\treason = $"dynamic_atlas_population_failed:{fontAsset.name}";
\t\t\t\t\treturn false;
\t\t\t\t}
\t\t\t}
\t\t\tif (fontAsset.atlasTexture == null || fontAsset.atlasTexture.width <= 0 || fontAsset.atlasTexture.height <= 0)
\t\t\t{
\t\t\t\treason = $"missing_atlas:{fontAsset.name}";
\t\t\t\treturn false;
\t\t\t}
\t\t\treason = "ok";
\t\t\treturn true;
\t\t}

\t\tprivate static bool CheckTmpFonts()
\t\t{
\t\t\tif (TMP_Settings.instance == null)
\t\t\t{
\t\t\t\tDebug.LogError("[SmokeTest] TMP_FONTS=FAIL reason=TMP_Settings.instance_is_null");
\t\t\t\treturn false;
\t\t\t}
\t\t\tShader sdfShader = Shader.Find("TextMeshPro/Distance Field");
\t\t\tShader mobileSdfShader = Shader.Find("TextMeshPro/Mobile/Distance Field");
\t\t\tif (sdfShader == null || !sdfShader.isSupported || sdfShader.name == "Hidden/InternalErrorShader" || sdfShader.renderQueue < 3000)
\t\t\t{
\t\t\t\tDebug.LogError($"[SmokeTest] TMP_FONTS=FAIL reason=invalid_sdf_shader name={(sdfShader != null ? sdfShader.name : "null")} supported={(sdfShader != null && sdfShader.isSupported)} queue={(sdfShader != null ? sdfShader.renderQueue : -1)}");
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (mobileSdfShader == null || !mobileSdfShader.isSupported || mobileSdfShader.name == "Hidden/InternalErrorShader" || mobileSdfShader.renderQueue < 3000)
\t\t\t{
\t\t\t\tDebug.LogError($"[SmokeTest] TMP_FONTS=FAIL reason=invalid_mobile_sdf_shader name={(mobileSdfShader != null ? mobileSdfShader.name : "null")} supported={(mobileSdfShader != null && mobileSdfShader.isSupported)} queue={(mobileSdfShader != null ? mobileSdfShader.renderQueue : -1)}");
\t\t\t\treturn false;
\t\t\t}

\t\t\tvar checkedFonts = new HashSet<TMP_FontAsset>();
\t\t\tif (TMP_Settings.defaultFontAsset != null)
\t\t\t{
\t\t\t\tcheckedFonts.Add(TMP_Settings.defaultFontAsset);
\t\t\t}
\t\t\tif (Shell.Instance != null && Shell.Instance.LocalizationService != null)
\t\t\t{
\t\t\t\tif (Shell.Instance.LocalizationService.StandardFont != null)
\t\t\t\t{
\t\t\t\t\tcheckedFonts.Add(Shell.Instance.LocalizationService.StandardFont);
\t\t\t\t}
\t\t\t\tif (Shell.Instance.LocalizationService.BoldFont != null)
\t\t\t\t{
\t\t\t\t\tcheckedFonts.Add(Shell.Instance.LocalizationService.BoldFont);
\t\t\t\t}
\t\t\t}
\t\t\t// Include active text fonts and their fallback chains as well as the
\t\t\t// configured default and localized fonts. Fallbacks can be used later
\t\t\t// for glyphs absent from the primary font.
\t\t\tforeach (TMP_Text textComponent in UnityEngine.Object.FindObjectsOfType<TMP_Text>())
\t\t\t{
\t\t\t\tif (textComponent != null && textComponent.isActiveAndEnabled && textComponent.font != null)
\t\t\t\t{
\t\t\t\t\tcheckedFonts.Add(textComponent.font);
\t\t\t\t}
\t\t\t}
\t\t\tif (checkedFonts.Count == 0)
\t\t\t{
\t\t\t\tDebug.LogError("[SmokeTest] TMP_FONTS=FAIL reason=no_tmp_fonts_loaded");
\t\t\t\treturn false;
\t\t\t}
\t\t\tif (TMP_Settings.fallbackFontAssets != null)
\t\t\t{
\t\t\t\tforeach (TMP_FontAsset fallback in TMP_Settings.fallbackFontAssets)
\t\t\t\t{
\t\t\t\t\tif (fallback != null) checkedFonts.Add(fallback);
\t\t\t\t}
\t\t\t}
\t\t\tvar pendingFonts = new Queue<TMP_FontAsset>(checkedFonts);
\t\t\twhile (pendingFonts.Count > 0)
\t\t\t{
\t\t\t\tTMP_FontAsset fontAsset = pendingFonts.Dequeue();
\t\t\t\tif (fontAsset.fallbackFontAssetTable != null)
\t\t\t\t{
\t\t\t\t\tforeach (TMP_FontAsset fallback in fontAsset.fallbackFontAssetTable)
\t\t\t\t\t{
\t\t\t\t\t\tif (fallback != null && checkedFonts.Add(fallback)) pendingFonts.Enqueue(fallback);
\t\t\t\t\t}
\t\t\t\t}
\t\t\t\tif (!IsValidTmpFontAsset(fontAsset, out string reason))
\t\t\t\t{
\t\t\t\t\tDebug.LogError($"[SmokeTest] TMP_FONTS=FAIL reason={reason}");
\t\t\t\t\treturn false;
\t\t\t\t}
\t\t\t}
\t\t\tstring stdName = (Shell.Instance != null && Shell.Instance.LocalizationService != null && Shell.Instance.LocalizationService.StandardFont != null) ? Shell.Instance.LocalizationService.StandardFont.name : "none";
\t\t\tstring boldName = (Shell.Instance != null && Shell.Instance.LocalizationService != null && Shell.Instance.LocalizationService.BoldFont != null) ? Shell.Instance.LocalizationService.BoldFont.name : "none";
\t\t\tDebug.Log($"[SmokeTest] TMP_FONTS=OK sdfQueue={sdfShader.renderQueue} mobileSdfQueue={mobileSdfShader.renderQueue} loadedFonts={checkedFonts.Count} std={stdName} bold={boldName}");
\t\t\treturn true;
\t\t}

\t\tprivate static string GetBuildSceneName(int buildIndex)
\t\t{
\t\t\tstring path = SceneUtility.GetScenePathByBuildIndex(buildIndex);
\t\t\treturn string.IsNullOrEmpty(path) ? $"index_{buildIndex}" : Path.GetFileNameWithoutExtension(path);
\t\t}

\t\tprivate const string HoldArgument = "-iamfish-smoke-hold=";

\t\t// Seconds to keep the last scene open before the player quits, so that an emulator can photograph it.
\t\tprivate static float ReadHoldSeconds()
\t\t{
\t\t\tforeach (string argument in Environment.GetCommandLineArgs())
\t\t\t{
\t\t\t\tif (argument.StartsWith(HoldArgument, StringComparison.Ordinal)
\t\t\t\t\t&& float.TryParse(argument.Substring(HoldArgument.Length), System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float seconds))
\t\t\t\t{
\t\t\t\t\treturn seconds;
\t\t\t\t}
\t\t\t}
\t\t\treturn 0f;
\t\t}

\t\tprivate static List<int> ResolveRequestedScenes(string spec, int totalScenes)
\t\t{
\t\t\tvar result = new List<int>();
\t\t\tvar seen = new HashSet<int>();
\t\t\tif (string.IsNullOrWhiteSpace(spec) || string.Equals(spec.Trim(), "all", StringComparison.OrdinalIgnoreCase))
\t\t\t{
\t\t\t\tfor (int i = 0; i < totalScenes; i++)
\t\t\t\t{
\t\t\t\t\tresult.Add(i);
\t\t\t\t}
\t\t\t\treturn result;
\t\t\t}

\t\t\tstring[] tokens = spec.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
\t\t\tfor (int t = 0; t < tokens.Length; t++)
\t\t\t{
\t\t\t\tstring tok = tokens[t].Trim();
\t\t\t\tint idx = -1;
\t\t\t\tif (int.TryParse(tok, out int parsed))
\t\t\t\t{
\t\t\t\t\tidx = parsed;
\t\t\t\t}
\t\t\t\telse if (tok.StartsWith("level", StringComparison.OrdinalIgnoreCase) && int.TryParse(tok.Substring(5), out int lvlIdx))
\t\t\t\t{
\t\t\t\t\tidx = lvlIdx;
\t\t\t\t}
\t\t\t\telse
\t\t\t\t{
\t\t\t\t\tfor (int i = 0; i < totalScenes; i++)
\t\t\t\t\t{
\t\t\t\t\t\tif (string.Equals(GetBuildSceneName(i), tok, StringComparison.OrdinalIgnoreCase))
\t\t\t\t\t\t{
\t\t\t\t\t\t\tidx = i;
\t\t\t\t\t\t\tbreak;
\t\t\t\t\t\t}
\t\t\t\t\t}
\t\t\t\t}

\t\t\t\tif (idx >= 0 && idx < totalScenes && seen.Add(idx))
\t\t\t\t{
\t\t\t\t\tresult.Add(idx);
\t\t\t\t}
\t\t\t\telse
\t\t\t\t{
\t\t\t\t\tDebug.LogWarning($"[SmokeTest] Ignoring unrecognized or duplicate scene token: {tok}");
\t\t\t\t}
\t\t\t}
\t\t\treturn result;
\t\t}
\t}
}
"""


def _split_csharp_params(param_str: str) -> list[str]:
    """Split C# parameter list at top-level commas."""
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in param_str:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            item = "".join(cur).strip()
            if item:
                parts.append(item)
            cur = []
            continue
        cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _wwise_stub_return_stmt(ret_type: str, method_name: str) -> str:
    """Return safe managed stub return statement for an AkSoundEnginePINVOKE signature."""
    if ret_type == "void":
        return ""
    if ret_type == "bool":
        return "return false;"
    if ret_type in ("byte", "ushort"):
        return "return 0;"
    if ret_type == "uint":
        return "return 0u;"
    if ret_type == "ulong":
        return "return 0uL;"
    if ret_type == "float":
        return "return 0f;"
    if ret_type == "IntPtr":
        return "return IntPtr.Zero;"
    if ret_type == "Vector3":
        return "return Vector3.zero;"
    if ret_type == "int":
        if method_name.endswith("_get") or method_name.endswith("_GetSizeOf"):
            return "return 0;"
        return "return 2;"
    return f"return default({ret_type});"


def stub_wwise_for_linux(scripts_dir: Path) -> list[str]:
    """Idempotently add Linux managed stubs and IntPtr.Zero guards to IAF.Wwise."""
    modified: list[str] = []
    wwise_dir = scripts_dir / "IAF.Wwise"
    if not wwise_dir.is_dir():
        return modified

    # 1. AkSoundEnginePINVOKE.cs
    pinvoke_path = wwise_dir / "AkSoundEnginePINVOKE.cs"
    if pinvoke_path.is_file():
        raw_txt = pinvoke_path.read_text(encoding="utf-8", errors="replace")
        native_section = raw_txt
        if "// [iamfish-wwise-stub]" in raw_txt:
            m_native = re.search(
                r"#if [^\n]+\n(.*?)\n#else\n",
                raw_txt,
                re.DOTALL,
            )
            if m_native:
                native_section = m_native.group(1)

        extern_re = re.compile(
            r"\t\[DllImport\(\"AkSoundEngine\"\)\]\n"
            r"\tpublic static extern ([A-Za-z0-9_]+) ([A-Za-z0-9_]+)\(([^\n]*)\);[ \t]*\n?"
        )
        expected_count = native_section.count('[DllImport("AkSoundEngine")]')
        matches = list(extern_re.finditer(native_section))
        if len(matches) != expected_count:
            raise RuntimeError(
                f"AkSoundEnginePINVOKE.cs regex matched {len(matches)}/{expected_count} DllImport methods"
            )
        if matches:
            native_lines: list[str] = []
            stub_lines: list[str] = []
            for m in matches:
                ret_type, method_name, params_raw = m.groups()
                native_lines.append(
                    f'\t[DllImport("AkSoundEngine")]\n'
                    f"\tpublic static extern {ret_type} {method_name}({params_raw});"
                )
                clean_params = re.sub(r"\[(?:In|Out|MarshalAs\([^)]+\))\]\s*", "", params_raw)
                clean_params = re.sub(r"\s{2,}", " ", clean_params).strip()
                out_inits: list[str] = []
                for prm in _split_csharp_params(clean_params):
                    if re.match(r"^out\s+", prm):
                        pname = prm.split()[-1]
                        out_inits.append(f"{pname} = default;")
                ret_stmt = _wwise_stub_return_stmt(ret_type, method_name)
                body_stmts = out_inits + ([ret_stmt] if ret_stmt else [])
                if not body_stmts:
                    body = "{ }"
                else:
                    body = "{ " + " ".join(body_stmts) + " }"
                stub_lines.append(f"\tpublic static {ret_type} {method_name}({clean_params}) {body}")

            rebuilt = (
                "// [iamfish-wwise-stub]\n"
                "using System;\n"
                "using System.Runtime.InteropServices;\n"
                "using UnityEngine;\n\n"
                "internal class AkSoundEnginePINVOKE\n"
                "{\n"
                "\tstatic AkSoundEnginePINVOKE()\n"
                "\t{\n"
                "\t}\n\n"
                f"#if {WWISE_NATIVE_GUARD}\n"
                + "\n\n".join(native_lines)
                + "\n#else\n"
                + "\n\n".join(stub_lines)
                + "\n#endif\n"
                "}\n"
            )
            if write_text_if_changed(pinvoke_path, rebuilt):
                modified.append("IAF.Wwise/AkSoundEnginePINVOKE.cs")

    # 2. AkSoundEngine.cs: IntPtr.Zero guards for string marshaling and array buffers
    ak_se_path = wwise_dir / "AkSoundEngine.cs"
    if ak_se_path.is_file():
        ak_reps: list[tuple[str, str]] = [
            (
                "\tpublic static string StringFromIntPtrString(IntPtr ptr)\n"
                "\t{\n"
                "\t\treturn Marshal.PtrToStringAnsi(ptr);\n"
                "\t}\n",
                "\tpublic static string StringFromIntPtrString(IntPtr ptr)\n"
                "\t{\n"
                "\t\tif (ptr == IntPtr.Zero)\n"
                "\t\t{\n"
                "\t\t\treturn string.Empty;\n"
                "\t\t}\n"
                "\t\treturn Marshal.PtrToStringAnsi(ptr) ?? string.Empty;\n"
                "\t}\n",
            ),
            (
                "\tpublic static string StringFromIntPtrWString(IntPtr ptr)\n"
                "\t{\n"
                "\t\treturn Marshal.PtrToStringUni(ptr);\n"
                "\t}\n",
                "\tpublic static string StringFromIntPtrWString(IntPtr ptr)\n"
                "\t{\n"
                "\t\tif (ptr == IntPtr.Zero)\n"
                "\t\t{\n"
                "\t\t\treturn string.Empty;\n"
                "\t\t}\n"
                "\t\treturn Marshal.PtrToStringUni(ptr) ?? string.Empty;\n"
                "\t}\n",
            ),
            (
                "\tpublic static AKRESULT SetObjectPosition(GameObject gameObject, Transform transform)\n"
                "\t{\n"
                "\t\treturn (AKRESULT)AkSoundEnginePINVOKE.CSharp_SetObjectPosition(GetAkGameObjectID(gameObject), transform.position, transform.forward, transform.up);\n"
                "\t}\n",
                "\tpublic static AKRESULT SetObjectPosition(GameObject gameObject, Transform transform)\n"
                "\t{\n"
                "\t\tif (transform == null)\n"
                "\t\t{\n"
                "\t\t\treturn AKRESULT.AK_InvalidParameter;\n"
                "\t\t}\n"
                "\t\treturn (AKRESULT)AkSoundEnginePINVOKE.CSharp_SetObjectPosition(GetAkGameObjectID(gameObject), transform.position, transform.forward, transform.up);\n"
                "\t}\n",
            ),
        ]
        if fix_text_replacements(ak_se_path, ak_reps):
            modified.append("IAF.Wwise/AkSoundEngine.cs")

    # 3. AkWwiseInitializationSettings.cs: quiet one-time Linux stub guard
    init_settings_path = wwise_dir / "AkWwiseInitializationSettings.cs"
    if init_settings_path.is_file():
        init_txt = init_settings_path.read_text(encoding="utf-8", errors="replace")
        # Normalize any prior guard before applying cleanly
        if "// [iamfish-wwise-init-guard]" not in init_txt:
            init_reps: list[tuple[str, str]] = [
                (
                    "\tprivate static AkBasePlatformSettings m_ActivePlatformSettings = null;\n",
                    "\tprivate static AkBasePlatformSettings m_ActivePlatformSettings = null;\n\n"
                    "\t// [iamfish-wwise-init-guard]\n"
                    f"#if !({WWISE_NATIVE_GUARD})\n"
                    "\tprivate static bool s_LoggedStubWarning;\n"
                    "#endif\n",
                ),
                (
                    "\tpublic static bool InitializeSoundEngine()\n"
                    "\t{\n",
                    "\tpublic static bool InitializeSoundEngine()\n"
                    "\t{\n"
                    f"#if !({WWISE_NATIVE_GUARD})\n"
                    "\t\tif (!s_LoggedStubWarning)\n"
                    "\t\t{\n"
                    "\t\t\ts_LoggedStubWarning = true;\n"
                    "\t\t\tDebug.Log(\"WwiseUnity: Native AkSoundEngine library unavailable on this platform; running with managed audio stub.\");\n"
                    "\t\t}\n"
                    "\t\treturn false;\n"
                    "#else\n",
                ),
                (
                    "\t\tAkBankManager.LoadInitBank();\n"
                    "\t\treturn true;\n"
                    "\t}\n",
                    "\t\tAkBankManager.LoadInitBank();\n"
                    "\t\treturn true;\n"
                    "#endif\n"
                    "\t}\n",
                ),
                (
                    "\tpublic static bool ResetSoundEngine(bool isPlaying)\n"
                    "\t{\n",
                    "\tpublic static bool ResetSoundEngine(bool isPlaying)\n"
                    "\t{\n"
                    f"#if !({WWISE_NATIVE_GUARD})\n"
                    "\t\treturn false;\n"
                    "#else\n",
                ),
                (
                    "\t\tAkCallbackManager.Init(ActivePlatformSettings.CallbackManagerInitializationSettings);\n"
                    "\t\treturn true;\n"
                    "\t}\n",
                    "\t\tAkCallbackManager.Init(ActivePlatformSettings.CallbackManagerInitializationSettings);\n"
                    "\t\treturn true;\n"
                    "#endif\n"
                    "\t}\n",
                ),
                (
                    "\tpublic static void TerminateSoundEngine()\n"
                    "\t{\n",
                    "\tpublic static void TerminateSoundEngine()\n"
                    "\t{\n"
                    f"#if !({WWISE_NATIVE_GUARD})\n"
                    "\t\treturn;\n"
                    "#else\n",
                ),
                (
                    "\t\tAkBankManager.Reset();\n"
                    "\t}\n",
                    "\t\tAkBankManager.Reset();\n"
                    "#endif\n"
                    "\t}\n",
                ),
            ]
            if fix_text_replacements(init_settings_path, init_reps):
                modified.append("IAF.Wwise/AkWwiseInitializationSettings.cs")

    return modified


def wrap_file_with_guard(path: Path, directive: str, marker: str) -> bool:
    """Wrap an entire `.cs` file inside `#if <directive> ... #endif` idempotently."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if marker in text:
        updated = text.replace(f"#if {OLD_STEAMWORKS_GUARD}\n", f"#if {directive}\n")
        return write_text_if_changed(path, updated)
    wrapped = f"// {marker}\n#if {directive}\n{text.rstrip()}\n#endif\n"
    return write_text_if_changed(path, wrapped)


def apply_platform_shims(scripts_dir: Path, log: LogBuffer) -> list[str]:
    """Apply clean, idempotent PC-only shims and portability `#if` guards."""
    modified: list[str] = []
    ac_dir = scripts_dir / "Assembly-CSharp"
    project_root = scripts_dir.parent.parent

    # 1. LocalPlatform.cs + FallbackGraphicsSettings.cs + Linux build/smoke helpers
    changed_lp, _ = ensure_cs_with_meta(ac_dir / "LocalPlatform.cs", LOCAL_PLATFORM_CS)
    if changed_lp:
        modified.append("Assembly-CSharp/LocalPlatform.cs")
    changed_fg, _ = ensure_cs_with_meta(
        ac_dir / "FallbackGraphicsSettings.cs", FALLBACK_GRAPHICS_SETTINGS_CS
    )
    if changed_fg:
        modified.append("Assembly-CSharp/FallbackGraphicsSettings.cs")
    if patch_graphics_settings_options(ac_dir / "GameSettingsOptions.cs"):
        modified.append("Assembly-CSharp/GameSettingsOptions.cs")
    if ensure_folder_meta(project_root / "Assets" / "Editor", seed="Assets/Editor"):
        modified.append("Assets/Editor.meta")
    changed_urp_setup, _ = ensure_cs_with_meta(
        project_root / "Assets" / "Editor" / "IamFishUrpSetup.cs", IAMFISH_URP_SETUP_CS
    )
    if changed_urp_setup:
        modified.append("Assets/Editor/IamFishUrpSetup.cs")
    changed_build, _ = ensure_cs_with_meta(
        project_root / "Assets" / "Editor" / "IamFishLinuxBuild.cs", IAMFISH_LINUX_BUILD_CS
    )
    if changed_build:
        modified.append("Assets/Editor/IamFishLinuxBuild.cs")
    for probe in sorted((ROOT / 'scripts/urp_probes').glob('*.cs')):
        target = ac_dir / 'IAmFish/Core/Bootstrap' / probe.name
        if ensure_cs_with_meta(target, probe.read_text())[0]:
            modified.append(str(target.relative_to(scripts_dir)))
    changed_smoke, _ = ensure_cs_with_meta(
        ac_dir / "IAmFish" / "Core" / "Bootstrap" / "LinuxSmokeTestRunner.cs",
        LINUX_SMOKE_TEST_RUNNER_CS,
    )
    if changed_smoke:
        modified.append("Assembly-CSharp/IAmFish/Core/Bootstrap/LinuxSmokeTestRunner.cs")

    # 2. PlatformService.cs
    if fix_text_replacements(
        ac_dir / "PlatformService.cs",
        [
            (
                f"#if {OLD_STEAMWORKS_GUARD}\n",
                f"#if {STEAMWORKS_GUARD}\n",
            ),
            (
                "\t\t_platform = new SteamPlatform();\n",
                f"#if {STEAMWORKS_GUARD}\n"
                "\t\t_platform = new SteamPlatform();\n"
                "#else\n"
                "\t\t_platform = new LocalPlatform();\n"
                "#endif\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/PlatformService.cs")

    # 3. Bootstrap.cs
    if fix_text_replacements(
        ac_dir / "IAmFish" / "Core" / "Bootstrap" / "Bootstrap.cs",
        [
            (
                f"#if {OLD_STEAMWORKS_GUARD}\n",
                f"#if {STEAMWORKS_GUARD}\n",
            ),
            (
                "using Steamworks;\n",
                f"#if {STEAMWORKS_GUARD}\n"
                "using Steamworks;\n"
                "#endif\n",
            ),
            (
                "\t\t\tif (SteamManager.Initialized)\n"
                "\t\t\t{\n"
                "\t\t\t\tcurrentGameLanguage = SteamApps.GetCurrentGameLanguage();\n"
                "\t\t\t}\n",
                f"#if {STEAMWORKS_GUARD}\n"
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
            f"#if {STEAMWORKS_GUARD}\n"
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
    elif f"#if {OLD_STEAMWORKS_GUARD}\n" in sm_txt:
        sm_upgraded = sm_txt.replace(f"#if {OLD_STEAMWORKS_GUARD}\n", f"#if {STEAMWORKS_GUARD}\n")
        if write_text_if_changed(sm_path, sm_upgraded):
            modified.append("Assembly-CSharp/SteamManager.cs")

    # 5. SteamPlatform.cs
    sp_path = ac_dir / "SteamPlatform.cs"
    sp_txt = sp_path.read_text(encoding="utf-8", errors="replace")
    if "// [iamfish-steam-guard]" not in sp_txt:
        sp_wrapped = (
            "// [iamfish-steam-guard]\n"
            f"#if {STEAMWORKS_GUARD}\n"
            f"{sp_txt.rstrip()}\n"
            "#else\n"
            "public class SteamPlatform : LocalPlatform\n"
            "{\n"
            "}\n"
            "#endif\n"
        )
        if write_text_if_changed(sp_path, sp_wrapped):
            modified.append("Assembly-CSharp/SteamPlatform.cs")
    elif f"#if {OLD_STEAMWORKS_GUARD}\n" in sp_txt:
        sp_upgraded = sp_txt.replace(f"#if {OLD_STEAMWORKS_GUARD}\n", f"#if {STEAMWORKS_GUARD}\n")
        if write_text_if_changed(sp_path, sp_upgraded):
            modified.append("Assembly-CSharp/SteamPlatform.cs")

    # 6. IAF.Plugins/Steamworks/*.cs
    sw_dir = scripts_dir / "IAF.Plugins" / "Steamworks"
    if sw_dir.is_dir():
        sw_count = 0
        for cs in sorted(sw_dir.rglob("*.cs")):
            if wrap_file_with_guard(
                cs,
                STEAMWORKS_GUARD,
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
        ] + [
            (
                "\tpublic string[] GetGraphicOptions(SettingOption setting)\n",
                "\tpublic bool IsSettingSupported(SettingOption setting)\n"
                "\t{\n"
                "\t\tif (_graphicsSettings is FallbackGraphicsSettings fallback) return fallback.IsSettingSupported(setting);\n"
                "\t\treturn _graphicsSettings != null;\n"
                "\t}\n\n"
                "\tpublic string[] GetGraphicOptions(SettingOption setting)\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/GraphicsService.cs")

    if fix_text_replacements(
        ac_dir / "GameSettingsVideo.cs",
        [
            (
                "\t\tSSAO.Setup(value6, OnSSAOChanged);\n"
                "\t\tSSR.Setup(value8, OnSSRChanged);\n"
                "\t\tStopNan.Setup(value12, OnStopNanChanged);\n",
                "\t\tSSAO.gameObject.SetActive(graphicsService.IsSettingSupported(GraphicsService.SettingOption.ssao));\n"
                "\t\tSSR.gameObject.SetActive(graphicsService.IsSettingSupported(GraphicsService.SettingOption.ssr));\n"
                "\t\tStopNan.gameObject.SetActive(graphicsService.IsSettingSupported(GraphicsService.SettingOption.stopNaN));\n"
                "\t\tSSAO.Setup(value6, OnSSAOChanged);\n"
                "\t\tSSR.Setup(value8, OnSSRChanged);\n"
                "\t\tStopNan.Setup(value12, OnStopNanChanged);\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/GameSettingsVideo.cs")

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

    # 13. IAF.Wwise Linux managed stub & IntPtr.Zero guards
    modified.extend(stub_wwise_for_linux(scripts_dir))

    # 14. Null-safety guards (EventSystem.current)
    pis_path = ac_dir / "IAmFish" / "Core" / "Services" / "PlayerInputService.cs"
    player_input_changed = fix_text_replacements(
        pis_path,
        [
            (
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(null);\n",
                "\t\t\t\tif (EventSystem.current != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tEventSystem.current.SetSelectedGameObject(null);\n"
                "\t\t\t\t}\n",
            ),
            (
                "\t\t\tif (CurrentControllerType != ControllerGeneralization.MouseKeyboard)\n"
                "\t\t\t{\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(selectable);\n"
                "\t\t\t}\n",
                "\t\t\tif (CurrentControllerType != ControllerGeneralization.MouseKeyboard && EventSystem.current != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(selectable);\n"
                "\t\t\t}\n",
            ),
            (
                "\t\tpublic void SetCurrentSelectableGameobjectForScene()\n"
                "\t\t{\n"
                "\t\t\tSetCurrentSelectableGameobjectForScene(EventSystem.current.currentSelectedGameObject);\n"
                "\t\t}\n",
                "\t\tpublic void SetCurrentSelectableGameobjectForScene()\n"
                "\t\t{\n"
                "\t\t\tSetCurrentSelectableGameobjectForScene(EventSystem.current != null ? EventSystem.current.currentSelectedGameObject : null);\n"
                "\t\t}\n",
            ),
            (
                "\t\t\tif (string.IsNullOrEmpty(key) || !_defaultSelectableForPanel.ContainsKey(key))\n"
                "\t\t\t{\n"
                "\t\t\t\tDebug.Log(\"Resetting selection to default \" + _defaultSelectable);\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(_defaultSelectable);\n"
                "\t\t\t}\n"
                "\t\t\telse\n"
                "\t\t\t{\n"
                "\t\t\t\tDebug.Log(\"Resetting selection to \" + _defaultSelectableForPanel[key].name);\n"
                "\t\t\t\tEventSystem.current.SetSelectedGameObject(_defaultSelectableForPanel[key]);\n"
                "\t\t\t}\n",
                "\t\t\tif (string.IsNullOrEmpty(key) || !_defaultSelectableForPanel.ContainsKey(key))\n"
                "\t\t\t{\n"
                "\t\t\t\tDebug.Log(\"Resetting selection to default \" + _defaultSelectable);\n"
                "\t\t\t\tif (EventSystem.current != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tEventSystem.current.SetSelectedGameObject(_defaultSelectable);\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t\telse\n"
                "\t\t\t{\n"
                "\t\t\t\tGameObject panelSelectable = _defaultSelectableForPanel[key];\n"
                "\t\t\t\tDebug.Log(\"Resetting selection to \" + (panelSelectable != null ? panelSelectable.name : \"null\"));\n"
                "\t\t\t\tif (EventSystem.current != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tEventSystem.current.SetSelectedGameObject(panelSelectable);\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n",
            ),
        ],
    )
    if patch_player_input_selection(pis_path):
        player_input_changed = True
    if player_input_changed:
        modified.append("Assembly-CSharp/IAmFish/Core/Services/PlayerInputService.cs")

    cutscene_pause_path = ac_dir / "IAmFish" / "UI" / "PauseCutSceneScreen.cs"
    if patch_cutscene_pause_keyboard_selection(cutscene_pause_path):
        modified.append("Assembly-CSharp/IAmFish/UI/PauseCutSceneScreen.cs")

    cutscene_model_path = ac_dir / "IAmFish" / "Core" / "Services" / "CutSceneModel.cs"
    if patch_cutscene_model_destroyed_reference_guards(cutscene_model_path):
        modified.append("Assembly-CSharp/IAmFish/Core/Services/CutSceneModel.cs")

    ui_service_path = ac_dir / "IAmFish" / "Core" / "Services" / "UIService.cs"
    if patch_ui_service_reload_after_preloader(ui_service_path):
        modified.append("Assembly-CSharp/IAmFish/Core/Services/UIService.cs")

    ui_hud_manager_path = ac_dir / "UiHudManager.cs"
    if patch_ui_hud_manager_root_liveness(ui_hud_manager_path):
        modified.append("Assembly-CSharp/UiHudManager.cs")

    apanel_path = ac_dir / "aPanel.cs"
    panel_captures = {
        apanel_path: (
            '\t\t\tstring capturePath = Application.dataPath + "/../save-panel-runtime-" + panelInstanceID + ".png";\n'
            '\t\t\tScreenCapture.CaptureScreenshot(capturePath);\n'
            '\t\t\tDebug.Log($"[UIPanelCaptureTrace] panel={Type} path={capturePath} frame={Time.frameCount}");',
            '\t\t\tstring folder = System.Environment.GetEnvironmentVariable("IAMFISH_CAPTURE_DIR");\n'
            '\t\t\tif (!string.IsNullOrEmpty(folder))\n'
            '\t\t\t{\n'
            '\t\t\t\tstring capturePath = System.IO.Path.Combine(folder, "save-panel-runtime-" + panelInstanceID + ".png");\n'
            '\t\t\t\tScreenCapture.CaptureScreenshot(capturePath);\n'
            '\t\t\t\tDebug.Log($"[UIPanelCaptureTrace] panel={Type} path={capturePath} frame={Time.frameCount}");\n'
            '\t\t\t}',
        ),
        cutscene_pause_path: (
            '\t\t\tstring capturePath = Application.dataPath + "/../cutscene-pause-runtime-" + GetInstanceID() + ".png";\n'
            '\t\t\tScreenCapture.CaptureScreenshot(capturePath);\n'
            '\t\t\tDebug.Log($"[UIPanelCaptureTrace] panel={Type} path={capturePath} frame={Time.frameCount}");',
            '\t\t\tstring folder = System.Environment.GetEnvironmentVariable("IAMFISH_CAPTURE_DIR");\n'
            '\t\t\tif (!string.IsNullOrEmpty(folder))\n'
            '\t\t\t{\n'
            '\t\t\t\tstring capturePath = System.IO.Path.Combine(folder, "cutscene-pause-runtime-" + GetInstanceID() + ".png");\n'
            '\t\t\t\tScreenCapture.CaptureScreenshot(capturePath);\n'
            '\t\t\t\tDebug.Log($"[UIPanelCaptureTrace] panel={Type} path={capturePath} frame={Time.frameCount}");\n'
            '\t\t\t}',
        ),
    }
    for panel, (old_capture, new_capture) in panel_captures.items():
        if not panel.is_file():
            continue
        original = panel.read_text()
        routed = original.replace(old_capture, new_capture)
        if routed != original and write_text_if_changed(panel, routed):
            modified.append(str(panel.relative_to(scripts_dir)))
    if fix_text_replacements(
        apanel_path,
        [
            (
                "\t\tif (EventSystem.current.currentSelectedGameObject != null)\n",
                "\t\tif (EventSystem.current != null && EventSystem.current.currentSelectedGameObject != null)\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/aPanel.cs")

    # 15. Headless Editor (-nographics / BuildPlayer) & EditMode null-safety guards
    if fix_text_replacements(
        ac_dir / "WaterForcesProbe.cs",
        [
            (
                "\tprivate void OnEnable()\n"
                "\t{\n"
                "\t\tShell.Instance.WaterForcesService.AddProbe(this);\n"
                "\t}\n\n"
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tShell.Instance.WaterForcesService.RemoveProbe(this);\n"
                "\t}\n",
                "\tprivate void OnEnable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.WaterForcesService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.WaterForcesService.AddProbe(this);\n"
                "\t\t}\n"
                "\t}\n\n"
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.WaterForcesService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.WaterForcesService.RemoveProbe(this);\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/WaterForcesProbe.cs")

    if fix_text_replacements(
        ac_dir / "InterpolateWaterTextures.cs",
        [
            (
                "\t\tif (!Application.isPlaying && !SystemInfo.supportsComputeShaders)\n",
                "\t\tif (!Application.isPlaying && SystemInfo.graphicsDeviceType == UnityEngine.Rendering.GraphicsDeviceType.Null)\n",
            ),
            (
                "\tprivate void Awake()\n"
                "\t{\n"
                "\t\tCausticsTextures = (from t in Resources.LoadAll<Texture2D>(CausticsTexturesPath)\n",
                "\tprivate void Awake()\n"
                "\t{\n"
                "\t\tif (!Application.isPlaying && SystemInfo.graphicsDeviceType == UnityEngine.Rendering.GraphicsDeviceType.Null)\n"
                "\t\t{\n"
                "\t\t\treturn;\n"
                "\t\t}\n"
                "\t\tCausticsTextures = (from t in Resources.LoadAll<Texture2D>(CausticsTexturesPath)\n",
            ),
            (
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\t_causticsWriteTexture.Release();\n"
                "\t\t_normalMapWriteTexture.Release();\n"
                "\t}\n",
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\tif (_causticsWriteTexture != null)\n"
                "\t\t{\n"
                "\t\t\t_causticsWriteTexture.Release();\n"
                "\t\t}\n"
                "\t\tif (_normalMapWriteTexture != null)\n"
                "\t\t{\n"
                "\t\t\t_normalMapWriteTexture.Release();\n"
                "\t\t}\n"
                "\t}\n",
            ),
            (
                "\tprivate void Update()\n"
                "\t{\n"
                "\t\tfloat num = Time.time * TimeScale % 1f;\n",
                "\tprivate void Update()\n"
                "\t{\n"
                "\t\tif (_causticsWriteTexture == null || _normalMapWriteTexture == null)\n"
                "\t\t{\n"
                "\t\t\treturn;\n"
                "\t\t}\n"
                "\t\tfloat num = Time.time * TimeScale % 1f;\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/InterpolateWaterTextures.cs")

    if fix_text_replacements(
        scripts_dir / "IAF.Wwise" / "AkInitializer.cs",
        [
            (
                "\t\tms_Instance = this;\n"
                "\t\tObject.DontDestroyOnLoad(this);\n",
                "\t\tms_Instance = this;\n"
                "\t\tif (Application.isPlaying)\n"
                "\t\t{\n"
                "\t\t\tObject.DontDestroyOnLoad(this);\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("IAF.Wwise/AkInitializer.cs")

    if fix_text_replacements(
        ac_dir / "FloatBlur.cs",
        [
            (
                "\t\tif (_computeShader != null && SystemInfo.supportsComputeShaders)\n",
                "\t\tif (_computeShader != null && SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null)\n",
            ),
            (
                "\tpublic FloatBlur()\n"
                "\t{\n"
                "\t\t_computeShader = Resources.Load<ComputeShader>(\"FloatBlur\");\n"
                "\t\t_blurKernel = _computeShader.FindKernel(\"KMain\");\n"
                "\t}\n",
                "\tpublic FloatBlur()\n"
                "\t{\n"
                "\t\t_computeShader = Resources.Load<ComputeShader>(\"FloatBlur\");\n"
                "\t\tif (_computeShader != null && SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null)\n"
                "\t\t{\n"
                "\t\t\t_blurKernel = _computeShader.FindKernel(\"KMain\");\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/FloatBlur.cs")

    if fix_text_replacements(
        ac_dir / "VehicularWaterSim.cs",
        [
            (
                "\t\tif (_cs != null && SystemInfo.supportsComputeShaders)\n",
                "\t\tif (_cs != null && SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null)\n",
            ),
            (
                "\t\tResetComputeBuffers(len);\n"
                "\t\t_velKernel = _cs.FindKernel(\"VelKernel\");\n"
                "\t\t_posKernel = _cs.FindKernel(\"PosKernel\");\n"
                "\t\t_normKernel = _cs.FindKernel(\"NormKernel\");\n"
                "\t\t_resetKernel = _cs.FindKernel(\"ResetKernel\");\n"
                "\t\t_texCopyKernel = _cs.FindKernel(\"TexCopyKernel\");\n"
                "\t\t_cs.SetTexture(_resetKernel, SpringTexId, SpringTex);\n"
                "\t\t_cs.SetTexture(_resetKernel, SpringOutTexId, _springOutTex);\n"
                "\t\t_cs.SetTexture(_resetKernel, NormalTexId, NormTex);\n"
                "\t\t_cs.SetFloat(WaterHeightId, _vehicularWaterArbitrary.WaterHeight);\n"
                "\t\t_cs.SetInt(SimResId, SpringRes);\n"
                "\t\t_cs.SetBuffer(_resetKernel, SpringPositionsArrayId, _springPositionsBuffer);\n"
                "\t\t_cs.SetBuffer(_resetKernel, Spring1DVelocityArrayId, _spring1DVelocityBuffer);\n"
                "\t\t_cs.Dispatch(_resetKernel, DispatchSize, DispatchSize, 1);\n",
                "\t\tResetComputeBuffers(len);\n"
                "\t\tif (_cs != null && SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null)\n"
                "\t\t{\n"
                "\t\t\t_velKernel = _cs.FindKernel(\"VelKernel\");\n"
                "\t\t\t_posKernel = _cs.FindKernel(\"PosKernel\");\n"
                "\t\t\t_normKernel = _cs.FindKernel(\"NormKernel\");\n"
                "\t\t\t_resetKernel = _cs.FindKernel(\"ResetKernel\");\n"
                "\t\t\t_texCopyKernel = _cs.FindKernel(\"TexCopyKernel\");\n"
                "\t\t\t_cs.SetTexture(_resetKernel, SpringTexId, SpringTex);\n"
                "\t\t\t_cs.SetTexture(_resetKernel, SpringOutTexId, _springOutTex);\n"
                "\t\t\t_cs.SetTexture(_resetKernel, NormalTexId, NormTex);\n"
                "\t\t\t_cs.SetFloat(WaterHeightId, _vehicularWaterArbitrary.WaterHeight);\n"
                "\t\t\t_cs.SetInt(SimResId, SpringRes);\n"
                "\t\t\t_cs.SetBuffer(_resetKernel, SpringPositionsArrayId, _springPositionsBuffer);\n"
                "\t\t\t_cs.SetBuffer(_resetKernel, Spring1DVelocityArrayId, _spring1DVelocityBuffer);\n"
                "\t\t\t_cs.Dispatch(_resetKernel, DispatchSize, DispatchSize, 1);\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/VehicularWaterSim.cs")

    if fix_text_replacements(
        scripts_dir
        / "AwesomeTechnologies.VegetationStudioPro.Runtime"
        / "AwesomeTechnologies"
        / "VegetationSystem"
        / "VegetationSystemPro.cs",
        [
            (
                "\t\t\tif (SystemInfo.supportsComputeShaders)\n",
                "\t\t\tif (SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null)\n",
            ),
            (
                "\t\t\tMergeBufferShader = (ComputeShader)Resources.Load(\"MergeInstancedIndirectBuffers\");\n"
                "\t\t\tMergeBufferKernelHandle = MergeBufferShader.FindKernel(\"MergeInstancedIndirectBuffers\");\n"
                "\t\t\tFrusumMatrixShader = (ComputeShader)Resources.Load(\"GPUFrustumCulling\");\n"
                "\t\t\tFrustumKernelHandle = FrusumMatrixShader.FindKernel(\"GPUFrustumCulling\");\n",
                "\t\t\tMergeBufferShader = (ComputeShader)Resources.Load(\"MergeInstancedIndirectBuffers\");\n"
                "\t\t\tFrusumMatrixShader = (ComputeShader)Resources.Load(\"GPUFrustumCulling\");\n"
                "\t\t\tif (SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (MergeBufferShader != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tMergeBufferKernelHandle = MergeBufferShader.FindKernel(\"MergeInstancedIndirectBuffers\");\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (FrusumMatrixShader != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tFrustumKernelHandle = FrusumMatrixShader.FindKernel(\"GPUFrustumCulling\");\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n",
            )
        ],
    ):
        modified.append("AwesomeTechnologies.VegetationStudioPro.Runtime/VegetationSystemPro.cs")

    if fix_text_replacements(
        scripts_dir
        / "AwesomeTechnologies.VegetationStudioPro.Runtime"
        / "AwesomeTechnologies"
        / "VegetationSystem"
        / "VegetationCellSpawner.cs",
        [
            (
                "\t\t\tVegetationInstanceDataPool.Dispose();\n",
                "\t\t\tif (VegetationInstanceDataPool != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tVegetationInstanceDataPool.Dispose();\n"
                "\t\t\t}\n",
            )
        ],
    ):
        modified.append("AwesomeTechnologies.VegetationStudioPro.Runtime/VegetationCellSpawner.cs")

    if fix_text_replacements(
        scripts_dir / "IAF.Plugins" / "FluffyUnderware" / "Curvy" / "Generator" / "CGModule.cs",
        [
            (
                "\t\tpublic List<CGModuleInputSlot> GetInputSlots(Type filterType = null)\n"
                "\t\t{\n"
                "\t\t\tif (filterType == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn new List<CGModuleInputSlot>(Input);\n"
                "\t\t\t}\n",
                "\t\tpublic List<CGModuleInputSlot> GetInputSlots(Type filterType = null)\n"
                "\t\t{\n"
                "\t\t\tif (Input == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn new List<CGModuleInputSlot>();\n"
                "\t\t\t}\n"
                "\t\t\tif (filterType == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn new List<CGModuleInputSlot>(Input);\n"
                "\t\t\t}\n",
            ),
            (
                "\t\tpublic List<CGModuleOutputSlot> GetOutputSlots(Type filterType = null)\n"
                "\t\t{\n"
                "\t\t\tif (filterType == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn new List<CGModuleOutputSlot>(Output);\n"
                "\t\t\t}\n",
                "\t\tpublic List<CGModuleOutputSlot> GetOutputSlots(Type filterType = null)\n"
                "\t\t{\n"
                "\t\t\tif (Output == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn new List<CGModuleOutputSlot>();\n"
                "\t\t\t}\n"
                "\t\t\tif (filterType == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn new List<CGModuleOutputSlot>(Output);\n"
                "\t\t\t}\n",
            ),
        ],
    ):
        modified.append("IAF.Plugins/FluffyUnderware/Curvy/Generator/CGModule.cs")

    # Guard [ExecuteInEditMode] water/SDF components during headless -batchmode -nographics builds
    headless_guard = (
        "\t\tif (!Application.isPlaying && (Application.isBatchMode || SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null))\n"
        "\t\t{\n"
        "\t\t\treturn;\n"
        "\t\t}\n"
    )
    if fix_text_replacements(
        ac_dir / "WaterMaps.cs",
        [
            (
                "\tprivate void Awake()\n\t{\n\t\tif (WaterGlobals.WaterFlowMap == null)\n",
                "\tprivate void Awake()\n\t{\n" + headless_guard + "\t\tif (WaterGlobals.WaterFlowMap == null)\n",
            ),
            (
                "\tprivate void OnEnable()\n\t{\n\t\tif (_waterHeightmapCamera == null)\n",
                "\tprivate void OnEnable()\n\t{\n" + headless_guard + "\t\tif (_waterHeightmapCamera == null)\n",
            ),
            (
                "\tprivate void LateUpdate()\n\t{\n\t\tSetShaderGlobals();\n",
                "\tprivate void LateUpdate()\n\t{\n" + headless_guard + "\t\tSetShaderGlobals();\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/WaterMaps.cs")

    headless_guard_fq = (
        "\t\tif (!Application.isPlaying && (Application.isBatchMode || SystemInfo.graphicsDeviceType == UnityEngine.Rendering.GraphicsDeviceType.Null))\n"
        "\t\t{\n"
        "\t\t\treturn;\n"
        "\t\t}\n"
    )
    if fix_text_replacements(
        ac_dir / "VehicularWaterArbitrary.cs",
        [
            (
                "\tprivate void OnEnable()\n\t{\n\t\tif (WaterSim == null)\n",
                "\tprivate void OnEnable()\n\t{\n" + headless_guard_fq + "\t\tif (WaterSim == null)\n",
            ),
            (
                "\t\tif (!_fluidVolumeRenderer)\n"
                "\t\t{\n"
                "\t\t\tDebug.LogError($\"No renderer assigned to {this}, aborting\");\n"
                "\t\t\tbase.enabled = false;\n"
                "\t\t}\n",
                "\t\tif (!_fluidVolumeRenderer)\n"
                "\t\t{\n"
                "\t\t\tDebug.LogError($\"No renderer assigned to {this}, aborting\");\n"
                "\t\t\tbase.enabled = false;\n"
                "\t\t\treturn;\n"
                "\t\t}\n",
            ),
            (
                "\t\tif (Application.isPlaying)\n"
                "\t\t{\n"
                "\t\t\t_currentCamera = ((Shell.Instance != null) ? Shell.Instance.CameraService.ActiveCamera : Camera.main);\n"
                "\t\t\tbool flag = (_vehicleRigidbody.position - _currentCamera.transform.position).sqrMagnitude > _camPauseDistance * _camPauseDistance && !_hasPlayerFishInside;\n"
                "\t\t\t_pauseTimer = (flag ? 0.1f : _pauseTimer);\n"
                "\t\t\tif (!flag)\n"
                "\t\t\t{\n"
                "\t\t\t\t_completedPauseUpdate = false;\n"
                "\t\t\t}\n"
                "\t\t}\n",
                "\t\tif (Application.isPlaying)\n"
                "\t\t{\n"
                "\t\t\t_currentCamera = ((Shell.Instance != null && Shell.Instance.CameraService != null) ? Shell.Instance.CameraService.ActiveCamera : Camera.main);\n"
                "\t\t\tif (_currentCamera != null && _vehicleRigidbody != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tbool flag = (_vehicleRigidbody.position - _currentCamera.transform.position).sqrMagnitude > _camPauseDistance * _camPauseDistance && !_hasPlayerFishInside;\n"
                "\t\t\t\t_pauseTimer = (flag ? 0.1f : _pauseTimer);\n"
                "\t\t\t\tif (!flag)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_completedPauseUpdate = false;\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n",
            ),
            (
                "\t\tif (_hasRegisteredCallBack && Shell.Instance.LevelService.HasFishManager)\n"
                "\t\t{\n"
                "\t\t\tFishManager fishManager = Shell.Instance.LevelService.FishManager;\n"
                "\t\t\tfishManager.ActiveFishChanged = (FishManager.ActiveFishChangedDelegate)Delegate.Remove(fishManager.ActiveFishChanged, new FishManager.ActiveFishChangedDelegate(PlayerFishCheck));\n"
                "\t\t}\n"
                "\t\tif (Application.isPlaying)\n"
                "\t\t{\n"
                "\t\t\t_fluidVolumeRenderer.materials = _fluidVolumeInsideMaterials;\n"
                "\t\t}\n",
                "\t\tif (_hasRegisteredCallBack && Shell.Instance != null && Shell.Instance.LevelService != null && Shell.Instance.LevelService.HasFishManager && Shell.Instance.LevelService.FishManager != null)\n"
                "\t\t{\n"
                "\t\t\tFishManager fishManager = Shell.Instance.LevelService.FishManager;\n"
                "\t\t\tfishManager.ActiveFishChanged = (FishManager.ActiveFishChangedDelegate)Delegate.Remove(fishManager.ActiveFishChanged, new FishManager.ActiveFishChangedDelegate(PlayerFishCheck));\n"
                "\t\t\t_hasRegisteredCallBack = false;\n"
                "\t\t}\n"
                "\t\telse\n"
                "\t\t{\n"
                "\t\t\t_hasRegisteredCallBack = false;\n"
                "\t\t}\n"
                "\t\tif (Application.isPlaying && _fluidVolumeRenderer != null && _fluidVolumeInsideMaterials != null && _fluidVolumeInsideMaterials.Length > 0)\n"
                "\t\t{\n"
                "\t\t\tbool hasNullMaterial = false;\n"
                "\t\t\tfor (int i = 0; i < _fluidVolumeInsideMaterials.Length; i++)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (_fluidVolumeInsideMaterials[i] == null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\thasNullMaterial = true;\n"
                "\t\t\t\t\tbreak;\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t\tif (!hasNullMaterial)\n"
                "\t\t\t{\n"
                "\t\t\t\t_fluidVolumeRenderer.materials = _fluidVolumeInsideMaterials;\n"
                "\t\t\t}\n"
                "\t\t}\n",
            ),
            (
                "\tprivate void UpdateRenderer()\n"
                "\t{\n"
                "\t\tif (Application.isPlaying && _fluidVolumeOutsideMat != null)\n"
                "\t\t{\n"
                "\t\t\tCamera camera = ((Shell.Instance != null) ? Shell.Instance.CameraService.ActiveCamera : Camera.main);\n"
                "\t\t\tif (camera != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tTransform transform = camera.transform;\n"
                "\t\t\t\tVector3 wsPoint = transform.position + transform.forward * camera.nearClipPlane;\n"
                "\t\t\t\tbool flag = MeshVolume.IsWsPointInVolume(wsPoint);\n"
                "\t\t\t\tif (flag)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_fluidVolumeRenderer.materials = _fluidVolumeInsideMaterials;\n"
                "\t\t\t\t}\n"
                "\t\t\t\telse\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_fluidVolumeRenderer.materials = _fluidVolumeOutsideMaterials;\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif ((bool)_densityVolume)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_densityVolume.enabled = flag;\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\t_fluidVolumeRenderer.GetPropertyBlock(_materialPropertyBlock);\n"
                "\t\tVehicularWaterSim waterSim = WaterSim;\n"
                "\t\t_materialPropertyBlock.SetTexture(WaterHeightId, waterSim.SpringTex);\n"
                "\t\t_materialPropertyBlock.SetTexture(WaterNormalsId, waterSim.NormTex);\n"
                "\t\t_materialPropertyBlock.SetVector(FluidExtentsId, _fluidBounds.extents);\n"
                "\t\t_materialPropertyBlock.SetVector(FluidBoundsOffsetId, _vehicleBoundsData.PositionOffset);\n"
                "\t\t_materialPropertyBlock.SetColor(FluidColorId, _fluidColor);\n"
                "\t\t_fluidVolumeRenderer.SetPropertyBlock(_materialPropertyBlock);\n"
                "\t\t_fluidSurfaceRenderer.SetPropertyBlock(_materialPropertyBlock);\n",
                "\tprivate static bool AreMaterialsValid(Material[] materials)\n"
                "\t{\n"
                "\t\tif (materials == null || materials.Length == 0)\n"
                "\t\t{\n"
                "\t\t\treturn false;\n"
                "\t\t}\n"
                "\t\tfor (int i = 0; i < materials.Length; i++)\n"
                "\t\t{\n"
                "\t\t\tif (materials[i] == null)\n"
                "\t\t\t{\n"
                "\t\t\t\treturn false;\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\treturn true;\n"
                "\t}\n\n"
                "\tprivate void UpdateRenderer()\n"
                "\t{\n"
                "\t\tif (Application.isPlaying && _fluidVolumeOutsideMat != null && _fluidVolumeRenderer != null && MeshVolume != null)\n"
                "\t\t{\n"
                "\t\t\tCamera camera = ((Shell.Instance != null && Shell.Instance.CameraService != null) ? Shell.Instance.CameraService.ActiveCamera : Camera.main);\n"
                "\t\t\tif (camera != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tTransform transform = camera.transform;\n"
                "\t\t\t\tVector3 wsPoint = transform.position + transform.forward * camera.nearClipPlane;\n"
                "\t\t\t\tbool flag = MeshVolume.IsWsPointInVolume(wsPoint);\n"
                "\t\t\t\tif (flag)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tif (AreMaterialsValid(_fluidVolumeInsideMaterials))\n"
                "\t\t\t\t\t{\n"
                "\t\t\t\t\t\t_fluidVolumeRenderer.materials = _fluidVolumeInsideMaterials;\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t}\n"
                "\t\t\t\telse\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tif (AreMaterialsValid(_fluidVolumeOutsideMaterials))\n"
                "\t\t\t\t\t{\n"
                "\t\t\t\t\t\t_fluidVolumeRenderer.materials = _fluidVolumeOutsideMaterials;\n"
                "\t\t\t\t\t}\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif ((bool)_densityVolume)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_densityVolume.enabled = flag;\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\tVehicularWaterSim waterSim = WaterSim;\n"
                "\t\tif (_fluidVolumeRenderer == null || _fluidSurfaceRenderer == null || _materialPropertyBlock == null || waterSim == null)\n"
                "\t\t{\n"
                "\t\t\treturn;\n"
                "\t\t}\n"
                "\t\t_fluidVolumeRenderer.GetPropertyBlock(_materialPropertyBlock);\n"
                "\t\t_materialPropertyBlock.SetTexture(WaterHeightId, waterSim.SpringTex);\n"
                "\t\t_materialPropertyBlock.SetTexture(WaterNormalsId, waterSim.NormTex);\n"
                "\t\t_materialPropertyBlock.SetVector(FluidExtentsId, _fluidBounds.extents);\n"
                "\t\t_materialPropertyBlock.SetVector(FluidBoundsOffsetId, _vehicleBoundsData.PositionOffset);\n"
                "\t\t_materialPropertyBlock.SetColor(FluidColorId, _fluidColor);\n"
                "\t\t_fluidVolumeRenderer.SetPropertyBlock(_materialPropertyBlock);\n"
                "\t\t_fluidSurfaceRenderer.SetPropertyBlock(_materialPropertyBlock);\n",
            ),
            (
                "\t\tif (_fluidVolumeRenderer == null || _fluidSurfaceRenderer == null || _materialPropertyBlock == null || waterSim == null || _vehicleBoundsData == null)\n",
                "\t\tif (_fluidVolumeRenderer == null || _fluidSurfaceRenderer == null || _materialPropertyBlock == null || waterSim == null)\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/VehicularWaterArbitrary.cs")

    curvy_destroy_re = re.compile(
        r"(\t\tpublic void Destroy\(CGModule cgModule, Component obj, string context, bool kill\)\n"
        r"\t\t\{\n)"
        r".*?"
        r"(\n\t\t\}\n)",
        re.DOTALL,
    )
    curvy_destroy_replacement = (
        r"\1"
        "\t\t\tif (obj != null)\n"
        "\t\t\t{\n"
        "\t\t\t\tif (Application.isPlaying)\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\tObject.Destroy(obj.gameObject);\n"
        "\t\t\t\t}\n"
        "\t\t\t\telse\n"
        "\t\t\t\t{\n"
        "\t\t\t\t\tObject.DestroyImmediate(obj.gameObject);\n"
        "\t\t\t\t}\n"
        "\t\t\t}"
        r"\2"
    )
    for curvy_loader in ("CGShapeResourceLoader.cs", "CGSplineResourceLoader.cs"):
        loader_path = scripts_dir / "IAF.Plugins" / "FluffyUnderware" / "Curvy" / "Generator" / curvy_loader
        if loader_path.is_file():
            raw_loader = loader_path.read_text(encoding="utf-8", errors="replace")
            fixed_loader = curvy_destroy_re.sub(curvy_destroy_replacement, raw_loader, count=1)
            if write_text_if_changed(loader_path, fixed_loader):
                modified.append(f"IAF.Plugins/FluffyUnderware/Curvy/Generator/{curvy_loader}")

    water_shader = project_root / "Assets" / "Shader" / "IamFish_Water_Arbitrary Water.shader"
    if water_shader.is_file() and fix_text_replacements(
        water_shader,
        [
            (
                '\t\t[NoScaleOffset] _AnimatedRefractionNormals ("Animated Refraction Map", 2D) = "bump" {}\n'
                '\t\t[NoScaleOffset] _AnimatedRefractionNormals ("Animated Refraction Map", 2D) = "bump" {}\n',
                '\t\t[NoScaleOffset] _AnimatedRefractionNormals ("Animated Refraction Map", 2D) = "bump" {}\n',
            )
        ],
    ):
        modified.append("Assets/Shader/IamFish_Water_Arbitrary Water.shader")

    drink_ctrl = project_root / "Assets" / "AnimatorController" / "AntagonistDrinkFish.controller"
    if drink_ctrl.is_file() and fix_text_replacements(
        drink_ctrl,
        [
            (
                "  m_Conditions:\n"
                "  - m_ConditionMode: 2\n"
                "    m_ConditionEvent: Drink\n"
                "    m_EventTreshold: 0\n"
                "  m_DstStateMachine: {fileID: 0}\n"
                "  m_DstState: {fileID: 1102099118695303065}\n",
                "  m_Conditions: []\n"
                "  m_DstStateMachine: {fileID: 0}\n"
                "  m_DstState: {fileID: 1102099118695303065}\n",
            )
        ],
    ):
        modified.append("Assets/AnimatorController/AntagonistDrinkFish.controller")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "GameplayObjects" / "FireFishAlongPath.cs",
        [
            (
                "\t\tprivate void Awake()\n"
                "\t\t{\n"
                "\t\t\t_fishController = _fish.GetComponent<FishController>();\n"
                "\t\t}\n",
                "\t\tprivate void Awake()\n"
                "\t\t{\n"
                "\t\t\tif (_fish != null)\n"
                "\t\t\t{\n"
                "\t\t\t\t_fishController = _fish.GetComponent<FishController>();\n"
                "\t\t\t}\n"
                "\t\t}\n",
            ),
            (
                "\t\tpublic void FireFish()\n"
                "\t\t{\n"
                "\t\t\tif (!(_coolDown > 0f) && (_isAllowedInWater || !_fishController.InWater))\n"
                "\t\t\t{\n"
                "\t\t\t\tif (_disableFishMovementTime > 0f)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_fishController.DisableControlFor(_disableFishMovementTime);\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (_disableFishAbility && _fishController != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_fishController.ForceDisableAbility();\n"
                "\t\t\t\t}\n"
                "\t\t\t\t_coolDown = 1f;\n"
                "\t\t\t\tStartCoroutine(DelayedFire());\n"
                "\t\t\t}\n"
                "\t\t}\n",
                "\t\tpublic void FireFish()\n"
                "\t\t{\n"
                "\t\t\tif (!(_coolDown > 0f) && (_isAllowedInWater || (_fishController != null && !_fishController.InWater)))\n"
                "\t\t\t{\n"
                "\t\t\t\tif (_disableFishMovementTime > 0f && _fishController != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_fishController.DisableControlFor(_disableFishMovementTime);\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (_disableFishAbility && _fishController != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_fishController.ForceDisableAbility();\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (_fish != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\t_coolDown = 1f;\n"
                "\t\t\t\t\tStartCoroutine(DelayedFire());\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/GameplayObjects/FireFishAlongPath.cs")

    if fix_text_replacements(
        ac_dir / "CarVisualsUpdater.cs",
        [
            (
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\tforeach (CarVisuals carVisuals in _carVisualsList)\n"
                "\t\t{\n"
                "\t\t\tUnityEngine.Object.Destroy(carVisuals);\n"
                "\t\t}\n"
                "\t\t_carVisualsList.Clear();\n"
                "\t}\n\n"
                "\tprivate void Update()\n"
                "\t{\n"
                "\t\t_camera = Shell.Instance.CameraService.ActiveCamera;\n"
                "\t\tforeach (CarVisuals carVisuals in _carVisualsList)\n"
                "\t\t{\n"
                "\t\t\tif (carVisuals.isActiveAndEnabled)\n"
                "\t\t\t{\n"
                "\t\t\t\tDoUpdate(carVisuals);\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t}\n",
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\tforeach (CarVisuals carVisuals in new List<CarVisuals>(_carVisualsList))\n"
                "\t\t{\n"
                "\t\t\tif (carVisuals != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tUnityEngine.Object.Destroy(carVisuals);\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\t_carVisualsList.Clear();\n"
                "\t}\n\n"
                "\tprivate void Update()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.CameraService != null)\n"
                "\t\t{\n"
                "\t\t\t_camera = Shell.Instance.CameraService.ActiveCamera;\n"
                "\t\t}\n"
                "\t\tforeach (CarVisuals carVisuals in new List<CarVisuals>(_carVisualsList))\n"
                "\t\t{\n"
                "\t\t\tif (carVisuals != null && carVisuals.isActiveAndEnabled)\n"
                "\t\t\t{\n"
                "\t\t\t\tDoUpdate(carVisuals);\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/CarVisualsUpdater.cs")

    if fix_text_replacements(
        ac_dir / "BirdThreatArea.cs",
        [
            (
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\tShell.Instance.LevelService.CheckpointSystem.OnCheckPointSkipped -= OnCheckPointSkip;\n"
                "\t}\n",
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.LevelService != null && Shell.Instance.LevelService.CheckpointSystem != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.LevelService.CheckpointSystem.OnCheckPointSkipped -= OnCheckPointSkip;\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/BirdThreatArea.cs")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "CauseAndEffect" / "GameCauseLevelStart.cs",
        [
            (
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.CutSceneService.OnCutSceneFinished -= CutsceneFinished;\n"
                "\t\t\tif (Shell.Instance.LevelService.HasFishManager)\n"
                "\t\t\t{\n"
                "\t\t\t\tShell.Instance.LevelService.CheckpointSystem.RestartAtBeginning -= LevelRespawnedBeforeCheckpoints;\n"
                "\t\t\t}\n"
                "\t\t}\n",
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tif (Shell.Instance != null && Shell.Instance.CutSceneService != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tShell.Instance.CutSceneService.OnCutSceneFinished -= CutsceneFinished;\n"
                "\t\t\t}\n"
                "\t\t\tif (Shell.Instance != null && Shell.Instance.LevelService != null && Shell.Instance.LevelService.HasFishManager && Shell.Instance.LevelService.CheckpointSystem != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tShell.Instance.LevelService.CheckpointSystem.RestartAtBeginning -= LevelRespawnedBeforeCheckpoints;\n"
                "\t\t\t}\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/CauseAndEffect/GameCauseLevelStart.cs")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "Checkpoints" / "CheckpointSystem.cs",
        [
            (
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.CutSceneService.OnCutSceneFinished -= PositionCameraCorrectly;\n"
                "\t\t\t_levelStateSystem = null;\n"
                "\t\t}\n",
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tif (Shell.Instance != null && Shell.Instance.CutSceneService != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tShell.Instance.CutSceneService.OnCutSceneFinished -= PositionCameraCorrectly;\n"
                "\t\t\t}\n"
                "\t\t\t_levelStateSystem = null;\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/Checkpoints/CheckpointSystem.cs")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "Player" / "FishManager.cs",
        [
            (
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.CutSceneService.Cleanup();\n"
                "\t\t\tShell.Instance.LevelService.UnRegisterFishManager();\n"
                "\t\t\tShell.Instance.SceneManager.SceneHasChange -= SceneHasChanged;\n"
                "\t\t\tShell.Instance.WaterForcesService.CleanUp();\n"
                "\t\t}\n",
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tif (Shell.Instance != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (Shell.Instance.CutSceneService != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tShell.Instance.CutSceneService.Cleanup();\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (Shell.Instance.LevelService != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tShell.Instance.LevelService.UnRegisterFishManager();\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (Shell.Instance.SceneManager != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tShell.Instance.SceneManager.SceneHasChange -= SceneHasChanged;\n"
                "\t\t\t\t}\n"
                "\t\t\t\tif (Shell.Instance.WaterForcesService != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tShell.Instance.WaterForcesService.CleanUp();\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/Player/FishManager.cs")

    if fix_text_replacements(
        ac_dir / "NigelController.cs",
        [
            (
                "\tprotected void OnDestroy()\n"
                "\t{\n"
                "\t\tNigelTrigger loungeStartCollider = _loungeStartCollider;\n"
                "\t\tloungeStartCollider.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(loungeStartCollider.OnTriggerEntered, new Action<NigelTrigger>(StartLoungeArea));\n"
                "\t\tNigelTrigger initialCorridorStartCollider = _initialCorridorStartCollider;\n"
                "\t\tinitialCorridorStartCollider.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(initialCorridorStartCollider.OnTriggerEntered, new Action<NigelTrigger>(StartInitialCorridorChase));\n"
                "\t\tforeach (NigelDashStartEndPoints nigelDashStartEndPoint in _nigelDashStartEndPoints)\n"
                "\t\t{\n"
                "\t\t\tNigelTrigger collider = nigelDashStartEndPoint.Collider;\n"
                "\t\t\tcollider.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(collider.OnTriggerEntered, new Action<NigelTrigger>(StartNigelDash));\n"
                "\t\t}\n"
                "\t\tShell.Instance.LevelService.CheckpointSystem.OnCheckPointSkipped -= OnCheckPointSkip;\n"
                "\t\tNigelAnimator nigelAnimator = _nigelAnimator;\n"
                "\t\tnigelAnimator.CompletedKickAttempt = (Action)Delegate.Remove(nigelAnimator.CompletedKickAttempt, new Action(CompletedKickAttempt));\n"
                "\t\tNigelTrigger stopAndLookForFishTrigger = _stopAndLookForFishTrigger;\n"
                "\t\tstopAndLookForFishTrigger.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(stopAndLookForFishTrigger.OnTriggerEntered, new Action<NigelTrigger>(LookForFishOnTrigger));\n"
                "\t\tNigelTrigger[] deactivationTriggers = _deactivationTriggers;\n"
                "\t\tforeach (NigelTrigger obj in deactivationTriggers)\n"
                "\t\t{\n"
                "\t\t\tobj.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(obj.OnTriggerEntered, new Action<NigelTrigger>(DeactivateNigel));\n"
                "\t\t}\n"
                "\t}\n",
                "\tprotected void OnDestroy()\n"
                "\t{\n"
                "\t\tif (_loungeStartCollider != null)\n"
                "\t\t{\n"
                "\t\t\t_loungeStartCollider.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(_loungeStartCollider.OnTriggerEntered, new Action<NigelTrigger>(StartLoungeArea));\n"
                "\t\t}\n"
                "\t\tif (_initialCorridorStartCollider != null)\n"
                "\t\t{\n"
                "\t\t\t_initialCorridorStartCollider.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(_initialCorridorStartCollider.OnTriggerEntered, new Action<NigelTrigger>(StartInitialCorridorChase));\n"
                "\t\t}\n"
                "\t\tif (_nigelDashStartEndPoints != null)\n"
                "\t\t{\n"
                "\t\t\tforeach (NigelDashStartEndPoints nigelDashStartEndPoint in _nigelDashStartEndPoints)\n"
                "\t\t\t{\n"
                "\t\t\t\tNigelTrigger collider = nigelDashStartEndPoint.Collider;\n"
                "\t\t\t\tif (collider != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tcollider.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(collider.OnTriggerEntered, new Action<NigelTrigger>(StartNigelDash));\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.LevelService != null && Shell.Instance.LevelService.HasFishManager && Shell.Instance.LevelService.CheckpointSystem != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.LevelService.CheckpointSystem.OnCheckPointSkipped -= OnCheckPointSkip;\n"
                "\t\t}\n"
                "\t\tif (_nigelAnimator != null)\n"
                "\t\t{\n"
                "\t\t\t_nigelAnimator.CompletedKickAttempt = (Action)Delegate.Remove(_nigelAnimator.CompletedKickAttempt, new Action(CompletedKickAttempt));\n"
                "\t\t}\n"
                "\t\tif (_stopAndLookForFishTrigger != null)\n"
                "\t\t{\n"
                "\t\t\t_stopAndLookForFishTrigger.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(_stopAndLookForFishTrigger.OnTriggerEntered, new Action<NigelTrigger>(LookForFishOnTrigger));\n"
                "\t\t}\n"
                "\t\tif (_deactivationTriggers != null)\n"
                "\t\t{\n"
                "\t\t\tforeach (NigelTrigger obj in _deactivationTriggers)\n"
                "\t\t\t{\n"
                "\t\t\t\tif (obj != null)\n"
                "\t\t\t\t{\n"
                "\t\t\t\t\tobj.OnTriggerEntered = (Action<NigelTrigger>)Delegate.Remove(obj.OnTriggerEntered, new Action<NigelTrigger>(DeactivateNigel));\n"
                "\t\t\t\t}\n"
                "\t\t\t}\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/NigelController.cs")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "Vehicles" / "DrunkAntagonistHealth.cs",
        [
            (
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.LevelService.CheckpointSystem.OnCheckPointSkipped -= OnCheckPointSkip;\n"
                "\t\t}\n",
                "\t\tprivate void OnDestroy()\n"
                "\t\t{\n"
                "\t\t\tif (Shell.Instance != null && Shell.Instance.LevelService != null && Shell.Instance.LevelService.CheckpointSystem != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tShell.Instance.LevelService.CheckpointSystem.OnCheckPointSkipped -= OnCheckPointSkip;\n"
                "\t\t\t}\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/Vehicles/DrunkAntagonistHealth.cs")

    if fix_text_replacements(
        ac_dir / "CollectableObject.cs",
        [
            (
                "\tprivate void OnEnable()\n"
                "\t{\n"
                "\t\tShell.Instance.LevelService.OnLevelComplete += MarkCollectableAsFound;\n"
                "\t}\n\n"
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tShell.Instance.LevelService.OnLevelComplete -= MarkCollectableAsFound;\n"
                "\t}\n",
                "\tprivate void OnEnable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.LevelService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.LevelService.OnLevelComplete += MarkCollectableAsFound;\n"
                "\t\t}\n"
                "\t}\n\n"
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.LevelService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.LevelService.OnLevelComplete -= MarkCollectableAsFound;\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/CollectableObject.cs")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "Input" / "ControllerSpecificObject.cs",
        [
            (
                "\t\tprivate void OnDisable()\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.InputService.ControllerTypeChanged -= OnControllerChanged;\n"
                "\t\t}\n",
                "\t\tprivate void OnDisable()\n"
                "\t\t{\n"
                "\t\t\tif (Shell.Instance != null && Shell.Instance.InputService != null)\n"
                "\t\t\t{\n"
                "\t\t\t\tShell.Instance.InputService.ControllerTypeChanged -= OnControllerChanged;\n"
                "\t\t\t}\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/Input/ControllerSpecificObject.cs")

    if fix_text_replacements(
        ac_dir / "InputUiHud.cs",
        [
            (
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tShell.Instance.InputService.ControllerTypeChanged -= OnControllerChanged;\n"
                "\t}\n",
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.InputService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.InputService.ControllerTypeChanged -= OnControllerChanged;\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/InputUiHud.cs")

    if fix_text_replacements(
        ac_dir / "PauseControllerModeUI.cs",
        [
            (
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tShell.Instance.InputService.ControllerTypeChanged -= OnControllerChanged;\n",
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.InputService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.InputService.ControllerTypeChanged -= OnControllerChanged;\n"
                "\t\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/PauseControllerModeUI.cs")

    if fix_text_replacements(
        ac_dir / "TMPFontSwitcher.cs",
        [
            (
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tShell.Instance.LocalizationService.OnLanguageChanged -= SetFont;\n"
                "\t}\n",
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.LocalizationService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.LocalizationService.OnLanguageChanged -= SetFont;\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/TMPFontSwitcher.cs")

    if fix_text_replacements(
        ac_dir / "XboxLoginPanel.cs",
        [
            (
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\t_switchUser.onClick.RemoveAllListeners();\n"
                "\t\tShell.Instance.PlatformService.PlatformUserChanged -= SetUserData;\n"
                "\t\tLeanLocalization.OnLocalizationChanged -= SetUserData;\n"
                "\t}\n",
                "\tprivate void OnDisable()\n"
                "\t{\n"
                "\t\t_switchUser.onClick.RemoveAllListeners();\n"
                "\t\tif (Shell.Instance != null && Shell.Instance.PlatformService != null)\n"
                "\t\t{\n"
                "\t\t\tShell.Instance.PlatformService.PlatformUserChanged -= SetUserData;\n"
                "\t\t}\n"
                "\t\tLeanLocalization.OnLocalizationChanged -= SetUserData;\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/XboxLoginPanel.cs")

    if fix_text_replacements(
        ac_dir / "MeshVolumeArbitrary.cs",
        [
            (
                "\t\telse\n\t\t{\n\t\t\tDebug.LogError($\"Missing SDF data on {this}\");\n\t\t}\n",
                "\t\telse if (Application.isPlaying || (!Application.isBatchMode && SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.Null))\n\t\t{\n\t\t\tDebug.LogError($\"Missing SDF data on {this}\");\n\t\t}\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/MeshVolumeArbitrary.cs")

    if fix_text_replacements(
        ac_dir / "FishDeath.cs",
        [
            (
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\t_fishController.ExitedWater -= OnExitedWater;\n"
                "\t\t_fishController.EnteredWater -= OnEnteredWater;\n"
                "\t\t_fishController.EnteredTrash -= OnExitedWater;\n"
                "\t\t_fishController.ExitedTrash -= OnExitedTrash;\n"
                "\t\t_fishController.RunOver -= OnFishRunOver;\n"
                "\t\t_fishController.ExitedShallowWater -= OnExitedWater;\n"
                "\t\t_fishController.EnteredShallowWater -= OnEnteredWater;\n"
                "\t}\n",
                "\tprivate void OnDestroy()\n"
                "\t{\n"
                "\t\tif (_fishController != null)\n"
                "\t\t{\n"
                "\t\t\t_fishController.ExitedWater -= OnExitedWater;\n"
                "\t\t\t_fishController.EnteredWater -= OnEnteredWater;\n"
                "\t\t\t_fishController.EnteredTrash -= OnExitedWater;\n"
                "\t\t\t_fishController.ExitedTrash -= OnExitedTrash;\n"
                "\t\t\t_fishController.RunOver -= OnFishRunOver;\n"
                "\t\t\t_fishController.ExitedShallowWater -= OnExitedWater;\n"
                "\t\t\t_fishController.EnteredShallowWater -= OnEnteredWater;\n"
                "\t\t}\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/FishDeath.cs")

    if fix_text_replacements(
        ac_dir / "GameEffectTranslateTransform.cs",
        [
            (
                "\tprivate void DoTranslation()\n"
                "\t{\n"
                "\t\tif (_targetTransformOverride.localPosition != _targetLocalPosition)\n"
                "\t\t{\n"
                "\t\t\t_targetTransformOverride.localPosition = Vector3.Lerp(_targetTransformOverride.localPosition, _targetLocalPosition, _lerpSpeed * Time.deltaTime);\n"
                "\t\t}\n"
                "\t}\n",
                "\tprivate Transform TargetTransform => _targetTransformOverride != null ? _targetTransformOverride : base.transform;\n\n"
                "\tprivate void DoTranslation()\n"
                "\t{\n"
                "\t\tTransform target = TargetTransform;\n"
                "\t\tif (target.localPosition != _targetLocalPosition)\n"
                "\t\t{\n"
                "\t\t\ttarget.localPosition = Vector3.Lerp(target.localPosition, _targetLocalPosition, _lerpSpeed * Time.deltaTime);\n"
                "\t\t}\n"
                "\t}\n",
            ),
            (
                "\tpublic override void LoadState(string data)\n"
                "\t{\n"
                "\t\tbase.LoadState(data);\n"
                "\t\t_targetTransformOverride.localPosition = new Vector3(Convert.ToSingle(_levelStateData[\"localTranslateX\"]), Convert.ToSingle(_levelStateData[\"localTranslateY\"]), Convert.ToSingle(_levelStateData[\"localTranslateZ\"]));\n"
                "\t}\n\n"
                "\tpublic override string SaveState()\n"
                "\t{\n"
                "\t\tVector3 localPosition = _targetTransformOverride.localPosition;\n",
                "\tpublic override void LoadState(string data)\n"
                "\t{\n"
                "\t\tbase.LoadState(data);\n"
                "\t\tTargetTransform.localPosition = new Vector3(Convert.ToSingle(_levelStateData[\"localTranslateX\"]), Convert.ToSingle(_levelStateData[\"localTranslateY\"]), Convert.ToSingle(_levelStateData[\"localTranslateZ\"]));\n"
                "\t}\n\n"
                "\tpublic override string SaveState()\n"
                "\t{\n"
                "\t\tVector3 localPosition = TargetTransform.localPosition;\n",
            ),
        ],
    ):
        modified.append("Assembly-CSharp/GameEffectTranslateTransform.cs")

    if fix_text_replacements(
        ac_dir / "PipeCamFollowSpline.cs",
        [
            (
                "\tprivate void InitializeCinemachineCamSettings()\n"
                "\t{\n"
                "\t\t_pipeCamVirtualCamera = _pipeCam.GetComponent<CinemachineVirtualCamera>();\n"
                "\t\t_vCamVirtualCamera = _vCam.GetComponent<CinemachineVirtualCamera>();\n"
                "\t\t_defaultBlendTime = _cinemachineBrain.m_DefaultBlend.m_Time;\n"
                "\t\t_pipeCamVirtualCamera.m_Priority = _vCamVirtualCamera.m_Priority - 1;\n",
                "\tprivate void InitializeCinemachineCamSettings()\n"
                "\t{\n"
                "\t\tif (_pipeCam == null || _vCam == null)\n"
                "\t\t{\n"
                "\t\t\treturn;\n"
                "\t\t}\n"
                "\t\t_pipeCamVirtualCamera = _pipeCam.GetComponent<CinemachineVirtualCamera>();\n"
                "\t\t_vCamVirtualCamera = _vCam.GetComponent<CinemachineVirtualCamera>();\n"
                "\t\tif (_cinemachineBrain != null)\n"
                "\t\t{\n"
                "\t\t\t_defaultBlendTime = _cinemachineBrain.m_DefaultBlend.m_Time;\n"
                "\t\t}\n"
                "\t\tif (_pipeCamVirtualCamera == null || _vCamVirtualCamera == null)\n"
                "\t\t{\n"
                "\t\t\treturn;\n"
                "\t\t}\n"
                "\t\t_pipeCamVirtualCamera.m_Priority = _vCamVirtualCamera.m_Priority - 1;\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/PipeCamFollowSpline.cs")

    if fix_text_replacements(
        ac_dir / "CutsceneReunions.cs",
        [
            (
                "\tprivate void ReturnToMap(CutSceneService.PlayPoint playpoint, bool skipped)\n"
                "\t{\n"
                "\t\tShell.Instance.CutSceneService.OnCutSceneFinished -= ReturnToMap;\n"
                "\t\tDebug.Log(\"CutsceneReunions Return to map\");\n"
                "\t\tShell.Instance.SceneManager.LoadMapScreen();\n"
                "\t}\n",
                "\tprivate void ReturnToMap(CutSceneService.PlayPoint playpoint, bool skipped)\n"
                "\t{\n"
                "\t\tShell.Instance.CutSceneService.OnCutSceneFinished -= ReturnToMap;\n"
                "\t\tif (LinuxSmokeTestRunner.IsSmokeTestActive)\n"
                "\t\t{\n"
                "\t\t\tDebug.Log(\"CutsceneReunions Return to map (suppressed in smoke test)\");\n"
                "\t\t\treturn;\n"
                "\t\t}\n"
                "\t\tDebug.Log(\"CutsceneReunions Return to map\");\n"
                "\t\tShell.Instance.SceneManager.LoadMapScreen();\n"
                "\t}\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/CutsceneReunions.cs")

    if fix_text_replacements(
        ac_dir / "IAmFish" / "Core" / "Services" / "IAFSceneManager.cs",
        [
            (
                "\t\tprivate void StartLoadingScene(Constants.SceneType sceneType, string targetSceneName)\n"
                "\t\t{\n"
                "\t\t\tTime.timeScale = 0f;\n",
                "\t\tprivate void StartLoadingScene(Constants.SceneType sceneType, string targetSceneName)\n"
                "\t\t{\n"
                "\t\t\tif (LinuxSmokeTestRunner.IsSceneTraversalActive)\n"
                "\t\t\t{\n"
                "\t\t\t\tUnityEngine.Debug.Log(\"[SmokeTest] Ignoring concurrent StartLoadingScene during smoke traversal: \" + targetSceneName);\n"
                "\t\t\t\treturn;\n"
                "\t\t\t}\n"
                "\t\t\tTime.timeScale = 0f;\n",
            )
        ],
    ):
        modified.append("Assembly-CSharp/IAmFish/Core/Services/IAFSceneManager.cs")

    log.info(f"Platform shims and portability guards applied ({len(modified)} entries).")
    return modified


def remediate_case_collisions(assets_dir: Path, log: LogBuffer) -> list[str]:
    """Rename case-colliding non-meta asset files in `Assets/` while preserving `.meta` GUIDs."""
    groups: dict[tuple[Path, str], list[Path]] = defaultdict(list)
    for root_dir, dirnames, filenames in os.walk(assets_dir):
        rel = Path(root_dir).relative_to(assets_dir)
        if rel.parts and rel.parts[0] in ("Resources", "StreamingAssets"):
            dirnames[:] = []
            continue
        dirnames.sort()
        for fname in sorted(filenames):
            if fname.endswith(".meta"):
                continue
            fpath = Path(root_dir) / fname
            groups[(fpath.parent, fname.lower())].append(fpath)

    renamed: list[str] = []
    for (_, _), paths in sorted(groups.items(), key=lambda kv: str(kv[0])):
        if len(paths) <= 1:
            continue
        for idx, path in enumerate(paths[1:], start=1):
            suffix_idx = idx
            while True:
                new_name = f"{path.stem}_case{suffix_idx}{path.suffix}"
                target = path.with_name(new_name)
                target_meta = path.with_name(f"{new_name}.meta")
                if not target.exists() and not target_meta.exists():
                    break
                suffix_idx += 1
            old_rel = str(path.relative_to(assets_dir))
            meta = path.with_name(f"{path.name}.meta")
            path.rename(target)
            if meta.is_file():
                meta.rename(target_meta)
            renamed.append(f"{old_rel} -> {target.name}")

    if renamed:
        log.info(f"Renamed {len(renamed)} case-colliding asset files in Assets/.")
    else:
        log.info("Case-collision check clean (0 duplicate-case assets).")
    return renamed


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


IAF_FEATURE_FLAGS_CS = """using System;

namespace UnityEngine.Rendering.HighDefinition
{
\t[GenerateHLSL(PackingRules.Exact, true, false, false, 1, false, false, false, -1)]
\t[Flags]
\tpublic enum IAFFeatureFlags : short
\t{
\t\tWaterFog = 1,
\t\tVolumetricCaustics = 2,
\t\tDirectSurfaceCaustics = 4,
\t\tReflectedSurfaceCaustics = 8,
\t\tTranslucentShadows = 0x10
\t}
}
"""

IAF_SHADER_IDS_CS = """namespace UnityEngine.Rendering.HighDefinition
{
\tpublic static class IAFShaderIds
\t{
\t\tpublic static readonly int _TimeParameters = Shader.PropertyToID("_TimeParameters");
\t\tpublic static readonly int _WaterFlowMap = Shader.PropertyToID("_WaterFlowMap");
\t\tpublic static readonly int _WaterDistanceField = Shader.PropertyToID("_WaterDistanceField");
\t\tpublic static readonly int _AnimatedNormalMap = Shader.PropertyToID("_AnimatedNormalMap");
\t\tpublic static readonly int _RealtimeWaterHeightMap = Shader.PropertyToID("_RealtimeWaterHeightMap");
\t\tpublic static readonly int _WorldPosToMapUV = Shader.PropertyToID("_WorldPosToMapUV");
\t\tpublic static readonly int _MaxWaterAbsorptionDistance = Shader.PropertyToID("_MaxWaterAbsorptionDistance");
\t\tpublic static readonly int _WaterAbsorptionIntensity = Shader.PropertyToID("_WaterAbsorptionIntensity");
\t\tpublic static readonly int _WaterAbsorptionFadeStartDistance = Shader.PropertyToID("_WaterAbsorptionFadeStartDistance");
\t\tpublic static readonly int _WaterAbsorptionFadePower = Shader.PropertyToID("_WaterAbsorptionFadePower");
\t\tpublic static readonly int _WaterFlowMapMin = Shader.PropertyToID("_WaterFlowMapMin");
\t\tpublic static readonly int _WaterFlowMapMax = Shader.PropertyToID("_WaterFlowMapMax");
\t\tpublic static readonly int _WaterDistanceFieldMin = Shader.PropertyToID("_WaterDistanceFieldMin");
\t\tpublic static readonly int _WaterDistanceFieldMax = Shader.PropertyToID("_WaterDistanceFieldMax");
\t\tpublic static readonly int _WaterAbsorptionRamp = Shader.PropertyToID("_WaterAbsorptionRamp");
\t\tpublic static readonly int _WaterRadianceRamp = Shader.PropertyToID("_WaterRadianceRamp");
\t\tpublic static readonly int _TranslucentShadowAlpha = Shader.PropertyToID("_TranslucentShadowAlpha");
\t\tpublic static readonly int _TranslucentShadowDepth = Shader.PropertyToID("_TranslucentShadowDepth");
\t\tpublic static readonly int _TranslucentShadowScale = Shader.PropertyToID("_TranslucentShadowScale");
\t\tpublic static readonly int _TranslucentShadowProjectionParams = Shader.PropertyToID("_TranslucentShadowProjectionParams");
\t\tpublic static readonly int _TranslucentShadowViewDistance = Shader.PropertyToID("_TranslucentShadowViewDistance");
\t\tpublic static readonly int _TranslucentShadowCastDistance = Shader.PropertyToID("_TranslucentShadowCastDistance");
\t\tpublic static readonly int _TranslucentShadowNearClipPadding = Shader.PropertyToID("_TranslucentShadowNearClipPadding");
\t\tpublic static readonly int _TranslucentShadowNearClipFadeDistance = Shader.PropertyToID("_TranslucentShadowNearClipFadeDistance");
\t\tpublic static readonly int _TranslucentShadowNormalBias = Shader.PropertyToID("_TranslucentShadowNormalBias");
\t\tpublic static readonly int _Caustics = Shader.PropertyToID("_Caustics");
\t\tpublic static readonly int _CausticsTileSize = Shader.PropertyToID("_CausticsTileSize");
\t\tpublic static readonly int _CausticsFlowGridResolution = Shader.PropertyToID("_CausticsFlowGridResolution");
\t\tpublic static readonly int _CausticsFlowMapTimeScale = Shader.PropertyToID("_CausticsFlowMapTimeScale");
\t\tpublic static readonly int _SeaLevel = Shader.PropertyToID("_SeaLevel");
\t\tpublic static readonly int _MaxUnderwaterDepth = Shader.PropertyToID("_MaxUnderwaterDepth");
\t\tpublic static readonly int _FlowMapNoiseFrequency = Shader.PropertyToID("_FlowMapNoiseFrequency");
\t\tpublic static readonly int _FlowMapNoiseAmplitude = Shader.PropertyToID("_FlowMapNoiseAmplitude");
\t\tpublic static readonly int _DirectCausticsAmbient = Shader.PropertyToID("_DirectCausticsAmbient");
\t\tpublic static readonly int _DirectCausticsContrast = Shader.PropertyToID("_DirectCausticsContrast");
\t\tpublic static readonly int _ReflectedCausticsAmbient = Shader.PropertyToID("_ReflectedCausticsAmbient");
\t\tpublic static readonly int _ReflectedCausticsContrast = Shader.PropertyToID("_ReflectedCausticsContrast");
\t\tpublic static readonly int _ReflectedCausticsDistance = Shader.PropertyToID("_ReflectedCausticsDistance");
\t\tpublic static readonly int _VolumetricWaterScatteringAndExtinction = Shader.PropertyToID("_VolumetricWaterScatteringAndExtinction");
\t\tpublic static readonly int _FallbackWaterScatteringAndExtinction = Shader.PropertyToID("_FallbackWaterScatteringAndExtinction");
\t\tpublic static readonly int _WaterScatteringExtinctionMap = Shader.PropertyToID("_WaterScatteringExtinctionMap");
\t\tpublic static readonly int _MaxAbsorptionDistance = Shader.PropertyToID("_MaxAbsorptionDistance");
\t\tpublic static readonly int _CausticsMultiplier = Shader.PropertyToID("_CausticsMultiplier");
\t\tpublic static readonly int _IAFFeatureFlags = Shader.PropertyToID("_IAFFeatureFlags");
\t}
}
"""

WATER_GLOBALS_CS = """using System;
using Unity.Profiling;
using UnityEngine.Serialization;

namespace UnityEngine.Rendering.HighDefinition
{
\t[Serializable]
\tpublic struct WaterGlobals
\t{
\t\tpublic Texture2D WaterFlowMap;
\t\tpublic Texture2D WaterDistanceField;

\t\t[Tooltip("Global map to multiply volumetric fog.")]
\t\tpublic Texture2D WaterScatteringExtinctionMap;

\t\t[FormerlySerializedAs("WaterFogAlbedo")]
\t\t[ColorUsage(true, true)]
\t\t[Tooltip("Global fog albedo multiplier.")]
\t\tpublic Color VolumetricWaterFogAlbedo;

\t\t[ColorUsage(true, true)]
\t\t[Tooltip("Global fog albedo multiplier.")]
\t\tpublic Color FallbackWaterFogAlbedo;

\t\t[Tooltip("Corresponds to Fog Attenuation Distance in the usual Fog setting, but this is used for underwater fog")]
\t\tpublic float WaterFogMeanFreePath;

\t\t[Tooltip("The colour towards which light absorption tends.")]
\t\tpublic Texture2D WaterAbsorptionRamp;

\t\tpublic float MaxWaterAbsorptionDistance;
\t\tpublic float WaterAbsorptionIntensity;
\t\tpublic float WaterAbsorptionFadeStartDistance;
\t\tpublic float WaterAbsorptionFadePower;
\t\tpublic float MaxUnderwaterDepth;

\t\t[HideInInspector]
\t\tpublic Matrix4x4 WorldPosToMapUvMatrix;

\t\tpublic Vector2 WaterFlowMapMin;
\t\tpublic Vector2 WaterFlowMapMax;
\t\tpublic float WaterDistanceFieldMin;
\t\tpublic float WaterDistanceFieldMax;
\t\tpublic float SeaLevel;

\t\t[Tooltip("Texture to use for the the caustics lookup.")]
\t\tpublic Texture Caustics;

\t\tpublic Texture WaterNormalMap;

\t\t[Tooltip("Divisor for the caustics UV")]
\t\tpublic float CausticsTileSize;

\t\t[Tooltip("Resolution of the caustics flow map grid")]
\t\tpublic float CausticsFlowGridResolution;

\t\t[Tooltip("Rate at which the caustics flow map is scrolled (multiplied by the flow map magnitude)")]
\t\tpublic float CausticsFlowMapTimeScale;

\t\t[Tooltip("Amount that light is multiplied by when rendering caustics")]
\t\tpublic float CausticsMultiplier;

\t\t[Tooltip("Frequency of noise used to avoid flow map artifacts")]
\t\tpublic float FlowMapNoiseFrequency;

\t\t[Tooltip("Maximum rotational noise in degrees")]
\t\tpublic float FlowMapNoiseAmplitude;

\t\tpublic float DirectCausticsAmbient;
\t\tpublic float DirectCausticsContrast;
\t\tpublic float ReflectedCausticsAmbient;
\t\tpublic float ReflectedCausticsContrast;
\t\tpublic float ReflectedCausticsDistance;
\t\tpublic IAFFeatureFlags FeatureFlags;

\t\tpublic Texture RealtimeWaterHeightMap { get; set; }
\t\tpublic RenderTexture WaterRadianceRamp { get; set; }
\t\tpublic Texture TranslucentShadowAlpha { get; set; }
\t\tpublic Texture TranslucentShadowDepth { get; set; }
\t\tpublic Vector4 TranslucentShadowScale { get; set; }
\t\tpublic Vector4 TranslucentShadowProjectionParams { get; set; }
\t\tpublic float TranslucentShadowViewDistance { get; set; }
\t\tpublic float TranslucentShadowCastDistance { get; set; }
\t\tpublic float TranslucentShadowResolution { get; set; }
\t\tpublic float TranslucentShadowNearClipPadding { get; set; }
\t\tpublic float TranslucentShadowNearClipFadeDistance { get; set; }
\t\tpublic float TranslucentShadowNormalBias { get; set; }

\t\tpublic static IAFFeatureFlags FeatureFlagsMask { get; set; } = (IAFFeatureFlags)short.MaxValue;

\t\tpublic IAFFeatureFlags MaskedFeatureFlags => FeatureFlags & FeatureFlagsMask;

\t\tprivate Vector4 FloatFeatureFlags
\t\t{
\t\t\tget
\t\t\t{
\t\t\t\tIAFFeatureFlags maskedFeatureFlags = MaskedFeatureFlags;
\t\t\t\tfloat x = (int)(byte)((uint)maskedFeatureFlags >> 8);
\t\t\t\tfloat y = (int)(byte)maskedFeatureFlags;
\t\t\t\treturn new Vector4(x, y, 0f, 0f);
\t\t\t}
\t\t}

\t\tpublic bool HasFeatureFlag(IAFFeatureFlags flag)
\t\t{
\t\t\treturn (MaskedFeatureFlags & flag) != 0;
\t\t}

\t\tpublic void SetShaderGlobals(HDCamera camera)
\t\t{
\t\t\tusing (new ProfilerMarker("SetShaderGlobals").Auto())
\t\t\t{
\t\t\t\tfloat time = camera.time;
\t\t\t\tShader.SetGlobalVector(value: new Vector4(time, Mathf.Sin(time), Mathf.Cos(time), 0f), nameID: IAFShaderIds._TimeParameters);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._WaterFlowMap, WaterFlowMap);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._WaterDistanceField, WaterDistanceField);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._AnimatedNormalMap, WaterNormalMap);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._RealtimeWaterHeightMap, RealtimeWaterHeightMap);
\t\t\t\tShader.SetGlobalMatrix(IAFShaderIds._WorldPosToMapUV, WorldPosToMapUvMatrix);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._MaxWaterAbsorptionDistance, MaxWaterAbsorptionDistance);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._WaterAbsorptionIntensity, WaterAbsorptionIntensity);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._WaterAbsorptionFadeStartDistance, WaterAbsorptionFadeStartDistance);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._WaterAbsorptionFadePower, WaterAbsorptionFadePower);
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._WaterFlowMapMin, WaterFlowMapMin);
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._WaterFlowMapMax, WaterFlowMapMax);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._WaterDistanceFieldMin, WaterDistanceFieldMin);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._WaterDistanceFieldMax, WaterDistanceFieldMax);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._WaterAbsorptionRamp, WaterAbsorptionRamp);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._WaterRadianceRamp, WaterRadianceRamp);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._TranslucentShadowAlpha, TranslucentShadowAlpha);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._TranslucentShadowDepth, TranslucentShadowDepth);
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._TranslucentShadowScale, TranslucentShadowScale);
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._TranslucentShadowProjectionParams, TranslucentShadowProjectionParams);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._TranslucentShadowViewDistance, TranslucentShadowViewDistance);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._TranslucentShadowCastDistance, TranslucentShadowCastDistance);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._TranslucentShadowNearClipPadding, TranslucentShadowNearClipPadding);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._TranslucentShadowNearClipFadeDistance, TranslucentShadowNearClipFadeDistance);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._TranslucentShadowNormalBias, TranslucentShadowNormalBias);
\t\t\t\tShader.SetGlobalTexture(IAFShaderIds._Caustics, Caustics);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._CausticsTileSize, CausticsTileSize);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._CausticsFlowGridResolution, CausticsFlowGridResolution);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._CausticsFlowMapTimeScale, CausticsFlowMapTimeScale);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._SeaLevel, SeaLevel);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._MaxUnderwaterDepth, MaxUnderwaterDepth);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._FlowMapNoiseFrequency, FlowMapNoiseFrequency);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._FlowMapNoiseAmplitude, FlowMapNoiseAmplitude);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._DirectCausticsAmbient, DirectCausticsAmbient);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._DirectCausticsContrast, DirectCausticsContrast);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._ReflectedCausticsAmbient, ReflectedCausticsAmbient);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._ReflectedCausticsContrast, ReflectedCausticsContrast);
\t\t\t\tShader.SetGlobalFloat(IAFShaderIds._ReflectedCausticsDistance, ReflectedCausticsDistance);
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._VolumetricWaterScatteringAndExtinction, GetScatteringAndExtinction(VolumetricWaterFogAlbedo, WaterFogMeanFreePath));
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._FallbackWaterScatteringAndExtinction, GetScatteringAndExtinction(FallbackWaterFogAlbedo, WaterFogMeanFreePath));
\t\t\t\tShader.SetGlobalVector(IAFShaderIds._IAFFeatureFlags, FloatFeatureFlags);
\t\t\t}
\t\t}

\t\tpublic void SetPerKernelComputeParams(ComputeShader computeShader, int kernelIndex, CommandBuffer cmd)
\t\t{
\t\t\tusing (new ProfilerMarker("SetPerKernelComputeParams").Auto())
\t\t\t{
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._Caustics, Caustics);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._WaterFlowMap, WaterFlowMap);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._WaterDistanceField, WaterDistanceField);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._RealtimeWaterHeightMap, RealtimeWaterHeightMap);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._WaterScatteringExtinctionMap, WaterScatteringExtinctionMap);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._WaterAbsorptionRamp, WaterAbsorptionRamp);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._WaterRadianceRamp, WaterRadianceRamp);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._TranslucentShadowAlpha, TranslucentShadowAlpha);
\t\t\t\tcmd.SetComputeTextureParam(computeShader, kernelIndex, IAFShaderIds._TranslucentShadowDepth, TranslucentShadowDepth);
\t\t\t}
\t\t}

\t\tpublic void SetComputeParams(ComputeShader computeShader, CommandBuffer cmd)
\t\t{
\t\t\tusing (new ProfilerMarker("SetComputeParams").Auto())
\t\t\t{
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._TranslucentShadowScale, TranslucentShadowScale);
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._TranslucentShadowProjectionParams, TranslucentShadowProjectionParams);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._TranslucentShadowViewDistance, TranslucentShadowViewDistance);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._TranslucentShadowCastDistance, TranslucentShadowCastDistance);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._TranslucentShadowNearClipPadding, TranslucentShadowNearClipPadding);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._TranslucentShadowNearClipFadeDistance, TranslucentShadowNearClipFadeDistance);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._TranslucentShadowNormalBias, TranslucentShadowNormalBias);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._MaxAbsorptionDistance, MaxWaterAbsorptionDistance);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._WaterAbsorptionIntensity, WaterAbsorptionIntensity);
\t\t\t\tcmd.SetComputeMatrixParam(computeShader, IAFShaderIds._WorldPosToMapUV, WorldPosToMapUvMatrix);
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._WaterFlowMapMin, WaterFlowMapMin);
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._WaterFlowMapMax, WaterFlowMapMax);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._WaterDistanceFieldMin, WaterDistanceFieldMin);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._WaterDistanceFieldMax, WaterDistanceFieldMax);
\t\t\t\tfloat time = Time.time;
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._TimeParameters, new Vector4(time, Mathf.Sin(time), Mathf.Cos(time), 0f));
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._CausticsMultiplier, CausticsMultiplier);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._SeaLevel, SeaLevel);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._MaxUnderwaterDepth, MaxUnderwaterDepth);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._CausticsFlowMapTimeScale, CausticsFlowMapTimeScale);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._CausticsFlowGridResolution, CausticsFlowGridResolution);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._CausticsTileSize, CausticsTileSize);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._FlowMapNoiseFrequency, FlowMapNoiseFrequency);
\t\t\t\tcmd.SetComputeFloatParam(computeShader, IAFShaderIds._FlowMapNoiseAmplitude, FlowMapNoiseAmplitude);
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._VolumetricWaterScatteringAndExtinction, GetScatteringAndExtinction(VolumetricWaterFogAlbedo, WaterFogMeanFreePath));
\t\t\t\tcmd.SetComputeVectorParam(computeShader, IAFShaderIds._IAFFeatureFlags, FloatFeatureFlags);
\t\t\t}
\t\t}

\t\tprivate Vector4 GetScatteringAndExtinction(Color albedo, float meanFreePath)
\t\t{
\t\t\tfloat num = VolumeRenderingUtils.ExtinctionFromMeanFreePath(meanFreePath);
\t\t\tVector3 vector = VolumeRenderingUtils.ScatteringFromExtinctionAndAlbedo(num, (Vector4)albedo);
\t\t\treturn new Vector4(vector.x, vector.y, vector.z, num);
\t\t}
\t}
}
"""

HDRP_IAF_WATER_CS = """namespace UnityEngine.Rendering.HighDefinition
{
\tpublic sealed partial class HDRenderPipeline
\t{
\t\tpublic static WaterGlobals WaterGlobals;
\t}
}
"""


HDRP_PACKAGE = "com.unity.render-pipelines.high-definition"
HDRP_CONFIG_PACKAGE = "com.unity.render-pipelines.high-definition-config"


def remove_embedded_hdrp_package(packages_dir: Path, log: LogBuffer) -> list[str]:
    """Remove the unreferenced HDRP package and lock entries from the URP project."""
    manifest_path = packages_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if HDRP_PACKAGE in manifest.get("dependencies", {}):
        raise RuntimeError(
            "Cannot remove the embedded HDRP package while manifest.json still declares HDRP."
        )

    modified: list[str] = []
    hdrp_dir = packages_dir / HDRP_PACKAGE
    if hdrp_dir.is_dir():
        shutil.rmtree(hdrp_dir)
        modified.append(f"Packages/{HDRP_PACKAGE} (removed)")

    lock_path = packages_dir / "packages-lock.json"
    if lock_path.is_file():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        locked_dependencies = lock.get("dependencies", {})
        lock_changes: list[str] = []
        if HDRP_PACKAGE in locked_dependencies:
            del locked_dependencies[HDRP_PACKAGE]
            lock_changes.append(HDRP_PACKAGE)
        config_referenced = HDRP_CONFIG_PACKAGE in manifest.get("dependencies", {}) or any(
            HDRP_CONFIG_PACKAGE in package.get("dependencies", {})
            for package in locked_dependencies.values()
            if isinstance(package, dict)
        )
        if not config_referenced and HDRP_CONFIG_PACKAGE in locked_dependencies:
            del locked_dependencies[HDRP_CONFIG_PACKAGE]
            lock_changes.append(HDRP_CONFIG_PACKAGE)
        if lock_changes:
            if write_text_if_changed(lock_path, json.dumps(lock, indent=2) + "\n"):
                modified.append("Packages/packages-lock.json (removed " + ", ".join(lock_changes) + ")")

    if modified:
        log.info("Removed unused embedded HDRP package data (" + "; ".join(modified) + ").")
    else:
        log.info("No embedded HDRP package data or stale lock entries found.")
    return modified


COMPUTE_REF_RE = re.compile(
    r"(\{fileID:\s*7200000,\s*guid:\s*)([0-9a-fA-F]{32})(,\s*type:\s*\d+\})"
)
COMPUTE_KERNEL_RE = re.compile(
    r"^\s*-\s*serializedVersion:\s*2\s*\n\s*name:\s*([A-Za-z_][A-Za-z0-9_]*)\s*$",
    re.MULTILINE,
)


def _query_container_upm_compute_guids(docker_context: str, unity_image: str) -> dict[str, str]:
    """Extract official `.compute.meta` GUIDs from Unity container UPM `.tgz` archives."""
    py_snippet = r"""
import json, re, tarfile
from pathlib import Path

guid_re = re.compile(r"^guid:\s*([0-9a-fA-F]{32})\s*$", re.MULTILINE)
pkg_tgzs = [
    "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.render-pipelines.core-10.5.0.tgz",
    "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.render-pipelines.high-definition-10.5.0.tgz",
    "/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.visualeffectgraph-10.5.0.tgz",
]
out = {}
for tgz_path in pkg_tgzs:
    with tarfile.open(tgz_path) as tf:
        for member in tf.getmembers():
            if not member.name.endswith(".compute.meta"):
                continue
            txt = tf.extractfile(member).read().decode("utf-8", errors="replace")
            gm = guid_re.search(txt)
            if gm:
                stem = Path(member.name[:-5]).stem.lower()
                out.setdefault(stem, gm.group(1).lower())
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
        raise RuntimeError(f"Failed to query container UPM .compute GUIDs: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def _collect_upm_compute_guids(
    project_root: Path,
    docker_context: str,
    unity_image: str,
) -> dict[str, str]:
    """Collect official UPM `.compute.meta` GUIDs from local packages or container `.tgz`s."""
    by_stem: dict[str, str] = {}
    for root in (project_root / "Packages", project_root / "Library" / "PackageCache"):
        if not root.is_dir():
            continue
        for cp in sorted(root.rglob("*.compute")):
            meta = Path(f"{cp}.meta")
            if not meta.is_file():
                continue
            gm = GUID_LINE_RE.search(meta.read_text(encoding="utf-8", errors="replace"))
            if gm:
                by_stem.setdefault(cp.stem.lower(), gm.group(1).lower())
    if not (project_root / "Library" / "PackageCache").is_dir():
        for k, v in _query_container_upm_compute_guids(docker_context, unity_image).items():
            by_stem.setdefault(k, v)
    return by_stem


def remediate_compute_shaders(
    project_root: Path,
    docker_context: str,
    unity_image: str,
    log: LogBuffer,
) -> dict[str, int]:
    """Replace AssetRipper binary ComputeShader `.asset`s with UPM `.compute` refs or `.compute` sources."""
    assets_dir = project_root / "Assets"
    cs_assets: list[Path] = []
    cs_dir = assets_dir / "ComputeShader"
    if cs_dir.is_dir():
        cs_assets.extend(sorted(cs_dir.glob("*.asset")))
    res_dir = assets_dir / "Resources"
    if res_dir.is_dir():
        for p in sorted(res_dir.rglob("*.asset")):
            head = p.read_text(encoding="utf-8", errors="replace")[:400]
            if "ComputeShader:" in head:
                cs_assets.append(p)

    if cs_assets:
        upm_by_stem = _collect_upm_compute_guids(project_root, docker_context, unity_image)
        guid_remap: dict[str, str] = {}
        upm_to_remove: list[Path] = []
        custom_to_convert: list[Path] = []

        for asset_path in cs_assets:
            if asset_path.stem.lower() in upm_by_stem:
                meta_path = Path(f"{asset_path}.meta")
                old_guid = None
                if meta_path.is_file():
                    gm = GUID_LINE_RE.search(meta_path.read_text(encoding="utf-8", errors="replace"))
                    if gm:
                        old_guid = gm.group(1).lower()
                new_guid = upm_by_stem[asset_path.stem.lower()]
                if old_guid and old_guid != new_guid:
                    guid_remap[old_guid] = new_guid
                upm_to_remove.append(asset_path)
            else:
                custom_to_convert.append(asset_path)

        yaml_files_updated = 0
        if guid_remap:
            for dirpath, dirnames, filenames in os.walk(assets_dir):
                if Path(dirpath).resolve() == assets_dir.resolve():
                    dirnames[:] = [d for d in dirnames if d not in SKIP_ASSET_SUBDIRS]
                for fname in filenames:
                    fpath = Path(dirpath) / fname
                    if fpath.suffix.lower() not in YAML_SCAN_EXTS:
                        continue
                    txt = fpath.read_text(encoding="utf-8", errors="replace")
                    if "7200000" not in txt:
                        continue
                    replaced, count = COMPUTE_REF_RE.subn(
                        lambda m: (
                            f"{m.group(1)}{guid_remap[m.group(2).lower()]}, type: 3}}"
                            if m.group(2).lower() in guid_remap
                            else m.group(0)
                        ),
                        txt,
                    )
                    if count > 0 and replaced != txt:
                        write_changed(fpath, replaced)
                        yaml_files_updated += 1

        for asset_path in upm_to_remove:
            asset_path.unlink(missing_ok=True)
            Path(f"{asset_path}.meta").unlink(missing_ok=True)

        custom_converted = 0
        for asset_path in custom_to_convert:
            txt = asset_path.read_text(encoding="utf-8", errors="replace")
            kernels: list[str] = []
            for k in COMPUTE_KERNEL_RE.findall(txt):
                if k not in kernels:
                    kernels.append(k)
            if not kernels:
                kernels = ["CSMain"]

            meta_path = Path(f"{asset_path}.meta")
            guid = deterministic_guid(f"compute:{asset_path.name}")
            if meta_path.is_file():
                gm = GUID_LINE_RE.search(meta_path.read_text(encoding="utf-8", errors="replace"))
                if gm:
                    guid = gm.group(1).lower()

            compute_path = asset_path.with_suffix(".compute")
            compute_meta_path = Path(f"{compute_path}.meta")
            pragmas = "\n".join(f"#pragma kernel {k}" for k in kernels)
            bodies = "\n\n".join(
                f"[numthreads(8, 8, 1)]\nvoid {k}(uint3 id : SV_DispatchThreadID)\n{{\n}}"
                for k in kernels
            )
            compute_src = (
                "// Auto-generated valid ComputeShader source for AssetRipper-extracted ComputeShader asset\n"
                f"{pragmas}\n\n"
                f"{bodies}\n"
            )
            compute_meta = (
                "fileFormatVersion: 2\n"
                f"guid: {guid}\n"
                "ComputeShaderImporter:\n"
                "  externalObjects: {}\n"
                "  currentAPIMask: 4\n"
                "  userData: \n"
                "  assetBundleName: \n"
                "  assetBundleVariant: \n"
            )
            write_text_if_changed(compute_path, compute_src)
            write_text_if_changed(compute_meta_path, compute_meta)
            asset_path.unlink(missing_ok=True)
            meta_path.unlink(missing_ok=True)
            custom_converted += 1
    else:
        upm_to_remove = []
        yaml_files_updated = 0
        custom_converted = 0

    # Ensure all {fileID: 7200000, guid: <compute>, type: 2} refs use type: 3 for .compute assets
    known_compute_guids: set[str] = set()
    for base in (assets_dir, project_root / "Packages", project_root / "Library" / "PackageCache"):
        if not base.is_dir():
            continue
        for cmeta in base.rglob("*.compute.meta"):
            gm = GUID_LINE_RE.search(cmeta.read_text(encoding="utf-8", errors="replace"))
            if gm:
                known_compute_guids.add(gm.group(1).lower())
    type3_updated = 0
    if known_compute_guids:
        for dirpath, dirnames, filenames in os.walk(assets_dir):
            if Path(dirpath).resolve() == assets_dir.resolve():
                dirnames[:] = [d for d in dirnames if d not in SKIP_ASSET_SUBDIRS]
            for fname in filenames:
                fpath = Path(dirpath) / fname
                if fpath.suffix.lower() not in YAML_SCAN_EXTS:
                    continue
                txt = fpath.read_text(encoding="utf-8", errors="replace")
                if "7200000" not in txt:
                    continue
                replaced, count = COMPUTE_REF_RE.subn(
                    lambda m: (
                        f"{m.group(1)}{m.group(2)}, type: 3}}"
                        if m.group(2).lower() in known_compute_guids and not m.group(3).strip().endswith("3}")
                        else m.group(0)
                    ),
                    txt,
                )
                if count > 0 and replaced != txt:
                    write_changed(fpath, replaced)
                    type3_updated += 1

    if not cs_assets and type3_updated == 0:
        log.info("ComputeShader remediation unchanged (0 .asset files remaining).")
    else:
        log.info(
            f"ComputeShader remediation complete: {len(upm_to_remove)} UPM remapped "
            f"({yaml_files_updated} YAML files updated), {custom_converted} custom converted to .compute, "
            f"{type3_updated} YAML files normalized to type: 3."
        )
    return {
        "upm_remapped": len(upm_to_remove),
        "yaml_files_updated": yaml_files_updated + type3_updated,
        "custom_converted": custom_converted,
    }


TMP_SHADER_RESOURCE_MAP: dict[str, str] = {
    "tmp_bitmap-custom-atlas.shader": "Assets/TextMesh Pro/Shaders/TMP_Bitmap-Custom-Atlas.shader",
    "tmp_bitmap-mobile.shader": "Assets/TextMesh Pro/Shaders/TMP_Bitmap-Mobile.shader",
    "tmp_bitmap.shader": "Assets/TextMesh Pro/Shaders/TMP_Bitmap.shader",
    "tmp_sdf overlay.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF Overlay.shader",
    "tmp_sdf-mobile masking.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF-Mobile Masking.shader",
    "tmp_sdf-mobile overlay.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF-Mobile Overlay.shader",
    "tmp_sdf-mobile.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF-Mobile.shader",
    "tmp_sdf-surface-mobile.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF-Surface-Mobile.shader",
    "tmp_sdf-surface.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF-Surface.shader",
    "tmp_sdf.shader": "Assets/TextMesh Pro/Shaders/TMP_SDF.shader",
    "tmp_sprite.shader": "Assets/TextMesh Pro/Shaders/TMP_Sprite.shader",
}

TMP_CGINC_RESOURCE_MAP: dict[str, str] = {
    "TMPro_Properties.cginc": "Assets/TextMesh Pro/Shaders/TMPro_Properties.cginc",
    "TMPro.cginc": "Assets/TextMesh Pro/Shaders/TMPro.cginc",
    "TMPro_Mobile.cginc": "Assets/TextMesh Pro/Shaders/TMPro_Mobile.cginc",
    "TMPro_Surface.cginc": "Assets/TextMesh Pro/Shaders/TMPro_Surface.cginc",
}

TMP_SDF_ATLAS_RELPATHS: tuple[str, ...] = (
    "Texture2D/CoopBlack SDF Atlas.png",
    "Texture2D/Futura SDF Atlas.png",
    "Texture2D/Futura-Bold SDF Atlas.png",
    "Texture2D/Futura-Oblique SDF Atlas.png",
    "Texture2D/KO-Medium SDF Atlas.png",
    "Texture2D/Mikado-Black SDF Extended Atlas.png",
    "Texture2D/Mikado-Bold SDF Extended Atlas.png",
    "Texture2D/Mikado-Bold SDF Atlas.png",
    "Texture2D/Mikado-Medium SDF Atlas.png",
    "Texture2D/Mikado-Ultra SDF Atlas.png",
    "Texture2D/ja_Medum SDF Atlas.png",
    "Texture2D/zh-tw-medium Atlas.png",
    "Texture2D/RU-Medium SDF Atlas.png",
    "Texture2D/zh-cn-medium Atlas.png",
    "Resources/fonts & materials/LiberationSans SDF Atlas.png",
    "Resources/fonts & materials/LiberationSans SDF Atlas_0.png",
)

TMP_FONT_ASSET_SCRIPT_GUID = "71c1514a6bd24e1e882cebbe1904ce04"


def _extract_tmp_files_from_unitypackage_bytes(
    pkg_bytes: bytes,
    wanted_paths: set[str],
) -> dict[str, str]:
    """Extract UTF-8 text assets by Unity package pathname from `TMP Essential Resources.unitypackage`."""
    entries: dict[str, dict[str, bytes]] = {}
    with tarfile.open(fileobj=io.BytesIO(pkg_bytes), mode="r:gz") as inner:
        for member in inner.getmembers():
            parts = member.name.split("/")
            if len(parts) == 2 and parts[1] in ("pathname", "asset"):
                extracted = inner.extractfile(member)
                if extracted is not None:
                    entries.setdefault(parts[0], {})[parts[1]] = extracted.read()
    results: dict[str, str] = {}
    for data in entries.values():
        raw_path = data.get("pathname")
        raw_asset = data.get("asset")
        if raw_path is None or raw_asset is None:
            continue
        asset_path = raw_path.decode("utf-8", errors="replace").splitlines()[0].strip()
        if asset_path in wanted_paths:
            results[asset_path] = raw_asset.decode("utf-8", errors="replace")
    return results


def _load_tmp_essential_sources(
    project_root: Path,
    docker_context: str,
    unity_image: str,
) -> dict[str, str]:
    """Load official TextMeshPro shaders and `.cginc` includes from PackageCache or container."""
    wanted = set(TMP_SHADER_RESOURCE_MAP.values()) | set(TMP_CGINC_RESOURCE_MAP.values())
    pkg_candidates = sorted(
        (project_root / "Library" / "PackageCache").glob(
            "com.unity.textmeshpro@*/Package Resources/TMP Essential Resources.unitypackage"
        )
    )
    if pkg_candidates and pkg_candidates[0].is_file():
        return _extract_tmp_files_from_unitypackage_bytes(pkg_candidates[0].read_bytes(), wanted)

    py_snippet = (
        "import io, json, tarfile\n"
        f"wanted = {sorted(wanted)!r}\n"
        'with tarfile.open("/opt/unity/Editor/Data/Resources/PackageManager/Editor/com.unity.textmeshpro-3.0.6.tgz") as outer:\n'
        '    pkg_bytes = outer.extractfile("package/Package Resources/TMP Essential Resources.unitypackage").read()\n'
        "entries = {}\n"
        'with tarfile.open(fileobj=io.BytesIO(pkg_bytes), mode="r:gz") as inner:\n'
        "    for m in inner.getmembers():\n"
        '        parts = m.name.split("/")\n'
        '        if len(parts) == 2 and parts[1] in ("pathname", "asset"):\n'
        "            entries.setdefault(parts[0], {})[parts[1]] = inner.extractfile(m).read()\n"
        "out = {}\n"
        "for d in entries.values():\n"
        '    p = d.get("pathname", b"").decode("utf-8", errors="replace").splitlines()[0].strip()\n'
        '    if p in wanted and "asset" in d:\n'
        '        out[p] = d["asset"].decode("utf-8", errors="replace")\n'
        "print(json.dumps(out))\n"
    )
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
            f"Failed to extract TMP Essential Resources from {unity_image}: {proc.stderr.strip()}"
        )
    return json.loads(proc.stdout)


def _ensure_cginc_with_meta(cginc_path: Path, content: str) -> bool:
    """Write a `.cginc` include file and deterministic `.cginc.meta` if missing or changed."""
    cginc_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path = Path(f"{cginc_path}.meta")
    meta_changed = False
    if not meta_path.is_file():
        guid = deterministic_guid(f"tmp_cginc:{cginc_path.name}")
        meta_text = (
            "fileFormatVersion: 2\n"
            f"guid: {guid}\n"
            "DefaultImporter:\n"
            "  externalObjects: {}\n"
            "  userData: \n"
            "  assetBundleName: \n"
            "  assetBundleVariant: \n"
        )
        meta_changed = write_text_if_changed(meta_path, meta_text)
    content_changed = write_text_if_changed(cginc_path, content)
    return meta_changed or content_changed


def _fix_tmp_atlas_meta(meta_path: Path) -> bool:
    """Configure a TMP SDF atlas `.png.meta` for uncompressed Alpha8 import (no mipmaps/sRGB)."""
    if not meta_path.is_file():
        return False
    text = meta_path.read_text(encoding="utf-8", errors="replace")
    updated = re.sub(r"^(\s*enableMipMap:\s*)\d+", r"\g<1>0", text, flags=re.MULTILINE)
    updated = re.sub(r"^(\s*sRGBTexture:\s*)\d+", r"\g<1>0", updated, flags=re.MULTILINE)
    updated = re.sub(r"^(\s*textureFormat:\s*)-?\d+", r"\g<1>1", updated, flags=re.MULTILINE)
    updated = re.sub(r"^(\s*textureCompression:\s*)\d+", r"\g<1>0", updated, flags=re.MULTILINE)
    return write_text_if_changed(meta_path, updated)


def remediate_textmeshpro_assets(
    project_root: Path,
    docker_context: str,
    unity_image: str,
    log: LogBuffer,
) -> list[str]:
    """Replace AssetRipper dummy TMP shaders, install TMP `.cginc`s, and fix SDF atlas metas."""
    assets_dir = project_root / "Assets"
    shaders_dir = assets_dir / "Resources" / "shaders"
    modified: list[str] = []

    needs_sources = False
    for local_name in TMP_SHADER_RESOURCE_MAP:
        target = shaders_dir / local_name
        if not target.is_file() or "DummyShaderTextExporter" in target.read_text(
            encoding="utf-8", errors="replace"
        ):
            needs_sources = True
            break
    if not needs_sources:
        for cginc_name in TMP_CGINC_RESOURCE_MAP:
            if not (shaders_dir / cginc_name).is_file() or not (shaders_dir / f"{cginc_name}.meta").is_file():
                needs_sources = True
                break
    has_local_pkg = bool(
        list(
            (project_root / "Library" / "PackageCache").glob(
                "com.unity.textmeshpro@*/Package Resources/TMP Essential Resources.unitypackage"
            )
        )
    )

    if needs_sources or has_local_pkg:
        sources = _load_tmp_essential_sources(project_root, docker_context, unity_image)
        for local_name, pkg_path in TMP_SHADER_RESOURCE_MAP.items():
            target = shaders_dir / local_name
            if not target.is_file():
                continue
            shader_src = sources.get(pkg_path)
            if not shader_src:
                raise RuntimeError(f"Missing {pkg_path} in TMP Essential Resources")
            if write_text_if_changed(target, shader_src):
                modified.append(f"Assets/Resources/shaders/{local_name}")
        for cginc_name, pkg_path in TMP_CGINC_RESOURCE_MAP.items():
            cginc_src = sources.get(pkg_path)
            if not cginc_src:
                raise RuntimeError(f"Missing {pkg_path} in TMP Essential Resources")
            if _ensure_cginc_with_meta(shaders_dir / cginc_name, cginc_src):
                modified.append(f"Assets/Resources/shaders/{cginc_name}")

    # Discover all SDF atlas PNGs from known paths + TMP SDF material _MainTex references
    tmp_shader_guids: set[str] = set()
    for local_name in TMP_SHADER_RESOURCE_MAP:
        meta_p = shaders_dir / f"{local_name}.meta"
        if meta_p.is_file():
            gm = GUID_LINE_RE.search(meta_p.read_text(encoding="utf-8", errors="replace"))
            if gm:
                tmp_shader_guids.add(gm.group(1).lower())

    tex_guid_to_png: dict[str, Path] = {}
    for tex_dir in (assets_dir / "Texture2D", assets_dir / "Resources" / "fonts & materials"):
        if not tex_dir.is_dir():
            continue
        for png_meta in tex_dir.glob("*.png.meta"):
            gm = GUID_LINE_RE.search(png_meta.read_text(encoding="utf-8", errors="replace"))
            if gm:
                tex_guid_to_png[gm.group(1).lower()] = png_meta.with_suffix("")

    atlas_paths: set[Path] = {assets_dir / rel for rel in TMP_SDF_ATLAS_RELPATHS if (assets_dir / rel).is_file()}
    for mat_dir in (assets_dir / "Material", assets_dir / "Resources" / "fonts & materials"):
        if not mat_dir.is_dir():
            continue
        for mat in mat_dir.glob("*.mat"):
            mtxt = mat.read_text(encoding="utf-8", errors="replace")
            sm = re.search(r"m_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})", mtxt)
            if not sm or sm.group(1).lower() not in tmp_shader_guids:
                continue
            if "tmp_sprite" in mat.name.lower() or "sprite" in mat.name.lower():
                continue
            tm = re.search(r"_MainTex:\s*\n\s*m_Texture:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})", mtxt)
            if tm and tm.group(1).lower() in tex_guid_to_png:
                atlas_paths.add(tex_guid_to_png[tm.group(1).lower()])

    for atlas_png in sorted(atlas_paths):
        if _fix_tmp_atlas_meta(Path(f"{atlas_png}.meta")):
            modified.append(str(atlas_png.relative_to(project_root)) + ".meta")

    # AssetRipper can export TMP_FontAsset and its Texture2D subasset in one
    # YAML file while leaving the texture payload empty. Rebind those local
    # references to the matching imported SDF atlas so both the TMP material
    # and FontAsset resolve a real texture at runtime.
    atlas_candidates_by_name: dict[str, list[tuple[str, Path, int, int]]] = defaultdict(list)
    for atlas_png in sorted(atlas_paths):
        meta_path = Path(f"{atlas_png}.meta")
        if not meta_path.is_file():
            continue
        gm = GUID_LINE_RE.search(meta_path.read_text(encoding="utf-8", errors="replace"))
        if gm:
            try:
                with atlas_png.open("rb") as atlas_file:
                    header = atlas_file.read(24)
                if header[:8] == b"\x89PNG\r\n\x1a\n":
                    atlas_width = int.from_bytes(header[16:20], "big")
                    atlas_height = int.from_bytes(header[20:24], "big")
                else:
                    atlas_width = atlas_height = 0
            except OSError:
                atlas_width = atlas_height = 0
            normalized_name = re.sub(r"_\d+$", "", atlas_png.stem.casefold())
            atlas_candidates_by_name[normalized_name].append(
                (gm.group(1).lower(), atlas_png, atlas_width, atlas_height)
            )

    if atlas_candidates_by_name:
        font_asset_roots = (
            assets_dir / "Resources" / "fonts & materials",
            assets_dir / "TextMesh Pro" / "Resources" / "Fonts & Materials",
        )
        material_guid_to_path: dict[str, Path] = {}
        for material_root in font_asset_roots:
            if not material_root.is_dir():
                continue
            for material_path in material_root.glob("*.mat"):
                material_meta = Path(f"{material_path}.meta")
                if not material_meta.is_file():
                    continue
                gm = GUID_LINE_RE.search(material_meta.read_text(encoding="utf-8", errors="replace"))
                if gm:
                    material_guid_to_path[gm.group(1).lower()] = material_path

        for font_root in font_asset_roots:
            if not font_root.is_dir():
                continue
            for font_asset in font_root.rglob("*.asset"):
                try:
                    font_text = font_asset.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if DYNAMIC.search(font_text):
                    continue
                if TMP_FONT_ASSET_SCRIPT_GUID not in font_text or "m_AtlasTextures:" not in font_text:
                    continue

                atlas_section = re.search(
                    r"(?ms)^  m_AtlasTextures:\n(?P<body>.*?)(?=^  m_AtlasTextureIndex:)",
                    font_text,
                )
                if not atlas_section:
                    continue
                local_atlas_ids = {
                    match.group(1)
                    for match in re.finditer(r"(?m)^\s*-\s*\{fileID:\s*(\d+)\s*\}", atlas_section.group("body"))
                }
                external_atlas_references = re.findall(
                    r"(?m)^\s*-\s*\{fileID:\s*2800000,\s*guid:\s*[0-9a-fA-F]{32},\s*type:\s*3\}",
                    atlas_section.group("body"),
                )
                if not local_atlas_ids and not external_atlas_references:
                    continue

                repaired_text = font_text
                texture_docs = list(re.finditer(
                    r"(?ms)^--- !u!28 &(?P<file_id>\d+)\nTexture2D:\n(?P<body>.*?)(?=^--- !u!|\Z)",
                    font_text,
                ))
                atlas_reference_count = len(external_atlas_references)
                for texture_doc in texture_docs:
                    file_id = texture_doc.group("file_id")
                    is_local_reference = file_id in local_atlas_ids
                    can_rebind_single_external_reference = (
                        not is_local_reference
                        and len(texture_docs) == 1
                        and atlas_reference_count == 1
                    )
                    if not is_local_reference and not can_rebind_single_external_reference:
                        continue
                    name_match = re.search(r"(?m)^\s*m_Name:\s*(.*?)\s*$", texture_doc.group("body"))
                    if not name_match:
                        continue
                    texture_body = texture_doc.group("body")
                    width_match = re.search(r"(?m)^\s*m_Width:\s*(\d+)\s*$", texture_body)
                    height_match = re.search(r"(?m)^\s*m_Height:\s*(\d+)\s*$", texture_body)
                    expected_dimensions = (
                        (int(width_match.group(1)), int(height_match.group(1)))
                        if width_match and height_match
                        else None
                    )
                    texture_name = name_match.group(1).strip()
                    normalized_name = re.sub(r"_\d+$", "", texture_name.casefold())
                    candidates = atlas_candidates_by_name.get(normalized_name, [])
                    if not candidates:
                        continue
                    atlas_entry = next(
                        (
                            candidate
                            for candidate in candidates
                            if expected_dimensions is not None
                            and (candidate[2], candidate[3]) == expected_dimensions
                        ),
                        None,
                    )
                    if atlas_entry is None:
                        atlas_entry = next(
                            (candidate for candidate in candidates if candidate[1].stem.casefold() == texture_name.casefold()),
                            candidates[0],
                        )
                    atlas_guid, _atlas_png, atlas_width, atlas_height = atlas_entry
                    if expected_dimensions is not None and expected_dimensions != (atlas_width, atlas_height):
                        log.info(
                            f"TMP atlas fallback for {font_asset.relative_to(project_root)}: "
                            f"{texture_name} {expected_dimensions[0]}x{expected_dimensions[1]} -> "
                            f"{_atlas_png.name} {atlas_width}x{atlas_height}"
                        )
                    external_ref = f"{{fileID: 2800000, guid: {atlas_guid}, type: 3}}"
                    if is_local_reference:
                        repaired_text, count = re.subn(
                            rf"\{{fileID:\s*{re.escape(file_id)}\}}",
                            external_ref,
                            repaired_text,
                        )
                    else:
                        repaired_text, count = re.subn(
                            r"(?ms)(^  m_AtlasTextures:\n\s*-\s*)\{fileID:\s*2800000,\s*guid:\s*[0-9a-fA-F]{32},\s*type:\s*3\}",
                            rf"\g<1>{external_ref}",
                            repaired_text,
                            count=1,
                        )
                    if count and repaired_text != font_text:
                        font_text = repaired_text
                        modified.append(str(font_asset.relative_to(project_root)))

                    material_match = re.search(
                        r"(?m)^\s*material:\s*\{fileID:\s*(\d+)(?:,\s*guid:\s*([0-9a-fA-F]{32}),\s*type:\s*2)?\}",
                        repaired_text,
                    )
                    if material_match:
                        material_file_id = material_match.group(1)
                        material_guid = material_match.group(2)
                        if material_guid:
                            material_path = material_guid_to_path.get(material_guid.lower())
                        else:
                            material_path = None

                        if material_path and material_path.is_file():
                            material_text = material_path.read_text(encoding="utf-8", errors="replace")
                            material_updated, material_count = re.subn(
                                r"(?m)(^\s*- _MainTex:\n\s*m_Texture:\s*)\{fileID:\s*2800000,\s*guid:\s*[0-9a-fA-F]{32},\s*type:\s*3\}",
                                rf"\g<1>{external_ref}",
                                material_text,
                            )
                            if material_count and write_text_if_changed(material_path, material_updated):
                                modified.append(str(material_path.relative_to(project_root)))
                        elif not material_guid:
                            embedded_material = re.search(
                                rf"(?ms)^--- !u!21 &{re.escape(material_file_id)}\nMaterial:\n(?P<body>.*?)(?=^--- !u!|\Z)",
                                repaired_text,
                            )
                            if embedded_material:
                                material_body, material_count = re.subn(
                                    r"(?m)(^\s*- _MainTex:\n\s*m_Texture:\s*)\{fileID:\s*2800000,\s*guid:\s*[0-9a-fA-F]{32},\s*type:\s*3\}",
                                    rf"\g<1>{external_ref}",
                                    embedded_material.group("body"),
                                )
                                if material_count and material_body != embedded_material.group("body"):
                                    start, end = embedded_material.span("body")
                                    repaired_text = repaired_text[:start] + material_body + repaired_text[end:]
                                    font_text = repaired_text
                                    font_asset_rel = str(font_asset.relative_to(project_root))
                                    if font_asset_rel not in modified:
                                        modified.append(font_asset_rel)

                if repaired_text != font_asset.read_text(encoding="utf-8", errors="replace"):
                    write_text_if_changed(font_asset, repaired_text)

    tmp_settings = assets_dir / "Resources" / "TMP Settings.asset"
    if tmp_settings.is_file() and fix_text_replacements(
        tmp_settings,
        [
            ("  m_defaultFontAssetPath: Fonts & Materials/\n", "  m_defaultFontAssetPath: fonts & materials/\n"),
            ("  m_defaultSpriteAssetPath: Sprite Assets/\n", "  m_defaultSpriteAssetPath: sprite assets/\n"),
        ],
    ):
        modified.append("Assets/Resources/TMP Settings.asset")

    if modified:
        log.info(f"TextMeshPro shader/atlas remediation applied ({len(modified)} entries).")
    else:
        log.info("TextMeshPro shader/atlas remediation unchanged.")
    return modified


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
        hdrp_package_cleanup = remove_embedded_hdrp_package(packages_dir, log)
        compute_stats = remediate_compute_shaders(
            project_root,
            args.docker_context,
            args.unity_image,
            log,
        )
        tmp_fixes = remediate_textmeshpro_assets(
            project_root,
            args.docker_context,
            args.unity_image,
            log,
        )
        removed_dispositions = remove_replaced_script_directories(scripts_dir, log)
        asmdef_report = configure_asmdefs_and_plugins(project_root, log)
        defect_fixes = fix_decompilation_defects(scripts_dir, log)
        urp_component_ports = remediate_urp_shared_components(scripts_dir, log)
        shim_fixes = apply_platform_shims(scripts_dir, log)
        case_renames = remediate_case_collisions(assets_dir, log)
        shim_fixes = tmp_fixes + shim_fixes + case_renames

        urp_migration_report_path = ROOT / "generated" / "urp-migration-report.json"
        urp_migration = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "migrate_hdrp_to_urp.py"),
                "--project-dir",
                str(project_root),
                "--report",
                str(urp_migration_report_path),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        if urp_migration.stdout.strip():
            log.info(urp_migration.stdout.strip())
        if urp_migration.stderr.strip():
            log.info(urp_migration.stderr.strip())
        if urp_migration.returncode != 0:
            raise RuntimeError(
                f"HDRP-to-URP migration failed with exit {urp_migration.returncode}; "
                f"see {urp_migration_report_path}"
            )
        urp_migration_report = json.loads(urp_migration_report_path.read_text(encoding="utf-8"))

        camera_mask_repair = restore_main_camera_volume_masks(assets_dir)
        log.info(
            "MainCamera Volume-mask baseline: "
            f"{camera_mask_repair['components_restored']} component(s) restored across "
            f"{camera_mask_repair['files_modified']} scene(s), "
            f"{len(camera_mask_repair['pending_scenes'])} awaiting Editor camera migration."
        )
        if camera_mask_repair["unresolved"]:
            raise RuntimeError(
                "Could not safely restore main camera Volume masks: "
                + "; ".join(camera_mask_repair["unresolved"])
            )

        map_scene_input_mappings = restore_map_scene_input_mappings(assets_dir)
        log.info(
            "MapScene Rewired mappings: "
            f"restored {', '.join(map_scene_input_mappings['sections_restored']) or 'none'}, "
            f"{map_scene_input_mappings['files_modified']} scene modified."
        )

        post_counts = scan_referenced_script_guids(assets_dir)
        retained_guids: set[str] = set()
        for meta in assets_dir.rglob("*.cs.meta"):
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
            "hdrp_package_cleanup": hdrp_package_cleanup,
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
            "compute_shader_remediation": compute_stats,
            "decompilation_defect_fixes": defect_fixes,
            "urp_shared_component_ports": urp_component_ports,
            "platform_shim_fixes": shim_fixes,
            "urp_visual_migration": {
                "material_count": urp_migration_report["materials"]["scanned"],
                "materials_modified": urp_migration_report["materials"]["modified"],
                "legacy_materials_remaining": len(
                    urp_migration_report["materials"]["remaining_legacy_properties"]
                ),
                "unbound_nonstandard_texture_materials": len(
                    urp_migration_report["materials"]["unbound_nonstandard_textures"]
                ),
                "details_report": str(urp_migration_report_path.relative_to(ROOT)),
            },
            "main_camera_volume_mask_repair": camera_mask_repair,
            "map_scene_input_mappings": map_scene_input_mappings,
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
