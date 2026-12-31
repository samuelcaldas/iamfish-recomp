#!/usr/bin/env python3
"""Change each video setting in the main menu of the game, in the Switch emulator, by its buttons, and keep what it does.

Purpose: proof for docs/specs/settings-screen/spec.md. One change at a time: settings, Video, row, new value, back, picture of
         the menu scene. The speed probe logs counts and frame rate meanwhile. The menu loads fast and has fish, shadows and
         scenery; a level takes minutes on a busy computer, and timed buttons then miss it.
Usage:   .venv/bin/python scripts/switch/prove_video_settings.py --sd CARD [--restart | --pairs]
         --restart: start again and only look at the page and the scene, to see the stored values.
         --pairs: options together, on a card with the default values.
Output:  the folder that run_emulator.py prints, with shot_then_<second>.png; the seconds of each change on stdout.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Row of the page from the top, button, how often. The values change from the defaults.
# Textures come last, because loading them again stops the game for some seconds.
CHANGES = (("quality", 1, "Left", 1), ("rate", 2, "Right", 1),
           ("resolution", 3, "Right", 3), ("smooth", 4, "Right", 1), ("shadow", 5, "Left", 2),
           ("texture", 0, "Right", 2))
# Options together, from the defaults; each step keeps the ones before it.
PAIRS = (("resolution at 30", 3, "Right", 3), ("with smooth", 4, "Right", 1), ("and 60", 2, "Right", 1),
         ("smooth off at 60", 4, "Left", 1), ("shadow off", 5, "Left", 3), ("shadow off at 30", 2, "Left", 1),
         ("full resolution", 3, "Left", 3), ("with smooth, full", 4, "Right", 1))
STEP = 2.0
SETTLE = 16.0
# Shorter taps are lost at low frame rates.
TAP = 0.3
FIRST = 50.0
# On the emulator's keyboard U is R and X is B.
NEXT_PAGE, BACK = "U", "X"


def timed(presses: list[str], moment: float) -> list[str]:
    return [f"{moment + STEP * index:.1f}:{press}:{TAP}" for index, press in enumerate(presses)]


def plan(changes: tuple) -> tuple[list[str], list[str]]:
    keys, shots, moment = [], [f"{FIRST - 4:.0f}"], FIRST
    for name, row, button, times in changes:
        # The main menu always starts at its first entry; "Settings" is the second.
        presses = ["Down", "Z", NEXT_PAGE, *["Down"] * row, *[button] * times]
        keys += timed(presses, moment)
        in_menu = moment + STEP * len(presses)
        keys.append(f"{in_menu + 2 * STEP:.1f}:{BACK}:{TAP}")
        moment = in_menu + 2 * STEP + SETTLE
        shots += [f"{in_menu + 1:.0f}", f"{moment - 2:.0f}"]
        print(f"{name}: page {in_menu + 1:.0f} s, scene {moment - 2:.0f} s", flush=True)
    return keys, shots


def look() -> tuple[list[str], list[str]]:
    return timed(["Down", "Z", NEXT_PAGE], FIRST), [f"{FIRST - 4:.0f}", f"{FIRST + STEP * 4:.0f}"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Prove the video settings in the Switch emulator.")
    parser.add_argument("--sd", type=Path, required=True)
    parser.add_argument("--restart", action="store_true")
    parser.add_argument("--pairs", action="store_true")
    args = parser.parse_args()
    if not (args.sd / "switch/iamfish/package.txt").is_file():
        print(f"[prove_video_settings] no card folder: {args.sd}", file=sys.stderr)
        return 2
    keys, shots = look() if args.restart else plan(PAIRS if args.pairs else CHANGES)
    command = [sys.executable, str(ROOT / "scripts/switch/run_emulator.py"), "--fast", "--sd", str(args.sd), "--seconds", "500",
               "--after", "Loading scene : MainMenuEnvironment", "--then-shots", ",".join(shots), "--then-keys", ",".join(keys),
               "--arguments= -iamfish-speed-probe"]
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
