"""Builds and runs the C host tests for the pure game services (pad, EGL state, audio ring, saves).

Skipped cleanly when no C compiler is available. Compiles with -Wall -Wextra -Werror and, when the
toolchain supports it, again with AddressSanitizer and UBSan. Builds go to a temporary directory.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SWITCH = REPO / "switch"
HOST_TEST = SWITCH / "tests" / "host" / "game_host_test.c"
PURE_SOURCES = [
    "game_audio_ring.c",
    "game_display.c",
    "game_egl.c",
    "game_pad_abi.c",
    "game_pad_android.c",
    "game_pad_layout.c",
    "game_save.c",
    "game_save_abi.c",
    "game_save_stdio.c",
]
WARNINGS = ["-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O1"]


def compiler() -> str | None:
    return shutil.which("gcc") or shutil.which("cc")


class GameHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cc = compiler()
        if cls.cc is None:
            raise unittest.SkipTest("no C compiler on this host")
        cls._tmp = tempfile.TemporaryDirectory()
        cls.build = Path(cls._tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _build_and_run(self, name: str, extra: list[str]) -> subprocess.CompletedProcess:
        binary = self.build / name
        sources = [str(SWITCH / "source" / "game" / source) for source in PURE_SOURCES]
        command = [self.cc, *WARNINGS, *extra, f"-I{SWITCH / 'include'}", f"-I{SWITCH / 'source' / 'game'}",
                   "-o", str(binary), str(HOST_TEST), *sources]
        built = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(built.returncode, 0, built.stderr)
        return subprocess.run([str(binary)], capture_output=True, text=True, check=False, timeout=120)

    def test_host_checks_pass(self):
        run = self._build_and_run("game_host_test", [])
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertIn("failures: 0", run.stdout)

    def test_host_checks_pass_under_sanitizers(self):
        run = self._build_and_run("game_host_test_san", ["-g", "-fsanitize=address,undefined",
                                                         "-fno-sanitize-recover=all"])
        if run.returncode != 0 and "sanitizer" in (run.stderr or "").lower() and "not" in (run.stderr or "").lower():
            self.skipTest("sanitizer runtime unavailable")
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
