#!/usr/bin/env python3
"""Decompile I Am Fish managed .NET assemblies into generated/decompiled_cs/ via ilspycmd."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANAGED_DIR = ROOT / "original" / "I Am Fish" / "IAmFish_Data" / "Managed"
OUT_DIR = ROOT / "generated" / "decompiled_cs"

DEFAULT_ASSEMBLIES = [
    "Assembly-CSharp.dll",
    "Bossa.dll",
    "IAF.Plugins.dll",
    "IAF.Wwise.dll",
    "IAF.Scripts.Utils.dll",
    "IAF.Scripts.Utils.SDFr.dll",
    "IAF.ThirdParty.dll",
]


def find_ilspycmd() -> str | None:
    found = shutil.which("ilspycmd")
    if found:
        return found
    fallback = Path.home() / ".dotnet" / "tools" / "ilspycmd"
    return str(fallback) if fallback.is_file() else None


def decompile_assembly(ilspycmd: str, dll_path: Path, out_dir: Path) -> int:
    target_dir = out_dir / dll_path.stem
    target_dir.mkdir(parents=True, exist_ok=True)
    cmd = [ilspycmd, "-p", "-o", str(target_dir), "-r", str(MANAGED_DIR), str(dll_path)]
    print(f"[decompile_managed] {dll_path.name} -> {target_dir.relative_to(ROOT)}")
    return subprocess.call(cmd)


def main() -> int:
    parser = argparse.ArgumentParser(description="Decompile managed assemblies with ilspycmd.")
    parser.add_argument("assemblies", nargs="*", help="DLL names (default: core game assemblies)")
    args = parser.parse_args()

    ilspycmd = find_ilspycmd()
    if not ilspycmd:
        print("ilspycmd not found. Install via: dotnet tool install --global ilspycmd", file=sys.stderr)
        return 1
    if not MANAGED_DIR.is_dir():
        print(f"Managed directory not found: {MANAGED_DIR}", file=sys.stderr)
        return 1

    names = args.assemblies or DEFAULT_ASSEMBLIES
    for name in names:
        dll = MANAGED_DIR / name
        if not dll.is_file():
            print(f"Assembly not found: {dll}", file=sys.stderr)
            return 1
        rc = decompile_assembly(ilspycmd, dll, OUT_DIR)
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
