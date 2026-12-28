"""Shared helpers for the Switch loader tests: compile the portable core and run its probes.

Compiling needs a C compiler; the tests call skip_without_compiler() so they skip cleanly without one.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOADER_DIR = ROOT / "switch" / "source" / "loader"
PROBE_DIR = ROOT / "tests" / "switch_loader"
CORE_SOURCES = [
    "elf_reader", "elf_file", "elf_layout", "elf_dynamic", "elf_symbols", "elf_relocate", "elf_relr",
    "loader_status", "loader_module_load", "loader_registry", "loader_resolve", "loader_unresolved",
    "loader_log", "loader_api", "init_runner", "loader_startup", "loader_buffer_backend",
    "loader_platform", "fallback_modules",
]
BUFFER_RUNTIME_BASE = 0x7100000000
CFLAGS = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-D_POSIX_C_SOURCE=200809L", f"-I{LOADER_DIR}",
          f"-I{ROOT / 'switch' / 'include'}"]


def compiler() -> str | None:
    return shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")


def skip_without_compiler(test: unittest.TestCase) -> None:
    if compiler() is None:
        test.skipTest("no C compiler on this host")


def build_probe(output_dir: Path) -> Path:
    """Builds the host probe (portable core + probe.c) with warnings as errors."""
    cc = compiler()
    assert cc is not None
    sources = [str(LOADER_DIR / f"{name}.c") for name in CORE_SOURCES]
    target = output_dir / "iamfish_probe"
    subprocess.run([cc, *CFLAGS, "-o", str(target), *sources, str(PROBE_DIR / "probe.c"), "-pthread"],
                   check=True, capture_output=True, text=True)
    return target


def build_thread_probe(output_dir: Path) -> Path:
    cc = compiler()
    assert cc is not None
    target = output_dir / "iamfish_thread_probe"
    subprocess.run([cc, *CFLAGS, "-o", str(target), str(LOADER_DIR / "thread_block.c"),
                    str(PROBE_DIR / "thread_probe.c"), "-pthread"], check=True, capture_output=True, text=True)
    return target


class ProbeRun:
    """Parsed output of one probe run: key=value lines (repeats kept in order) and the stderr log."""

    def __init__(self, completed: subprocess.CompletedProcess) -> None:
        self.returncode = completed.returncode
        self.stderr = completed.stderr
        self.lines = [line for line in completed.stdout.splitlines() if "=" in line]

    def values(self, key: str) -> list[str]:
        prefix = key + "="
        return [line[len(prefix):] for line in self.lines if line.startswith(prefix)]

    def value(self, key: str) -> str:
        values = self.values(key)
        if len(values) != 1:
            raise AssertionError(f"expected one {key}= line, got {values!r}\n{self.lines!r}")
        return values[0]

    def slot(self, vaddr: int) -> int:
        for entry in self.values("slot"):
            address, value = entry.split(":")
            if int(address, 16) == vaddr:
                return int(value, 16)
        raise AssertionError(f"slot {vaddr:#x} not reported")

    def symbol(self, name: str) -> int:
        for entry in self.values("symbol"):
            label, value = entry.split(":")
            if label == name:
                return int(value, 16)
        raise AssertionError(f"symbol {name} not reported")


def run_probe(probe: Path, library: Path, *extra: str) -> ProbeRun:
    completed = subprocess.run([str(probe), str(library), *extra], capture_output=True, text=True, timeout=120)
    return ProbeRun(completed)


def make_temp_dir() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="iamfish-switch-loader-")
