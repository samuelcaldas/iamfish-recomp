#!/usr/bin/env python3
"""Decompile all Tier 1 & Tier 2 I Am Fish managed assemblies and scan Tier 3 P/Invokes.

Purpose:
    Orchestrates per-assembly managed decompilation across all 7 Tier 1 core
    assemblies and 20 Tier 2 middleware/rendering assemblies, quarantines any
    strict-mode Tier 2 failures into a separate partial directory using
    `ilspycmd --ignore-decompilation-errors`, scans generated `.cs` files for
    decompiler error markers, and runs an ECMA-335 `ImplMap` + `ModuleRef`
    P/Invoke metadata scan across all 24 Tier 3 `type: 16` assemblies from
    `ScriptingAssemblies.json`.

Inputs / CLI Arguments:
    --managed-dir PATH   Path to Unity Managed DLL directory.
    --out-dir PATH       Root output directory under gitignored `generated/`.
    --strict             Exit non-zero if any Tier 1 or Tier 2 strict run fails.
    -h, --help           Show CLI help and exit.

Environment Variables:
    IAMFISH_MANAGED_DIR     Default for `--managed-dir`
                            (fallback: `original/I Am Fish/IAmFish_Data/Managed`).
    IAMFISH_GENERATED_DIR   Default for `--out-dir`
                            (fallback: `generated`).

Outputs:
    - `<out_dir>/decompiled_cs/<AssemblyStem>/`          Clean strict outputs.
    - `<out_dir>/decompiled_cs_partial/<AssemblyStem>/`  Quarantined fallback outputs (only on strict failure).
    - `<out_dir>/logs/<AssemblyStem>.log`                Full stdout + stderr per assembly.
    - `<out_dir>/decompilation-report.json`              Structured Tier 1/2/3 report.

Example Invocation:
    python3 scripts/decompile_all_managed.py
    python3 scripts/decompile_all_managed.py --strict
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANAGED_DIR = ROOT / "original" / "I Am Fish" / "IAmFish_Data" / "Managed"
DEFAULT_OUT_DIR = ROOT / "generated"
TOOLS_DECOMPILE_SCRIPT = ROOT / "tools" / "decompile_managed.py"

TIER1_ASSEMBLIES: tuple[str, ...] = (
    "Assembly-CSharp.dll",
    "Bossa.dll",
    "IAF.Plugins.dll",
    "IAF.Wwise.dll",
    "IAF.Scripts.Utils.dll",
    "IAF.Scripts.Utils.SDFr.dll",
    "IAF.ThirdParty.dll",
)

TIER2_ASSEMBLIES: tuple[str, ...] = (
    "Rewired_Core.dll",
    "Rewired_Windows.dll",
    "Unity.InputSystem.dll",
    "telemetry.dll",
    "telemetry-analytics.dll",
    "Unity.Formats.Alembic.Runtime.dll",
    "Unity.Formats.Fbx.Runtime.dll",
    "Autodesk.Fbx.dll",
    "AwesomeTechnologies.VegetationStudioPro.Runtime.dll",
    "AwesomeTechnologies.TouchReactSystemPro.Runtime.dll",
    "VacuumShaders.TerrainToMesh.dll",
    "ZFTrack.dll",
    "clipper_library.dll",
    "Unity.Burst.dll",
    "Unity.Burst.Unsafe.dll",
    "Unity.RenderPipelines.HighDefinition.Runtime.dll",
    "Unity.RenderPipelines.HighDefinition.Config.Runtime.dll",
    "Unity.RenderPipelines.Core.Runtime.dll",
    "Unity.Postprocessing.Runtime.dll",
    "Unity.VisualEffectGraph.Runtime.dll",
)

TIER3_DEFAULT_ASSEMBLIES: tuple[str, ...] = (
    "Cinemachine.dll",
    "FbxBuildTestAssets.dll",
    "Newtonsoft.Json.dll",
    "Unity.Collections.dll",
    "Unity.Collections.LowLevel.ILSupport.dll",
    "Unity.Jobs.dll",
    "Unity.Mathematics.dll",
    "Unity.MemoryProfiler.dll",
    "Unity.Polybrush.dll",
    "Unity.ProBuilder.dll",
    "Unity.ProBuilder.Csg.dll",
    "Unity.ProBuilder.KdTree.dll",
    "Unity.ProBuilder.Poly2Tri.dll",
    "Unity.ProBuilder.Stl.dll",
    "Unity.RenderPipelines.Core.ShaderLibrary.dll",
    "Unity.RenderPipelines.ShaderGraph.ShaderGraphLibrary.dll",
    "Unity.Subsystem.Registration.dll",
    "Unity.TerrainTools.dll",
    "Unity.TextMeshPro.dll",
    "Unity.Timeline.dll",
    "Unity.XR.Management.dll",
    "UnityEngine.SpatialTracking.dll",
    "UnityEngine.UI.dll",
    "UnityEngine.XR.LegacyInputHelpers.dll",
)

DECOMPILER_ERROR_MARKERS: tuple[str, ...] = (
    "ICSharpCode.Decompiler",
    "Error decompiling",
    "// IL_",
    "// Method not decompiled",
)

MAX_MARKER_SAMPLES_PER_ASSEMBLY = 50


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line options with environment variable fallbacks."""
    env_managed = os.environ.get("IAMFISH_MANAGED_DIR") or str(DEFAULT_MANAGED_DIR)
    env_out = os.environ.get("IAMFISH_GENERATED_DIR") or str(DEFAULT_OUT_DIR)

    parser = argparse.ArgumentParser(
        description=(
            "Decompile Tier 1 & Tier 2 managed assemblies and scan Tier 3 "
            "assemblies for native P/Invoke metadata."
        )
    )
    parser.add_argument(
        "--managed-dir",
        type=Path,
        default=Path(env_managed),
        help=f"Managed assemblies directory (default: {env_managed})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(env_out),
        help=f"Generated output root directory (default: {env_out})",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any Tier 1 or Tier 2 assembly fails strict decompilation.",
    )
    return parser.parse_args(argv)


