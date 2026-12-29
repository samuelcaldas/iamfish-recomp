#!/usr/bin/env python3
"""Gate: every symbol the Android libraries import must be exported by the Switch modules.

Compares the undefined dynamic symbols of libunity.so and libmain.so (per Unity
variant) with the export tables under switch/source/android and switch/source/game.

Inputs:
  --libs-dir DIR      folder with <variant>/Libs/arm64-v8a/*.so
                      (or env IAMFISH_ANDROID_LIBS_DIR). Required.
  --variants NAMES    comma list, default Release,Development
  --android-src DIR   default switch/source/android
  --game-src DIR      default switch/source/game (may be empty; EGL/GLES/OpenSLES
                      are then reported as owned by game, not missing)
  --built-libs DIR    .so files of a built APK (adds libil2cpp and the Burst code)
  --out FILE          default generated/switch-android-symbol-audit.json

Output: JSON at --out (a path is printed at the end). Exit 0 when nothing is
missing, 1 when a symbol is missing, 2 on bad input.

Status per imported symbol:
  implemented   found in a table as a real function or object
  stub          found as ANDROID_STUB (returns 0) or ANDROID_STUB_ERR (returns -1)
  owned_by_game EGL, GLES or OpenSLES while the game table is empty
  missing       not exported and not owned by game (fails the gate)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from android_imports import LibraryImports, owner_of, read_library  # noqa: E402
from export_tables import ExportEntry, index_entries, scan_tree  # noqa: E402

LIBRARIES = ("libunity.so", "libmain.so")
ANDROID_SUFFIXES = (".c", ".h", ".def", ".inc")
GAME_SUFFIXES = (".c", ".h")
DEFAULT_VARIANTS = "Release,Development"
DEFAULT_OUT = ROOT / "generated" / "switch-android-symbol-audit.json"


@dataclass(frozen=True)
class SymbolStatus:
    name: str
    origin: str
    status: str
    source: str


def resolve(name: str, origin: str, android: dict[str, ExportEntry],
            game: dict[str, ExportEntry]) -> SymbolStatus:
    """Decide the status of one imported symbol. The loader searches game first."""
    for table in (game, android):
        if name in table:
            entry = table[name]
            return SymbolStatus(name, origin, entry.kind, entry.source)
    if owner_of(origin) == "game" and not game:
        return SymbolStatus(name, origin, "owned_by_game", "")
    return SymbolStatus(name, origin, "missing", "")


def summarize(statuses: list[SymbolStatus]) -> dict:
    by_status = Counter(s.status for s in statuses)
    by_origin: dict[str, Counter] = {}
    for item in statuses:
        by_origin.setdefault(item.origin, Counter())[item.status] += 1
    return {
        "imports": len(statuses),
        "by_status": dict(sorted(by_status.items())),
        "by_origin": {origin: dict(sorted(counts.items())) for origin, counts in sorted(by_origin.items())},
        "missing": sorted(s.name for s in statuses if s.status == "missing"),
        "stubs": sorted(s.name for s in statuses if s.status == "stub"),
        "owned_by_game": sorted(s.name for s in statuses if s.status == "owned_by_game"),
    }


def audit_built_libs(folder: Path, android: dict, game: dict) -> dict:
    """Audit every library taken from a built APK, which adds libil2cpp and the Burst code."""
    result: dict = {}
    for path in sorted(folder.glob("*.so")):
        imports = read_library(path)
        result[path.name] = summarize(audit_library(imports, android, game))
        result[path.name]["needed"] = imports.needed
    return result


def audit_library(imports: LibraryImports, android: dict, game: dict) -> list[SymbolStatus]:
    seen: dict[str, SymbolStatus] = {}
    for item in imports.imports:
        if item.name not in seen:
            seen[item.name] = resolve(item.name, item.origin, android, game)
    return list(seen.values())


def audit_variant(libs_dir: Path, variant: str, android: dict, game: dict) -> dict:
    result: dict = {}
    for library in LIBRARIES:
        imports = read_library(libs_dir / variant / "Libs" / "arm64-v8a" / library)
        result[library] = summarize(audit_library(imports, android, game))
        result[library]["needed"] = imports.needed
    return result


def build_report(libs_dir: Path, variants: list[str], android_src: Path, game_src: Path,
                 built_libs: Path | None = None) -> dict:
    android_entries = scan_tree(android_src, ANDROID_SUFFIXES)
    game_entries = scan_tree(game_src, GAME_SUFFIXES)
    android, android_dups = index_entries(android_entries)
    game, game_dups = index_entries(game_entries)
    per_variant = {v: audit_variant(libs_dir, v, android, game) for v in variants}
    if built_libs:
        per_variant["Built APK"] = audit_built_libs(built_libs, android, game)
    missing = sorted({name for v in per_variant.values() for lib in v.values() for name in lib["missing"]})
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "libraries": list(LIBRARIES),
        "android_entries": {
            "implemented": sum(1 for e in android_entries if e.kind == "implemented"),
            "stub": sum(1 for e in android_entries if e.kind == "stub"),
        },
        "game_entries": len(game_entries),
        "duplicate_names": sorted(set(android_dups) | set(game_dups)),
        "variants": per_variant,
        "missing_union": missing,
        "passed": not missing,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--libs-dir", default=os.environ.get("IAMFISH_ANDROID_LIBS_DIR", ""))
    parser.add_argument("--variants", default=DEFAULT_VARIANTS)
    parser.add_argument("--built-libs", type=Path, help="folder with the .so files of a built APK")
    parser.add_argument("--android-src", default=str(ROOT / "switch" / "source" / "android"))
    parser.add_argument("--game-src", default=str(ROOT / "switch" / "source" / "game"))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    return parser.parse_args(argv)


def validate(args: argparse.Namespace, variants: list[str]) -> str | None:
    """Return an error message, or None when the inputs are usable."""
    if not args.libs_dir:
        return "--libs-dir or IAMFISH_ANDROID_LIBS_DIR is required"
    libs = Path(args.libs_dir)
    for variant in variants:
        for library in LIBRARIES:
            path = libs / variant / "Libs" / "arm64-v8a" / library
            if not path.is_file():
                return f"missing library: {path}"
    if not Path(args.android_src).is_dir():
        return f"android source folder not found: {args.android_src}"
    return None


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    error = validate(args, variants)
    if error:
        print(f"[audit_symbols] {error}", file=sys.stderr)
        return 2
    report = build_report(Path(args.libs_dir), variants, Path(args.android_src), Path(args.game_src),
                          args.built_libs)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[audit_symbols] missing={len(report['missing_union'])} passed={report['passed']}")
    print(f"[audit_symbols] report: {out}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
