#!/usr/bin/env python3
"""Verify Unity 2020.3.9f1 C# compilation via offline Roslyn pre-gate and Unity Editor batchmode.

Purpose:
    Executes two explicit, non-interchangeable compilation gates inside the
    `iamfish-unity:2020.3.9f1` container (`docker-dev` context):

    - Gate A (`--gate-a-only` or default step 1): Offline Unity 2020.3.9f1 Roslyn
      (`/opt/unity/Editor/Data/Tools/RoslynScripts/unity_csc.sh`) static C# 8.0
      pre-gate (no license required). Parses `.asmdef` files under `Assets/`,
      respects `includePlatforms`, `excludePlatforms`, `allowUnsafeCode`,
      `references`, `defineConstraints`, `versionDefines`, and
      `precompiledReferences`, compiles `BuiltInPackages/com.unity.ugui` and
      all Linux-Editor-active `.asmdef` + `Assembly-CSharp*` targets in
      topological dependency order against container Managed/NetStandard DLLs and
      read-only external UPM `-r:` references, and writes
      `generated/logs/unity_roslyn_check.log`.

    - Gate B (`--gate-b-only` or default step 2): Official Unity 2020.3.9f1
      Editor batchmode gate (`-batchmode -nographics -quit -projectPath ...`),
      required for R2. Checks `.ulf` license (`--license-file` /
      `UNITY_LICENSE_FILE`) or Unity credentials (`UNITY_USERNAME` +
      `UNITY_PASSWORD` [+ `UNITY_SERIAL`]) without ever logging secrets. When
      unlicensed, generates `generated/logs/Unity_v2020.3.9f1.alf` via
      `-createManualActivationFile`, records `unity_editor_status: "BLOCKED_NO_LICENSE"`,
      prints manual activation instructions, and exits non-zero unless
      `--allow-blocked-license` is passed.

Inputs / CLI Arguments:
    --project-dir PATH        Unity project directory (default: `generated/unity_project`,
                              resolved through symlinks; rejected if inside repo
                              outside `generated/`).
    --original-dir PATH       Read-only game root containing `IAmFish_Data/Managed/`
                              for UPM DLL fallback `-r:` refs (default: `original/I Am Fish`).
    --docker-context NAME     Docker context name (default: `docker-dev`).
    --image NAME              Unity Docker image tag (default: `iamfish-unity:2020.3.9f1`).
    --gate-a-only             Run only Gate A (offline Roslyn pre-gate).
    --gate-b-only             Run only Gate B (official Unity Editor batchmode).
    --license-file PATH       Path to Unity `.ulf` license file.
    --refresh-alf             Regenerate `generated/logs/Unity_v2020.3.9f1.alf` even if present.
    --allow-blocked-license   Exit 0 when Gate A passes and Gate B is `BLOCKED_NO_LICENSE`
                              (report still records `BLOCKED_NO_LICENSE`).
    --define SYMBOL           Additional preprocessor define for Gate A (repeatable).
    --timeout INT             Per-container execution timeout in seconds (default: 1800).
    --report PATH             Output JSON report path
                              (default: `generated/unity-compile-report.json`).
    --container-gate-a        Internal entrypoint executed inside the Unity container.
    -h, --help                Show CLI help and exit.

Environment Variables:
    IAMFISH_UNITY_PROJECT_DIR Default for `--project-dir`.
    IAMFISH_ORIGINAL_DIR      Default for `--original-dir`.
    IAMFISH_DOCKER_CONTEXT    Default for `--docker-context`.
    IAMFISH_UNITY_IMAGE       Default for `--image`.
    UNITY_LICENSE_FILE        Default for `--license-file` (`.ulf` path).
    UNITY_USERNAME            Unity account email/username for batchmode activation.
    UNITY_PASSWORD            Unity account password (read from env/`.env`, never logged).
    UNITY_SERIAL              Optional Unity Pro/Plus serial key (never logged).

Outputs:
    - `generated/logs/unity_roslyn_check.log`
    - `generated/logs/unity_editor_compile.log`
    - `generated/logs/Unity_v2020.3.9f1.alf` (when Gate B runs without license)
    - `generated/unity-compile-report.json`

Example Invocation:
    python3 scripts/verify_unity_compile.py --gate-a-only
    python3 scripts/verify_unity_compile.py --license-file /path/to/Unity_lic.ulf
    python3 scripts/verify_unity_compile.py --allow-blocked-license
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import iamfish_storage as storage
except ModuleNotFoundError:
    from scripts import iamfish_storage as storage

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECT_DIR = ROOT / "generated" / "unity_project"
DEFAULT_ORIGINAL_DIR = ROOT / "original" / "I Am Fish"
LOGS_DIR = ROOT / "generated" / "logs"
DEFAULT_REPORT_PATH = ROOT / "generated" / "unity-compile-report.json"
ROSLYN_LOG_PATH = LOGS_DIR / "unity_roslyn_check.log"
EDITOR_LOG_PATH = LOGS_DIR / "unity_editor_compile.log"
ALF_LOG_PATH = LOGS_DIR / "unity_manual_activation.log"
ALF_FILE_PATH = LOGS_DIR / "Unity_v2020.3.9f1.alf"
MANUAL_ACTIVATION_URL = "https://license.unity3d.com/manual"

UNITY_CSC_PATH = Path("/opt/unity/Editor/Data/Tools/RoslynScripts/unity_csc.sh")
UNITY_EDITOR_PATH = Path("/opt/unity/Editor/Unity")
UNITY_MANAGED_DIR = Path("/opt/unity/Editor/Data/Managed")
UNITY_MODULAR_MANAGED_DIR = UNITY_MANAGED_DIR / "UnityEngine"
UNITY_NETSTANDARD_REF = Path("/opt/unity/Editor/Data/NetStandard/ref/2.0.0/netstandard.dll")
UNITY_NETSTANDARD_DIRS = (
    Path("/opt/unity/Editor/Data/NetStandard/compat/2.0.0/shims/netstandard"),
    Path("/opt/unity/Editor/Data/NetStandard/compat/2.0.0/shims/netfx"),
    Path("/opt/unity/Editor/Data/NetStandard/Extensions/2.0.0"),
)
UNITY_NET4X_DIR = Path("/opt/unity/Editor/Data/MonoBleedingEdge/lib/mono/4.7.1-api")
UNITY_NET4X_FACADES_DIR = UNITY_NET4X_DIR / "Facades"
UNITY_UGUI_DIR = Path("/opt/unity/Editor/Data/Resources/PackageManager/BuiltInPackages/com.unity.ugui")

BASE_UNITY_DEFINES = [
    "UNITY_2020_3_9",
    "UNITY_2020_3",
    "UNITY_2020_3_OR_NEWER",
    "UNITY_2020",
    "UNITY_2020_1_OR_NEWER",
    "UNITY_2020_2_OR_NEWER",
    "UNITY_2019_1_OR_NEWER",
    "UNITY_2018_1_OR_NEWER",
    "UNITY_2017_1_OR_NEWER",
    "UNITY_5_6_OR_NEWER",
    "UNITY_5_5_OR_NEWER",
    "UNITY_5_4_OR_NEWER",
    "UNITY_5_3_OR_NEWER",
    "UNITY_EDITOR",
    "UNITY_EDITOR_64",
    "UNITY_EDITOR_LINUX",
    "UNITY_STANDALONE_LINUX",
    "UNITY_STANDALONE",
    "UNITY_ASSERTIONS",
    "ENABLE_MONO",
    "CSHARP_7_OR_LATER",
    "CSHARP_7_3_OR_LATER",
    "CSHARP_8_OR_LATER",
    "CSHARP_8_0_OR_NEWER",
]

NON_CONFLICTING_CONTAINER_MANAGED_DLLS = (
    "ExCSS.Unity.dll",
    "Newtonsoft.Json.dll",
    "Unity.Cecil.dll",
    "Unity.Cecil.Mdb.dll",
    "Unity.Cecil.Pdb.dll",
    "Unity.Cecil.Rocks.dll",
    "Unity.CecilTools.dll",
    "Unity.CompilationPipeline.Common.dll",
    "Unity.SerializationLogic.dll",
    "UnityEditor.Graphs.dll",
)

ORIGINAL_SKIP_EXACT = {
    "accessibility",
    "assembly-csharp",
    "assembly-csharp-firstpass",
    "assembly-csharp-editor",
    "assembly-csharp-editor-firstpass",
    "mscorlib",
    "netstandard",
    "unityengine",
    "unityeditor",
}
ORIGINAL_SKIP_PREFIXES = (
    "mono.",
    "novell.",
    "system.",
    "unityeditor.",
    "unity.cecil",
)


@dataclass
class AsmdefSpec:
    """Parsed `.asmdef` metadata and assigned `.cs` sources."""

    name: str
    asmdef_path: Path
    root_dir: Path
    guid: str | None = None
    references: list[str] = field(default_factory=list)
    include_platforms: list[str] = field(default_factory=list)
    exclude_platforms: list[str] = field(default_factory=list)
    allow_unsafe_code: bool = False
    override_references: bool = False
    precompiled_references: list[str] = field(default_factory=list)
    auto_referenced: bool = True
    define_constraints: list[str] = field(default_factory=list)
    version_defines: list[dict[str, str]] = field(default_factory=list)
    no_engine_references: bool = False
    cs_files: list[Path] = field(default_factory=list)
    is_editor_only: bool = False


@dataclass
class PrecompiledPlugin:
    """Managed `.dll` inside `Assets/` with parsed `.dll.meta` platform state."""

    name: str
    dll_path: Path
    enabled_for_editor: bool
    auto_referenced: bool
    define_constraints: list[str]


def load_dotenv(dotenv_path: Path) -> dict[str, str]:
    """Load key=value pairs from `.env` without mutating or printing secrets."""
    values: dict[str, str] = {}
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def get_config_value(key: str, dotenv_values: dict[str, str]) -> str:
    """Return environment value first, falling back to `.env`."""
    env_val = os.environ.get(key)
    if env_val is not None and env_val != "":
        return env_val
    return dotenv_values.get(key, "")


def is_within(path: Path, parent: Path) -> bool:
    """Return True if `path` resolves inside `parent` (inclusive)."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def validate_project_dir(project_arg: Path) -> Path:
    """Resolve `--project-dir` realpath and reject unsafe paths inside repo outside `generated/`."""
    resolved = project_arg.resolve()
    repo_root = ROOT.resolve()
    generated_root = (ROOT / "generated").resolve()

    if is_within(resolved, repo_root) and not is_within(resolved, generated_root):
        raise ValueError(
            f"Unsafe project directory inside repository outside generated/: {resolved}"
        )
    if not resolved.is_dir():
        raise FileNotFoundError(f"Unity project directory does not exist: {resolved}")
    if not (resolved / "Assets").is_dir() or not (resolved / "ProjectSettings").is_dir():
        raise FileNotFoundError(
            f"Unity project directory missing Assets/ or ProjectSettings/: {resolved}"
        )
    return resolved