def find_ilspycmd() -> str | None:
    """Locate ilspycmd on PATH or in the standard dotnet tools directory."""
    found = shutil.which("ilspycmd")
    if found:
        return found
    fallback = Path.home() / ".dotnet" / "tools" / "ilspycmd"
    if fallback.is_file():
        return str(fallback)
    return None


def format_path(path: Path) -> str:
    """Return path relative to repository root when possible, else absolute string."""
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def validate_inputs(
    managed_dir: Path,
    ilspycmd: str | None,
    use_tools_wrapper: bool,
) -> list[str]:
    """Validate prerequisites and required Tier 1/2 DLL paths before executing."""
    errors: list[str] = []
    if not ilspycmd:
        errors.append("ilspycmd not found (checked PATH and ~/.dotnet/tools/ilspycmd).")
    if use_tools_wrapper and not TOOLS_DECOMPILE_SCRIPT.is_file():
        errors.append(f"Wrapper script not found: {TOOLS_DECOMPILE_SCRIPT}")
    if not managed_dir.is_dir():
        errors.append(f"Managed directory not found: {managed_dir}")
        return errors
    for dll_name in (*TIER1_ASSEMBLIES, *TIER2_ASSEMBLIES):
        dll_path = managed_dir / dll_name
        if not dll_path.is_file():
            errors.append(f"Missing required assembly: {dll_path}")
    return errors


def resolve_tier3_assemblies(managed_dir: Path) -> tuple[list[str], str]:
    """Resolve Tier 3 type:16 assemblies from ScriptingAssemblies.json or fallback."""
    scripting_json = managed_dir.parent / "ScriptingAssemblies.json"
    if not scripting_json.is_file():
        return list(TIER3_DEFAULT_ASSEMBLIES), "fallback_list"

    try:
        payload = json.loads(scripting_json.read_text(encoding="utf-8"))
        names = payload.get("names", [])
        types = payload.get("types", [])
        if len(names) != len(types):
            raise ValueError("Mismatched 'names' and 'types' array lengths")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Failed to parse {scripting_json}: {exc}") from exc

    excluded = set(TIER1_ASSEMBLIES) | set(TIER2_ASSEMBLIES)
    tier3 = [
        name
        for name, asm_type in zip(names, types)
        if asm_type == 16 and name not in excluded
    ]
    return tier3, format_path(scripting_json)


