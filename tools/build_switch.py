#!/usr/bin/env python3
"""Build the Nintendo Switch homebrew .nro (build/switch/iamfish.nro).

Uses a local devkitPro when DEVKITPRO is set. Otherwise it builds through the
iamfish-switch Docker image (docker-dev context), building the image first when missing.

Args: none. Env: DEVKITPRO (optional), IAMFISH_DOCKER_CONTEXT (default docker-dev).
Output: build/switch/iamfish.nro and the make log under generated/logs/build_switch_<timestamp>.log.
Example: python3 tools/build_switch.py
"""

from __future__ import annotations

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


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    log_path = LOG_DIR / f"build_switch_{stamp}.log"
    context = os.environ.get("IAMFISH_DOCKER_CONTEXT", "docker-dev")
    if os.environ.get("DEVKITPRO"):
        print("[build_switch] using local devkitPro")
        rc = run_native(log_path)
    else:
        print(f"[build_switch] DEVKITPRO unset, building in Docker image {IMAGE_TAG} (context={context})")
        rc = run_in_docker(context, log_path)
    if rc != 0:
        print(f"[build_switch] build failed (log: {log_path})", file=sys.stderr)
        return rc
    print(f"[build_switch] {NRO_PATH}")
    print(f"[build_switch] log: {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
