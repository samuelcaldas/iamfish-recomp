#!/usr/bin/env python3
"""Extract compilation and portability blocker inventory from decompiled I Am Fish code.

Purpose:
    Reads `generated/decompilation-report.json`, scans all Tier 1 and Tier 2
    decompiled C# sources (`generated/decompiled_cs/`, falling back to
    `generated/decompiled_cs_partial/` for any assembly marked `failed` or
    `partial_quarantined`), inspects `original/I Am Fish/IAmFish_Data/`
    metadata and native plugins, runs a comment/string-stripped C# > 8.0 syntax
    scan plus a live `ilspycmd -lv CSharp8_0` differential check, and writes a
    structured blocker database across all 9 SPEC §6 categories.

Inputs / CLI Arguments:
    --managed-dir PATH     Path to Unity Managed DLL directory.
    --out-dir PATH         Root output directory under gitignored `generated/`.
    --data-dir PATH        Path to `IAmFish_Data/` directory.
    --skip-differential    Skip live `ilspycmd -lv CSharp8_0` differential check.
    -h, --help             Show CLI help and exit.

Environment Variables:
    IAMFISH_MANAGED_DIR     Default for `--managed-dir`
                            (fallback: `original/I Am Fish/IAmFish_Data/Managed`).
    IAMFISH_GENERATED_DIR   Default for `--out-dir`
                            (fallback: `generated`).
    IAMFISH_DATA_DIR        Default for `--data-dir`
                            (fallback: `original/I Am Fish/IAmFish_Data`).

Outputs:
    - `<out_dir>/blocker-inventory.json`  Structured 9-category blocker inventory.

Example Invocation:
    python3 scripts/inventory_blockers.py
    python3 scripts/inventory_blockers.py --out-dir generated
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANAGED_DIR = ROOT / "original" / "I Am Fish" / "IAmFish_Data" / "Managed"
DEFAULT_OUT_DIR = ROOT / "generated"
DEFAULT_DATA_DIR = ROOT / "original" / "I Am Fish" / "IAmFish_Data"

MAX_SAMPLES_DEFAULT = 40
MAX_FILES_PER_LIST = 60

DECOMPILER_ERROR_MARKERS: tuple[str, ...] = (
    "ICSharpCode.Decompiler",
    "Error decompiling",
    "// IL_",
    "// Method not decompiled",
)

DLL_IMPORT_RE = re.compile(
    r'\[DllImport\s*\(\s*"([^"]+)"([^]]*)\)\]\s*'
    r'(?:\[[^]]+\]\s*)*'
    r'(?:(?:public|private|internal|protected|static|extern|unsafe|new)\s+)+'
    r'[^\s(]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(',
    re.MULTILINE,
)

DLL_IMPORT_SIMPLE_RE = re.compile(r'\[DllImport\s*\(\s*"([^"]+)"([^]]*)\)\]')
ENTRYPOINT_RE = re.compile(r'EntryPoint\s*=\s*"([^"]+)"')
NAMESPACE_FILE_SCOPED_RE = re.compile(r'^\s*namespace\s+([A-Za-z_][A-Za-z0-9_.]*)\s*;', re.MULTILINE)
NAMESPACE_BLOCK_RE = re.compile(r'^\s*namespace\s+([A-Za-z_][A-Za-z0-9_.]*)\s*\{', re.MULTILINE)
TYPE_DECL_RE = re.compile(
    r'^\s*(?:(?:public|private|internal|protected|static|sealed|abstract|partial|readonly|ref)\s+)*'
    r'(?:class|struct|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_`]*)',
    re.MULTILINE,
)

CSHARP_GT8_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "file_scoped_namespace",
        "C# 10.0",
        re.compile(r'^\s*namespace\s+[A-Za-z_][A-Za-z0-9_.]*\s*;', re.MULTILINE),
    ),
    (
        "primary_constructor_type",
        "C# 12.0",
        re.compile(
            r'^\s*(?:(?:public|private|internal|protected|file|sealed|abstract|partial|readonly|ref)\s+)*'
            r'(?:class|struct)\s+[A-Za-z_][A-Za-z0-9_]*(?:<[^>{};]+>)?\s*\([^)]+\)\s*(?::|\{|where\b|$)',
            re.MULTILINE,
        ),
    ),
    (
        "init_accessor",
        "C# 9.0",
        re.compile(r'\binit\s*;'),
    ),
    (
        "record_declaration",
        "C# 9.0/10.0",
        re.compile(
            r'^\s*(?:(?:public|private|internal|protected|file|sealed|abstract|partial|readonly)\s+)*'
            r'record\s+(?:class\s+|struct\s+)?[A-Za-z_][A-Za-z0-9_]*',
            re.MULTILINE,
        ),
    ),
    (
        "is_not_pattern",
        "C# 9.0",
        re.compile(r'\bis\s+not\b'),
    ),
    (
        "combinator_or_relational_pattern",
        "C# 9.0",
        re.compile(r'\bis\s+(?:<=|>=|<|>)\s*[-\w.]|\bis\b[^;\n]*\b(?:and|or)\b'),
    ),
    (
        "target_typed_new",
        "C# 9.0",
        re.compile(r'(?:^|[=\s(,;?\[])new\s*\('),
    ),
    (
        "static_lambda",
        "C# 9.0",
        re.compile(r'\bstatic\s+(?:\([^)]*\)\s*=>|[A-Za-z_][A-Za-z0-9_]*\s*=>|delegate\b)'),
    ),
    (
        "unsigned_right_shift",
        "C# 11.0",
        re.compile(r'[A-Za-z0-9_)\]]\s+>>>\s+[A-Za-z0-9_(-]'),
    ),
)

GENERIC_WHERE_CLAUSE_RE = re.compile(r'\bwhere\s+[A-Za-z_][A-Za-z0-9_]*\s*:\s*[^;{]+')

CLOSURE_STATE_MACHINE_RE = re.compile(r'<>c__DisplayClass|<>c\b|<[^>]+>d__\d+')
UNSAFE_FIXED_RE = re.compile(r'\bunsafe\b|\bfixed\s*\(')
URL_RE = re.compile(r'https?://[^\s"\'<>]+')


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options with environment variable fallbacks."""
    env_managed = os.environ.get("IAMFISH_MANAGED_DIR") or str(DEFAULT_MANAGED_DIR)
    env_out = os.environ.get("IAMFISH_GENERATED_DIR") or str(DEFAULT_OUT_DIR)
    env_data = os.environ.get("IAMFISH_DATA_DIR") or str(DEFAULT_DATA_DIR)

    parser = argparse.ArgumentParser(
        description=(
            "Inventory compilation and portability blockers from decompiled "
            "I Am Fish C# sources and game metadata."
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
        "--data-dir",
        type=Path,
        default=Path(env_data),
        help=f"Unity IAmFish_Data directory (default: {env_data})",
    )
    parser.add_argument(
        "--skip-differential",
        action="store_true",
        help="Skip live `ilspycmd -lv CSharp8_0` differential syntax check.",
    )
    return parser.parse_args(argv)


def format_path(path: Path) -> str:
    """Return repo-relative POSIX path when inside repository root."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return resolved.as_posix()


def find_ilspycmd() -> str | None:
    """Locate ilspycmd binary on PATH or standard dotnet tools folder."""
    found = shutil.which("ilspycmd")
    if found:
        return found
    fallback = Path.home() / ".dotnet" / "tools" / "ilspycmd"
    if fallback.is_file():
        return str(fallback)
    return None


def strip_cs_comments_and_literals(source: str) -> str:
    """Replace C# comments and string/char literal bodies with spaces, preserving newlines."""
    out: list[str] = []
    n = len(source)
    i = 0
    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if ch == "/" and nxt == "/":
            i += 2
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue

        if ch == "/" and nxt == "*":
            out.extend((" ", " "))
            i += 2
            while i < n:
                if source[i] == "*" and i + 1 < n and source[i + 1] == "/":
                    out.extend((" ", " "))
                    i += 2
                    break
                out.append("\n" if source[i] == "\n" else " ")
                i += 1
            continue

        if ch in ("@", "$") and (nxt == '"' or (ch == "$" and nxt == "@" and i + 2 < n and source[i + 2] == '"') or (ch == "@" and nxt == "$" and i + 2 < n and source[i + 2] == '"')):
            is_verbatim = ch == "@" or nxt == "@"
            if is_verbatim:
                prefix_len = 3 if (nxt in ("@", "$")) else 2
                out.append('"' if prefix_len == 2 else " ")
                out.extend(" " for _ in range(prefix_len - 1))
                i += prefix_len
                while i < n:
                    if source[i] == '"':
                        if i + 1 < n and source[i + 1] == '"':
                            out.extend((" ", " "))
                            i += 2
                            continue
                        out.append('"')
                        i += 1
                        break
                    out.append("\n" if source[i] == "\n" else " ")
                    i += 1
                continue

        if ch == '"':
            out.append('"')
            i += 1
            while i < n:
                cur = source[i]
                if cur == "\\":
                    out.extend((" ", " ") if i + 1 < n else (" ",))
                    i += 2
                    continue
                if cur == '"':
                    out.append('"')
                    i += 1
                    break
                out.append("\n" if cur == "\n" else " ")
                i += 1
            continue

        if ch == "'":
            out.append("'")
            i += 1
            while i < n:
                cur = source[i]
                if cur == "\\":
                    out.extend((" ", " ") if i + 1 < n else (" ",))
                    i += 2
                    continue
                if cur == "'":
                    out.append("'")
                    i += 1
                    break
                out.append("\n" if cur == "\n" else " ")
                i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def load_report(out_dir: Path) -> dict[str, Any]:
    """Load and validate generated/decompilation-report.json."""
    report_path = out_dir / "decompilation-report.json"
    if not report_path.is_file():
        raise FileNotFoundError(f"Missing decompilation report: {report_path}")
    return json.loads(report_path.read_text(encoding="utf-8"))


def resolve_assembly_source_dir(entry: dict[str, Any], out_dir: Path) -> Path:
    """Resolve source directory for one assembly, falling back to partial quarantine."""
    stem = Path(entry["assembly"]).stem
    status = entry.get("status", "ok")
    output_dir_raw = entry.get("output_dir")
    if output_dir_raw:
        candidate = (ROOT / output_dir_raw) if not Path(output_dir_raw).is_absolute() else Path(output_dir_raw)
        if candidate.is_dir():
            return candidate
    if status in ("failed", "partial_quarantined"):
        partial = out_dir / "decompiled_cs_partial" / stem
        if partial.is_dir():
            return partial
    return out_dir / "decompiled_cs" / stem


def collect_assembly_sources(
    report: dict[str, Any], out_dir: Path
) -> list[dict[str, Any]]:
    """Load metadata and stripped/raw C# file lists for every Tier 1 & Tier 2 assembly."""
    loaded: list[dict[str, Any]] = []
    for entry in report.get("assemblies", []):
        src_dir = resolve_assembly_source_dir(entry, out_dir)
        cs_files = sorted(src_dir.rglob("*.cs")) if src_dir.is_dir() else []
        csproj_files = sorted(src_dir.glob("*.csproj")) if src_dir.is_dir() else []
        csproj_refs: list[str] = []
        for proj in csproj_files:
            text = proj.read_text(encoding="utf-8", errors="replace")
            csproj_refs.extend(re.findall(r'<Reference\s+Include="([^"]+)"', text))

        file_records: list[dict[str, Any]] = []
        for cs_path in cs_files:
            raw = cs_path.read_text(encoding="utf-8", errors="replace")
            stripped = strip_cs_comments_and_literals(raw)
            file_records.append(
                {
                    "path": format_path(cs_path),
                    "rel": cs_path.relative_to(src_dir).as_posix(),
                    "raw": raw,
                    "stripped": stripped,
                }
            )
        loaded.append(
            {
                "assembly": entry["assembly"],
                "stem": Path(entry["assembly"]).stem,
                "tier": entry["tier"],
                "status": entry.get("status", "ok"),
                "source_dir": format_path(src_dir),
                "csproj_refs": sorted(set(csproj_refs)),
                "files": file_records,
            }
        )
    return loaded


def line_number_at(text: str, offset: int) -> int:
    """Return 1-based line number for character offset."""
    return text.count("\n", 0, offset) + 1


def extract_namespace(stripped: str) -> str:
    """Extract primary namespace declared in stripped C# file, or '<global>'."""
    match = NAMESPACE_FILE_SCOPED_RE.search(stripped) or NAMESPACE_BLOCK_RE.search(stripped)
    return match.group(1) if match else "<global>"


def extract_primary_type(stripped: str) -> str | None:
    """Extract first declared type name in stripped C# file."""
    match = TYPE_DECL_RE.search(stripped)
    return match.group(1) if match else None


def find_pattern_hits(
    assemblies: list[dict[str, Any]],
    pattern: re.Pattern[str],
    *,
    tiers: tuple[int, ...] = (1, 2),
    assembly_filter: set[str] | None = None,
    use_stripped: bool = True,
    strip_where_clauses: bool = False,
    max_samples: int = MAX_SAMPLES_DEFAULT,
) -> dict[str, Any]:
    """Search files matching tiers/filter and return counts, per-assembly breakdown, and samples."""
    by_assembly: Counter[str] = Counter()
    files_by_assembly: dict[str, set[str]] = defaultdict(set)
    namespaces: set[str] = set()
    samples: list[dict[str, Any]] = []
    total_matches = 0

    for asm in assemblies:
        if asm["tier"] not in tiers:
            continue
        if assembly_filter is not None and asm["assembly"] not in assembly_filter:
            continue
        for fobj in asm["files"]:
            haystack = fobj["stripped"] if use_stripped else fobj["raw"]
            if strip_where_clauses:
                haystack = GENERIC_WHERE_CLAUSE_RE.sub(
                    lambda m: "".join("\n" if c == "\n" else " " for c in m.group(0)),
                    haystack,
                )
            matches = list(pattern.finditer(haystack))
            if not matches:
                continue
            total_matches += len(matches)
            by_assembly[asm["assembly"]] += len(matches)
            files_by_assembly[asm["assembly"]].add(fobj["path"])
            namespaces.add(extract_namespace(fobj["stripped"]))
            if len(samples) < max_samples:
                first = matches[0]
                ln = line_number_at(haystack, first.start())
                line_text = fobj["raw"].splitlines()[ln - 1].strip()[:180]
                samples.append(
                    {
                        "assembly": asm["assembly"],
                        "file": fobj["path"],
                        "line": ln,
                        "namespace": extract_namespace(fobj["stripped"]),
                        "type": extract_primary_type(fobj["stripped"]),
                        "match": first.group(0).strip()[:120],
                        "snippet": line_text,
                    }
                )

    return {
        "total_matches": total_matches,
        "file_count": sum(len(v) for v in files_by_assembly.values()),
        "counts_by_assembly": dict(sorted(by_assembly.items())),
        "namespaces": sorted(namespaces),
        "sample_files": sorted(
            p for paths in files_by_assembly.values() for p in paths
        )[:MAX_FILES_PER_LIST],
        "samples": samples,
    }


def scan_all_pinvokes(assemblies: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract all [DllImport] declarations across all Tier 1 and Tier 2 files."""
    by_target: dict[str, dict[str, Any]] = {}
    by_assembly: dict[str, Counter[str]] = defaultdict(Counter)

    for asm in assemblies:
        for fobj in asm["files"]:
            raw = fobj["raw"]
            for match in DLL_IMPORT_SIMPLE_RE.finditer(raw):
                lib = match.group(1)
                attrs = match.group(2)
                ep_match = ENTRYPOINT_RE.search(attrs)
                ep_name = ep_match.group(1) if ep_match else None
                ln = line_number_at(raw, match.start())

                by_assembly[asm["assembly"]][lib] += 1
                bucket = by_target.setdefault(
                    lib,
                    {
                        "library": lib,
                        "total_declarations": 0,
                        "assemblies": set(),
                        "files": set(),
                        "sample_entrypoints": [],
                    },
                )
                bucket["total_declarations"] += 1
                bucket["assemblies"].add(asm["assembly"])
                bucket["files"].add(fobj["path"])
                if ep_name and len(bucket["sample_entrypoints"]) < 15 and ep_name not in bucket["sample_entrypoints"]:
                    bucket["sample_entrypoints"].append(ep_name)
                elif not ep_name and len(bucket["sample_entrypoints"]) < 15:
                    sig_match = DLL_IMPORT_RE.match(raw, match.start())
                    if sig_match and sig_match.group(3) not in bucket["sample_entrypoints"]:
                        bucket["sample_entrypoints"].append(sig_match.group(3))
                _ = ln

    normalized_targets: list[dict[str, Any]] = []
    for lib in sorted(by_target):
        item = by_target[lib]
        normalized_targets.append(
            {
                "library": lib,
                "total_declarations": item["total_declarations"],
                "assemblies": sorted(item["assemblies"]),
                "file_count": len(item["files"]),
                "files": sorted(item["files"])[:20],
                "sample_entrypoints": item["sample_entrypoints"],
            }
        )

    return {
        "total_dllimport_declarations": sum(t["total_declarations"] for t in normalized_targets),
        "distinct_native_libraries": len(normalized_targets),
        "by_library": normalized_targets,
        "by_assembly": {
            asm_name: dict(sorted(counts.items()))
            for asm_name, counts in sorted(by_assembly.items())
        },
    }


def run_csharp8_differential_check(
    assemblies: list[dict[str, Any]],
    managed_dir: Path,
    ilspycmd: str | None,
) -> dict[str, Any]:
    """Compare existing `-lv Latest` Tier 1 output against fresh `-lv CSharp8_0` output."""
    if not ilspycmd:
        return {"status": "skipped", "reason": "ilspycmd not found"}

    tier1 = [a for a in assemblies if a["tier"] == 1]
    per_assembly: list[dict[str, Any]] = []
    non_ns_samples: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="iamfish_cs8_diff_") as tmp_root_str:
        tmp_root = Path(tmp_root_str)
        for asm in tier1:
            dll_path = managed_dir / asm["assembly"]
            if not dll_path.is_file():
                per_assembly.append({"assembly": asm["assembly"], "status": "missing_dll"})
                continue

            out_cs8 = tmp_root / asm["stem"]
            out_cs8.mkdir(parents=True, exist_ok=True)
            cmd = [
                ilspycmd,
                "--disable-updatecheck",
                "-lv",
                "CSharp8_0",
                "-p",
                "-o",
                str(out_cs8),
                "-r",
                str(managed_dir),
                str(dll_path),
            ]
            proc = subprocess.run(
                cmd,
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )

            identical = 0
            ns_only = 0
            non_ns_files: list[str] = []
            for fobj in asm["files"]:
                pb = out_cs8 / fobj["rel"]
                if not pb.is_file():
                    non_ns_files.append(fobj["path"])
                    continue
                ta = fobj["raw"]
                tb = pb.read_text(encoding="utf-8", errors="replace")
                if ta == tb:
                    identical += 1
                    continue
                na = re.sub(r"\s+", " ", re.sub(r"namespace\s+[A-Za-z0-9_.]+;", "", ta)).strip()
                nb_body = re.sub(
                    r"namespace\s+[A-Za-z0-9_.]+\s*\{(.*)\}\s*$",
                    r"\1",
                    tb,
                    flags=re.S,
                )
                nb = re.sub(r"\s+", " ", nb_body).strip()
                if na == nb:
                    ns_only += 1
                else:
                    non_ns_files.append(fobj["path"])
                    if len(non_ns_samples) < 25:
                        non_ns_samples.append(
                            {
                                "assembly": asm["assembly"],
                                "file": fobj["path"],
                            }
                        )

            per_assembly.append(
                {
                    "assembly": asm["assembly"],
                    "cs8_exit_code": proc.returncode,
                    "total_cs_files": len(asm["files"]),
                    "identical_files": identical,
                    "namespace_syntax_only_diffs": ns_only,
                    "non_namespace_syntax_diffs": len(non_ns_files),
                    "non_namespace_diff_files": non_ns_files[:30],
                }
            )

    return {
        "status": "ok",
        "ilspycmd_language_version_tested": "CSharp8_0",
        "scope": "all_tier1_assemblies",
        "all_cs8_decompile_exit_zero": all(x.get("cs8_exit_code") == 0 for x in per_assembly),
        "totals": {
            "total_cs_files": sum(x.get("total_cs_files", 0) for x in per_assembly),
            "identical_files": sum(x.get("identical_files", 0) for x in per_assembly),
            "namespace_syntax_only_diffs": sum(x.get("namespace_syntax_only_diffs", 0) for x in per_assembly),
            "non_namespace_syntax_diffs": sum(x.get("non_namespace_syntax_diffs", 0) for x in per_assembly),
        },
        "per_assembly": per_assembly,
        "non_namespace_diff_samples": non_ns_samples,
    }


def inventory_category1_decompilation(
    report: dict[str, Any],
    assemblies: list[dict[str, Any]],
    managed_dir: Path,
    ilspycmd: str | None,
    skip_diff: bool,
) -> dict[str, Any]:
    """Category 1: Decompilation artifacts, unsafe/closures, and C# > 8.0 syntax."""
    syntax_features: dict[str, Any] = {}
    for feat_name, cs_ver, pat in CSHARP_GT8_PATTERNS:
        hits = find_pattern_hits(
            assemblies,
            pat,
            use_stripped=True,
            strip_where_clauses=(feat_name == "target_typed_new"),
            max_samples=20,
        )
        syntax_features[feat_name] = {
            "introduced_in": cs_ver,
            "total_matches": hits["total_matches"],
            "file_count": hits["file_count"],
            "counts_by_assembly": hits["counts_by_assembly"],
            "samples": hits["samples"],
        }

    unsafe_hits = find_pattern_hits(assemblies, UNSAFE_FIXED_RE, use_stripped=True, max_samples=25)
    closure_hits = find_pattern_hits(assemblies, CLOSURE_STATE_MACHINE_RE, use_stripped=True, max_samples=20)

    diff_result = (
        {"status": "skipped", "reason": "--skip-differential passed"}
        if skip_diff
        else run_csharp8_differential_check(assemblies, managed_dir, ilspycmd)
    )

    return {
        "category": "1_decompilation_and_csharp_language_version",
        "unity_target_compiler": "Unity 2020.3.9f1 Roslyn C# 8.0",
        "decompiler": "ilspycmd 11.1.0.9782 (-lv Latest default)",
        "decompilation_report_counts": report.get("counts", {}),
        "inline_decompiler_error_markers": {
            "total_matches": report.get("counts", {}).get("total_decompiler_error_markers", 0),
            "quarantined_assemblies": [
                a["assembly"]
                for a in report.get("assemblies", [])
                if a.get("status") != "ok"
            ],
        },
        "csharp_gt_8_features_stripped_scan": syntax_features,
        "differential_check_lv_CSharp8_0": diff_result,
        "unsafe_and_fixed_blocks": unsafe_hits,
        "compiler_generated_closures_state_machines": closure_hits,
    }


def inventory_category2_steamworks(
    assemblies: list[dict[str, Any]],
    pinvokes: dict[str, Any],
    data_dir: Path,
) -> dict[str, Any]:
    """Category 2: Steamworks SDK, native DLLs, and managed callers."""
    steam_libs = {"steam_api64", "steam_api", "sdkencryptedappticket64"}
    pinvoke_entries = [item for item in pinvokes["by_library"] if item["library"] in steam_libs]

    tier1_refs = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:Steamworks|SteamAPI|SteamManager|SteamPlatform|SteamUserStats|SteamFriends|SteamRemoteStorage|SteamUtils|SteamClient)\b'),
        tiers=(1,),
        use_stripped=True,
        max_samples=35,
    )

    plugins_dir = data_dir / "Plugins" / "x86_64"
    native_files = [
        {"file": format_path(p), "size_bytes": p.stat().st_size}
        for name in ("steam_api64.dll", "steam_api64.cdx", "steam_emu.ini")
        for p in [plugins_dir / name]
        if p.is_file()
    ]

    steam_txt = data_dir / "Plugins" / "Steamworks.NET.txt"
    steam_txt_text = steam_txt.read_text(encoding="utf-8", errors="replace").strip() if steam_txt.is_file() else None

    return {
        "category": "2_steamworks",
        "native_plugins": native_files,
        "steamworks_net_metadata": {
            "file": format_path(steam_txt) if steam_txt.is_file() else None,
            "content": steam_txt_text,
        },
        "pinvoke_targets": pinvoke_entries,
        "tier1_managed_usage": tier1_refs,
    }


