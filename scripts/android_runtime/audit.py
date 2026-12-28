"""Assemble the Android runtime audit report from per-file scans.

`run_audit` is read-only: it walks `<project>/Assets`, reads `.cs`, `.asmdef`,
`.shader`/`.compute` and plugin `.meta` files, and returns a JSON-ready dict.
"""
from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from android_runtime.asmdef import Asmdef, load_asmdefs
from android_runtime.defines import ANDROID_DEFINES, LINUX_PLAYER_DEFINES
from android_runtime.project_state import native_binaries, original_plugin_names, scripting_defines
from android_runtime.rules import SHADER_RULES, SEVERITY_ORDER, library_action
from android_runtime.scan import ANDROID_PLATFORM, LINUX_PLATFORM, FileScan, scan_cs_file

SCRIPT_SUFFIXES = (".cs",)
SHADER_SUFFIXES = (".shader", ".compute", ".cginc", ".hlsl")
JSON_TARGET = re.compile(r"DeserializeObject<(\w+)>")
REFLECTION_RULES = {"reflection.string_type", "reflection.json_target", "il2cpp.dynamic_code",
                    "il2cpp.dynamic_keyword", "il2cpp.binary_serializer"}


def _relative(path: Path, project: Path) -> str:
    return str(path.relative_to(project))


def _collect_scans(project: Path, asmdefs: list[Asmdef]) -> list[FileScan]:
    assets = project / "Assets"
    scans: list[FileScan] = []
    for root, _dirs, files in _walk(assets):
        for name in files:
            if name.endswith(SCRIPT_SUFFIXES):
                scans.append(scan_cs_file(root / name, _relative(root / name, project), asmdefs, assets))
    return scans


def _walk(top: Path):
    """Yield (directory, subdirectories, files) in sorted order, without following links."""
    for root, dirs, files in os.walk(top):
        dirs.sort()
        yield Path(root), dirs, sorted(files)


