#!/usr/bin/env python3
"""Change one player or time setting inside a built APK, to test it on Switch or Android without a Unity build.

Purpose:
    A Unity build takes hours. Settings such as gpuSkinning are one byte in globalgamemanagers, so a copy of the
    package with that value changed answers in minutes whether the setting causes a defect. For tests only: the lasting
    change belongs in the build scripts. The new package is not signed, which the Switch layer does not check.

Usage:
    .venv/bin/python -I scripts/switch/set_player_flag.py --apk base.apk --out test.apk --set gpuSkinning=0
    .venv/bin/python -I scripts/switch/set_player_flag.py --apk base.apk --out test.apk \
        --set "TimeManager.Maximum Allowed Timestep=0.05"

Arguments:
    --apk FILE   package to read, never changed
    --out FILE   package to write, must not exist
    --set K=V    K is a setting of PlayerSettings, or OBJECT.SETTING for another settings object; V is a number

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


def converted(current: object, value: float) -> object:
    """The value in the type that the setting already has. Raises ValueError when it does not fit."""
    if isinstance(current, bool) and value in (0, 1):
        return bool(value)
    if isinstance(current, int) and not isinstance(current, bool) and value.is_integer():
        return int(value)
    if isinstance(current, float):
        return value
    raise ValueError(f"{value} does not fit a setting that holds {current!r}")


def changed_managers(data: bytes, name: str, value: float) -> bytes:
    """globalgamemanagers with one setting changed. Raises KeyError when there is no such setting."""
    owner, _, field = name.rpartition(".")
    environment = UnityPy.load(data)
    for item in environment.objects:
        if item.type.name != (owner or "PlayerSettings"):
            continue
        tree = item.read_typetree()
        if field not in tree:
            raise KeyError(f"no setting named {field}; there are {sorted(tree)}")
        tree[field] = converted(tree[field], value)
        item.save_typetree(tree)
        return environment.file.save()
    raise KeyError(f"no {owner or 'PlayerSettings'} object in the package")


def rewrite(source: Path, target: Path, name: str, value: float) -> None:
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
    if not args.apk.is_file() or args.out.exists():
        print("[set_player_flag] need an existing --apk and a new --out", file=sys.stderr)
        return 2
    try:
        rewrite(args.apk, args.out, name, float(value))
    except (KeyError, ValueError) as problem:
        args.out.unlink(missing_ok=True)
        print(f"[set_player_flag] {problem}", file=sys.stderr)
        return 2
    print(f"[set_player_flag] {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
