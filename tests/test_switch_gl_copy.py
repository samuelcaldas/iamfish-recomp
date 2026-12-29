"""Builds and runs the host test of the texture copy that the Switch layer gives to the game."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GAME = REPO / "switch/source/game"


@unittest.skipUnless(shutil.which("gcc") and Path("/usr/include/GLES3/gl32.h").is_file(), "no compiler or GLES headers")
class TextureCopyTests(unittest.TestCase):
    def test_copies_through_a_framebuffer_and_keeps_the_games_state(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / "copy"
            built = subprocess.run(
                ["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-g", "-fsanitize=address,undefined",
                 f"-I{REPO / 'switch/include'}", f"-I{GAME}", "-o", str(binary),
                 str(REPO / "tests/test_switch_gl_copy.c"), str(GAME / "game_gl_copy.c")],
                capture_output=True, text=True, check=False)
            self.assertEqual(built.returncode, 0, built.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
