#!/usr/bin/env python3
"""Install and run the Android build on the local emulator, then save the log and screenshots.

Purpose:
    Runtime gate for the APK without a phone. Needs a `google_apis` x86_64 image of Android 11, which
    translates ARM64 code. GLES3 runs on the host GPU, so speed and driver limits differ from a device.
    `adb push` reports success but writes nothing in Android/obb on Android 11, so the OBB is copied as
    root and its size is checked.

Usage:
    .venv/bin/python scripts/run_android_emulator.py [--build DIR] [--shots 30,60,120] [--skip-install]
    .venv/bin/python scripts/run_android_emulator.py --scenes MainMenuEnvironment,Gold_1_Master

Arguments:
    --build DIR      folder with IAmFish.apk and IAmFish.main.obb (default: runtime builds/android/current)
    --shots LIST     seconds after launch at which a screenshot is taken
    --press LIST     seconds after launch at which the controller's A button is pressed
    --touch LIST     what fingers do: SECOND:tap:X:Y or SECOND:drag:X1:Y1:X2:Y2:MS, separated by commas. X and Y are
                     parts of the screen from its top left corner, from 0 to 1
    --tilt LIST      SECOND:X:Y:Z readings of the emulator's accelerometer in m/s2. Flat is 0:0:9.8, upright 0:9.8:0
    --serial ID      use this connected phone instead of the emulator. Nothing else may choose a phone: without this
                     option the script talks to emulators only. On a phone only the game's own log is read, the
                     phone's log is not cleared, and pictures are taken only while the game is in front.
                     The game is closed at the end
    --memory MIB     memory of the emulator, for the behaviour of a small phone. Pictures and meshes on the graphics
                     chip lie outside of it, in this computer, so a phone needs more than the emulator shows
    --skip-install   run the version already installed
    --arguments S    player arguments, such as -iamfish-player-probe
    --scenes LIST    open these scenes directly with the game's smoke runner, which quits at the end. Frames
                     are saved all the time, since each scene stays only a few seconds.

Environment:
    ANDROID_SDK_ROOT  default ~/Android/Sdk (holds emulator/ and the AVD named `iamfish`)

Output:
    outputs/android_emulator/<timestamp>/{logcat.txt,shot_<s>.png and memory_<s>.txt, or frame_<n>.png,report.json}; exit 1 on a crash, an
    unmounted OBB or any managed exception.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "com.example.iamfishport"
ACTIVITY = f"{PACKAGE}/com.unity3d.player.UnityPlayerActivity"
AVD = "iamfish"
SETTLE_SECONDS = 30
SCENE_LOADED = "SceneSuccessfullyLoaded"
DEFAULT_BUILD = Path.home() / "source/iamfish-runtime/builds/android/current"
OBB_DIR = f"/data/media/0/Android/obb/{PACKAGE}"
OBB_NAME = f"main.1.{PACKAGE}.obb"
PRESS = ["shell", "input", "gamepad", "keyevent", "KEYCODE_BUTTON_A"]
EXCEPTION = re.compile(r"E/Unity\s*\(\s*\d+\): (\w*(?:Exception|Error): .*)")
CRASH = re.compile(r"Fatal signal|FATAL EXCEPTION|has died|CRASH")


def adb(*args: str, check: bool = True, binary: bool = False):
    done = subprocess.run(["adb", *args], capture_output=True, text=not binary, check=False)
    if check and done.returncode != 0:
        raise RuntimeError(f"adb {' '.join(args)} failed: {done.stderr or done.stdout}")
    return done.stdout


def emulator_serial() -> str:
    """The running emulator, or the name that the first one gets. Never a phone, even if it is the only device."""
    lines = adb("devices", check=False).splitlines()[1:]
    names = [line.split()[0] for line in lines if line.startswith("emulator-")]
    return names[0] if names else "emulator-5554"


def on_phone() -> bool:
    return not os.environ.get("ANDROID_SERIAL", "emulator-").startswith("emulator-")


def in_front() -> bool:
    """The game has the focus. An open notification shade takes it while the game stays the active app."""
    return focused(adb("shell", "dumpsys window | grep mCurrentFocus", check=False))


def focused(text: str) -> bool:
    lines = [line for line in text.splitlines() if "mCurrentFocus" in line and "=null" not in line]
    return bool(lines) and all(f" {PACKAGE}/" in line for line in lines)


def booted() -> bool:
    return adb("shell", "getprop", "sys.boot_completed", check=False).strip() == "1"


def emulator_command(sdk: Path, memory: int, display: str) -> list[str]:
    """Without a display the emulator cannot draw, so it then gets a virtual one that lives as long as it does."""
    virtual = [] if display else ["xvfb-run", "-a"]
    sized = ["-memory", str(memory)] if memory else []
    return [*virtual, str(sdk / "emulator/emulator"), "-avd", AVD, "-gpu", "host", "-no-audio", "-no-boot-anim",
            "-no-snapshot", "-no-window", *sized]


def start_emulator(output: Path, memory: int = 0) -> None:
    if booted():
        if memory:
            raise RuntimeError("--memory needs a new start, but an emulator runs already")
        return
    sdk = Path(os.environ.get("ANDROID_SDK_ROOT", Path.home() / "Android/Sdk"))
    with (output / "emulator.log").open("w") as log:
        subprocess.Popen(emulator_command(sdk, memory, os.environ.get("DISPLAY", "")), stdout=log, stderr=log,
                         start_new_session=True)
    deadline = time.monotonic() + 240
    while not booted():
        if time.monotonic() > deadline:
            raise RuntimeError(f"emulator did not boot; see {output / 'emulator.log'}")
        time.sleep(3)
    # Android starts its own apps now and loses a game that is opened in the first seconds.
    time.sleep(SETTLE_SECONDS)


def install_data_on_phone(obb: Path) -> None:
    target = f"/sdcard/Android/obb/{PACKAGE}/{OBB_NAME}"
    adb("shell", "mkdir", "-p", f"/sdcard/Android/obb/{PACKAGE}")
    adb("push", str(obb), target)
    if int(adb("shell", "stat", "-c", "%s", target)) != obb.stat().st_size:
        raise RuntimeError("the game data did not arrive whole on the phone")


def install(build: Path) -> None:
    obb = build / "IAmFish.main.obb"
    adb("install", "-r", "-g", str(build / "IAmFish.apk"))
    if on_phone():
        install_data_on_phone(obb)
        return
    adb("root")
    adb("wait-for-device")
    adb("push", str(obb), "/data/local/tmp/game.obb")
    owner = adb("shell", "stat", "-c", "%u", f"/data/data/{PACKAGE}").strip()
    target = f"{OBB_DIR}/{OBB_NAME}"
    adb("shell", f"mkdir -p {OBB_DIR} && mv /data/local/tmp/game.obb {target} && "
                 f"chown -R {owner}:ext_obb_rw {OBB_DIR} && chmod 660 {target} && restorecon -R {OBB_DIR}")
    size = int(adb("shell", "stat", "-c", "%s", target))
    if size != obb.stat().st_size:
        raise RuntimeError(f"OBB on the device has {size} bytes, expected {obb.stat().st_size}")


def alive() -> bool:
    return bool(adb("shell", "pidof", PACKAGE, check=False).strip())


def touch_command(kind: str, values: list[str], size: tuple[int, int]) -> list[str]:
    """The adb command of one touch. Raises ValueError when it is not a tap or a drag inside the screen."""
    parts = {"tap": 2, "drag": 4}.get(kind)
    if parts is None or len(values) != (parts if kind == "tap" else parts + 1):
        raise ValueError(f"not a touch: {kind}:{':'.join(values)}")
    places = [float(value) for value in values[:parts]]
    if not all(0 <= place <= 1 for place in places):
        raise ValueError(f"outside the screen: {places}")
    points = [str(round(place * size[index % 2])) for index, place in enumerate(places)]
    return ["shell", "input", "touchscreen", "tap" if kind == "tap" else "swipe", *points, *values[parts:]]


def finger_steps(touches: str, tilts: str, size: tuple[int, int]) -> list[tuple[float, list[str]]]:
    """Seconds and adb commands of --touch and --tilt."""
    steps = []
    for item in filter(None, touches.split(",")):
        second, kind, *values = item.split(":")
        steps.append((float(second), touch_command(kind, values, size)))
    for item in filter(None, tilts.split(",")):
        second, *axes = item.split(":")
        steps.append((float(second), ["emu", "sensor", "set", "acceleration", ":".join(str(float(axis)) for axis in axes)]))
    return steps


def screen_size() -> tuple[int, int]:
    """Width and height as the game sees them, always landscape."""
    sides = sorted(int(side) for side in re.findall(r"(\d+)x(\d+)", adb("shell", "wm", "size"))[-1])
    return sides[1], sides[0]


def timed_shots(output: Path, shots: list[int], steps: list[tuple[float, list[str]]]) -> None:
    started = time.monotonic()
    timeline = [(shot, None) for shot in shots] + steps
    for second, step in sorted(timeline, key=lambda item: item[0]):
        time.sleep(max(0.0, second - (time.monotonic() - started)))
        if on_phone() and not in_front():
            print(f"second {second}: the game is not in front, skipped", file=sys.stderr)
            continue
        if step is not None:
            adb(*step)
            continue
        (output / f"shot_{second}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))
        (output / f"memory_{second}.txt").write_text(adb("shell", "dumpsys", "meminfo", PACKAGE, check=False))


def frames_until_exit(output: Path, limit: int = 600) -> None:
    deadline = time.monotonic() + limit
    number = 0
    time.sleep(3)
    while alive() and time.monotonic() < deadline:
        number += 1
        (output / f"frame_{number:03d}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))
        time.sleep(0.4)


def run(output: Path, shots: list[int], scenes: str, steps: list[tuple[float, list[str]]], arguments: str = "") -> bool:
    """Launch the game and take the screenshots. Returns whether it ended as expected."""
    extra = f" -e unity '-iamfish-smoke-test -iamfish-smoke-scenes={scenes}'" if scenes else ""
    if arguments and not scenes:
        extra = f" -e unity {shlex.quote(arguments)}"
    adb("shell", "am", "force-stop", PACKAGE)
    command = ["adb", "logcat", "-v", "time"]
    if on_phone():
        owner = re.search(r"uid:(\d+)", adb("shell", "pm", "list", "packages", "-U", PACKAGE))[1]
        command += ["-T", "1", f"--uid={owner}"]
    else:
        adb("logcat", "-G", "16M")
        adb("logcat", "-c", check=False)
    with (output / "logcat.txt").open("w") as log:
        logger = subprocess.Popen(command, stdout=log, stderr=log)
        try:
            adb("shell", f"am start -n {ACTIVITY}{extra}")
            if scenes:
                frames_until_exit(output)
                return "[SmokeTest] SUMMARY" in (output / "logcat.txt").read_text(errors="replace")
            timed_shots(output, shots, steps)
            return alive()
        finally:
            logger.terminate()
            logger.wait()
            if on_phone():
                adb("shell", "am", "force-stop", PACKAGE, check=False)


def before_exit(text: str) -> str:
    """Drop what follows the smoke summary: closing the player crashes in the ARM translator."""
    return text.partition("[SmokeTest] SUMMARY")[0]


def summarize(text: str, alive: bool, own_log_only: bool = False) -> dict:
    """The verdict. Android itself logs the mounted data file, so the game's own log cannot tell (None)."""
    text = before_exit(text)
    exceptions = collections.Counter(match.strip() for match in EXCEPTION.findall(text))
    crashes = [line for line in text.splitlines() if CRASH.search(line) and PACKAGE in line]
    # A release build does not log the mounted file; a loaded scene comes out of it.
    mounted = OBB_NAME in text or SCENE_LOADED in text or (None if own_log_only else False)
    passed = alive and mounted is not False and not exceptions and not crashes
    return {"status": "PASSED" if passed else "FAILED", "alive": alive, "obb_mounted": mounted,
            "crashes": crashes[:20], "exceptions": dict(exceptions.most_common(40))}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Android build on the local emulator.")
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--shots", default="30,60,120")
    parser.add_argument("--press", default="")
    parser.add_argument("--touch", default="")
    parser.add_argument("--tilt", default="")
    parser.add_argument("--serial", default="")
    parser.add_argument("--arguments", default="")
    parser.add_argument("--memory", type=int, default=0)
    parser.add_argument("--skip-install", action="store_true")
    parser.add_argument("--scenes", default="")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    shots = sorted(int(value) for value in args.shots.split(","))
    output = ROOT / "outputs/android_emulator" / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    output.mkdir(parents=True)
    os.environ["ANDROID_SERIAL"] = args.serial or emulator_serial()
    if not args.serial:
        start_emulator(output, args.memory)
    if not args.skip_install:
        install(args.build)
    steps = [(float(value), PRESS) for value in args.press.split(",") if value]
    if args.touch or args.tilt:
        steps += finger_steps(args.touch, args.tilt, screen_size())
    finished = run(output, shots, args.scenes, steps, args.arguments)
    report = summarize((output / "logcat.txt").read_text(errors="replace"), finished, on_phone())
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1)[:4000])
    print(output)
    return 0 if report["status"] == "PASSED" else 1


if __name__ == "__main__":
    sys.exit(main())
