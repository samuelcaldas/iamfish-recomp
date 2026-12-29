"""The touch and tilt controls: their logic, compiled and run without Unity, and their installer."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import install_touch_controls as touch  # noqa: E402

CORE = Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data/Managed/UnityEngine/UnityEngine.CoreModule.dll"
LOGIC = ("TouchLayout.cs", "TouchFingers.cs", "TiltSteering.cs")
PROJECT = f"""<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>
<TargetFramework>net{{version}}</TargetFramework><LangVersion>8.0</LangVersion></PropertyGroup>
<ItemGroup><Reference Include="{CORE}" /></ItemGroup></Project>"""


class InstallTest(unittest.TestCase):
    def test_wraps_the_controllers_once(self) -> None:
        once = touch.patched_service("a\n\t\t\t" + touch.ORIGINAL + "\nb")
        self.assertIn(touch.WRAPPED, once)
        self.assertEqual(touch.patched_service(once), once)

    def test_refuses_an_unknown_service(self) -> None:
        with self.assertRaises(touch.TouchError):
            touch.patched_service("class PlayerInputService {}")


class LogicTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("dotnet") and CORE.is_file(), "needs dotnet and the Unity editor")
    def test_layout_fingers_and_tilt(self) -> None:
        version = subprocess.run(["dotnet", "--version"], capture_output=True, text=True, check=True).stdout
        with tempfile.TemporaryDirectory() as name:
            for source in LOGIC:
                shutil.copy(touch.SOURCE / source, name)
            shutil.copy(REPO / "tests/touch_controls/Checks.cs", name)
            project = Path(name) / "Checks.csproj"
            project.write_text(PROJECT.format(version=".".join(version.split(".")[:2])), encoding="utf-8")
            ran = subprocess.run(["dotnet", "run", "--project", str(project)], capture_output=True, text=True, check=False)
            self.assertEqual(ran.returncode, 0, ran.stdout[-4000:] + ran.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
