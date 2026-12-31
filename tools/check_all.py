#!/usr/bin/env python3
"""Run all static verification checks.

The checks use the project .venv (requirements.txt) when it exists, whichever Python starts this file.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT / ".venv" / "bin" / "python"


def checks_python() -> str:
    if VENV_PYTHON.is_file():
        return str(VENV_PYTHON)
    return sys.executable


def main() -> int:
    python = checks_python()
    checks = [
        [python, "-m", "unittest", "tests.test_unity_storage"],
        [python, str(ROOT / "tools" / "check_platform_header.py")],
        [python, "-m", "unittest", "discover", "-s", str(ROOT / "tests"),
         "-p", "test_urp_*.py"],
        [python, "-m", "unittest", "discover", "-s", str(ROOT / "tests"),
         "-p", "test_switch*.py"],
        [python, "-m", "unittest", "tests.test_run_android_emulator", "tests.test_wwise_convert", "tests.test_game_audio", "tests.test_install_game_audio", "tests.test_vfx_tools", "tests.test_particle_fallbacks", "tests.test_android_lightmaps", "tests.test_survey_merging", "tests.test_bake_occlusion", "tests.test_build_unity_android"],
    ]
    for cmd in checks:
        subprocess.run(cmd, check=True)
    print("[check_all] ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