def inventory_category3_rewired(
    assemblies: list[dict[str, Any]],
    pinvokes: dict[str, Any],
    data_dir: Path,
) -> dict[str, Any]:
    """Category 3: Rewired native DirectInput/Win32 P/Invokes and Unity.InputSystem."""
    rewired_pinvokes: dict[str, Any] = {}
    for asm_name in ("Rewired_Core.dll", "Rewired_Windows.dll"):
        rewired_pinvokes[asm_name] = pinvokes["by_assembly"].get(asm_name, {})

    rewired_directinput_details = [
        item for item in pinvokes["by_library"]
        if item["library"] in (
            "Rewired_DirectInput", "user32.dll", "User32.dll",
            "kernel32.dll", "Kernel32.dll", "Kernel32",
            "hid.dll", "setupapi.dll", "bthprops.cpl", "msvcrt.dll",
            "xinput1_1.dll", "xinput1_2.dll", "xinput1_3.dll", "xinput1_4.dll", "xinput9_1_0.dll",
            "SDL2", "libSDL2-2.0.so.0", "steam_api", "steam_api64",
        )
    ]

    game_rewired_usage = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:Rewired|ReInput)\b'),
        tiers=(1,),
        use_stripped=True,
        max_samples=35,
    )
    input_system_usage = find_pattern_hits(
        assemblies,
        re.compile(r'\bUnityEngine\.InputSystem\b'),
        tiers=(1,),
        use_stripped=True,
        max_samples=25,
    )

    directinput_dll = data_dir / "Plugins" / "x86_64" / "Rewired_DirectInput.dll"
    return {
        "category": "3_rewired_and_input_system",
        "native_plugins": [
            {"file": format_path(directinput_dll), "size_bytes": directinput_dll.stat().st_size}
        ] if directinput_dll.is_file() else [],
        "pinvoke_counts_by_rewired_assembly": rewired_pinvokes,
        "pinvoke_library_details": rewired_directinput_details,
        "tier1_rewired_usage": game_rewired_usage,
        "tier1_unity_input_system_usage": input_system_usage,
    }


