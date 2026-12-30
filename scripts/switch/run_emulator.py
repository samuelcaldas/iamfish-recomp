#!/usr/bin/env python3
"""Run the Switch .nro in the Ryujinx emulator and keep its log, the game log and screenshots.

Purpose:
    Boot gate for the Switch build without a console. The emulator runs in Docker with no network, as the
    current user, and sees only the runtime folder below and the .nro. Homebrew only: no keys or firmware.

Usage:
    .venv/bin/python scripts/switch/run_emulator.py [--nro FILE] [--sd DIR] [--seconds 60] [--shots 10,30,55]
        [--keys 240:Z,250:Down] [--after TEXT --then-shots 5,20 --then-keys 10:p] [--arguments "-iamfish-smoke-test -iamfish-smoke-scenes=Gold_1_Master"]

Arguments:
    --nro FILE      homebrew to run (default: build/switch/iamfish.nro)
    --sd DIR        SD card root, holding switch/iamfish (default: ~/source/iamfish-runtime/switch/sd)
    --seconds N     stop the emulator after N seconds
    --shots LIST    seconds after launch at which a screenshot is taken
    --keys LIST     SECOND:KEY pairs of the emulator's keyboard pad (Z is A, X is B, arrows are the cross, W A S D the
                    left stick, I J K L the right stick, Q and O the triggers, E and U L and R, C is X, V is Y, P is +, M is -). SECOND:KEY:HOLD holds it for HOLD seconds
    --after TEXT    wait for this text in the game log, at most until --seconds, then do --then-shots and --then-keys.
                    Loading times change by minutes between runs, so use this for anything inside a level
    --touch LIST    one finger, as SECOND:X:Y for a tap or SECOND:X1:Y1:X2:Y2:HOLD for a drag that then stays HOLD seconds.
                    Places are pixels of the 1280x720 screen. The emulator takes its mouse as the finger
    --then-shots, --then-keys, --then-touch   as --shots, --keys and --touch, with seconds counted from that line. The run ends 5 s after the last
    --arguments S   player arguments, written to switch/iamfish/arguments.txt for this run only
    --fast          without the debugger, which slows every instruction. Use it to measure speed; no threads.txt
    --docked        run as on the television (1920x1080); without it, handheld (1280x720)
    --debug         also print the emulator's debug messages

Environment:
    IAMFISH_DOCKER_CONTEXT   default docker-dev

Output:
    outputs/switch_emulator/<timestamp>/{emulator.log,iamfish.log,shot_<s>.png,report.json}, plus crash.txt with
    function names after a crash,
    trace.txt with who asked for something that failed,
    or threads.txt with where every thread was at the end
    Exit 0 when the game wrote its log and the emulator reported no crash, 1 otherwise, 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "switch"))

import symbolize  # noqa: E402

RUNTIME = Path.home() / "source/iamfish-runtime/switch"
IMAGE = "iamfish-switch-emulator:latest"
ARGUMENTS = Path("switch/iamfish/arguments.txt")
GAME_LOG = Path("switch/iamfish/iamfish.log")
GPU = Path("/dev/dri/renderD128")
KEY_HOLD_SECONDS = 0.5
FOCUS = "xdotool search --onlyvisible --name Ryujinx windowfocus >>/out/keys.log 2>&1; xdotool getwindowfocus getwindowname >>/out/keys.log 2>&1"
KEY_ITEM = re.compile(r"(\d+(?:\.\d+)?):([A-Za-z0-9_]+)(?::(\d+(?:\.\d+)?))?")
THREAD_SCRIPT = ROOT / "scripts/switch/dump_threads.py"
CRASH = re.compile(r"Unhandled exception|Guest stack trace|Invalid memory access|InvalidMemoryRegion"
                   r"|Undefined instruction|Break\(|Break hit|Aborted|Segmentation fault|stack smashing", re.IGNORECASE)


def crash_lines(text: str) -> list[str]:
    """Emulator log lines that mean the guest or the emulator died. The thread dump at the end reads bad addresses."""
    text = text.partition("GDB client connected")[0]
    return [line for line in text.splitlines() if CRASH.search(line)]


def shot_events(shots: list[int], prefix: str = "shot_") -> list[tuple[float, str]]:
    return [(shot, f"import -window root /out/{prefix}{shot}.png || true") for shot in shots]


def steps_after(text: str, events: list[tuple[float, str]], limit: int) -> list[str]:
    """Shell lines that wait for a text in the game log and then run events counted from that moment."""
    if not text:
        return []
    found = f"grep -qF -- {shlex.quote(text)} /data/sdcard/{GAME_LOG}"
    last = max((moment for moment, _ in events), default=0)
    return [f'while ! {found} && [ $(( $(date +%s) - ${{start%.*}} )) -lt {limit} ]; do sleep 1; done',
            f"{found} && touch /out/text_found", "start=$(date +%s.%N)",
            *(f"until_second {moment}; {command}" for moment, command in sorted(events)), f"until_second {last + 5}"]


def key_events(text: str) -> list[tuple[float, str]]:
    """Commands for "SECOND:KEY[:HOLD]" items; raises ValueError on anything else."""
    events = []
    for item in filter(None, text.split(",")):
        match = KEY_ITEM.fullmatch(item)
        if match is None:
            raise ValueError(f"bad key item: {item}")
        moment, key, hold = float(match[1]), match[2], float(match[3] or KEY_HOLD_SECONDS)
        # Without a window manager nothing has the focus until asked.
        events.append((moment, f"{FOCUS}; xdotool keydown {key}"))
        events.append((moment + hold, f"xdotool keyup {key}"))
    return events


def touch_events(text: str) -> list[tuple[float, str]]:
    """Shell commands of the finger. Raises ValueError for an item that is neither a tap nor a drag."""
    events = []
    for item in filter(None, text.split(",")):
        numbers = [float(value) for value in item.split(":")]
        if len(numbers) not in (3, 6):
            raise ValueError(f"not a touch: {item}")
        moment, *places = numbers
        start = f"{places[0]:.0f} {places[1]:.0f}"
        events.append((moment, f"{FOCUS}; xdotool mousemove {start}; sleep 0.2; xdotool mousedown 1"))
        if len(places) == 2:
            events.append((moment + KEY_HOLD_SECONDS, "xdotool mouseup 1"))
            continue
        events.append((moment + KEY_HOLD_SECONDS, f"xdotool mousemove {places[2]:.0f} {places[3]:.0f}"))
        events.append((moment + KEY_HOLD_SECONDS + places[4], "xdotool mouseup 1"))
    return events


def bind_letters(config: Path) -> None:
    """Put + and - on the P and M keys: the emulator does not recognise its own default keys for them."""
    if not config.is_file():
        return
    settings = json.loads(config.read_text(encoding="utf-8"))
    for pad in settings.get("input_config", []):
        pad["right_joycon"]["button_plus"] = "P"
        pad["left_joycon"]["button_minus"] = "M"
    config.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def container_script(seconds: int, events: list[tuple[float, str]], debug: bool, text: str = "",
                     later: list[tuple[float, str]] | None = None, threads: bool = True, docked: bool = False) -> str:
    """Shell run inside the container: virtual screen, emulator, timed keys and screenshots, stop."""
    flags = ("--enable-gdb-stub" if threads else "") + (" --enable-debug-logs" if debug else "")
    flags += "" if docked else " --disable-docked-mode"
    lines = [
        "Xvfb :7 -screen 0 1280x720x24 >/dev/null 2>&1 &",
        "export DISPLAY=:7; sleep 2; cd /tmp",
        "cp /app/game.nro /tmp/game.nro  # the emulator opens the file for writing",
        f"Ryujinx --no-gui --root-data-dir /data --disable-file-logging {flags} /tmp/game.nro >/out/emulator.log 2>&1 &",
        "game=$!; start=$(date +%s.%N)",
        'until_second() { sleep "$(echo "$1 $start $(date +%s.%N)" | awk \'{t=$1+$2-$3; print (t>0?t:0)}\')"; }',
    ]
    for moment, command in sorted(event for event in events if event[0] < seconds):
        lines.append(f"until_second {moment}; {command}")
    lines.extend(steps_after(text, later or [], seconds) or [f"until_second {seconds}"])
    lines.append("kill -0 $game 2>/dev/null && echo alive >/out/alive")
    lines.append(f'[ -e /out/alive ] && {str(threads).lower()} && timeout 60 gdb-multiarch -batch -ex "set architecture aarch64" '
                 '-ex "target remote :55555" -x /app/dump_threads.py >/out/threads.raw 2>&1')
    lines.append("kill $game 2>/dev/null; sleep 2; kill -9 $game 2>/dev/null; true")
    return "\n".join(lines)


def docker_command(nro: Path, sd_root: Path, out: Path, script: str) -> list[str]:
    context = os.environ.get("IAMFISH_DOCKER_CONTEXT", "docker-dev")
    command = ["docker", "--context", context, "run", "--rm", "--init", "--network", "none", "--shm-size", "8g",
               "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/data", "-e", "XDG_RUNTIME_DIR=/tmp",
               "-v", f"{RUNTIME / 'emulator'}:/data", "-v", f"{sd_root}:/data/sdcard",
               "-v", f"{nro}:/app/game.nro:ro", "-v", f"{out}:/out",
               "-v", f"{THREAD_SCRIPT}:/app/dump_threads.py:ro"]
    if GPU.exists():
        # The virtual screen has no DRI3, so without this Mesa hides the card and the emulator draws on the CPU.
        command += ["--device", str(GPU), "--group-add", str(GPU.stat().st_gid), "-e", "MESA_VK_WSI_DEBUG=sw"]
    return [*command, IMAGE, "bash", "-c", script]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def whole_numbers(text: str) -> list[int]:
    return [int(item) for item in text.split(",") if item]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Switch .nro in the emulator.")
    parser.add_argument("--nro", type=Path, default=ROOT / "build/switch/iamfish.nro")
    parser.add_argument("--sd", type=Path, default=RUNTIME / "sd")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--shots", default="10,30,55")
    parser.add_argument("--keys", default="")
    parser.add_argument("--after", default="")
    parser.add_argument("--then-shots", default="")
    parser.add_argument("--then-keys", default="")
    parser.add_argument("--touch", default="")
    parser.add_argument("--then-touch", default="")
    parser.add_argument("--arguments", default="")
    parser.add_argument("--fast", action="store_true")
    parser.add_argument("--docked", action="store_true")
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.nro.is_file() or not args.sd.is_dir():
        print(f"[run_emulator] missing {args.nro} or {args.sd}", file=sys.stderr)
        return 2
    out = ROOT / "outputs/switch_emulator" / datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out.mkdir(parents=True)
    (RUNTIME / "emulator/sdcard").mkdir(parents=True, exist_ok=True)
    bind_letters(RUNTIME / "emulator/Config.json")
    game_log = args.sd / GAME_LOG
    game_log.unlink(missing_ok=True)
    for frame in game_log.parent.glob("gl_frame_*.txt"):
        frame.unlink()
    events = shot_events(whole_numbers(args.shots)) + key_events(args.keys) + touch_events(args.touch)
    later = shot_events(whole_numbers(args.then_shots), "shot_then_") + key_events(args.then_keys) + touch_events(args.then_touch)
    script = container_script(args.seconds, events, args.debug, args.after, later, not args.fast, args.docked)
    longest = args.seconds + int(max((moment for moment, _ in later), default=0))
    arguments = args.sd / ARGUMENTS
    arguments.write_text(args.arguments, encoding="utf-8")
    command = docker_command(args.nro.resolve(), args.sd.resolve(), out, script)
    print(f"[run_emulator] {shlex.join(command[:6])} ... ({args.seconds} s)")
    try:
        subprocess.run(command, check=False, timeout=longest + 120)
    finally:
        arguments.unlink(missing_ok=True)

    game_text = read_text(game_log)
    (out / "iamfish.log").write_text(game_text, encoding="utf-8")
    for frame in game_log.parent.glob("gl_frame_*.txt"):
        shutil.move(frame, out / frame.name)
    emulator_text = read_text(out / "emulator.log")
    crashes = crash_lines(emulator_text)
    if crashes:
        names = symbolize.symbolize(game_text, emulator_text)
        (out / "crash.txt").write_text("\n".join(names) + "\n", encoding="utf-8")
    if "trace: 0x" in game_text:
        traced = "\n".join(line for line in game_text.splitlines() if " trace: " in line)
        named = symbolize.name_threads(game_text, emulator_text, traced)
        (out / "trace.txt").write_text(named, encoding="utf-8")
    if (out / "threads.raw").exists():
        named = symbolize.name_threads(game_text, emulator_text, read_text(out / "threads.raw"))
        (out / "threads.txt").write_text(named, encoding="utf-8")
    report = {"nro": str(args.nro), "alive_at_end": (out / "alive").exists(),
              "game_log_lines": len(game_text.splitlines()), "crashes": crashes[:20]}
    report["text_found"] = not args.after or (out / "text_found").exists()
    report["passed"] = bool(game_text) and not crashes and report["alive_at_end"] and report["text_found"]
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[run_emulator] passed={report['passed']} alive={report['alive_at_end']} "
          f"game log lines={report['game_log_lines']} crashes={len(crashes)}\n[run_emulator] {out}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
