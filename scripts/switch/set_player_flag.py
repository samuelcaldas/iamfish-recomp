#!/usr/bin/env python3
"""Change one on/off player setting inside a built APK, to test it on Switch or Android without a Unity build.

Purpose:
    A Unity build takes hours. Settings such as gpuSkinning are one byte in globalgamemanagers, so a copy of the
    package with that byte changed answers in minutes whether the setting causes a defect. For tests only: the lasting
    change belongs in the build scripts. The new package is not signed, which the Switch layer does not check.

Usage:
    .venv/bin/python -I scripts/switch/set_player_flag.py --apk base.apk --out test.apk --set gpuSkinning=0

Arguments:
    --apk FILE   package to read, never changed
    --out FILE   package to write, must not exist
    --set K=V    setting of the PlayerSettings object, V is 0 or 1

Output:
    the package at --out; exit 0, or 2 on bad input
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

import UnityPy

MANAGERS = "assets/bin/Data/globalgamemanagers"


def changed_managers(data: bytes, name: str, value: bool) -> bytes:
    """globalgamemanagers with one PlayerSettings flag changed. Raises KeyError when there is no such flag."""
    environment = UnityPy.load(data)
    for item in environment.objects:
        if item.type.name != "PlayerSettings":
            continue
        tree = item.read_typetree()
        if not isinstance(tree.get(name), bool):
            raise KeyError(f"no on/off player setting named {name}")
        tree[name] = value
        item.save_typetree(tree)
        return environment.file.save()
    raise KeyError("no PlayerSettings object in the package")


def rewrite(source: Path, target: Path, name: str, value: bool) -> None:
    """Copy the package entry by entry, with the changed settings file."""
    with zipfile.ZipFile(source) as before, zipfile.ZipFile(target, "x") as after:
        for entry in before.infolist():
            data = before.read(entry)
            if entry.filename == MANAGERS:
                data = changed_managers(data, name, value)
            after.writestr(entry, data, entry.compress_type)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--set", required=True, dest="setting")
    args = parser.parse_args()
    name, _, value = args.setting.partition("=")
    if value not in ("0", "1") or not args.apk.is_file() or args.out.exists():
        print("[set_player_flag] need an existing --apk, a new --out and --set NAME=0 or NAME=1", file=sys.stderr)
        return 2
    rewrite(args.apk, args.out, name, value == "1")
    print(f"[set_player_flag] {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