def inventory_category4_wwise(
    assemblies: list[dict[str, Any]],
    pinvokes: dict[str, Any],
    data_dir: Path,
) -> dict[str, Any]:
    """Category 4: Wwise audio engine P/Invokes, DSP plugins, WAAPI, and soundbanks."""
    ak_pinvokes = [item for item in pinvokes["by_library"] if "AkSoundEngine" in item["library"] or item["library"].startswith("Ak")]
    waapi_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\bAkWaapi\w*\b'),
        tiers=(1, 2),
        use_stripped=True,
        max_samples=20,
    )
    game_wwise_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:AkSoundEngine|AkBank|AkInitializer|AkGameObj|AK\.Wwise|Wwise)\b'),
        tiers=(1,),
        assembly_filter={"Assembly-CSharp.dll", "Bossa.dll", "IAF.Plugins.dll", "IAF.Scripts.Utils.dll", "IAF.ThirdParty.dll"},
        use_stripped=True,
        max_samples=35,
    )
    bank_path_hits = find_pattern_hits(
        assemblies,
        re.compile(r'GeneratedSoundBanks|AkBasePathGetter|GetPlatformName|streamingAssetsPath'),
        assembly_filter={"IAF.Wwise.dll"},
        use_stripped=False,
        max_samples=25,
    )

    plugins_dir = data_dir / "Plugins" / "x86_64"
    native_plugins = [
        {"file": format_path(p), "size_bytes": p.stat().st_size}
        for p in sorted(plugins_dir.glob("Ak*.dll"))
    ] if plugins_dir.is_dir() else []

    audio_dir = data_dir / "StreamingAssets" / "Audio"
    ext_counts: Counter[str] = Counter()
    ext_bytes: Counter[str] = Counter()
    if audio_dir.is_dir():
        for f in audio_dir.rglob("*"):
            if f.is_file():
                ext = f.suffix.lower() or "<no_ext>"
                ext_counts[ext] += 1
                ext_bytes[ext] += f.stat().st_size

    return {
        "category": "4_wwise",
        "native_plugins": native_plugins,
        "pinvoke_targets": ak_pinvokes,
        "waapi_references": waapi_hits,
        "bank_path_resolution_in_iaf_wwise": bank_path_hits,
        "game_code_wwise_usage": game_wwise_hits,
        "streaming_assets_audio": {
            "dir": format_path(audio_dir),
            "platform_subdirs": sorted(p.name for p in (audio_dir / "GeneratedSoundBanks").iterdir() if p.is_dir())
            if (audio_dir / "GeneratedSoundBanks").is_dir() else [],
            "file_counts_by_ext": dict(sorted(ext_counts.items())),
            "total_bytes_by_ext": dict(sorted(ext_bytes.items())),
            "total_bytes": sum(ext_bytes.values()),
        },
    }


