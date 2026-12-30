"""Builds and runs the host test of the numbers in the console report of the Switch layer."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GAME = REPO / "switch/source/game"


@unittest.skipUnless(shutil.which("gcc"), "no compiler")
class UsageTests(unittest.TestCase):
    def test_shares_and_frame_times(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "usage"
            built = subprocess.run(
                ["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", "-fsanitize=address,undefined",
                 f"-I{GAME}", "-o", str(binary), str(REPO / "tests/test_switch_usage.c"), str(GAME / "game_usage.c")],
                capture_output=True, text=True, check=False)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