def is_managed_pe(dll_path: Path) -> bool:
    """Return True iff `dll_path` is a PE binary with a non-zero CLR runtime header."""
    try:
        data = dll_path.read_bytes()
    except OSError:
        return False
    if len(data) < 0x40 or data[:2] != b"MZ":
        return False
    pe_offset = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_offset + 28 > len(data) or data[pe_offset:pe_offset + 4] != b"PE\x00\x00":
        return False
    opt_offset = pe_offset + 24
    magic = struct.unpack_from("<H", data, opt_offset)[0]
    if magic == 0x10B:
        clr_dd_offset = opt_offset + 208
    elif magic == 0x20B:
        clr_dd_offset = opt_offset + 224
    else:
        return False
    if clr_dd_offset + 8 > len(data):
        return False
    clr_rva, clr_size = struct.unpack_from("<II", data, clr_dd_offset)
    return clr_rva != 0 and clr_size != 0


def evaluate_define_constraints(constraints: list[str], active_defines: set[str]) -> bool:
    """Evaluate Unity `.asmdef` / `PluginImporter` `defineConstraints`."""
    for raw in constraints:
        token = raw.strip()
        if not token:
            continue
        if token.startswith("!"):
            if token[1:].strip() in active_defines:
                return False
        else:
            if token not in active_defines:
                return False
    return True


def parse_plugin_meta(dll_path: Path) -> PrecompiledPlugin:
    """Parse Unity `.dll.meta` `PluginImporter` fields without external YAML libs."""
    meta_path = Path(f"{dll_path}.meta")
    if not meta_path.is_file():
        return PrecompiledPlugin(
            name=dll_path.stem,
            dll_path=dll_path,
            enabled_for_editor=True,
            auto_referenced=True,
            define_constraints=[],
        )

    text = meta_path.read_text(encoding="utf-8", errors="replace")
    explicit_match = re.search(r"^\s*isExplicitlyReferenced:\s*(\d+)\s*$", text, re.MULTILINE)
    auto_referenced = not (explicit_match and explicit_match.group(1) == "1")

    constraints: list[str] = []
    dc_block = re.search(
        r"^\s*defineConstraints:\s*\n((?:\s*-\s*.+\n)*)", text, re.MULTILINE
    )
    if dc_block:
        for item in re.findall(r"^\s*-\s*(.+?)\s*$", dc_block.group(1), re.MULTILINE):
            cleaned = item.strip().strip("'\"")
            if cleaned:
                constraints.append(cleaned)

    any_enabled = None
    editor_enabled = None
    exclude_editor = False
    exclude_linux64 = False

    blocks = re.split(r"(?=^\s*-\s+first:\s*$)", text, flags=re.MULTILINE)
    for block in blocks[1:]:
        enabled_match = re.search(r"^\s*enabled:\s*(\d+)\s*$", block, re.MULTILINE)
        enabled_val = enabled_match.group(1) == "1" if enabled_match else None
        if re.search(r"^\s*Any:\s*$", block, re.MULTILINE):
            any_enabled = enabled_val
            if re.search(r"^\s*Exclude Editor:\s*1\s*$", block, re.MULTILINE):
                exclude_editor = True
            if re.search(r"^\s*Exclude Linux64:\s*1\s*$", block, re.MULTILINE):
                exclude_linux64 = True
        elif re.search(r"^\s*Editor:\s*Editor\s*$", block, re.MULTILINE):
            editor_enabled = enabled_val

    if editor_enabled is not None:
        enabled_for_editor = editor_enabled
    elif any_enabled is not None:
        enabled_for_editor = any_enabled and not exclude_editor and not exclude_linux64
    else:
        enabled_for_editor = True

    return PrecompiledPlugin(
        name=dll_path.stem,
        dll_path=dll_path,
        enabled_for_editor=enabled_for_editor,
        auto_referenced=auto_referenced,
        define_constraints=constraints,
    )


def parse_manifest_packages(project_dir: Path) -> dict[str, str]:
    """Read `Packages/manifest.json` dependencies map."""
    manifest_path = project_dir / "Packages" / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return {}
    deps = data.get("dependencies")
    return dict(deps) if isinstance(deps, dict) else {}


def read_project_settings(project_dir: Path) -> dict[str, Any]:
    """Extract `allowUnsafeCode`, `activeInputHandler`, `apiCompatibilityLevel`, and defines."""
    ps_path = project_dir / "ProjectSettings" / "ProjectSettings.asset"
    result: dict[str, Any] = {
        "allow_unsafe_code": False,
        "active_input_handler": 2,
        "api_compatibility_level": 6,
        "scripting_defines": [],
    }
    if not ps_path.is_file():
        return result
    text = ps_path.read_text(encoding="utf-8", errors="replace")

    unsafe_match = re.search(r"^\s*allowUnsafeCode:\s*(\d+)\s*$", text, re.MULTILINE)
    if unsafe_match:
        result["allow_unsafe_code"] = unsafe_match.group(1) == "1"

    input_match = re.search(r"^\s*activeInputHandler:\s*(\d+)\s*$", text, re.MULTILINE)
    if input_match:
        result["active_input_handler"] = int(input_match.group(1))

    api_match = re.search(r"^\s*apiCompatibilityLevel:\s*(\d+)\s*$", text, re.MULTILINE)
    if api_match:
        result["api_compatibility_level"] = int(api_match.group(1))

    ds_section = re.search(
        r"^\s*scriptingDefineSymbols:\s*\n((?:\s+\d+:.*\n)*)",
        text,
        re.MULTILINE,
    )
    if ds_section:
        m1 = re.search(r"^\s+1:[ \t]*(.*)$", ds_section.group(1), re.MULTILINE)
        if m1:
            raw_syms = m1.group(1).strip().strip("'\"")
            result["scripting_defines"] = [s.strip() for s in raw_syms.split(";") if s.strip()]
    return result


