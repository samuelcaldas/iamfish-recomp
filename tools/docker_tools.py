#!/usr/bin/env python3
"""Build and verify Docker toolchains for iamfish (unity, extract, android, switch)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCKER_DIR = ROOT / "docker"

# Images whose Dockerfile only needs its own folder get a narrow build context, so the
# game binaries and generated assets under the repo root are never sent to the daemon.
NARROW_CONTEXT = {"switch", "switch-emulator"}

TARGETS = {
    "unity": ("iamfish-unity:2020.3.9f1", DOCKER_DIR / "Dockerfile.unity"),
    "extract": ("iamfish-extract:latest", DOCKER_DIR / "Dockerfile.extract"),
    "android": ("iamfish-android:latest", DOCKER_DIR / "Dockerfile.android"),
    "switch": ("iamfish-switch:latest", DOCKER_DIR / "Dockerfile.switch"),
    "switch-emulator": ("iamfish-switch-emulator:latest", DOCKER_DIR / "Dockerfile.switch-emulator"),
}


def build_image(name: str, context: str) -> int:
    tag, dockerfile = TARGETS[name]
    if name == "unity":
        prefix = ["docker", "--context", context]
        endpoint = subprocess.check_output(
            ["docker", "context", "inspect", context, "--format", "{{.Endpoints.docker.Host}}"],
            text=True).strip()
        if endpoint.startswith("unix://"):
            directory = Path(subprocess.check_output(
                [*prefix, "info", "--format", "{{.DockerRootDir}}"], text=True).strip())
            if not directory.is_dir() or directory.stat().st_dev == Path("/").stat().st_dev:
                print("Refusing Unity image build on root disk or unknown storage", file=sys.stderr)
                return 3
    build_root = DOCKER_DIR if name in NARROW_CONTEXT else ROOT
    cmd = ["docker", "--context", context, "build", "-t", tag, "-f", str(dockerfile), str(build_root)]
    print(f"[docker_tools] building {tag} from {dockerfile.name} (context={context})")
    return subprocess.call(cmd)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build iamfish Docker toolchain images.")
    parser.add_argument("targets", nargs="+", choices=[*TARGETS.keys(), "all"], help="Target image(s) to build")
    parser.add_argument("--context", default="docker-dev", help="Docker context (default: docker-dev)")
    args = parser.parse_args()

    selected = list(TARGETS.keys()) if "all" in args.targets else args.targets
    for name in selected:
        rc = build_image(name, args.context)
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
