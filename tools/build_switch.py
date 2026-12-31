#!/usr/bin/env python3
"""Build the Nintendo Switch homebrew .nro (build/switch/iamfish.nro).

Uses a local devkitPro when DEVKITPRO is set. Otherwise it builds through the
iamfish-switch Docker image (docker-dev context), building the image first when missing.

By default only the .nro is built. From the original game it needs only the program, for the icon. The whole Switch edition is one command more:

  --sd [DIR]   also put the .nro and the last Android build into an SD card folder
               (default ~/source/iamfish-runtime/switch/sd; saves on it are kept). See scripts/switch/assemble_sd.py.
  --all        first make a new Android build of every scene, then the .nro and the SD card folder.
               The Android build has no Switch code: the .nro loads its libraries and imitates Android.

Env: DEVKITPRO (optional), IAMFISH_DOCKER_CONTEXT (default docker-dev).
Output: build/switch/iamfish.nro and the make log under generated/logs/build_switch_<timestamp>.log.
Example: python3 tools/build_switch.py --all
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SWITCH_DIR = ROOT / "switch"
LOG_DIR = ROOT / "generated" / "logs"
NRO_PATH = ROOT / "build" / "switch" / "iamfish.nro"
IMAGE_TAG = "iamfish-switch:latest"
JOBS = "4"
DEFAULT_SD = Path.home() / "source/iamfish-runtime/switch/sd"
VENV_PYTHON = ROOT / ".venv" / "bin" / "python"
ANDROID_BUILD = [sys.executable, str(ROOT / "scripts/build_unity_android.py"), "--scenes", "all", "--max-obb-gib", "16",
                 "--build-timeout", "43200"]


def run_logged(cmd: list[str], log_path: Path) -> int:
    """Run cmd, echo its output to the console and append it to log_path."""
    with log_path.open("a", encoding="utf-8") as log:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            sys.stdout.write(line)
            log.write(line)
        return proc.wait()


def run_native(log_path: Path) -> int:
    return run_logged(["make", "-C", str(SWITCH_DIR), f"-j{JOBS}"], log_path)


def ensure_image(context: str, log_path: Path) -> int:
    probe = subprocess.call(["docker", "--context", context, "image", "inspect", IMAGE_TAG],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if probe == 0:
        return 0
    print(f"[build_switch] image {IMAGE_TAG} missing, building it")
    return run_logged([sys.executable, str(ROOT / "tools" / "docker_tools.py"), "switch",
                       "--context", context], log_path)


def run_in_docker(context: str, log_path: Path) -> int:
    rc = ensure_image(context, log_path)
    if rc != 0:
        return rc
    uid, gid = os.getuid(), os.getgid()
    cmd = ["docker", "--context", context, "run", "--rm",
           "--user", f"{uid}:{gid}",
           "-e", "DEVKITPRO=/opt/devkitpro",
           "-v", f"{ROOT}:/src",
           "-w", "/src/switch",
           IMAGE_TAG, "make", f"-j{JOBS}"]
    return run_logged(cmd, log_path)


def build_nro(log_path: Path) -> int:
    context = os.environ.get("IAMFISH_DOCKER_CONTEXT", "docker-dev")
    if os.environ.get("DEVKITPRO"):
        print("[build_switch] using local devkitPro")
        return run_native(log_path)
    print(f"[build_switch] DEVKITPRO unset, building in Docker image {IMAGE_TAG} (context={context})")
    return run_in_docker(context, log_path)


def make_icon(log_path: Path) -> int:
    """The game's own icon. A build without it would show a wrong picture in the console's menu, so it stops here."""
    python = str(VENV_PYTHON) if VENV_PYTHON.is_file() else sys.executable
    return run_logged([python, str(ROOT / "scripts/extract_game_icon.py")], log_path)


def assemble_command(sd_root: Path) -> list[str]:
    python = str(VENV_PYTHON) if VENV_PYTHON.is_file() else sys.executable
    return [python, str(ROOT / "scripts/switch/assemble_sd.py"), "--sd", str(sd_root)]


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the Nintendo Switch edition.")
    parser.add_argument("--sd", type=Path, nargs="?", const=DEFAULT_SD)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    if args.all and args.sd is None:
        args.sd = DEFAULT_SD
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"build_switch_{datetime.now():%Y-%m-%d_%H%M%S}.log"
    # The .nro comes first: it takes a minute, and an error there must not wait for hours of Unity.
    steps = [("icon", lambda: make_icon(log_path)), ("nro", lambda: build_nro(log_path))]
    if args.all:
        steps.append(("Android build", lambda: run_logged(ANDROID_BUILD, log_path)))
    if args.sd is not None:
        steps.append(("SD card folder", lambda: run_logged(assemble_command(args.sd), log_path)))
    for name, step in steps:
        code = step()
        if code != 0:
            print(f"[build_switch] {name} failed (log: {log_path})", file=sys.stderr)
            return code
    print(f"[build_switch] {NRO_PATH}")
    print(f"[build_switch] log: {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
