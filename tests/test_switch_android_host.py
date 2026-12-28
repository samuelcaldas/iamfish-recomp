"""Host tests for the Switch Android layer's pure C modules and JNI table.

Compiles the C drivers in tests/test_switch_android_host_*.c with the host C compiler, with
-Werror, and runs them. Skips when no C compiler is installed. Binaries go to a temporary
directory; nothing is written into the repository.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
ANDROID_SRC = ROOT / "switch" / "source" / "android"
INCLUDE = ROOT / "switch" / "include"

# Modules that need no libnx or newlib: everything except threads, libc and libandroid glue.
PURE_SOURCES = [
    "android_boot.c",
    "android_dl.c",
    "android_errno.c",
    "android_jni_calls.c",
    "android_jni_env.c",
    "android_jni_handles.c",
    "android_jni_natives.c",
    "android_jni_served.c",
    "android_log.c",
    "android_paths.c",
    "android_stat.c",
]
DRIVERS = ["pure", "jni"]


def host_compiler() -> str | None:
    return shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")


class HostDriverTest(unittest.TestCase):
    def setUp(self) -> None:
        self.compiler = host_compiler()
        if self.compiler is None:
            self.skipTest("no host C compiler installed")

    def build_driver(self, driver: str, output_dir: Path) -> Path:
        binary = output_dir / driver
        sources = [str(ANDROID_SRC / name) for name in PURE_SOURCES]
        command = [
            self.compiler, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
            f"-I{INCLUDE}", f"-I{ANDROID_SRC}",
            str(TESTS / "test_switch_android_host_stubs.c"),
            str(TESTS / f"test_switch_android_host_{driver}.c"),
            *sources, "-o", str(binary),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, f"compile failed:\n{result.stderr}")
        return binary

    def test_pure_modules_and_jni_table_pass_their_checks(self) -> None:
        with tempfile.TemporaryDirectory(prefix="iamfish-android-host-") as tmp:
            for driver in DRIVERS:
                with self.subTest(driver=driver):
                    binary = self.build_driver(driver, Path(tmp))
                    result = subprocess.run([str(binary)], capture_output=True, text=True, check=False)
                    self.assertEqual(result.returncode, 0,
                                     f"{driver} checks failed:\n{result.stdout}{result.stderr}")

    def test_jni_table_has_every_slot_bound(self) -> None:
        header = (ANDROID_SRC / "android_jni.h").read_text(encoding="utf-8")
        self.assertIn("#define JNI_SLOT_COUNT 233", header)


if __name__ == "__main__":
    sys.exit(unittest.main())
