#!/usr/bin/env python3
"""Every Android constant written by hand in the Switch layer must equal the one in the NDK headers.

Skips when the Unity editor's NDK is not installed. Example: python3 -m unittest tests.test_switch_bionic_constants
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID_SRC = ROOT / "switch/source/android"
EDITOR = Path(os.environ.get("UNITY_EDITOR_DATA", Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data"))
CLANG = EDITOR / "PlaybackEngines/AndroidPlayer/NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/clang"
DEFINITION = re.compile(r"^#define (BIONIC_|ANDROID_ERR_|SYSCALL_|FUTEX_)(\w+) (\(.*\)|\S+)", re.MULTILINE)
HEADERS = ("dirent.h", "errno.h", "fcntl.h", "linux/futex.h", "pthread.h", "sched.h", "signal.h", "stdio.h",
           "sys/mman.h", "sys/socket.h", "sys/stat.h", "sys/syscall.h", "time.h", "unistd.h")
NOT_IN_HEADERS = {
    "BIONIC_FILE_SIZE",  # private in bionic; the size is checked by test_switch_android_host
    "BIONIC_STATIC_RECURSIVE",  # part of an initializer
    "BIONIC_MAP_FAILED",  # a pointer, which a static assertion cannot compare
}


def official_name(prefix: str, name: str) -> str:
    if prefix == "ANDROID_ERR_":
        return "E" + name
    if prefix == "SYSCALL_":
        return "__NR_" + name.lower()
    if prefix == "FUTEX_":
        return "FUTEX_" + name
    return "_" + name if name.startswith("SC_") else name


def definitions() -> dict[str, tuple[str, str]]:
    """Our name -> (official name, our value)."""
    found = {}
    for source in sorted(ANDROID_SRC.glob("*.[ch]")):
        for prefix, name, value in DEFINITION.findall(source.read_text(encoding="utf-8")):
            if prefix + name not in NOT_IN_HEADERS:
                found[prefix + name] = (official_name(prefix, name), value)
    return found


@unittest.skipUnless(CLANG.is_file(), "the Unity editor's NDK is not installed")
class BionicConstantsTest(unittest.TestCase):
    def test_values_match_the_ndk(self) -> None:
        known = definitions()
        self.assertGreater(len(known), 30)
        lines = ["#define _GNU_SOURCE", *(f"#include <{header}>" for header in HEADERS)]
        lines += [f'_Static_assert((long)({official}) == (long)({value}), "{ours}");'
                  for ours, (official, value) in known.items()]
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "constants.c"
            source.write_text("\n".join(lines) + "\n", encoding="utf-8")
            done = subprocess.run([str(CLANG), "--target=aarch64-linux-android29", "-fsyntax-only",
                                   "-ferror-limit=0", str(source)], capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