def inventory_category5_telemetry(
    assemblies: list[dict[str, Any]],
    data_dir: Path,
) -> dict[str, Any]:
    """Category 5: Telemetry & analytics endpoints, threads/NTP, and game callers."""
    telemetry_urls: list[dict[str, Any]] = []
    other_urls: list[dict[str, Any]] = []
    for asm in assemblies:
        if asm["assembly"] not in ("telemetry.dll", "telemetry-analytics.dll", "Assembly-CSharp.dll", "Bossa.dll"):
            continue
        for fobj in asm["files"]:
            for match in URL_RE.finditer(fobj["raw"]):
                entry = {
                    "assembly": asm["assembly"],
                    "file": fobj["path"],
                    "line": line_number_at(fobj["raw"], match.start()),
                    "url": match.group(0),
                }
                is_telemetry = (
                    asm["assembly"] in ("telemetry.dll", "telemetry-analytics.dll")
                    or any(k in fobj["path"] for k in ("Feedback", "Telemetry", "AutoPerf", "SRDebug", "WebServer"))
                )
                if is_telemetry:
                    telemetry_urls.append(entry)
                else:
                    other_urls.append(entry)

    hw_os_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:SystemInfo|Environment|UdpClient|HttpClient|WebClient)\b'),
        assembly_filter={"telemetry.dll", "telemetry-analytics.dll"},
        use_stripped=True,
        max_samples=30,
    )
    caller_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:TelemetryService|Telemetry\.|TELEMETRY_ENABLED)\b'),
        assembly_filter={"Assembly-CSharp.dll", "Bossa.dll"},
        use_stripped=False,
        max_samples=30,
    )

    cfg_path = data_dir / "StreamingAssets" / "telemetry" / "config.json"
    cfg_json = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else None

    return {
        "category": "5_telemetry",
        "streaming_assets_config": {
            "file": format_path(cfg_path) if cfg_path.is_file() else None,
            "parsed": cfg_json,
        },
        "telemetry_and_reporting_urls": telemetry_urls,
        "other_urls_in_scanned_assemblies": other_urls,
        "hardware_os_network_apis": hw_os_hits,
        "game_callers": caller_hits,
    }