def build_active_defines(project_dir: Path, extra_defines: list[str]) -> tuple[set[str], dict[str, Any]]:
    """Compute Unity 2020.3.9f1 Linux Editor preprocessor defines."""
    ps_info = read_project_settings(project_dir)
    defines = set(BASE_UNITY_DEFINES)
    if ps_info["api_compatibility_level"] == 3:
        defines.add("NET_4_6")
    else:
        defines.add("NET_STANDARD_2_0")
    handler = ps_info["active_input_handler"]
    if handler in (1, 2):
        defines.add("ENABLE_INPUT_SYSTEM")
    if handler in (0, 2):
        defines.add("ENABLE_LEGACY_INPUT_MANAGER")
    for sym in ps_info["scripting_defines"]:
        defines.add(sym)
    for sym in extra_defines:
        if sym.strip():
            defines.add(sym.strip())
    return defines, ps_info


def read_meta_guid(asset_path: Path) -> str | None:
    """Return lowercase 32-hex GUID from `<asset_path>.meta` if present."""
    meta_path = Path(f"{asset_path}.meta")
    if not meta_path.is_file():
        return None
    text = meta_path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"^guid:\s*([0-9a-fA-F]{32})\s*$", text, re.MULTILINE)
    return match.group(1).lower() if match else None


def resolve_reference_name(raw_ref: str, guid_to_name: dict[str, str]) -> str:
    """Resolve `GUID:<32hex>` `.asmdef` reference to assembly name if known."""
    if raw_ref.upper().startswith("GUID:"):
        guid = raw_ref.split(":", 1)[1].strip().lower()
        return guid_to_name.get(guid, raw_ref)
    return raw_ref


def collect_container_base_refs(
    exclude_stems: set[str],
    api_compatibility_level: int = 6,
) -> list[Path]:
    """Collect deduplicated Unity 2020.3.9f1 .NET (4.x or NetStandard 2.0) + Managed DLL refs."""
    refs: list[Path] = []
    seen: set[str] = set()

    def add_dll(dll_path: Path) -> None:
        stem = dll_path.stem.lower()
        if stem in exclude_stems or stem in seen or not dll_path.is_file():
            return
        seen.add(stem)
        refs.append(dll_path)

    if api_compatibility_level == 3 and UNITY_NET4X_DIR.is_dir():
        for dll in sorted(UNITY_NET4X_DIR.glob("*.dll")):
            add_dll(dll)
        if UNITY_NET4X_FACADES_DIR.is_dir():
            for dll in sorted(UNITY_NET4X_FACADES_DIR.glob("*.dll")):
                add_dll(dll)
    else:
        add_dll(UNITY_NETSTANDARD_REF)
        for shim_dir in UNITY_NETSTANDARD_DIRS:
            if shim_dir.is_dir():
                for dll in sorted(shim_dir.glob("*.dll")):
                    add_dll(dll)

    if UNITY_MODULAR_MANAGED_DIR.is_dir():
        for dll in sorted(UNITY_MODULAR_MANAGED_DIR.glob("*.dll")):
            add_dll(dll)
    for name in NON_CONFLICTING_CONTAINER_MANAGED_DLLS:
        add_dll(UNITY_MANAGED_DIR / name)
    return refs


def run_csc_compile(
    out_dll: Path,
    cs_files: list[Path],
    references: list[Path],
    defines: set[str],
    allow_unsafe: bool,
) -> tuple[int, str, list[str], list[str]]:
    """Invoke `/opt/unity/Editor/Data/Tools/RoslynScripts/unity_csc.sh` via response file."""
    out_dll.parent.mkdir(parents=True, exist_ok=True)
    rsp_path = out_dll.with_suffix(".rsp")

    dedup_refs: list[Path] = []
    seen_stems: set[str] = set()
    for ref in references:
        stem = ref.stem.lower()
        if stem in seen_stems:
            continue
        seen_stems.add(stem)
        dedup_refs.append(ref)

    rsp_lines = [
        "-nostdlib",
        "-target:library",
        "-langversion:8.0",
        f"-out:{out_dll}",
        f"-define:{';'.join(sorted(defines))}",
    ]
    if allow_unsafe:
        rsp_lines.append("-unsafe")
    for ref in dedup_refs:
        rsp_lines.append(f"-r:{ref}")
    for cs_file in sorted(cs_files):
        rsp_lines.append(str(cs_file))

    rsp_path.write_text("\n".join(rsp_lines) + "\n", encoding="utf-8")
    proc = subprocess.run(
        [str(UNITY_CSC_PATH), "-noconfig", f"@{rsp_path}"],
        capture_output=True,
        text=True,
        check=False,
    )
    output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    errors: list[str] = []
    warnings: list[str] = []
    for line in output.splitlines():
        if re.search(r"\berror CS\d+\b", line) or line.strip().startswith("error "):
            errors.append(line.strip())
        elif re.search(r"\bwarning CS\d+\b", line):
            warnings.append(line.strip())
    return proc.returncode, output, errors, warnings


def compile_builtin_ugui(
    out_dir: Path,
    base_refs: list[Path],
    base_defines: set[str],
    manifest_pkgs: dict[str, str],
) -> tuple[dict[str, Path], list[dict[str, Any]], list[str]]:
    """Compile `BuiltInPackages/com.unity.ugui` Runtime and Editor assemblies if present."""
    compiled: dict[str, Path] = {}
    records: list[dict[str, Any]] = []
    log_chunks: list[str] = []

    if not UNITY_UGUI_DIR.is_dir():
        return compiled, records, log_chunks

    for sub in ("Runtime", "Editor"):
        asmdef_candidates = sorted((UNITY_UGUI_DIR / sub).glob("*.asmdef"))
        if not asmdef_candidates:
            continue
        asmdef_path = asmdef_candidates[0]
        data = json.loads(asmdef_path.read_text(encoding="utf-8"))
        name = data["name"]
        cs_files = sorted((UNITY_UGUI_DIR / sub).rglob("*.cs"))
        if not cs_files:
            continue
        local_defines = set(base_defines)
        for vdef in data.get("versionDefines", []):
            pkg = vdef.get("name", "")
            sym = vdef.get("define", "")
            if pkg and sym and (pkg in manifest_pkgs or pkg.startswith("com.unity.modules.")):
                local_defines.add(sym)

        refs = list(base_refs)
        for ref_name in data.get("references", []):
            if ref_name in compiled:
                refs.append(compiled[ref_name])

        out_dll = out_dir / f"{name}.dll"
        rc, raw_out, errors, warnings = run_csc_compile(
            out_dll=out_dll,
            cs_files=cs_files,
            references=refs,
            defines=local_defines,
            allow_unsafe=bool(data.get("allowUnsafeCode", False)),
        )
        log_chunks.append(f"=== [builtin] {name} (exit={rc}, cs={len(cs_files)}) ===\n{raw_out}\n")
        if rc == 0 and out_dll.is_file():
            compiled[name] = out_dll
        records.append(
            {
                "name": name,
                "kind": "builtin",
                "asmdef_path": str(asmdef_path),
                "status": "PASSED" if rc == 0 and not errors else "FAILED",
                "cs_file_count": len(cs_files),
                "allow_unsafe": bool(data.get("allowUnsafeCode", False)),
                "include_platforms": data.get("includePlatforms", []),
                "exclude_platforms": data.get("excludePlatforms", []),
                "define_constraints": data.get("defineConstraints", []),
                "references": data.get("references", []),
                "exit_code": rc,
                "error_count": len(errors),
                "warning_count": len(warnings),
                "errors_sample": errors[:50],
                "warnings_sample": warnings[:25],
            }
        )
    return compiled, records, log_chunks


