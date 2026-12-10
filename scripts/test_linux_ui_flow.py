#!/usr/bin/env python3
"""Automated Linux UI flow test: Menu -> Save Slot -> Map -> In-Game with screenshots & crash detection.

Purpose:
    Launches IAmFish.x86_64 on DISPLAY=:0, drives UI navigation via xdotool,
    captures screenshots to .playwright-mcp/, and monitors the process + log
    for crashes, hangs, NullReferenceException, or DllNotFoundException.
Inputs/Args:
    --binary PATH     Path to IAmFish.x86_64 (default: /mnt/svn/iamfish_builds/linux/IAmFish.x86_64)
    --display STR     X11 DISPLAY (default: :0)
    --report PATH     Output JSON report (default: generated/linux-ui-flow-report.json)
Env Vars:
    DISPLAY, VK_ICD_FILENAMES
Output Location:
    generated/linux-ui-flow-report.json, .playwright-mcp/flow_*.png, generated/logs/linux_ui_flow.log
Example Invocation:
    python3 scripts/test_linux_ui_flow.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BIN = Path("/mnt/svn/iamfish_builds/linux/IAmFish.x86_64")
SCREENSHOT_DIR = ROOT / ".playwright-mcp"
LOG_PATH = ROOT / "generated" / "logs" / "linux_ui_flow.log"
DEFAULT_REPORT = ROOT / "generated" / "linux-ui-flow-report.json"


def find_window(display: str, timeout: float = 45.0) -> str | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = subprocess.run(
            ["xdotool", "search", "--name", "IAmFish"],
            env={**os.environ, "DISPLAY": display},
            capture_output=True,
            text=True,
        )
        ids = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        if ids:
            return ids[-1]
        time.sleep(1.0)
    return None


def capture(display: str, win_id: str, name: str) -> str:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    out = SCREENSHOT_DIR / name
    subprocess.run(
        ["import", "-window", win_id, str(out)],
        env={**os.environ, "DISPLAY": display},
        check=False,
    )
    return str(out)


def click(display: str, win_id: str, x: int, y: int) -> None:
    env = {**os.environ, "DISPLAY": display}
    subprocess.run(["xdotool", "windowactivate", "--sync", win_id], env=env, check=False)
    subprocess.run(["xdotool", "mousemove", "--window", win_id, str(x), str(y), "click", "1"], env=env, check=False)


def press_key(display: str, win_id: str, key: str) -> None:
    env = {**os.environ, "DISPLAY": display}
    subprocess.run(["xdotool", "windowactivate", "--sync", win_id], env=env, check=False)
    subprocess.run(["xdotool", "key", "--window", win_id, key], env=env, check=False)


def wait_for_log(pattern: str, timeout: float = 45.0, offset: int = 0) -> int | None:
    deadline = time.time() + timeout
    rx = re.compile(pattern)
    while time.time() < deadline:
        if LOG_PATH.is_file():
            txt = LOG_PATH.read_text(encoding="utf-8", errors="ignore")
            m = rx.search(txt, pos=offset)
            if m:
                return m.end()
        time.sleep(1.0)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Automated Linux UI flow test to in-game.")
    parser.add_argument("--binary", type=Path, default=DEFAULT_BIN)
    parser.add_argument("--display", default=os.environ.get("DISPLAY", ":0"))
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    if not args.binary.is_file():
        print(f"Binary not found: {args.binary}", file=sys.stderr)
        return 1

    subprocess.run(["pkill", "-f", str(args.binary)], check=False)
    time.sleep(1.0)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if LOG_PATH.is_file():
        LOG_PATH.unlink()

    env = {
        **os.environ,
        "DISPLAY": args.display,
        "VK_ICD_FILENAMES": os.environ.get("VK_ICD_FILENAMES", "/usr/share/vulkan/icd.d/radeon_icd.json"),
    }
    proc = subprocess.Popen(
        [
            str(args.binary),
            "-force-vulkan",
            "-screen-fullscreen", "0",
            "-screen-width", "1280",
            "-screen-height", "720",
            "-logFile", str(LOG_PATH),
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    screenshots = []
    crashed = False
    try:
        win_id = find_window(args.display, timeout=45.0)
        if not win_id:
            raise RuntimeError("IAmFish window did not appear within 45s")
        pos = wait_for_log(r"Shell: current state = Ready", timeout=90.0)
        if pos is None:
            raise RuntimeError("Shell did not reach Ready state within 90s")
        pos = wait_for_log(r"MainMenuEnvironment", timeout=45.0, offset=pos) or pos
        pos = wait_for_log(r"SceneSuccessfullyLoaded", timeout=60.0, offset=pos) or pos
        time.sleep(5.0)
        screenshots.append(capture(args.display, win_id, "flow_01_menu.png"))

        click(args.display, win_id, 250, 200)  # JOGAR
        time.sleep(2.5)
        screenshots.append(capture(args.display, win_id, "flow_02_slots.png"))

        click(args.display, win_id, 265, 430)  # Arquivo 1
        time.sleep(1.0)
        press_key(args.display, win_id, "Return")
        pos = wait_for_log(r"SceneSuccessfullyLoaded", timeout=60.0, offset=pos) or pos
        time.sleep(2.0)
        screenshots.append(capture(args.display, win_id, "flow_03_map.png"))

        pos = wait_for_log(r"SceneSuccessfullyLoaded", timeout=60.0, offset=pos) or pos
        time.sleep(4.0)
        screenshots.append(capture(args.display, win_id, "flow_03_map.png"))

        click(args.display, win_id, 1120, 675)  # CONTINUAR
        time.sleep(0.5)
        press_key(args.display, win_id, "Return")
        wait_for_log(r"SceneSuccessfullyLoaded", timeout=90.0, offset=pos)
        time.sleep(5.0)
        screenshots.append(capture(args.display, win_id, "flow_04_ingame.png"))

        crashed = proc.poll() is not None
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()

    log_text = LOG_PATH.read_text(encoding="utf-8", errors="ignore") if LOG_PATH.is_file() else ""
    null_refs = len(re.findall(r"NullReferenceException", log_text))
    dll_not_found = len(re.findall(r"DllNotFoundException", log_text))
    segfault = bool(re.search(r"SIGSEGV|Caught fatal signal", log_text))

    report = {
        "crashed": crashed or segfault,
        "null_reference_exceptions": null_refs,
        "dll_not_found_exceptions": dll_not_found,
        "screenshots": screenshots,
        "log_path": str(LOG_PATH),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 1 if (report["crashed"] or null_refs > 0 or dll_not_found > 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