def prepare_assembly_dirs(out_dir: Path, stem: str) -> tuple[Path, Path]:
    """Delete stale clean/partial directories for one assembly and return their paths."""
    clean_dir = out_dir / "decompiled_cs" / stem
    partial_dir = out_dir / "decompiled_cs_partial" / stem
    if clean_dir.exists():
        shutil.rmtree(clean_dir)
    if partial_dir.exists():
        shutil.rmtree(partial_dir)
    return clean_dir, partial_dir


def build_strict_command(
    use_tools_wrapper: bool,
    ilspycmd: str,
    managed_dir: Path,
    clean_dir: Path,
    dll_path: Path,
) -> list[str]:
    """Build strict decompilation command using tools/decompile_managed.py when default."""
    if use_tools_wrapper:
        return [sys.executable, str(TOOLS_DECOMPILE_SCRIPT), dll_path.name]
    return [ilspycmd, "-p", "-o", str(clean_dir), "-r", str(managed_dir), str(dll_path)]


def run_subprocess(cmd: list[str]) -> tuple[int, str, str, float]:
    """Execute a command capturing stdout, stderr, and elapsed duration."""
    start = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    elapsed = round(time.monotonic() - start, 3)
    return proc.returncode, proc.stdout, proc.stderr, elapsed


def quarantine_and_fallback(
    ilspycmd: str,
    managed_dir: Path,
    clean_dir: Path,
    partial_dir: Path,
    dll_path: Path,
) -> tuple[list[str], int, str, str, float]:
    """Move partial clean output into quarantine and run fallback decompilation."""
    partial_dir.parent.mkdir(parents=True, exist_ok=True)
    if clean_dir.exists():
        shutil.move(str(clean_dir), str(partial_dir))
    partial_dir.mkdir(parents=True, exist_ok=True)

    fallback_cmd = [
        ilspycmd,
        "--ignore-decompilation-errors",
        "-p",
        "-o",
        str(partial_dir),
        "-r",
        str(managed_dir),
        str(dll_path),
    ]
    rc, stdout, stderr, duration = run_subprocess(fallback_cmd)
    if clean_dir.exists():
        shutil.rmtree(clean_dir)
    return fallback_cmd, rc, stdout, stderr, duration