def inventory_category6_alembic_fbx(
    assemblies: list[dict[str, Any]],
    pinvokes: dict[str, Any],
    data_dir: Path,
) -> dict[str, Any]:
    """Category 6: Alembic (abci.dll) and Autodesk FBX runtime usage."""
    abci_pinvokes = [item for item in pinvokes["by_library"] if item["library"] == "abci"]
    alembic_game_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:AlembicStreamPlayer|Alembic|Autodesk\.Fbx|Formats\.Fbx)\b'),
        tiers=(1,),
        use_stripped=True,
        max_samples=30,
    )
    fbx_types = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:Fbx|AlembicStreamPlayer|AbcAPI)\b'),
        assembly_filter={"Autodesk.Fbx.dll", "Unity.Formats.Fbx.Runtime.dll", "Unity.Formats.Alembic.Runtime.dll"},
        use_stripped=True,
        max_samples=25,
    )
    abci_dll = data_dir / "Plugins" / "x86_64" / "abci.dll"
    return {
        "category": "6_alembic_and_fbx",
        "native_plugins": [
            {"file": format_path(abci_dll), "size_bytes": abci_dll.stat().st_size}
        ] if abci_dll.is_file() else [],
        "pinvoke_targets": abci_pinvokes,
        "tier1_references": alembic_game_hits,
        "middleware_types": fbx_types,
    }