def _shader_findings(project: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for root, _dirs, files in _walk(project / "Assets"):
        for name in files:
            if not name.endswith(SHADER_SUFFIXES):
                continue
            path = root / name
            text = path.read_text(encoding="utf-8", errors="replace")
            for rule in SHADER_RULES:
                match = rule.pattern.search(text)
                if match is None:
                    continue
                line = text.count("\n", 0, match.start()) + 1
                findings.append({"rule": rule.rule_id, "category": rule.category, "severity": rule.severity,
                                 "action": rule.action, "file": _relative(path, project), "line": line,
                                 "android_active": True, "note": rule.note, "text": match.group(0)[:160]})
    return findings


def _library_table(scans: list[FileScan]) -> list[dict[str, Any]]:
    stats: dict[str, Counter] = defaultdict(Counter)
    files: dict[str, Counter] = defaultdict(Counter)
    for scan in scans:
        for call in scan.dll_imports:
            library = call["library"]
            stats[library]["total"] += 1
            stats[library]["android_active"] += int(call["android_active"])
            stats[library]["linux_active"] += int(call["linux_active"])
            if call["android_active"]:
                files[library][scan.path] += 1
    table = []
    for library in sorted(stats, key=lambda name: -stats[name]["android_active"]):
        fix = library_action(library)
        table.append({"library": library, **stats[library], "action": fix["action"], "note": fix["note"],
                      "android_files": dict(files[library].most_common(10))})
    return table


def _flips(scans: list[FileScan]) -> dict[str, Any]:
    per_file = []
    totals: Counter = Counter()
    for scan in scans:
        if not scan.flips:
            continue
        counts = Counter(flip["direction"] for flip in scan.flips)
        totals.update(counts)
        per_file.append({"file": scan.path, "android_only": counts["android_only"],
                         "linux_only": counts["linux_only"]})
    per_file.sort(key=lambda row: -(row["android_only"] + row["linux_only"]))
    return {"totals": dict(totals), "per_file": per_file[:200]}


def _gpu(scans: list[FileScan]) -> list[dict[str, Any]]:
    rows = []
    for scan in scans:
        hits = [f for f in scan.findings if f["rule"] == "gpu.compute"]
        if hits:
            rows.append({"file": scan.path, "compute_sites": len(hits), "guard": scan.gpu_guard})
    rows.sort(key=lambda row: -row["compute_sites"])
    return rows


def _json_targets(scans: list[FileScan], project: Path) -> list[dict[str, Any]]:
    """Newtonsoft target types with their use counts and declaring files (one read per file)."""
    uses: Counter = Counter()
    for scan in scans:
        for finding in scan.findings:
            if finding["rule"] == "reflection.json_target":
                uses.update(JSON_TARGET.findall(finding["text"]))
    declared: dict[str, list[str]] = {name: [] for name in uses}
    patterns = {name: re.compile(rf"\b(class|struct)\s+{re.escape(name)}\b") for name in uses}
    for scan in scans:
        text = (project / scan.path).read_text(encoding="utf-8", errors="replace")
        for name, pattern in patterns.items():
            if pattern.search(text):
                declared[name].append(scan.path)
    return [{"type": name, "uses": uses[name], "declared_in": declared[name]} for name in sorted(uses)]


def _reflection_assemblies(scans: list[FileScan]) -> dict[str, int]:
    counts: Counter = Counter()
    for scan in scans:
        for finding in scan.findings:
            if finding["rule"] in REFLECTION_RULES:
                counts[scan.assembly] += 1
    return dict(counts.most_common())


def _blockers(libraries: list[dict[str, Any]], findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Native libraries whose calls are compiled for Android and need a fix, then high-risk rules."""
    blockers: list[dict[str, Any]] = []
    for library in libraries:
        if library["android_active"] and library["action"] != "none_needed":
            blockers.append({"kind": "native_library", "id": library["library"], "severity": "blocker",
                             "count": library["android_active"], "action": library["action"], "note": library["note"]})
    by_rule: Counter = Counter()
    severities: dict[str, str] = {}
    for finding in findings:
        by_rule[finding["rule"]] += 1
        severities[finding["rule"]] = finding["severity"]
    for rule, count in by_rule.most_common():
        if severities[rule] in ("blocker", "high"):
            blockers.append({"kind": "rule", "id": rule, "severity": severities[rule], "count": count})
    blockers.sort(key=lambda row: SEVERITY_ORDER.index(row["severity"]))
    return blockers


def run_audit(project: Path, original_plugins: Path | None = None) -> dict[str, Any]:
    """Audit `project` for Android runtime readiness and return the report dict."""
    assets = project / "Assets"
    asmdefs = load_asmdefs(assets)
    scans = _collect_scans(project, asmdefs)
    findings = [f for scan in scans for f in scan.findings] + _shader_findings(project)
    libraries = _library_table(scans)
    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project": str(project),
        "defines": {"android": sorted(ANDROID_DEFINES), "linux_player": sorted(LINUX_PLAYER_DEFINES)},
        "scripting_defines": scripting_defines(project / "ProjectSettings" / "ProjectSettings.asset"),
        "assemblies": [{"name": a.name, "path": _relative(a.directory, project),
                        "android": a.compiled_on(ANDROID_PLATFORM), "linux": a.compiled_on(LINUX_PLATFORM)}
                       for a in asmdefs],
        "cs_files_scanned": len(scans),
        "parse_errors": [{"file": s.path, "error": s.parse_error} for s in scans if s.parse_error],
        "blockers": _blockers(libraries, findings),
        "native_libraries": libraries,
        "findings_by_severity": dict(Counter(f["severity"] for f in findings)),
        "findings": sorted(findings, key=lambda f: (SEVERITY_ORDER.index(f["severity"]), f["file"], f["line"])),
        "platform_flips": _flips(scans),
        "gpu_compute_files": _gpu(scans),
        "reflection_by_assembly": _reflection_assemblies(scans),
        "json_deserialized_types": _json_targets(scans, project),
        "native_binaries_in_assets": native_binaries(assets),
        "original_plugins": original_plugin_names(original_plugins),
    }
