"""Host tests for the Switch Android layer's pure C modules and JNI table.

Compiles the C drivers in DRIVERS with the host C compiler, with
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
    "../game/game_pad_android.c",
    "android_archive.c",
    "android_boot.c",
    "android_dl.c",
    "android_errno.c",
    "android_java_audio.c",
    "android_java_display.c",
    "android_java_files.c",
    "android_java_input.c",
    "android_java_language.c",
    "android_java_looper.c",
    "android_java_package.c",
    "android_java_preferences.c",
    "android_java_proxy.c",
    "android_jni_arrays.c",
    "android_jni_calls.c",
    "android_jni_env.c",
    "android_jni_handles.c",
    "android_jni_locals.c",
    "android_jni_natives.c",
    "android_jni_served.c",
    "android_log.c",
    "android_memory_meter.c",
    "android_package.c",
    "android_parts.c",
    "android_read_cache.c",
    "android_read_heads.c",
    "android_read_meter.c",
    "android_read_trace.c",
    "android_paths.c",
    "android_sensors.c",
    "android_stat.c",
    "android_system_files.c",
    "android_thread_cores.c",
    "android_touch.c",
    "android_vm.c",
]
DRIVERS = ["android_host_pure", "android_host_jni", "android_java", "android_vm", "android_devices"]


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
            "-D_GNU_SOURCE", "-pthread",
            f"-I{INCLUDE}", f"-I{ANDROID_SRC}", f"-I{ANDROID_SRC.parent / 'game'}",
            str(TESTS / "test_switch_android_host_stubs.c"),
            str(TESTS / f"test_switch_{driver}.c"),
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