def inventory_category7_burst_jobs(
    assemblies: list[dict[str, Any]],
    data_dir: Path,
) -> dict[str, Any]:
    """Category 7: Unity Burst compilation, Burst.Unsafe, and Unity.Jobs usage."""
    burst_attr_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\[BurstCompile\b|\bBurstRuntime\b|\bBurstCompiler\b'),
        tiers=(1, 2),
        use_stripped=True,
        max_samples=35,
    )
    jobs_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:IJobParallelForTransform|IJobParallelFor|IJobFor|IJob|JobHandle|Unity\.Jobs)\b'),
        tiers=(1, 2),
        use_stripped=True,
        max_samples=35,
    )
    burst_unsafe_hits = find_pattern_hits(
        assemblies,
        re.compile(r'\bUnity\.Burst\.Unsafe\b'),
        tiers=(1, 2),
        use_stripped=True,
        max_samples=15,
    )

    burst_dll = data_dir / "Plugins" / "x86_64" / "lib_burst_generated.dll"
    burst_txt = data_dir / "Plugins" / "x86_64" / "lib_burst_generated.txt"
    burst_meta: dict[str, Any] = {}
    if burst_txt.is_file():
        lines = burst_txt.read_text(encoding="utf-8", errors="replace").splitlines()
        defines = [ln.split("=", 1)[1] for ln in lines if ln.startswith("--compilation-defines=")]
        funcs = [ln for ln in lines if ln.startswith("Function: ")]
        burst_meta = {
            "file": format_path(burst_txt),
            "header_flags": [ln for ln in lines[:10] if not ln.startswith("--compilation-defines=")],
            "compilation_defines_count": len(defines),
            "aot_function_count": len(funcs),
            "sample_functions": [f.removeprefix("Function: ")[:140] for f in funcs[:15]],
        }

    return {
        "category": "7_unity_burst_and_jobs",
        "native_plugins": [
            {"file": format_path(burst_dll), "size_bytes": burst_dll.stat().st_size}
        ] if burst_dll.is_file() else [],
        "lib_burst_generated_txt": burst_meta,
        "burst_compile_and_runtime_usage": burst_attr_hits,
        "unity_jobs_usage": jobs_hits,
        "burst_unsafe_usage": burst_unsafe_hits,
    }


def inventory_category8_hdrp_shaders_middleware(
    assemblies: list[dict[str, Any]],
) -> dict[str, Any]:
    """Category 8: HDRP, Postprocessing, VFX Graph, SDFr, and terrain/vegetation middleware."""
    tier1_hdrp = find_pattern_hits(
        assemblies,
        re.compile(
            r'\b(?:UnityEngine\.Rendering\.HighDefinition|HDRenderPipelineAsset|'
            r'HDAdditionalCameraData|HDAdditionalLightData|CustomPass|FrameSettingsField|'
            r'ScreenSpaceReflection|HDShadowSettings|VolumeProfile|Volume)\b'
        ),
        tiers=(1,),
        use_stripped=True,
        max_samples=35,
    )
    tier1_vfx_post = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:UnityEngine\.VFX|VisualEffect|VFXEventAttribute|PostProcessVolume|PostProcessLayer|UnityEngine\.Rendering\.PostProcessing)\b'),
        tiers=(1,),
        use_stripped=True,
        max_samples=30,
    )
    tier1_compute_gpu = find_pattern_hits(
        assemblies,
        re.compile(r'\b(?:ComputeShader|ComputeBuffer|DispatchCompute|Shader\.Find|CommandBuffer)\b'),
        tiers=(1,),
        use_stripped=True,
        max_samples=30,
    )
    tier1_middleware_refs = {
        "SDFr": find_pattern_hits(assemblies, re.compile(r'\b(?:SDFr|SDFVolume|SDFBaker|SDFGenerator)\b'), tiers=(1,), use_stripped=True, max_samples=20),
        "VegetationStudioPro_TouchReact": find_pattern_hits(assemblies, re.compile(r'\bAwesomeTechnologies\b'), tiers=(1,), use_stripped=True, max_samples=20),
        "TerrainToMesh": find_pattern_hits(assemblies, re.compile(r'\bVacuumShaders\b'), tiers=(1,), use_stripped=True, max_samples=15),
        "ZFTrack": find_pattern_hits(assemblies, re.compile(r'\bZFTrack\b'), tiers=(1,), use_stripped=True, max_samples=15),
        "ClipperLib": find_pattern_hits(assemblies, re.compile(r'\bClipperLib\b'), tiers=(1,), use_stripped=True, max_samples=15),
    }

    tier2_middleware_sizes = [
        {
            "assembly": asm["assembly"],
            "cs_file_count": len(asm["files"]),
            "csproj_refs": asm["csproj_refs"],
        }
        for asm in assemblies
        if asm["assembly"] in (
            "Unity.RenderPipelines.HighDefinition.Runtime.dll",
            "Unity.RenderPipelines.HighDefinition.Config.Runtime.dll",
            "Unity.RenderPipelines.Core.Runtime.dll",
            "Unity.Postprocessing.Runtime.dll",
            "Unity.VisualEffectGraph.Runtime.dll",
            "AwesomeTechnologies.VegetationStudioPro.Runtime.dll",
            "AwesomeTechnologies.TouchReactSystemPro.Runtime.dll",
            "VacuumShaders.TerrainToMesh.dll",
            "ZFTrack.dll",
            "clipper_library.dll",
        )
    ]

    return {
        "category": "8_hdrp_shaders_vfx_and_middleware",
        "tier1_hdrp_references": tier1_hdrp,
        "tier1_vfx_and_postprocessing": tier1_vfx_post,
        "tier1_compute_shader_and_commandbuffer": tier1_compute_gpu,
        "tier1_terrain_vegetation_geometry_sdfr": tier1_middleware_refs,
        "tier2_middleware_assemblies": tier2_middleware_sizes,
    }


