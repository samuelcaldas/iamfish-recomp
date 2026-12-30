#!/usr/bin/env python3
"""Compile the editor code of scripts/merging against Unity's own libraries, without opening the editor (seconds, light).

Purpose:  finds errors before a turn of the editor or a build of many minutes. Needs one earlier Android build, for the game's library.
Usage:    python3 scripts/check_merging_compile.py
Env:      IAMFISH_FAST_ROOT (default ~/iamfish-fast), UNITY_EDITOR_DATA (default: the Hub's 2020.3.9f1).
Output:   errors on stdout and in generated/logs/merging_compile.log. Exit 0, 1 with errors, 2 when a tool or library is missing.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "generated/logs/merging_compile.log"
DATA = Path(os.environ.get("UNITY_EDITOR_DATA", Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data"))
FAST = Path(os.environ.get("IAMFISH_FAST_ROOT", Path.home() / "iamfish-fast"))
GAME = FAST / "cache/unity/2020.3.9f1/android/Library/ScriptAssemblies/Assembly-CSharp.dll"
FRAMEWORK = DATA / "MonoBleedingEdge/lib/mono/4.7.1-api"


def compiler() -> Path | None:
    """The compiler of the newest installed .NET SDK; the one that Unity brings does not start on this system."""
    listed = subprocess.run(["dotnet", "--list-sdks"], capture_output=True, text=True, check=False).stdout.splitlines()
    folders = [Path(line.split("[", 1)[1].rstrip("]")) / line.split()[0] for line in listed if "[" in line]
    found = [folder / "Roslyn/bincore/csc.dll" for folder in folders]
    return next((path for path in reversed(found) if path.is_file()), None)


def libraries() -> list[Path]:
    names = ("mscorlib.dll", "System.dll", "System.Core.dll", "Facades/netstandard.dll")
    return [*(FRAMEWORK / name for name in names), *sorted((DATA / "Managed/UnityEngine").glob("*.dll")), GAME]


def main() -> int:
    try:
        tool = compiler()
    except FileNotFoundError:
        tool = None
    missing = [str(path) for path in libraries() if not path.is_file()]
    if tool is None or missing:
        print(f"[check_merging_compile] missing: {missing or 'the dotnet SDK'}", file=sys.stderr)
        return 2
    sources = sorted(str(path) for path in (ROOT / "scripts/merging").glob("*.cs"))
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run(["dotnet", str(tool), "-noconfig", "-nostdlib", "-nologo", "-langversion:8.0", "-target:library",
                               "-nowarn:1701,1702", f"-out:{folder}/merging.dll", *(f"-r:{path}" for path in libraries()), *sources],
                              capture_output=True, text=True, check=False)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(done.stdout + done.stderr, encoding="utf-8")
    print(done.stdout.strip() or "[check_merging_compile] no errors")
    print(f"[check_merging_compile] {LOG}")
    return int(done.returncode != 0)


if __name__ == "__main__":
    sys.exit(main())
