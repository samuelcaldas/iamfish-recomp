#!/usr/bin/env python3
"""Read the symbol names that the Switch modules export, without compiling them.

Two conventions are recognised in the C sources:
  - implemented: a table initializer {"symbol", (const void *)address}; the cast is required,
                 so served Java names such as {"getFilesDir", "()..."} are not counted
  - stub:        ANDROID_STUB(symbol) or ANDROID_STUB_ERR(symbol) in a *.def list

Comments are stripped first, so names in documentation are not counted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

LITERAL_ENTRY = re.compile(r'\{\s*"([A-Za-z_][A-Za-z0-9_]*)"\s*,\s*\(const void \*\)')
STUB_ENTRY = re.compile(r"^\s*ANDROID_STUB(?:_ERR)?\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)", re.MULTILINE)
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)


@dataclass(frozen=True)
class ExportEntry:
    name: str
    kind: str  # "implemented" or "stub"
    source: str  # path relative to the scanned root


def strip_comments(text: str) -> str:
    """Remove C block and line comments; keep line structure for readable paths."""
    return COMMENT.sub(lambda match: "\n" * match.group(0).count("\n"), text)


def parse_source(text: str, source: str) -> list[ExportEntry]:
    """Return the entries declared in one C or definition file."""
    cleaned = strip_comments(text)
    entries = [ExportEntry(m.group(1), "implemented", source) for m in LITERAL_ENTRY.finditer(cleaned)]
    entries += [ExportEntry(m.group(1), "stub", source) for m in STUB_ENTRY.finditer(cleaned)]
    return entries


def scan_tree(root: Path, suffixes: tuple[str, ...]) -> list[ExportEntry]:
    """Parse every matching file under root, in sorted order."""
    if not root.is_dir():
        return []
    entries: list[ExportEntry] = []
    for path in sorted(root.rglob("*")):
        if path.suffix not in suffixes or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        entries += parse_source(text, path.relative_to(root).as_posix())
    return entries


def index_entries(entries: list[ExportEntry]) -> tuple[dict[str, ExportEntry], list[str]]:
    """Map name to its first entry; return the names declared more than once."""
    index: dict[str, ExportEntry] = {}
    duplicates: list[str] = []
    for entry in entries:
        if entry.name in index:
            duplicates.append(entry.name)
            continue
        index[entry.name] = entry
    return index, sorted(set(duplicates))