def scan_unguarded_unity_editor(assemblies: list[dict[str, Any]]) -> dict[str, Any]:
    """Find `UnityEditor` namespace/API and reflection references, tracking `#if UNITY_EDITOR`."""
    api_pat = re.compile(r'\bUnityEditor(?:\.[A-Za-z_]\w*|\s*;)')
    str_pat = re.compile(r'"[^"\n]*UnityEditor[^"\n]*"')
    unguarded_api: list[dict[str, Any]] = []
    unguarded_reflection: list[dict[str, Any]] = []
    guarded_count = 0
    api_by_asm: Counter[str] = Counter()
    refl_by_asm: Counter[str] = Counter()

    for asm in assemblies:
        for fobj in asm["files"]:
            stripped_lines = fobj["stripped"].splitlines()
            raw_lines = fobj["raw"].splitlines()
            editor_stack: list[bool] = []
            for idx, line in enumerate(stripped_lines, start=1):
                s = line.strip()
                if s.startswith("#if"):
                    editor_stack.append("UNITY_EDITOR" in s)
                    continue
                if s.startswith("#elif"):
                    if editor_stack:
                        editor_stack[-1] = "UNITY_EDITOR" in s
                    continue
                if s.startswith("#else"):
                    if editor_stack:
                        editor_stack[-1] = False
                    continue
                if s.startswith("#endif"):
                    if editor_stack:
                        editor_stack.pop()
                    continue
                in_guard = any(editor_stack)
                raw_line = raw_lines[idx - 1]
                if api_pat.search(line):
                    if in_guard:
                        guarded_count += 1
                    else:
                        api_by_asm[asm["assembly"]] += 1
                        if len(unguarded_api) < MAX_SAMPLES_DEFAULT:
                            unguarded_api.append(
                                {
                                    "assembly": asm["assembly"],
                                    "file": fobj["path"],
                                    "line": idx,
                                    "snippet": raw_line.strip()[:180],
                                }
                            )
                if str_pat.search(raw_line):
                    if in_guard:
                        guarded_count += 1
                    else:
                        refl_by_asm[asm["assembly"]] += 1
                        if len(unguarded_reflection) < MAX_SAMPLES_DEFAULT:
                            unguarded_reflection.append(
                                {
                                    "assembly": asm["assembly"],
                                    "file": fobj["path"],
                                    "line": idx,
                                    "snippet": raw_line.strip()[:180],
                                }
                            )

    return {
        "guarded_count": guarded_count,
        "unguarded_api_or_namespace_count": sum(api_by_asm.values()),
        "unguarded_api_by_assembly": dict(sorted(api_by_asm.items())),
        "unguarded_api_samples": unguarded_api,
        "unguarded_reflection_string_count": sum(refl_by_asm.values()),
        "unguarded_reflection_by_assembly": dict(sorted(refl_by_asm.items())),
        "unguarded_reflection_samples": unguarded_reflection,
    }


def collect_host_metadata(data_dir: Path, managed_dir: Path) -> dict[str, Any]:
    """Read host-readable metadata files under `IAmFish_Data/`."""
    scripting_path = data_dir / "ScriptingAssemblies.json"
    scripting_summary: dict[str, Any] = {}
    if scripting_path.is_file():
        payload = json.loads(scripting_path.read_text(encoding="utf-8"))
        names = payload.get("names", [])
        types = payload.get("types", [])
        type_counts = Counter(types)
        scripting_summary = {
            "file": format_path(scripting_path),
            "total_entries": len(names),
            "counts_by_type": {str(k): v for k, v in sorted(type_counts.items())},
            "type_2_unity_modules": [n for n, t in zip(names, types) if t == 2],
            "type_16_game_and_middleware": [n for n, t in zip(names, types) if t == 16],
        }

    runtime_init_path = data_dir / "RuntimeInitializeOnLoads.json"
    runtime_init_summary: dict[str, Any] = {}
    if runtime_init_path.is_file():
        roots = json.loads(runtime_init_path.read_text(encoding="utf-8")).get("root", [])
        runtime_init_summary = {
            "file": format_path(runtime_init_path),
            "entry_count": len(roots),
            "entries": roots,
        }

    boot_path = data_dir / "boot.config"
    boot_entries: dict[str, str] = {}
    if boot_path.is_file():
        for line in boot_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                boot_entries[k.strip()] = v.strip()

    version_dir = data_dir / "StreamingAssets" / "VersionInfo"
    version_files: dict[str, str] = {}
    if version_dir.is_dir():
        for p in sorted(version_dir.iterdir()):
            if p.is_file():
                version_files[p.name] = p.read_text(encoding="utf-8", errors="replace").strip()

    desktop_mono_bcl_dlls = sorted(
        p.name
        for p in managed_dir.glob("*.dll")
        if p.name.startswith(("Mono.", "Novell.", "System.Windows.Forms", "System.Drawing", "Accessibility"))
    ) if managed_dir.is_dir() else []

    return {
        "app_info": (data_dir / "app.info").read_text(encoding="utf-8", errors="replace").strip()
        if (data_dir / "app.info").is_file() else None,
        "scripting_assemblies": scripting_summary,
        "runtime_initialize_on_loads": runtime_init_summary,
        "boot_config": {
            "file": format_path(boot_path) if boot_path.is_file() else None,
            "settings": boot_entries,
        },
        "version_info": {
            "dir": format_path(version_dir) if version_dir.is_dir() else None,
            "files": version_files,
        },
        "managed_dir_total_dlls": len(list(managed_dir.glob("*.dll"))) if managed_dir.is_dir() else 0,
        "desktop_mono_bcl_dlls_present_in_managed": desktop_mono_bcl_dlls,
    }