def write_assembly_log(
    log_path: Path,
    strict_cmd: list[str],
    strict_rc: int,
    strict_stdout: str,
    strict_stderr: str,
    fallback_info: tuple[list[str], int, str, str, float] | None,
) -> None:
    """Write full captured stdout and stderr for an assembly to its log file."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    sections = [
        f"=== STRICT COMMAND ===\n$ {shlex.join(strict_cmd)}\nexit_code={strict_rc}\n",
        f"=== STRICT STDOUT ===\n{strict_stdout.rstrip()}\n",
        f"=== STRICT STDERR ===\n{strict_stderr.rstrip()}\n",
    ]
    if fallback_info is not None:
        fb_cmd, fb_rc, fb_out, fb_err, _ = fallback_info
        sections.extend(
            [
                f"\n=== FALLBACK QUARANTINE COMMAND ===\n$ {shlex.join(fb_cmd)}\nexit_code={fb_rc}\n",
                f"=== FALLBACK STDOUT ===\n{fb_out.rstrip()}\n",
                f"=== FALLBACK STDERR ===\n{fb_err.rstrip()}\n",
            ]
        )
    log_path.write_text("\n".join(sections) + "\n", encoding="utf-8")


def scan_decompiler_markers(target_dir: Path) -> dict[str, Any]:
    """Scan generated .cs files for ilspycmd inline decompilation error markers."""
    by_marker = {marker: 0 for marker in DECOMPILER_ERROR_MARKERS}
    samples: list[dict[str, Any]] = []
    cs_files = sorted(target_dir.rglob("*.cs")) if target_dir.is_dir() else []

    for cs_path in cs_files:
        try:
            text = cs_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line_no, line in enumerate(text.splitlines(), start=1):
            for marker in DECOMPILER_ERROR_MARKERS:
                if marker not in line:
                    continue
                by_marker[marker] += 1
                if len(samples) < MAX_MARKER_SAMPLES_PER_ASSEMBLY:
                    samples.append(
                        {
                            "marker": marker,
                            "file": format_path(cs_path),
                            "line": line_no,
                            "text": line.strip()[:200],
                        }
                    )

    return {
        "total_matches": sum(by_marker.values()),
        "by_marker": by_marker,
        "samples": samples,
    }


def collect_output_stats(target_dir: Path) -> tuple[bool, int, int]:
    """Return (csproj_present, cs_file_count, total_cs_bytes) for an output dir."""
    if not target_dir.is_dir():
        return False, 0, 0
    csproj_present = any(target_dir.glob("*.csproj"))
    cs_files = list(target_dir.rglob("*.cs"))
    total_bytes = sum(path.stat().st_size for path in cs_files if path.is_file())
    return csproj_present, len(cs_files), total_bytes


def process_assembly(
    dll_name: str,
    tier: int,
    managed_dir: Path,
    out_dir: Path,
    ilspycmd: str,
    use_tools_wrapper: bool,
) -> dict[str, Any]:
    """Decompile one assembly, quarantine on strict failure, and collect metrics."""
    dll_path = managed_dir / dll_name
    stem = dll_path.stem
    size_bytes = dll_path.stat().st_size

    clean_dir, partial_dir = prepare_assembly_dirs(out_dir, stem)
    if not use_tools_wrapper:
        clean_dir.mkdir(parents=True, exist_ok=True)

    strict_cmd = build_strict_command(
        use_tools_wrapper, ilspycmd, managed_dir, clean_dir, dll_path
    )
    print(f"[tier {tier}] {dll_name} -> {format_path(clean_dir)}")
    strict_rc, strict_stdout, strict_stderr, strict_duration = run_subprocess(strict_cmd)

    fallback_info: tuple[list[str], int, str, str, float] | None = None
    active_dir = clean_dir
    status = "ok"
    total_duration = strict_duration

    if strict_rc != 0:
        print(
            f"[tier {tier}] STRICT FAILED ({strict_rc}) for {dll_name}; quarantining to {format_path(partial_dir)}",
            file=sys.stderr,
        )
        fallback_info = quarantine_and_fallback(
            ilspycmd, managed_dir, clean_dir, partial_dir, dll_path
        )
        _, fb_rc, _, _, fb_duration = fallback_info
        total_duration = round(strict_duration + fb_duration, 3)
        active_dir = partial_dir
        status = "partial_quarantined" if fb_rc == 0 else "failed"

    log_path = out_dir / "logs" / f"{stem}.log"
    write_assembly_log(
        log_path, strict_cmd, strict_rc, strict_stdout, strict_stderr, fallback_info
    )

    csproj_present, cs_file_count, total_cs_bytes = collect_output_stats(active_dir)
    markers = scan_decompiler_markers(active_dir)
    stderr_lines = [line for line in strict_stderr.splitlines() if line.strip()]

    return {
        "assembly": dll_name,
        "tier": tier,
        "size_bytes": size_bytes,
        "command": shlex.join(strict_cmd),
        "exit_code": strict_rc,
        "fallback_command": shlex.join(fallback_info[0]) if fallback_info else None,
        "fallback_exit_code": fallback_info[1] if fallback_info else None,
        "duration_sec": total_duration,
        "status": status,
        "output_dir": format_path(active_dir),
        "log_file": format_path(log_path),
        "csproj_present": csproj_present,
        "cs_file_count": cs_file_count,
        "total_cs_bytes": total_cs_bytes,
        "stderr_lines": stderr_lines,
        "decompiler_error_markers": markers,
    }


def dump_metadata_table(ilspycmd: str, dll_path: Path, table_name: str) -> dict[str, Any]:
    """Run ilspycmd --dump-table <table_name> --json and return parsed JSON."""
    cmd = [
        ilspycmd,
        "--disable-updatecheck",
        "--dump-table",
        table_name,
        "--json",
        str(dll_path),
    ]
    rc, stdout, stderr, _ = run_subprocess(cmd)
    if rc != 0:
        raise RuntimeError(
            f"ilspycmd --dump-table {table_name} failed for {dll_path.name} (rc={rc}): {stderr.strip()}"
        )
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Invalid JSON from --dump-table {table_name} for {dll_path.name}: {exc}"
        ) from exc


def scan_single_tier3_assembly(ilspycmd: str, dll_path: Path) -> dict[str, Any]:
    """Inspect ImplMap and ModuleRef metadata tables for one Tier 3 assembly."""
    if not dll_path.is_file():
        return {
            "assembly": dll_path.name,
            "size_bytes": 0,
            "status": "missing",
            "implmap_count": 0,
            "modules": [],
            "imports": [],
            "error": f"Assembly not found: {dll_path}",
        }

    size_bytes = dll_path.stat().st_size
    try:
        impl_table = dump_metadata_table(ilspycmd, dll_path, "ImplMap")
        impl_rows = impl_table.get("rows", [])
        module_by_token: dict[str, str] = {}
        if impl_rows:
            mod_table = dump_metadata_table(ilspycmd, dll_path, "ModuleRef")
            module_by_token = {
                row.get("Token", ""): row.get("Name", "")
                for row in mod_table.get("rows", [])
            }
    except RuntimeError as exc:
        return {
            "assembly": dll_path.name,
            "size_bytes": size_bytes,
            "status": "error",
            "implmap_count": 0,
            "modules": [],
            "imports": [],
            "error": str(exc),
        }

    imports: list[dict[str, Any]] = []
    modules: set[str] = set()
    for row in impl_rows:
        scope_token = row.get("ImportScope", "")
        module_name = module_by_token.get(scope_token, scope_token)
        if module_name:
            modules.add(module_name)
        imports.append(
            {
                "module": module_name,
                "import_name": row.get("ImportName", ""),
                "mapping_flags": row.get("MappingFlags", ""),
                "member_forwarded": row.get("MemberForwarded", ""),
                "token": row.get("Token", ""),
            }
        )

    return {
        "assembly": dll_path.name,
        "size_bytes": size_bytes,
        "status": "ok",
        "implmap_count": len(imports),
        "modules": sorted(modules),
        "imports": imports,
    }


def scan_tier3_pinvokes(
    ilspycmd: str, managed_dir: Path, tier3_assemblies: list[str], source: str
) -> dict[str, Any]:
    """Run ImplMap/ModuleRef scan across all Tier 3 type:16 assemblies."""
    entries: list[dict[str, Any]] = []
    for dll_name in tier3_assemblies:
        print(f"[tier 3 scan] {dll_name}")
        entries.append(scan_single_tier3_assembly(ilspycmd, managed_dir / dll_name))

    with_pinvokes = sum(1 for item in entries if item["implmap_count"] > 0)
    total_rows = sum(item["implmap_count"] for item in entries)
    errors = sum(1 for item in entries if item["status"] != "ok")
    return {
        "source": source,
        "total_assemblies": len(entries),
        "assemblies_with_pinvokes": with_pinvokes,
        "total_implmap_rows": total_rows,
        "scan_errors": errors,
        "assemblies": entries,
    }


def compute_exit_code(
    results: list[dict[str, Any]],
    tier3_scan: dict[str, Any],
    strict_mode: bool,
) -> int:
    """Apply SPEC §5 exit-code policy for default and --strict modes."""
    if tier3_scan["scan_errors"] > 0:
        return 1
    for item in results:
        if strict_mode and item["exit_code"] != 0:
            return 1
        if item["tier"] == 1 and item["status"] != "ok":
            return 1
        if item["tier"] == 2 and item["status"] not in ("ok", "partial_quarantined"):
            return 1
    return 0


def build_summary(
    results: list[dict[str, Any]],
    tier3_scan: dict[str, Any],
    managed_dir: Path,
    out_dir: Path,
    strict_mode: bool,
) -> dict[str, Any]:
    """Assemble the complete decompilation-report.json document."""
    tier1 = [item for item in results if item["tier"] == 1]
    tier2 = [item for item in results if item["tier"] == 2]
    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "managed_dir": format_path(managed_dir),
        "out_dir": format_path(out_dir),
        "strict_mode": strict_mode,
        "counts": {
            "tier1_total": len(tier1),
            "tier1_ok": sum(1 for item in tier1 if item["status"] == "ok"),
            "tier2_total": len(tier2),
            "tier2_ok": sum(1 for item in tier2 if item["status"] == "ok"),
            "tier2_partial_quarantined": sum(
                1 for item in tier2 if item["status"] == "partial_quarantined"
            ),
            "tier2_failed": sum(1 for item in tier2 if item["status"] == "failed"),
            "total_cs_files": sum(item["cs_file_count"] for item in results),
            "total_cs_bytes": sum(item["total_cs_bytes"] for item in results),
            "total_decompiler_error_markers": sum(
                item["decompiler_error_markers"]["total_matches"] for item in results
            ),
        },
        "assemblies": results,
        "tier3_pinvoke_scan": tier3_scan,
    }


def main(argv: list[str] | None = None) -> int:
    """Entry point for full Tier 1/2 managed decompilation and Tier 3 P/Invoke scan."""
    args = parse_args(argv)
    managed_dir = args.managed_dir.resolve()
    out_dir = args.out_dir.resolve()
    use_tools_wrapper = (
        managed_dir == DEFAULT_MANAGED_DIR.resolve()
        and out_dir == DEFAULT_OUT_DIR.resolve()
    )
    ilspycmd = find_ilspycmd()

    errors = validate_inputs(managed_dir, ilspycmd, use_tools_wrapper)
    if errors:
        for err in errors:
            print(f"[decompile_all_managed] ERROR: {err}", file=sys.stderr)
        return 1

    assert ilspycmd is not None  # validated above
    try:
        tier3_assemblies, tier3_source = resolve_tier3_assemblies(managed_dir)
    except RuntimeError as exc:
        print(f"[decompile_all_managed] ERROR: {exc}", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "decompiled_cs").mkdir(parents=True, exist_ok=True)
    (out_dir / "logs").mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    for dll_name in TIER1_ASSEMBLIES:
        results.append(
            process_assembly(dll_name, 1, managed_dir, out_dir, ilspycmd, use_tools_wrapper)
        )
    for dll_name in TIER2_ASSEMBLIES:
        results.append(
            process_assembly(dll_name, 2, managed_dir, out_dir, ilspycmd, use_tools_wrapper)
        )

    tier3_scan = scan_tier3_pinvokes(ilspycmd, managed_dir, tier3_assemblies, tier3_source)
    report = build_summary(results, tier3_scan, managed_dir, out_dir, args.strict)
    report_path = out_dir / "decompilation-report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    exit_code = compute_exit_code(results, tier3_scan, args.strict)
    print("\n[decompile_all_managed] Completed.")
    print(f"  Report:       {format_path(report_path)}")
    print(f"  Decompiled:   {format_path(out_dir / 'decompiled_cs')}")
    if (out_dir / "decompiled_cs_partial").exists():
        print(f"  Quarantined:  {format_path(out_dir / 'decompiled_cs_partial')}")
    print(f"  Logs:         {format_path(out_dir / 'logs')}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
