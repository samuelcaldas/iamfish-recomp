"""Per-file scanning for the Android runtime audit.

A line counts as active on a platform only when its assembly is compiled for
that platform (asmdef filter) and its `#if` regions are active under that
platform's defines. Editor folders are never part of a player build.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from android_runtime.asmdef import Asmdef, owning_assembly
from android_runtime.defines import ANDROID_DEFINES, LINUX_PLAYER_DEFINES, ConditionError, active_lines
from android_runtime.rules import (
    CODE_RULES, COMPUTE_GUARD, DLL_IMPORT, FILE_GUARD, FILE_OPERATION, HEADLESS_GUARD,
    PERSISTENT_ROOT, STREAMING_ASSETS, Rule,
)

ANDROID_PLATFORM = "Android"
LINUX_PLATFORM = "LinuxStandalone64"
MAX_TEXT = 160


@dataclass
class FileScan:
    """Everything the audit learns from one C# file."""

    path: str
    assembly: str
    parse_error: str | None = None
    findings: list[dict[str, Any]] = field(default_factory=list)
    dll_imports: list[dict[str, Any]] = field(default_factory=list)
    flips: list[dict[str, Any]] = field(default_factory=list)
    gpu_guard: str | None = None


def _text(line: str) -> str:
    return line.strip()[:MAX_TEXT]


def _platform_flags(lines: list[str], asmdef: Asmdef | None, assembly_is_editor: bool) -> tuple[list[bool], list[bool]]:
    """Return (android_active, linux_active) per line, including the asmdef filter."""
    if assembly_is_editor:
        blank = [False] * len(lines)
        return blank, blank
    android_asm = asmdef is None or asmdef.compiled_on(ANDROID_PLATFORM)
    linux_asm = asmdef is None or asmdef.compiled_on(LINUX_PLATFORM)
    android = active_lines(lines, ANDROID_DEFINES)
    linux = active_lines(lines, LINUX_PLAYER_DEFINES)
    return [a and android_asm for a in android], [l and linux_asm for l in linux]



def _suppressed(rule: Rule, lines: list[str], index: int) -> bool:
    """Drop write findings whose window already names a persistent storage root."""
    if rule.rule_id != "io.write_outside_persistent":
        return False
    window = lines[max(0, index - 6):index + 1]
    return any(PERSISTENT_ROOT.search(text) for text in window)


def _guard_follows(lines: list[str], index: int) -> bool:
    """True when an Exists check follows this access before the next StreamingAssets access."""
    span = [lines[index]]
    for text in lines[index + 1:index + 4]:
        if STREAMING_ASSETS.search(text):
            break
        span.append(text)
    return any(FILE_GUARD.search(text) for text in span)


def _streaming_read(lines: list[str], index: int) -> dict[str, Any] | None:
    """Describe a StreamingAssets file access on this line, or None."""
    if not STREAMING_ASSETS.search(lines[index]):
        return None
    ahead = lines[index:index + 3]
    if not any(FILE_OPERATION.search(text) for text in ahead):
        return None
    guarded = _guard_follows(lines, index)
    return {"guarded": guarded}


def _rule_findings(path: str, lines: list[str], android: list[bool], linux: list[bool],
                   scan: FileScan) -> None:
    for index, text in enumerate(lines):
        for rule in CODE_RULES:
            if not rule.pattern.search(text) or _suppressed(rule, lines, index):
                continue
            if android[index]:
                scan.findings.append(_finding(rule, path, index, text, rule.severity, rule.action))
        _streaming_finding(path, lines, index, android, scan)
        _dll_finding(text, index, android, linux, scan)
        if android[index] != linux[index] and text.strip():
            scan.flips.append({"line": index + 1, "direction": "android_only" if android[index] else "linux_only",
                               "text": _text(text)})


def _finding(rule: Rule, path: str, index: int, text: str, severity: str, action: str) -> dict[str, Any]:
    return {"rule": rule.rule_id, "category": rule.category, "severity": severity, "action": action,
            "file": path, "line": index + 1, "android_active": True, "note": rule.note, "text": _text(text)}


def _streaming_finding(path: str, lines: list[str], index: int, android: list[bool], scan: FileScan) -> None:
    if not android[index]:
        return
    access = _streaming_read(lines, index)
    if access is None:
        return
    severity = "medium" if access["guarded"] else "high"
    note = ("StreamingAssets is a jar:file:// URI on Android; the File.Exists guard turns this into a silent fallback."
            if access["guarded"] else
            "StreamingAssets is a jar:file:// URI on Android; System.IO cannot read it and this throws.")
    scan.findings.append({"rule": "io.streaming_assets_file_read", "category": "io", "severity": severity,
                          "action": "replace", "file": path, "line": index + 1, "android_active": True,
                          "note": note, "text": _text(lines[index])})


def _dll_finding(text: str, index: int, android: list[bool], linux: list[bool], scan: FileScan) -> None:
    match = DLL_IMPORT.search(text)
    if match is None:
        return
    scan.dll_imports.append({"library": match.group(1), "line": index + 1,
                             "android_active": android[index], "linux_active": linux[index]})


def _gpu_guard(text: str) -> str:
    if COMPUTE_GUARD.search(text):
        return "supportsComputeShaders"
    if HEADLESS_GUARD.search(text):
        return "headless_only"
    return "none"


def scan_cs_file(path: Path, rel: str, asmdefs: list[Asmdef], assets_dir: Path) -> FileScan:
    """Scan one `.cs` file; a malformed `#if` is recorded, not raised."""
    assembly, asmdef = owning_assembly(path, asmdefs, assets_dir)
    scan = FileScan(path=rel, assembly=assembly)
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    is_editor = assembly == "Assembly-CSharp-Editor"
    try:
        android, linux = _platform_flags(lines, asmdef, is_editor)
    except ConditionError as error:
        scan.parse_error = str(error)
        return scan
    _rule_findings(rel, lines, android, linux, scan)
    if any(f["rule"] == "gpu.compute" for f in scan.findings):
        scan.gpu_guard = _gpu_guard(text)
    return scan
