#!/usr/bin/env python3
"""Build Android native libraries using ANDROID_NDK_HOME."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ndk = os.environ.get("ANDROID_NDK_HOME")
    if not ndk:
        print("ANDROID_NDK_HOME is not set.", file=sys.stderr)
        return 1

    toolchain = Path(ndk) / "build" / "cmake" / "android.toolchain.cmake"
    if not toolchain.exists():
        print(f"Toolchain not found: {toolchain}", file=sys.stderr)
        return 1

    for abi in ("arm64-v8a", "armeabi-v7a"):
        build_dir = ROOT / "build" / "android" / abi
        build_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "cmake",
                "-S", str(ROOT / "android"),
                "-B", str(build_dir),
                f"-DCMAKE_TOOLCHAIN_FILE={toolchain}",
                f"-DANDROID_ABI={abi}",
                "-DANDROID_PLATFORM=android-24",
            ],
            check=True,
        )
        subprocess.run(["cmake", "--build", str(build_dir), "--parallel"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