def inventory_category9_os_threading_metadata(
    report: dict[str, Any],
    assemblies: list[dict[str, Any]],
    pinvokes: dict[str, Any],
    data_dir: Path,
    managed_dir: Path,
) -> dict[str, Any]:
    """Category 9: Remaining P/Invokes, OS/Mono BCL, UnityEditor, paths, threading, metadata."""
    bcl_os_apis = {
        "Microsoft.Win32": find_pattern_hits(assemblies, re.compile(r'\bMicrosoft\.Win32\b'), use_stripped=True, max_samples=20),
        "System.Windows.Forms": find_pattern_hits(assemblies, re.compile(r'\bSystem\.Windows\.Forms\b'), use_stripped=True, max_samples=15),
        "System.Drawing": find_pattern_hits(assemblies, re.compile(r'\bSystem\.Drawing\b'), use_stripped=True, max_samples=15),
        "System.Diagnostics.Process": find_pattern_hits(assemblies, re.compile(r'\bSystem\.Diagnostics\.Process\b|\bnew\s+Process\b'), use_stripped=True, max_samples=20),
        "Mono_or_Novell_in_code": find_pattern_hits(assemblies, re.compile(r'\b(?:Mono\.Data\.Sqlite|Mono\.Posix|Mono\.WebBrowser|Novell\.Directory\.Ldap)\b'), use_stripped=True, max_samples=15),
    }
    csproj_mono_novell_refs = {
        asm["assembly"]: [
            r for r in asm["csproj_refs"]
            if r.startswith(("Mono.", "Novell.", "System.Windows.Forms", "System.Drawing"))
        ]
        for asm in assemblies
        if any(r.startswith(("Mono.", "Novell.", "System.Windows.Forms", "System.Drawing")) for r in asm["csproj_refs"])
    }

    path_hazards = {
        "Application_dataPath": find_pattern_hits(assemblies, re.compile(r'\bApplication\.dataPath\b'), tiers=(1, 2), use_stripped=True, max_samples=20),
        "Application_streamingAssetsPath": find_pattern_hits(assemblies, re.compile(r'\bApplication\.streamingAssetsPath\b'), tiers=(1, 2), use_stripped=True, max_samples=20),
        "windows_path_separators_and_drive_paths": find_pattern_hits(
            assemblies,
            re.compile(
                r'"[A-Za-z]:\\\\|@"[A-Za-z]:\\|'
                r'Path\.DirectorySeparatorChar|Path\.AltDirectorySeparatorChar|'
                r'"[A-Za-z0-9_.-]+\\\\[A-Za-z0-9_.-]+'
            ),
            tiers=(1, 2),
            use_stripped=False,
            max_samples=25,
        ),
    }

    threading_hazards = {
        "Thread_Sleep_0": find_pattern_hits(assemblies, re.compile(r'\bThread\.Sleep\s*\(\s*0\s*\)'), tiers=(1, 2), use_stripped=True, max_samples=20),
        "Thread_Sleep_any": find_pattern_hits(assemblies, re.compile(r'\bThread\.Sleep\s*\('), tiers=(1, 2), use_stripped=True, max_samples=20),
        "SpinWait_or_SpinUntil": find_pattern_hits(assemblies, re.compile(r'\b(?:SpinWait|SpinUntil)\b'), tiers=(1, 2), use_stripped=True, max_samples=20),
        "ThreadPriority": find_pattern_hits(assemblies, re.compile(r'\bThreadPriority\b'), tiers=(1, 2), use_stripped=True, max_samples=20),
        "new_Thread": find_pattern_hits(assemblies, re.compile(r'\bnew\s+Thread\s*\('), tiers=(1, 2), use_stripped=True, max_samples=20),
    }

    return {
        "category": "9_other_unity_windows_os_threading_and_metadata",
        "all_tier1_tier2_pinvokes": pinvokes,
        "tier3_pinvoke_scan_from_report": report.get("tier3_pinvoke_scan", {}),
        "os_and_mono_bcl_references": bcl_os_apis,
        "csproj_mono_novell_references": csproj_mono_novell_refs,
        "unity_editor_references": scan_unguarded_unity_editor(assemblies),
        "path_and_streaming_assets_hazards": path_hazards,
        "threading_and_switch_scheduling_hazards": threading_hazards,
        "host_readable_metadata": collect_host_metadata(data_dir, managed_dir),
    }


def main(argv: list[str] | None = None) -> int:
    """Entry point for generating `generated/blocker-inventory.json`."""
    args = parse_args(argv)
    managed_dir = args.managed_dir.resolve()
    out_dir = args.out_dir.resolve()
    data_dir = args.data_dir.resolve()

    try:
        report = load_report(out_dir)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"[inventory_blockers] ERROR: {exc}", file=sys.stderr)
        return 1

    if not data_dir.is_dir():
        print(f"[inventory_blockers] ERROR: Data directory not found: {data_dir}", file=sys.stderr)
        return 1

    assemblies = collect_assembly_sources(report, out_dir)
    pinvokes = scan_all_pinvokes(assemblies)
    ilspycmd = find_ilspycmd()

    inventory = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_report": format_path(out_dir / "decompilation-report.json"),
        "managed_dir": format_path(managed_dir),
        "data_dir": format_path(data_dir),
        "assemblies_scanned": len(assemblies),
        "total_cs_files_scanned": sum(len(a["files"]) for a in assemblies),
        "categories": {
            "1_decompilation_and_csharp_language_version": inventory_category1_decompilation(
                report, assemblies, managed_dir, ilspycmd, args.skip_differential
            ),
            "2_steamworks": inventory_category2_steamworks(assemblies, pinvokes, data_dir),
            "3_rewired": inventory_category3_rewired(assemblies, pinvokes, data_dir),
            "4_wwise": inventory_category4_wwise(assemblies, pinvokes, data_dir),
            "5_telemetry": inventory_category5_telemetry(assemblies, data_dir),
            "6_alembic_and_fbx": inventory_category6_alembic_fbx(assemblies, pinvokes, data_dir),
            "7_unity_burst_and_jobs": inventory_category7_burst_jobs(assemblies, data_dir),
            "8_hdrp_shaders_vfx_and_middleware": inventory_category8_hdrp_shaders_middleware(assemblies),
            "9_other_unity_windows_os_threading_and_metadata": inventory_category9_os_threading_metadata(
                report, assemblies, pinvokes, data_dir, managed_dir
            ),
        },
    }

    out_path = out_dir / "blocker-inventory.json"
    out_path.write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    print("[inventory_blockers] Completed.")
    print(f"  Inventory: {format_path(out_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
