#!/usr/bin/env python3
"""Put a finished Android build and the .nro into an SD card folder for the Switch.

Purpose:
    Last steps of the Switch build: package the APK and OBB (package_data.py), then swap the game files into
    SD/switch/iamfish and copy the .nro beside them. Saves and everything else the game wrote stay.

Usage:
    .venv/bin/python scripts/switch/assemble_sd.py [--build DIR] [--sd DIR] [--nro FILE]

Arguments:
    --build DIR   folder with the .apk and .obb (default: ~/source/iamfish-runtime/builds/android/current)
    --sd DIR      root of the card or of a folder that stands for it (default: ~/source/iamfish-runtime/switch/sd)
    --nro FILE    default build/switch/iamfish.nro

Environment: none.

Output:
    SD/switch/iamfish/{iamfish.nro,lib/,base.apk,obb/,package.txt,manifest.json} and the report of package_data.py
    in outputs/package_data/. Exit 0, or 2 when an input is missing or the package is refused.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "switch"))

import package_data  # noqa: E402

RUNTIME = Path.home() / "source/iamfish-runtime"
DEFAULT_BUILD = RUNTIME / "builds/android/current"
DEFAULT_SD = RUNTIME / "switch/sd"
DEFAULT_NRO = ROOT / "build/switch/iamfish.nro"
# What a package may contain. Only these names are ever replaced on the card.
GAME_ENTRIES = ("lib", "base.apk", "obb", "package.txt", "manifest.json")


class MissingInput(Exception):
    """An input of the assembly does not exist or is ambiguous."""


def single_file(folder: Path, suffix: str) -> Path:
    found = sorted(folder.glob(f"*{suffix}"))
    if len(found) != 1:
        raise MissingInput(f"{folder} must hold exactly one {suffix} file, found {len(found)}")
    return found[0]


def remove_entry(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
        return
    path.unlink(missing_ok=True)


def split_leftovers(target: Path) -> list[Path]:
    """Pieces of an earlier, larger base.apk. The reader would prefer the whole file, but they take space."""
    return sorted(target.glob("base.apk.part*"))


def swap_in(staged: Path, target: Path) -> list[str]:
    """Replace the game files in target with those in staged. Returns the names moved."""
    target.mkdir(parents=True, exist_ok=True)
    for old in [target / name for name in GAME_ENTRIES] + split_leftovers(target):
        remove_entry(old)
    moved = sorted(entry.name for entry in staged.iterdir())
    for name in moved:
        (staged / name).rename(target / name)
    staged.rmdir()
    return moved


def assemble(build: Path, sd_root: Path, nro: Path) -> Path:
    """Returns the game folder on the card."""
    if not nro.is_file():
        raise MissingInput(f"missing {nro}; run tools/build_switch.py")
    apk, obb = single_file(build, ".apk"), single_file(build, ".obb")
    target = sd_root / "switch/iamfish"
    staged = sd_root / "switch/iamfish.new"
    staged.parent.mkdir(parents=True, exist_ok=True)
    remove_entry(staged)
    if package_data.main(["--apk", str(apk), "--obb", str(obb), "--out", str(staged)]) != 0:
        raise MissingInput("the package was refused; its report says why")
    swap_in(staged, target)
    shutil.copyfile(nro, target / "iamfish.nro")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble the Switch SD card folder.")
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--sd", type=Path, default=DEFAULT_SD)
    parser.add_argument("--nro", type=Path, default=DEFAULT_NRO)
    args = parser.parse_args(argv)
    try:
        target = assemble(args.build, args.sd, args.nro)
    except MissingInput as error:
        print(f"[assemble_sd] {error}", file=sys.stderr)
        return 2
    print(f"[assemble_sd] {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
