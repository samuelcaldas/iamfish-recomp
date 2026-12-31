#!/usr/bin/env python3
"""Compile the settings screen and the game classes it changes, without opening the editor (seconds, light).

Purpose:  finds errors before a build of many minutes. Uses the libraries of the last Android build, so other changed classes of
          the project are not compiled here. Run install_device_settings.py --apply first.
Usage:    python3 scripts/check_settings_compile.py
Env:      as check_merging_compile.py.
Output:   errors on stdout and in generated/logs/settings_compile.log. Exit 0, 1 with errors, 2 when a tool or library is missing.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_merging_compile as base  # noqa: E402
import install_device_settings as settings  # noqa: E402

LOG = base.ROOT / "generated/logs/settings_compile.log"
PROJECT = base.ROOT / "generated/unity_project"
SYMBOLS = "UNITY_ANDROID;UNITY_2020_3_OR_NEWER;ENABLE_IL2CPP"
# CS0436: the changed class is also in the library of the last build; the source wins, as wanted.
QUIET = "1701,1702,0436,0649,0169,0414,0067"


# Its nested type is part of an interface in the library, so a second copy of it does not fit there.
LEFT_OUT = f"{settings.CODE}/GraphicsService.cs"


def sources() -> list[Path]:
    changed = [PROJECT / name for name in settings.PATCHES if name != LEFT_OUT]
    # The touch controls are internal to the game, so they are compiled along.
    folders = (settings.FOLDER, f"{settings.CODE}/IamFishTouch")
    return [*(path for folder in folders for path in sorted((PROJECT / folder).glob("*.cs"))), *changed]


def libraries() -> list[Path]:
    engine = [path for path in base.libraries() if path != base.GAME]
    return [*engine, *sorted(base.GAME.parent.glob("*.dll")), *sorted((PROJECT / "Assets").rglob("*.dll"))]


def main() -> int:
    tool = base.compiler()
    if tool is None or not base.GAME.is_file():
        print(f"[check_settings_compile] missing: the dotnet SDK or {base.GAME}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run(["dotnet", str(tool), "-noconfig", "-nostdlib", "-nologo", "-langversion:8.0", "-target:library",
                               "-unsafe", f"-define:{SYMBOLS}", f"-nowarn:{QUIET}", f"-out:{folder}/settings.dll",
                               *(f"-r:{path}" for path in libraries()), *map(str, sources())],
                              capture_output=True, text=True, check=False)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(done.stdout + done.stderr, encoding="utf-8")
    print(done.stdout.strip()[:3000] or "[check_settings_compile] no errors")
    print(f"[check_settings_compile] {LOG}")
    return int(done.returncode != 0)


if __name__ == "__main__":
    sys.exit(main())
