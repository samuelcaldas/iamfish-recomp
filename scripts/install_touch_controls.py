#!/usr/bin/env python3
"""Put the touch and tilt controls into the generated Unity project.

Purpose:
    Copies scripts/touch_controls/runtime/*.cs and makes the game's input service use them. Normal controllers work as
    before. Android builds run it, and the Switch edition is made from the Android package. Running it again changes
    nothing. Design: docs/specs/touch-and-tilt/spec.md.

Usage:
    python3 scripts/install_touch_controls.py [--check | --apply] [--project DIR]

Arguments:
    --check     only list what differs (default)
    --apply     write the project
    --project   Unity project (default generated/unity_project)

Environment: none.

Output:
    the changed files on stdout and in generated/touch-controls-install.json.
    Exit 0 when in place, 1 when changes are pending, 2 when the input service is not as expected.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from prepare_unity_project import ensure_cs_with_meta, ensure_folder_meta  # noqa: E402

SOURCE = REPO / "scripts/touch_controls/runtime"
CODE = "Assets/Scripts/Assembly-CSharp"
FOLDER = f"{CODE}/IamFishTouch"
SERVICE = f"{CODE}/IAmFish/Core/Services/PlayerInputService.cs"
ORIGINAL = "_inputSystem = new RewiredInputSystem();"
WRAPPED = "_inputSystem = new IamFish.Touch.TouchInputSystem(new RewiredInputSystem());"
REPORT = REPO / "generated/touch-controls-install.json"


class TouchError(Exception):
    """The input service of the project is missing or not as expected."""


def patched_service(text: str) -> str:
    """The input service with the touch controls around the original controllers. Raises TouchError."""
    if text.count(WRAPPED) == 1:
        return text
    if text.count(ORIGINAL) != 1:
        raise TouchError(f"{SERVICE} does not create its input system as expected")
    return text.replace(ORIGINAL, WRAPPED)


def wanted_files(project: Path) -> dict[str, str]:
    service = project / SERVICE
    if not service.is_file():
        raise TouchError(f"no {service}")
    wanted = {f"{FOLDER}/{path.name}": path.read_text(encoding="utf-8") for path in sorted(SOURCE.glob("*.cs"))}
    wanted[SERVICE] = patched_service(service.read_text(encoding="utf-8"))
    return wanted


def is_current(path: Path, text: str) -> bool:
    return path.is_file() and path.read_text(encoding="utf-8") == text


def install(project: Path, apply: bool) -> list[str]:
    """Bring the project up to date. Returns the files that differed."""
    wanted = wanted_files(project)
    changed = [name for name, text in wanted.items() if not is_current(project / name, text)]
    if not apply:
        return changed
    ensure_folder_meta(project / FOLDER, "folder:IamFishTouch")
    for name in changed:
        if name == SERVICE:
            (project / name).write_text(wanted[name], encoding="utf-8")
        else:
            ensure_cs_with_meta(project / name, wanted[name])
    return changed


def install_for_build(project: Path) -> None:
    """What the Android build calls. Raises TouchError."""
    print(f"[install_touch_controls] {len(install(project, apply=True))} files written")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    options = parser.parse_args(argv)
    try:
        changed = install(options.project.resolve(), options.apply)
    except (TouchError, OSError) as error:
        print(f"[install_touch_controls] {error}", file=sys.stderr)
        return 2
    REPORT.write_text(json.dumps({"applied": options.apply, "changes": changed}, indent=1))
    state = "written" if options.apply else "pending"
    print("\n".join([*changed, f"[install_touch_controls] {len(changed)} files {state} -> {REPORT}"]))
    return int(bool(changed) and not options.apply)


if __name__ == "__main__":
    sys.exit(main())
