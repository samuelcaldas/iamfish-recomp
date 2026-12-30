#!/usr/bin/env python3
"""Tell whether heat slows the game on a phone: same still place in level 1, with temperature and speed side by side.

Purpose:  starts the installed game, opens level 1 of the first save, skips the cutscene, touches nothing more and samples.
Usage:    flock -w 900 /run/user/1000/android-phone.lock .venv/bin/python scripts/measure_phone_heat.py --serial ID [--minutes 6]
Arguments: --serial ID   the phone; there is no default, on purpose
           --minutes N   time of sampling in the level (default 6)
           --hottest C   does not start above this battery temperature (default 35)
Env:      none.
Output:   outputs/phone_heat/<timestamp>/{samples.csv,logcat.txt,place.png}; a table on stdout. Reads only the game's own log,
          takes its picture only while the game has the focus, and closes the game at the end.
          Exit 0, 1 when the game ended or never reached the level, 2 when the phone is too warm.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_android_emulator as runner  # noqa: E402

LEVEL = "Loading scene : Gold_1_Master"
READY = "NotifySceneChange Finished"
SPEED = re.compile(r"\[iamfish-speed\] ([\d.]+) frames/s")
FIELDS = ("seconds", "frames_per_second", "battery", "skin", "chip", "thermal_status", "memory_mib", "focus")
GAP = 10
KEY = ["shell", "input", "gamepad", "keyevent"]


def temperatures(text: str) -> dict[str, str]:
    """The newest values that Android gives, by name, and its own judgement of the heat."""
    current = text.partition("Current temperatures from HAL:")[2]
    found = dict((name, value) for value, name in re.findall(r"mValue=([\d.]+), mType=\d+, mName=(\w+)", current))
    status = re.search(r"Thermal Status: (\d+)", text)
    return {"battery": found.get("BAT", ""), "skin": found.get("SKIN", ""), "chip": found.get("AP", ""),
            "thermal_status": status[1] if status else ""}


def memory_mib() -> str:
    found = re.search(r"TOTAL PSS:\s+(\d+)", runner.adb("shell", "dumpsys", "meminfo", runner.PACKAGE, check=False))
    return str(int(found[1]) // 1024) if found else ""


def wait_for(log: Path, done, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if done(log.read_text(errors="replace")):
            return True
        time.sleep(1)
    return False


def press(key: str, pause: float) -> None:
    if runner.in_front():
        runner.adb(*KEY, key)
    time.sleep(pause)


def open_level(log: Path) -> bool:
    """From the start of the game to the bowl, without the cutscene."""
    if not wait_for(log, lambda text: "MainMenuEnvironment" in text and READY in text.partition("MainMenuEnvironment")[2], 60):
        return False
    time.sleep(5)
    for _ in range(8):
        if LEVEL in log.read_text(errors="replace"):
            break
        press("KEYCODE_BUTTON_A", 5)
    if not wait_for(log, lambda text: READY in text.partition(LEVEL)[2], 90):
        return False
    time.sleep(4)
    press("KEYCODE_BUTTON_START", 2)
    press("KEYCODE_BUTTON_A", 6)
    return runner.alive()


def sample(started: float, log: Path) -> dict[str, str]:
    speeds = SPEED.findall(log.read_text(errors="replace"))
    return {"seconds": f"{time.monotonic() - started:.0f}", "frames_per_second": speeds[-1] if speeds else "",
            **temperatures(runner.adb("shell", "dumpsys", "thermalservice", check=False)),
            "memory_mib": memory_mib(), "focus": str(runner.in_front())}


def measure(output: Path, minutes: float) -> bool:
    log = output / "logcat.txt"
    if not open_level(log):
        return False
    if runner.in_front():
        (output / "place.png").write_bytes(runner.adb("exec-out", "screencap", "-p", binary=True))
    started = time.monotonic()
    with (output / "samples.csv").open("w", newline="") as file:
        table = csv.DictWriter(file, FIELDS)
        table.writeheader()
        while time.monotonic() - started < minutes * 60 and runner.alive():
            row = sample(started, log)
            table.writerow(row)
            file.flush()
            print(" ".join(f"{name} {row[name]}" for name in FIELDS), flush=True)
            time.sleep(max(0.0, GAP - (time.monotonic() - started) % GAP))
    return runner.alive()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--minutes", type=float, default=6)
    parser.add_argument("--hottest", type=float, default=35)
    options = parser.parse_args()
    os.environ["ANDROID_SERIAL"] = options.serial
    battery = float(temperatures(runner.adb("shell", "dumpsys", "thermalservice"))["battery"] or 0)
    if battery > options.hottest:
        print(f"[measure_phone_heat] battery at {battery} degrees, too warm to start", file=sys.stderr)
        return 2
    output = runner.ROOT / "outputs/phone_heat" / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    output.mkdir(parents=True)
    owner = re.search(r"uid:(\d+)", runner.adb("shell", "pm", "list", "packages", "-U", runner.PACKAGE))[1]
    runner.adb("shell", "am", "force-stop", runner.PACKAGE)
    with (output / "logcat.txt").open("w") as log:
        logger = subprocess.Popen(["adb", "logcat", "-v", "time", "-T", "1", f"--uid={owner}"], stdout=log, stderr=log)
        try:
            runner.adb("shell", f"am start -n {runner.ACTIVITY} -e unity '-iamfish-speed-probe'")
            passed = measure(output, options.minutes)
        finally:
            logger.terminate()
            logger.wait()
            runner.adb("shell", "am", "force-stop", runner.PACKAGE, check=False)
    print(f"[measure_phone_heat] {output}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
