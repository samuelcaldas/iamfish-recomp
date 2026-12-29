"""Builds and runs the C# tests of the sound player (scripts/game_audio/Core) with dotnet, without Unity."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOUNDS = REPO / "generated/wwise/sounds.json"


@unittest.skipUnless(shutil.which("dotnet"), "needs the dotnet SDK")
class GameAudioTest(unittest.TestCase):
    def test_player(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for path in (REPO / "tests/game_audio").glob("*.*"):
                shutil.copy(path, folder)
            build = ["dotnet", "build", "-c", "Release", "-nologo", "-v", "q", f"-p:AudioCore={REPO / 'scripts/game_audio/Core'}",
                     "-o", f"{folder}/out", f"{folder}/GameAudioTests.csproj"]
            built = subprocess.run(build, capture_output=True, text=True, check=False)
            self.assertEqual(built.returncode, 0, built.stdout[-4000:])
            sounds = [str(SOUNDS)] if SOUNDS.is_file() else []
            run = subprocess.run(["dotnet", f"{folder}/out/GameAudioTests.dll", *sounds], capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            print(run.stdout)


if __name__ == "__main__":
    unittest.main()
