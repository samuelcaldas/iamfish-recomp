#!/usr/bin/env python3
"""Put the Nintendo Switch button labels into the generated Unity project.

Purpose:
    Copies scripts/switch_labels/SwitchLabels.cs and its pictures. The game then shows ZL, ZR, L, R, + and - on that
    console; the other editions keep the original labels. Android builds run it, because the Switch edition is made
    from the Android package. Running it again changes nothing. Design: docs/specs/switch-port/button-labels.md.

Usage:
    python3 scripts/install_switch_labels.py [--check | --apply] [--project DIR]

Arguments:
    --check     only list what differs (default)
    --apply     write the project
    --project   Unity project (default generated/unity_project)

Environment: none.

Output:
    the changed files on stdout and in generated/switch-labels-install.json.
    Exit 0 when in place, 1 when changes are pending, 2 when a picture is missing or not as expected.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from prepare_unity_project import deterministic_guid, ensure_cs_with_meta, ensure_folder_meta  # noqa: E402

SOURCE = REPO / "scripts/switch_labels"
SCRIPT = "Assets/Scripts/Assembly-CSharp/IamFishSwitch/SwitchLabels.cs"
PICTURES = "Assets/Resources/SwitchLabels"
# Import settings of the original label, which the new ones share.
TEMPLATE = "Assets/Texture2D/rt.png.meta"
NAMES = ("button_zl", "button_zr", "button_l", "button_r", "button_minus", "pad")
SIDE = 128
RGBA = 6
REPORT = REPO / "generated/switch-labels-install.json"


class LabelError(Exception):
    """A picture or the import settings are missing or wrong."""


def picture_bytes(name: str, folder: Path = SOURCE / "pictures") -> bytes:
    """The PNG, checked for size and transparency. Raises LabelError."""
    path = folder / f"{name}.png"
    if not path.is_file():
        raise LabelError(f"no picture {path}")
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 26:
        raise LabelError(f"{path} is not a PNG")
    width, height, depth, colour = struct.unpack(">IIBB", data[16:26])
    if (width, height, depth, colour) != (SIDE, SIDE, 8, RGBA):
        raise LabelError(f"{path} must be {SIDE}x{SIDE} with transparency")
    return data


def import_settings(template: str, name: str) -> str:
    """The settings of the original label with an identity of its own and the pivot in the centre."""
    guid = deterministic_guid(f"switch-label:{name}")
    text = template
    for pattern, value in ((r"^guid: \w+", f"guid: {guid}"), (r"^    spriteID: \w+", f"    spriteID: {guid}"),
                           (r"^  alignment: \d+", "  alignment: 0"),
                           (r"^  spritePivot: .*", "  spritePivot: {x: 0.5, y: 0.5}")):
        text, count = re.subn(pattern, value, text, count=1, flags=re.M)
        if count != 1:
            raise LabelError(f"the import settings have no line like {pattern}")
    return text


def install(project: Path, apply: bool) -> list[str]:
    """Bring the project up to date. Returns the files that differed."""
    template = project / TEMPLATE
    if not template.is_file():
        raise LabelError(f"no {template}")
    code = (SOURCE / "SwitchLabels.cs").read_text(encoding="utf-8")
    wanted = {SCRIPT: code.encode()}
    for name in NAMES:
        wanted[f"{PICTURES}/{name}.png"] = picture_bytes(name)
        wanted[f"{PICTURES}/{name}.png.meta"] = import_settings(template.read_text(encoding="utf-8"), name).encode()
    changed = [path for path, data in wanted.items() if not is_current(project / path, data)]
    if not apply:
        return changed
    ensure_folder_meta(project / PICTURES, "folder:SwitchLabels")
    for path in changed:
        target = project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(wanted[path])
    ensure_cs_with_meta(project / SCRIPT, code)
    return changed


def is_current(path: Path, data: bytes) -> bool:
    return path.is_file() and path.read_bytes() == data


def install_for_build(project: Path) -> None:
    """What the Android build calls. Raises LabelError."""
    print(f"[install_switch_labels] {len(install(project, apply=True))} files written")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    options = parser.parse_args(argv)
    try:
        changed = install(options.project.resolve(), options.apply)
    except (LabelError, OSError) as error:
        print(f"[install_switch_labels] {error}", file=sys.stderr)
        return 2
    REPORT.write_text(json.dumps({"applied": options.apply, "changes": changed}, indent=1))
    print("\n".join([*changed, f"[install_switch_labels] {len(changed)} files {'written' if options.apply else 'pending'} -> {REPORT}"]))
    return int(bool(changed) and not options.apply)


if __name__ == "__main__":
    sys.exit(main())
