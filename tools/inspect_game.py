#!/usr/bin/env python3
"""Inspect I Am Fish PE binaries in original/ and optionally generate port.json."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_DIR = ROOT / "original"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_pe(path: Path) -> dict:
    try:
        import pefile
    except ImportError:
        return {
            "file": str(path.relative_to(ROOT)),
            "sha256": sha256_file(path),
            "warning": "pefile not installed; run pip install -r requirements.txt",
        }

    pe = pefile.PE(str(path), fast_load=True)
    machine = pe.FILE_HEADER.Machine
    arch = "x86_64" if machine == 0x8664 else ("x86" if machine == 0x014C else hex(machine))
    return {
        "name": path.stem,
        "prefix": path.stem.lower(),
        "file": str(path.relative_to(ROOT)),
        "sha256": sha256_file(path),
        "arch": arch,
        "base": hex(pe.OPTIONAL_HEADER.ImageBase),
        "entry_point": hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint),
        "sections": len(pe.sections),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect PE binaries in original/")
    parser.add_argument("--write-port", action="store_true", help="Write port.json")
    args = parser.parse_args()

    search_dir = ORIGINAL_DIR / "I Am Fish" if (ORIGINAL_DIR / "I Am Fish").is_dir() else ORIGINAL_DIR
    skip_names = {"unins000.exe", "unitycrashhandler64.exe"}
    binaries = sorted(
        p for p in search_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".exe", ".dll"} and p.name.lower() not in skip_names
    )
    if not binaries:
        print("No .exe or .dll files found in original/.", file=sys.stderr)
        print("Place I Am Fish game files in original/ first.", file=sys.stderr)
        return 1

    modules = [inspect_pe(p) for p in binaries]
    report = {
        "game_name": "I Am Fish",
        "arch": modules[0].get("arch", "x86_64"),
        "modules": modules,
    }
    print(json.dumps(report, indent=2))

    if args.write_port:
        out = ROOT / "port.json"
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