def discover_project_asmdefs(assets_dir: Path) -> tuple[dict[str, AsmdefSpec], dict[str, str]]:
    """Discover all `.asmdef` files under `Assets/` and map `.asmdef.meta` GUIDs."""
    specs: dict[str, AsmdefSpec] = {}
    guid_to_name: dict[str, str] = {}

    for asmdef_path in sorted(assets_dir.rglob("*.asmdef")):
        try:
            data = json.loads(asmdef_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Invalid .asmdef JSON at {asmdef_path}: {exc}") from exc
        name = data.get("name") or asmdef_path.stem
        guid = read_meta_guid(asmdef_path)
        if guid:
            guid_to_name[guid] = name
        inc = list(data.get("includePlatforms") or [])
        exc_plat = list(data.get("excludePlatforms") or [])
        specs[name] = AsmdefSpec(
            name=name,
            asmdef_path=asmdef_path,
            root_dir=asmdef_path.parent.resolve(),
            guid=guid,
            references=list(data.get("references") or []),
            include_platforms=inc,
            exclude_platforms=exc_plat,
            allow_unsafe_code=bool(data.get("allowUnsafeCode", False)),
            override_references=bool(data.get("overrideReferences", False)),
            precompiled_references=list(data.get("precompiledReferences") or []),
            auto_referenced=bool(data.get("autoReferenced", True)),
            define_constraints=list(data.get("defineConstraints") or []),
            version_defines=list(data.get("versionDefines") or []),
            no_engine_references=bool(data.get("noEngineReferences", False)),
            is_editor_only=(inc == ["Editor"]),
        )

    for spec in specs.values():
        spec.references = [resolve_reference_name(r, guid_to_name) for r in spec.references]
    return specs, guid_to_name


def assign_cs_files_to_assemblies(
    assets_dir: Path,
    asmdefs: dict[str, AsmdefSpec],
) -> dict[str, list[Path]]:
    """Assign every `.cs` file in `Assets/` to its owning `.asmdef` or predefined assembly."""
    predefined: dict[str, list[Path]] = {
        "Assembly-CSharp-firstpass": [],
        "Assembly-CSharp-Editor-firstpass": [],
        "Assembly-CSharp": [],
        "Assembly-CSharp-Editor": [],
    }
    sorted_specs = sorted(
        asmdefs.values(),
        key=lambda s: len(s.root_dir.parts),
        reverse=True,
    )
    resolved_assets = assets_dir.resolve()

    for cs_path in sorted(assets_dir.rglob("*.cs")):
        resolved_cs = cs_path.resolve()
        owner: AsmdefSpec | None = None
        for spec in sorted_specs:
            if is_within(resolved_cs, spec.root_dir):
                owner = spec
                break
        if owner is not None:
            owner.cs_files.append(cs_path)
            continue

        rel_parts = [p.lower() for p in resolved_cs.relative_to(resolved_assets).parts[:-1]]
        in_editor = "editor" in rel_parts
        in_firstpass = bool(rel_parts) and rel_parts[0] in ("plugins", "standard assets", "pro standard assets")
        if in_firstpass and in_editor:
            predefined["Assembly-CSharp-Editor-firstpass"].append(cs_path)
        elif in_firstpass:
            predefined["Assembly-CSharp-firstpass"].append(cs_path)
        elif in_editor:
            predefined["Assembly-CSharp-Editor"].append(cs_path)
        else:
            predefined["Assembly-CSharp"].append(cs_path)

    return predefined


def is_asmdef_active_for_editor(spec: AsmdefSpec, active_defines: set[str]) -> tuple[bool, str]:
    """Return (active, skip_status) for Linux Editor compilation target."""
    if spec.include_platforms:
        if "Editor" not in spec.include_platforms:
            return False, "SKIPPED_PLATFORM"
    if "Editor" in spec.exclude_platforms:
        return False, "SKIPPED_PLATFORM"
    if not evaluate_define_constraints(spec.define_constraints, active_defines):
        return False, "SKIPPED_DEFINE_CONSTRAINT"
    return True, "ACTIVE"


def topo_sort_asmdefs(active_specs: dict[str, AsmdefSpec]) -> list[AsmdefSpec]:
    """Topologically order active `.asmdef` assemblies by `references`."""
    in_degree: dict[str, int] = {name: 0 for name in active_specs}
    dependents: dict[str, list[str]] = defaultdict(list)

    for name, spec in active_specs.items():
        seen_deps: set[str] = set()
        for ref in spec.references:
            if ref in active_specs and ref != name and ref not in seen_deps:
                seen_deps.add(ref)
                in_degree[name] += 1
                dependents[ref].append(name)

    queue = deque(sorted(n for n, deg in in_degree.items() if deg == 0))
    ordered: list[AsmdefSpec] = []
    while queue:
        current = queue.popleft()
        ordered.append(active_specs[current])
        for dep in sorted(dependents[current]):
            in_degree[dep] -= 1
            if in_degree[dep] == 0:
                queue.append(dep)

    if len(ordered) < len(active_specs):
        remaining = [active_specs[n] for n in sorted(active_specs) if active_specs[n] not in ordered]
        ordered.extend(remaining)
    return ordered


def discover_assets_managed_plugins(
    assets_dir: Path,
    active_defines: set[str],
) -> tuple[dict[str, PrecompiledPlugin], set[str]]:
    """Discover managed `.dll` files under `Assets/` (skipping native C++ `.dll`s)."""
    active_plugins: dict[str, PrecompiledPlugin] = {}
    all_asset_dll_stems: set[str] = set()
    for dll_path in sorted(assets_dir.rglob("*.dll")):
        if not is_managed_pe(dll_path):
            continue
        all_asset_dll_stems.add(dll_path.stem.lower())
        plugin = parse_plugin_meta(dll_path)
        if not plugin.enabled_for_editor:
            continue
        if not evaluate_define_constraints(plugin.define_constraints, active_defines):
            continue
        active_plugins[plugin.name.lower()] = plugin
    return active_plugins, all_asset_dll_stems


def index_original_upm_dlls(
    original_managed_dir: Path | None,
    blocked_stems: set[str],
) -> dict[str, Path]:
    """Index read-only UPM/external managed DLLs from `original/I Am Fish/IAmFish_Data/Managed/`."""
    index: dict[str, Path] = {}
    if original_managed_dir is None or not original_managed_dir.is_dir():
        return index
    for dll_path in sorted(original_managed_dir.glob("*.dll")):
        stem = dll_path.stem.lower()
        if stem in blocked_stems or stem in ORIGINAL_SKIP_EXACT:
            continue
        if any(stem.startswith(prefix) for prefix in ORIGINAL_SKIP_PREFIXES):
            continue
        if stem.startswith("unityengine.") and stem.endswith("module"):
            continue
        index[stem] = dll_path
    return index


def run_container_gate_a(args: argparse.Namespace) -> int:
    """Execute Gate A inside `iamfish-unity:2020.3.9f1` using `unity_csc.sh`."""
    project_dir = Path("/work/unity_project")
    assets_dir = project_dir / "Assets"
    original_managed = Path("/work/original/IAmFish_Data/Managed")
    if not original_managed.is_dir():
        original_managed = None

    out_dir = Path("/tmp/gate_a_out")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    active_defines, ps_info = build_active_defines(project_dir, args.define or [])
    manifest_pkgs = parse_manifest_packages(project_dir)

    all_asmdefs, _ = discover_project_asmdefs(assets_dir)
    predefined_sources = assign_cs_files_to_assemblies(assets_dir, all_asmdefs)
    active_plugins, all_asset_dll_stems = discover_assets_managed_plugins(assets_dir, active_defines)

    # Exclude Unity's internal Newtonsoft.Json (10.0.0.0) & System.Net.Http.Formatting
    # when Assets/ or UPM Packages/manifest.json provides Newtonsoft.Json (12.0.1.0).
    container_excludes = {"system.net.http.formatting"}
    if "newtonsoft.json" in all_asset_dll_stems or "com.unity.nuget.newtonsoft-json" in manifest_pkgs:
        container_excludes.add("newtonsoft.json")
    base_refs = collect_container_base_refs(
        container_excludes,
        api_compatibility_level=int(ps_info["api_compatibility_level"]),
    )
    project_package_refs: list[Path] = []
    package_reference_candidates = (
        project_dir / "Library" / "ScriptAssemblies" / "Unity.RenderPipelines.Universal.Runtime.dll",
    )
    base_ref_stems = {path.stem.lower() for path in base_refs}
    for package_ref in package_reference_candidates:
        if package_ref.is_file() and package_ref.stem.lower() not in base_ref_stems:
            base_refs.append(package_ref)
            project_package_refs.append(package_ref)
            base_ref_stems.add(package_ref.stem.lower())

    compiled_dlls, builtin_records, log_chunks = compile_builtin_ugui(
        out_dir=out_dir,
        base_refs=base_refs,
        base_defines=active_defines,
        manifest_pkgs=manifest_pkgs,
    )

    blocked_for_original = (
        {name.lower() for name in all_asmdefs}
        | all_asset_dll_stems
        | {name.lower() for name in compiled_dlls}
    )
    original_upm_index = index_original_upm_dlls(original_managed, blocked_for_original)

    active_asmdefs: dict[str, AsmdefSpec] = {}
    assembly_records: list[dict[str, Any]] = list(builtin_records)

    for spec in sorted(all_asmdefs.values(), key=lambda s: s.name):
        active, skip_status = is_asmdef_active_for_editor(spec, active_defines)
        if not active:
            assembly_records.append(
                {
                    "name": spec.name,
                    "kind": "asmdef",
                    "asmdef_path": str(spec.asmdef_path.relative_to(project_dir)),
                    "status": skip_status,
                    "cs_file_count": len(spec.cs_files),
                    "allow_unsafe": spec.allow_unsafe_code,
                    "include_platforms": spec.include_platforms,
                    "exclude_platforms": spec.exclude_platforms,
                    "define_constraints": spec.define_constraints,
                    "references": spec.references,
                    "exit_code": None,
                    "error_count": 0,
                    "warning_count": 0,
                    "errors_sample": [],
                    "warnings_sample": [],
                }
            )
            continue
        active_asmdefs[spec.name] = spec

    ordered_asmdefs = topo_sort_asmdefs(active_asmdefs)
    compiled_lower: dict[str, Path] = {k.lower(): v for k, v in compiled_dlls.items()}

    for spec in ordered_asmdefs:
        if not spec.cs_files:
            assembly_records.append(
                {
                    "name": spec.name,
                    "kind": "asmdef",
                    "asmdef_path": str(spec.asmdef_path.relative_to(project_dir)),
                    "status": "SKIPPED_EMPTY",
                    "cs_file_count": 0,
                    "allow_unsafe": spec.allow_unsafe_code,
                    "include_platforms": spec.include_platforms,
                    "exclude_platforms": spec.exclude_platforms,
                    "define_constraints": spec.define_constraints,
                    "references": spec.references,
                    "exit_code": None,
                    "error_count": 0,
                    "warning_count": 0,
                    "errors_sample": [],
                    "warnings_sample": [],
                }
            )
            continue

        refs = [] if spec.no_engine_references else list(base_refs)
        for ref_name in spec.references:
            key = ref_name.lower()
            if key in compiled_lower:
                refs.append(compiled_lower[key])
            elif key in active_plugins:
                refs.append(active_plugins[key].dll_path)
            elif key in original_upm_index:
                refs.append(original_upm_index[key])

        if spec.override_references:
            for pre_ref in spec.precompiled_references:
                pre_stem = Path(pre_ref).stem.lower()
                if pre_stem in active_plugins:
                    refs.append(active_plugins[pre_stem].dll_path)
                elif pre_stem in original_upm_index:
                    refs.append(original_upm_index[pre_stem])
        else:
            for plugin in active_plugins.values():
                if plugin.auto_referenced:
                    refs.append(plugin.dll_path)
            # Provide UPM fallback DLLs for auto-referenced assemblies when overrideReferences=false
            for dll_path in original_upm_index.values():
                refs.append(dll_path)

        local_defines = set(active_defines)
        for vdef in spec.version_defines:
            pkg = vdef.get("name", "")
            sym = vdef.get("define", "")
            if pkg and sym and (pkg in manifest_pkgs or pkg.startswith("com.unity.modules.")):
                local_defines.add(sym)

        out_dll = out_dir / f"{spec.name}.dll"
        rc, raw_out, errors, warnings = run_csc_compile(
            out_dll=out_dll,
            cs_files=spec.cs_files,
            references=refs,
            defines=local_defines,
            allow_unsafe=spec.allow_unsafe_code,
        )
        log_chunks.append(
            f"=== [asmdef] {spec.name} (exit={rc}, cs={len(spec.cs_files)}, unsafe={spec.allow_unsafe_code}) ===\n"
            f"{raw_out}\n"
        )
        if rc == 0 and out_dll.is_file():
            compiled_dlls[spec.name] = out_dll
            compiled_lower[spec.name.lower()] = out_dll

        assembly_records.append(
            {
                "name": spec.name,
                "kind": "asmdef",
                "asmdef_path": str(spec.asmdef_path.relative_to(project_dir)),
                "status": "PASSED" if rc == 0 and not errors else "FAILED",
                "cs_file_count": len(spec.cs_files),
                "allow_unsafe": spec.allow_unsafe_code,
                "include_platforms": spec.include_platforms,
                "exclude_platforms": spec.exclude_platforms,
                "define_constraints": spec.define_constraints,
                "references": spec.references,
                "exit_code": rc,
                "error_count": len(errors),
                "warning_count": len(warnings),
                "errors_sample": errors[:50],
                "warnings_sample": warnings[:25],
            }
        )

    predefined_order = (
        "Assembly-CSharp-firstpass",
        "Assembly-CSharp-Editor-firstpass",
        "Assembly-CSharp",
        "Assembly-CSharp-Editor",
    )
    for pred_name in predefined_order:
        cs_files = predefined_sources[pred_name]
        if not cs_files:
            continue

        is_editor_target = "Editor" in pred_name
        is_firstpass = "firstpass" in pred_name
        refs = list(base_refs)
        if "UnityEngine.UI" in compiled_dlls:
            refs.append(compiled_dlls["UnityEngine.UI"])
        if is_editor_target and "UnityEditor.UI" in compiled_dlls:
            refs.append(compiled_dlls["UnityEditor.UI"])
        for spec in ordered_asmdefs:
            if not spec.auto_referenced:
                continue
            if spec.is_editor_only and not is_editor_target:
                continue
            if spec.name in compiled_dlls:
                refs.append(compiled_dlls[spec.name])
        if not is_firstpass:
            if "Assembly-CSharp-firstpass" in compiled_dlls:
                refs.append(compiled_dlls["Assembly-CSharp-firstpass"])
        if is_editor_target:
            for dep_name in ("Assembly-CSharp", "Assembly-CSharp-Editor-firstpass"):
                if dep_name in compiled_dlls:
                    refs.append(compiled_dlls[dep_name])
        for plugin in active_plugins.values():
            if plugin.auto_referenced:
                refs.append(plugin.dll_path)
        for dll_path in original_upm_index.values():
            refs.append(dll_path)

        out_dll = out_dir / f"{pred_name}.dll"
        rc, raw_out, errors, warnings = run_csc_compile(
            out_dll=out_dll,
            cs_files=cs_files,
            references=refs,
            defines=active_defines,
            allow_unsafe=bool(ps_info["allow_unsafe_code"]),
        )
        log_chunks.append(
            f"=== [predefined] {pred_name} (exit={rc}, cs={len(cs_files)}) ===\n{raw_out}\n"
        )
        if rc == 0 and out_dll.is_file():
            compiled_dlls[pred_name] = out_dll
            compiled_lower[pred_name.lower()] = out_dll

        assembly_records.append(
            {
                "name": pred_name,
                "kind": "predefined",
                "asmdef_path": None,
                "status": "PASSED" if rc == 0 and not errors else "FAILED",
                "cs_file_count": len(cs_files),
                "allow_unsafe": bool(ps_info["allow_unsafe_code"]),
                "include_platforms": ["Editor"] if is_editor_target else [],
                "exclude_platforms": [],
                "define_constraints": [],
                "references": [],
                "exit_code": rc,
                "error_count": len(errors),
                "warning_count": len(warnings),
                "errors_sample": errors[:50],
                "warnings_sample": warnings[:25],
            }
        )

    roslyn_log = Path("/src/generated/logs/unity_roslyn_check.log")
    roslyn_log.parent.mkdir(parents=True, exist_ok=True)
    roslyn_log.write_text("\n".join(log_chunks), encoding="utf-8")

    total_errors = sum(r["error_count"] for r in assembly_records)
    total_warnings = sum(r["warning_count"] for r in assembly_records)
    failed = [r for r in assembly_records if r["status"] == "FAILED"]
    compiled = [r for r in assembly_records if r["status"] in ("PASSED", "FAILED")]
    skipped = [r for r in assembly_records if r["status"].startswith("SKIPPED_")]

    gate_a_result = {
        "executed": True,
        "status": "PASSED" if not failed and total_errors == 0 else "FAILED",
        "exit_code": 0 if not failed and total_errors == 0 else 1,
        "langversion": "8.0",
        "defines": sorted(active_defines),
        "project_allow_unsafe_code": bool(ps_info["allow_unsafe_code"]),
        "original_upm_refs_used": sorted(str(p) for p in original_upm_index.values()),
        "project_package_refs_used": sorted(str(p) for p in project_package_refs),
        "assemblies_total": len(assembly_records),
        "assemblies_compiled": len(compiled),
        "assemblies_skipped": len(skipped),
        "assemblies_failed": len(failed),
        "roslyn_errors": total_errors,
        "roslyn_warnings": total_warnings,
        "log_path": "generated/logs/unity_roslyn_check.log",
        "assemblies": assembly_records,
    }
    Path("/src/generated/logs/gate_a_container_result.json").write_text(
        json.dumps(gate_a_result, indent=2) + "\n", encoding="utf-8"
    )
    return gate_a_result["exit_code"]


def build_base_docker_run(
    docker_context: str,
    image: str,
    resolved_project: Path,
    original_dir: Path,
) -> list[str]:
    """Construct common `docker --context <ctx> run --rm` prefix with safe mounts."""
    uid_gid = f"{os.getuid()}:{os.getgid()}"
    cmd = [
        "docker",
        "--context",
        docker_context,
        "run",
        "--rm",
        "--pull=never",
        "-v",
        f"{storage.ROOT / 'tmp/unity'}:/tmp",
        "--user",
        uid_gid,
        "-e",
        "HOME=/tmp/unity_home",
        "-v",
        f"{ROOT.resolve()}:/src",
    ]
    from build_unity_linux import resolve_library_cache_dir, prepare_unity_project_overlay
    configured = os.environ.get("IAMFISH_UNITY_LIBRARY_CACHE")
    cache = resolve_library_cache_dir(resolved_project, Path(configured) if configured else None)
    from build_unity_linux import prepare_unity_library_cache
    prepare_unity_library_cache(resolved_project, cache)
    if cache.is_dir():
        overlay = prepare_unity_project_overlay(resolved_project, cache)
        cmd.extend(["-v", f"{overlay}:/work/unity_project"])
        for folder in ("Assets", "Packages", "ProjectSettings", "UserSettings"):
            if (resolved_project / folder).is_dir():
                cmd.extend(["-v", f"{resolved_project / folder}:/work/unity_project/{folder}"])
    else:
        raise storage.StorageError("Managed Library unavailable")
    if original_dir.is_dir():
        cmd.extend(["-v", f"{original_dir.resolve()}:/work/original:ro"])
    if Path("/etc/machine-id").is_file():
        cmd.extend(
            [
                "-v",
                "/etc/machine-id:/etc/machine-id:ro",
                "-v",
                "/etc/machine-id:/var/lib/dbus/machine-id:ro",
            ]
        )
    return cmd


def local_gate(project, original, license_file=None):
    from build_unity_linux import prepare_unity_library_cache, prepare_unity_project_overlay
    cache = storage.library(project)
    prepare_unity_library_cache(project, cache)
    overlay = prepare_unity_project_overlay(project, cache)
    return storage.local_prefix(project, overlay, LOGS_DIR, license_file, original=original, temp="compile-check")


def run_gate_a(
    args: argparse.Namespace,
    resolved_project: Path,
    original_dir: Path,
) -> dict[str, Any]:
    """Run Gate A inside `iamfish-unity:2020.3.9f1` and return structured Gate A results."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    result_file = LOGS_DIR / "gate_a_container_result.json"
    if result_file.exists():
        result_file.unlink()

    if args.local_editor:
        cmd = local_gate(resolved_project, original_dir)
    else:
        cmd = build_base_docker_run(args.docker_context, args.image, resolved_project, original_dir)
        cmd.append(args.image)
    cmd.extend(["python3", "/src/scripts/verify_unity_compile.py", "--container-gate-a"])
    for sym in args.define or []:
        cmd.extend(["--define", sym])

    print(f"[gate-a] Running offline Roslyn C# 8.0 pre-gate in {args.image} ({args.docker_context})...")
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=str(ROOT), timeout=args.timeout, check=False)
    elapsed = round(time.monotonic() - t0, 2)

    if not result_file.is_file():
        return {
            "executed": True,
            "status": "FAILED",
            "exit_code": proc.returncode or 1,
            "duration_sec": elapsed,
            "roslyn_errors": None,
            "roslyn_warnings": None,
            "log_path": "generated/logs/unity_roslyn_check.log",
            "error": "Container Gate A did not produce gate_a_container_result.json",
            "assemblies": [],
        }

    data = json.loads(result_file.read_text(encoding="utf-8"))
    data["duration_sec"] = elapsed
    if proc.returncode != 0 and data.get("status") == "PASSED":
        data["status"] = "FAILED"
        data["exit_code"] = proc.returncode
    print(
        f"[gate-a] status={data['status']} compiled={data.get('assemblies_compiled')} "
        f"skipped={data.get('assemblies_skipped')} errors={data.get('roslyn_errors')} "
        f"warnings={data.get('roslyn_warnings')} ({elapsed}s)"
    )
    return data


def generate_manual_activation_file(
    args: argparse.Namespace,
    resolved_project: Path,
    original_dir: Path,
) -> Path:
    """Generate `generated/logs/Unity_v2020.3.9f1.alf` unless already present."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if ALF_FILE_PATH.is_file() and ALF_FILE_PATH.stat().st_size > 0 and not args.refresh_alf:
        print(f"[gate-b] Reusing existing manual activation request: {ALF_FILE_PATH}")
        return ALF_FILE_PATH

    cmd = build_base_docker_run(args.docker_context, args.image, resolved_project, original_dir)
    cmd.extend(
        [
            "-w",
            "/src/generated/logs",
            args.image,
            "bash",
            "-c",
            (
                "mkdir -p /tmp/unity_home/.local/share/unity3d/Unity /tmp/unity_home/.config && "
                f"{UNITY_EDITOR_PATH} -batchmode -nographics -createManualActivationFile "
                "-logFile /src/generated/logs/unity_manual_activation.log"
            ),
        ]
    )
    print(f"[gate-b] Generating Unity manual activation file (.alf) in {args.image}...")
    subprocess.run(cmd, cwd=str(ROOT), timeout=min(args.timeout, 300), check=False)
    if not ALF_FILE_PATH.is_file() or ALF_FILE_PATH.stat().st_size == 0:
        raise RuntimeError(
            f"Unity did not produce {ALF_FILE_PATH}; inspect {ALF_LOG_PATH}"
        )
    return ALF_FILE_PATH


def parse_unity_editor_log(log_path: Path) -> dict[str, Any]:
    """Inspect Unity Editor log for C# errors, compiler failure banner, and license errors."""
    if not log_path.is_file():
        return {
            "log_present": False,
            "shader_errors": [],
            "cs_errors_count": 0,
            "cs_errors_sample": [],
            "scripts_have_compiler_errors": False,
            "license_errors_detected": [],
        }

    text = log_path.read_text(encoding="utf-8", errors="replace")
    cs_errors: list[str] = []
    license_errors: list[str] = []
    scripts_banner = False

    license_patterns = (
        "failed to activate/update license",
        "missing or bad username or password",
        "no valid unity editor license found",
        "entitlement-based licensing",
        "license error",
        "machine identification is invalid",
        "machine binding",
        "current license is invalid",
    )
    for line in text.splitlines():
        if re.search(r"\berror CS\d+\b", line):
            if len(cs_errors) < 100:
                cs_errors.append(line.strip()[:300])
        lower = line.lower()
        if "scripts have compiler errors" in lower:
            scripts_banner = True
        if any(pat in lower for pat in license_patterns) and (
            "failed" in lower
            or "error" in lower
            or "missing" in lower
            or "no valid" in lower
            or "invalid" in lower
            or "mismatch" in lower
        ):
            if len(license_errors) < 25:
                license_errors.append(line.strip()[:300])

    return {
        "log_present": True,
        "shader_errors": re.findall(r"(?im)^Shader error in .+$", text),
        "cs_errors_count": len(cs_errors),
        "cs_errors_sample": cs_errors,
        "scripts_have_compiler_errors": scripts_banner,
        "license_errors_detected": license_errors,
    }


def run_gate_b(
    args: argparse.Namespace,
    resolved_project: Path,
    original_dir: Path,
    dotenv_values: dict[str, str],
) -> dict[str, Any]:
    """Execute Gate B (official Unity 2020.3.9f1 Editor batchmode) or record BLOCKED_NO_LICENSE."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    license_file_raw = str(args.license_file) if args.license_file else get_config_value("UNITY_LICENSE_FILE", dotenv_values)
    username = get_config_value("UNITY_USERNAME", dotenv_values)
    password = get_config_value("UNITY_PASSWORD", dotenv_values)
    serial = get_config_value("UNITY_SERIAL", dotenv_values)

    instructions = [
        f"1. Upload {ALF_FILE_PATH.relative_to(ROOT)} to {MANUAL_ACTIVATION_URL} to obtain Unity_lic.ulf.",
        "2. Provide the license via `--license-file /path/to/Unity_lic.ulf` or `UNITY_LICENSE_FILE=/path/to/Unity_lic.ulf` in `.env`, "
        "OR set `UNITY_USERNAME` and `UNITY_PASSWORD` (plus optional `UNITY_SERIAL`) in `.env`.",
        "3. Re-run `python3 scripts/verify_unity_compile.py` (never commit `.ulf` or `.env`).",
    ]

    if license_file_raw:
        ulf_path = Path(license_file_raw).expanduser().resolve()
        if not ulf_path.is_file() or ulf_path.stat().st_size == 0:
            raise FileNotFoundError(f"Configured Unity license file not found or empty: {ulf_path}")
        license_source = "ulf_file"
    elif username and password:
        ulf_path = None
        license_source = "credentials"
    else:
        alf_path = generate_manual_activation_file(args, resolved_project, original_dir)
        print("[gate-b] BLOCKED_NO_LICENSE: No Unity .ulf license or credentials configured.")
        for step in instructions:
            print(f"[gate-b]   {step}")
        return {
            "executed": False,
            "license_source": "none",
            "unity_editor_status": "BLOCKED_NO_LICENSE",
            "unity_editor_exit_code": None,
            "unity_editor_cs_errors": None,
            "unity_editor_scripts_compiler_errors": None,
            "license_errors_detected": [],
            "cs_errors_sample": [],
            "alf_path": str(alf_path.relative_to(ROOT)),
            "manual_activation_url": MANUAL_ACTIVATION_URL,
            "manual_activation_instructions": instructions,
            "log_path": "generated/logs/unity_editor_compile.log",
        }

    if args.local_editor:
        cmd = local_gate(resolved_project, original_dir, ulf_path)
        cmd.extend([str(UNITY_EDITOR_PATH), "-batchmode", "-nographics", "-quit",
                    "-projectPath", "/work/unity_project",
                    "-logFile", "/src/generated/logs/unity_editor_compile.log"])
    else:
        cmd = build_base_docker_run(args.docker_context, args.image, resolved_project, original_dir)
    if not args.local_editor and ulf_path is not None:
        cmd.extend(
            [
                "-v",
                f"{ulf_path}:/root/.local/share/unity3d/Unity/Unity_lic.ulf:ro",
                "-v",
                f"{ulf_path}:/tmp/unity_lic/Unity_lic.ulf:ro",
                args.image,
                "bash",
                "-c",
                (
                    "mkdir -p /tmp/unity_home/.local/share/unity3d/Unity /tmp/unity_home/.config && "
                    "ln -sf /tmp/unity_lic/Unity_lic.ulf /tmp/unity_home/.local/share/unity3d/Unity/Unity_lic.ulf && "
                    f"{UNITY_EDITOR_PATH} -batchmode -nographics -quit "
                    "-projectPath /work/unity_project "
                    "-logFile /src/generated/logs/unity_editor_compile.log"
                ),
            ]
        )
    elif not args.local_editor:
        run_env = dict(os.environ)
        run_env["UNITY_USERNAME"] = username
        run_env["UNITY_PASSWORD"] = password
        if serial:
            run_env["UNITY_SERIAL"] = serial
        cmd.extend(["-e", "UNITY_USERNAME", "-e", "UNITY_PASSWORD"])
        if serial:
            cmd.extend(["-e", "UNITY_SERIAL"])
        cmd.extend(
            [
                args.image,
                "bash",
                "-c",
                (
                    "mkdir -p /tmp/unity_home/.local/share/unity3d/Unity /tmp/unity_home/.config && "
                    f'{UNITY_EDITOR_PATH} -batchmode -nographics -quit '
                    '-username "$UNITY_USERNAME" -password "$UNITY_PASSWORD" '
                    '${UNITY_SERIAL:+-serial "$UNITY_SERIAL"} '
                    '-projectPath /work/unity_project '
                    '-logFile /src/generated/logs/unity_editor_compile.log'
                ),
            ]
        )

    from build_unity_linux import handle_unity_lockfile, resolve_library_cache_dir
    configured = os.environ.get("IAMFISH_UNITY_LIBRARY_CACHE")
    cache = resolve_library_cache_dir(resolved_project, Path(configured) if configured else None)
    handle_unity_lockfile(resolved_project, args.docker_context, args.image, cache)
    if args.configure_urp:
        if args.local_editor:
            cmd.extend(["-executeMethod", "IamFishUrpSetup.ConfigureUrp"])
        else:
            cmd[-1] += " -executeMethod IamFishUrpSetup.ConfigureUrp"
    print(f"[gate-b] Running Unity 2020.3.9f1 Editor batchmode ({license_source})...")
    t0 = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=run_env if ulf_path is None else None,
        timeout=args.timeout,
        check=False,
    )
    elapsed = round(time.monotonic() - t0, 2)
    log_audit = parse_unity_editor_log(EDITOR_LOG_PATH)

    if log_audit["license_errors_detected"]:
        status = "BLOCKED_LICENSE_ERROR"
    elif (
        proc.returncode == 0
        and log_audit["log_present"]
        and not log_audit["shader_errors"]
        and log_audit["cs_errors_count"] == 0
        and not log_audit["scripts_have_compiler_errors"]
    ):
        status = "PASSED"
    else:
        status = "FAILED"

    print(
        f"[gate-b] status={status} exit={proc.returncode} "
        f"cs_errors={log_audit['cs_errors_count']} ({elapsed}s)"
    )
    return {
        "executed": True,
        "license_source": license_source,
        "duration_sec": elapsed,
        "unity_editor_status": status,
        "unity_editor_exit_code": proc.returncode,
        "shader_errors": log_audit["shader_errors"],
        "unity_editor_cs_errors": log_audit["cs_errors_count"],
        "unity_editor_scripts_compiler_errors": log_audit["scripts_have_compiler_errors"],
        "license_errors_detected": log_audit["license_errors_detected"],
        "cs_errors_sample": log_audit["cs_errors_sample"],
        "alf_path": str(ALF_FILE_PATH.relative_to(ROOT)) if ALF_FILE_PATH.is_file() else None,
        "manual_activation_url": MANUAL_ACTIVATION_URL,
        "manual_activation_instructions": instructions if status != "PASSED" else [],
        "log_path": "generated/logs/unity_editor_compile.log",
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for host and container Gate A modes."""
    parser = argparse.ArgumentParser(
        description="Verify Unity 2020.3.9f1 C# compilation via Roslyn pre-gate and Unity Editor batchmode."
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=None,
        help="Unity project path (default: IAMFISH_UNITY_PROJECT_DIR or generated/unity_project).",
    )
    parser.add_argument(
        "--original-dir",
        type=Path,
        default=None,
        help="Read-only original game root (default: IAMFISH_ORIGINAL_DIR or original/I Am Fish).",
    )
    parser.add_argument(
        "--docker-context",
        default=None,
        help="Docker context name (default: IAMFISH_DOCKER_CONTEXT or docker-dev).",
    )
    parser.add_argument(
        "--image",
        default=None,
        help="Unity Docker image tag (default: IAMFISH_UNITY_IMAGE or iamfish-unity:2020.3.9f1).",
    )
    parser.add_argument("--configure-urp", action="store_true", help="Run the URP Editor setup during Gate B.")
    gate_group = parser.add_mutually_exclusive_group()
    gate_group.add_argument(
        "--gate-a-only",
        action="store_true",
        help="Run only Gate A (offline unity_csc.sh Roslyn C# 8.0 pre-gate).",
    )
    gate_group.add_argument(
        "--gate-b-only",
        action="store_true",
        help="Run only Gate B (official Unity 2020.3.9f1 Editor batchmode gate).",
    )
    parser.add_argument(
        "--license-file",
        type=Path,
        default=None,
        help="Path to Unity .ulf license file (overrides UNITY_LICENSE_FILE).",
    )
    parser.add_argument(
        "--refresh-alf",
        action="store_true",
        help="Regenerate generated/logs/Unity_v2020.3.9f1.alf even if already present.",
    )
    parser.add_argument(
        "--allow-blocked-license",
        action="store_true",
        help="Exit 0 when Gate A passes and Gate B is BLOCKED_NO_LICENSE (report still marks BLOCKED).",
    )
    parser.add_argument(
        "--define",
        action="append",
        default=[],
        help="Extra preprocessor define for Gate A (repeatable).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=1800,
        help="Per-Docker invocation timeout in seconds (default: 1800).",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Output JSON report path (default: generated/unity-compile-report.json).",
    )
    parser.add_argument(
        "--container-gate-a",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--local-editor", action="store_true", help="Use Unity Hub in bubblewrap")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Orchestrate Gate A and Gate B verification and write `unity-compile-report.json`."""
    args = parse_args(argv)
    if args.container_gate_a:
        return run_container_gate_a(args)

    dotenv_values = load_dotenv(ROOT / ".env")
    project_arg = args.project_dir or Path(
        get_config_value("IAMFISH_UNITY_PROJECT_DIR", dotenv_values) or DEFAULT_PROJECT_DIR
    )
    original_arg = args.original_dir or Path(
        get_config_value("IAMFISH_ORIGINAL_DIR", dotenv_values) or DEFAULT_ORIGINAL_DIR
    )
    args.docker_context = args.docker_context or (
        get_config_value("IAMFISH_DOCKER_CONTEXT", dotenv_values) or "docker-dev"
    )
    args.image = args.image or (
        get_config_value("IAMFISH_UNITY_IMAGE", dotenv_values) or "iamfish-unity:2020.3.9f1"
    )

    try:
        resolved_project = validate_project_dir(project_arg)
    except Exception as exc:
        print(f"[verify_unity_compile] ERROR: {exc}", file=sys.stderr)
        return 1

    from build_unity_linux import resolve_library_cache_dir
    configured = get_config_value("IAMFISH_UNITY_LIBRARY_CACHE", dotenv_values)
    cache = resolve_library_cache_dir(resolved_project, Path(configured) if configured else None)
    if args.local_editor:
        args.image = "local-unity:2020.3.9f1"
        args.docker_context = "local-editor"
        if not args.gate_a_only and not args.license_file:
            args.license_file = get_config_value("UNITY_LICENSE_FILE", dotenv_values) or (
                Path.home() / ".local/share/unity3d/Unity/Unity_lic.ulf")
    storage.preflight(resolved_project, cache, args.docker_context, args.image, args.local_editor)
    run_a = not args.gate_b_only
    run_b = not args.gate_a_only

    gate_a_data: dict[str, Any] = {
        "executed": False,
        "status": "NOT_RUN",
        "exit_code": None,
        "roslyn_errors": None,
        "roslyn_warnings": None,
        "log_path": "generated/logs/unity_roslyn_check.log",
        "assemblies": [],
    }
    gate_b_data: dict[str, Any] = {
        "executed": False,
        "license_source": "none",
        "unity_editor_status": "NOT_RUN",
        "unity_editor_exit_code": None,
        "unity_editor_cs_errors": None,
        "unity_editor_scripts_compiler_errors": None,
        "log_path": "generated/logs/unity_editor_compile.log",
    }

    try:
        # The offline compiler needs the URP assembly produced on the first Editor import.
        runtime = cache / "ScriptAssemblies/Unity.RenderPipelines.Universal.Runtime.dll"
        cold_import = run_a and run_b and not runtime.is_file()
        if run_a and not cold_import:
            gate_a_data = run_gate_a(args, resolved_project, original_arg)
        if run_b:
            gate_b_data = run_gate_b(args, resolved_project, original_arg, dotenv_values)
        if cold_import:
            gate_a_data = run_gate_a(args, resolved_project, original_arg)
    except Exception as exc:
        print(f"[verify_unity_compile] ERROR: {exc}", file=sys.stderr)
        return 1

    gate_a_ok = (not run_a) or (gate_a_data.get("status") == "PASSED")
    gate_b_status = gate_b_data.get("unity_editor_status")

    if not run_b:
        overall_status = "GATE_A_PASSED" if gate_a_ok else "FAILED"
        r2_status = "NOT_RUN"
        exit_code = 0 if gate_a_ok else 1
    elif gate_b_status == "PASSED":
        overall_status = "PASSED" if gate_a_ok else "FAILED"
        r2_status = "PASSED"
        exit_code = 0 if gate_a_ok else 1
    elif gate_b_status in ("BLOCKED_NO_LICENSE", "BLOCKED_LICENSE_ERROR"):
        overall_status = gate_b_status if gate_a_ok else "FAILED"
        r2_status = "BLOCKED"
        if gate_a_ok and args.allow_blocked_license and gate_b_status == "BLOCKED_NO_LICENSE":
            exit_code = 0
        else:
            exit_code = 2 if gate_a_ok else 1
    else:
        overall_status = "FAILED"
        r2_status = "FAILED"
        exit_code = 1

    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project_dir": str(project_arg),
        "resolved_project_dir": str(resolved_project),
        "docker_context": args.docker_context,
        "image": args.image,
        "overall_status": overall_status,
        "r2_status": r2_status,
        "gate_a_roslyn": gate_a_data,
        "gate_b_unity_editor": gate_b_data,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[verify_unity_compile] Wrote report: {args.report} (overall={overall_status}, r2={r2_status})")
    return exit_code


if __name__ == "__main__":
    import iamfish_storage
    raise SystemExit(iamfish_storage.cli(main))
