"""Tests of scripts/install_game_audio.py on a small project, and a compile of the Unity layer against the editor's libraries."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import install_game_audio as audio  # noqa: E402

MANAGED = Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data/Managed/UnityEngine"
STUB = """using System;
public class AkSoundEnginePINVOKE
{
	public static uint CSharp_PostEvent__SWIG_3(uint jarg1, ulong jarg2) { return 0u; }
	public static uint CSharp_PostEvent__SWIG_7(string jarg1, ulong jarg2) { return 0u; }
	public static int CSharp_SetRTPCValue__SWIG_2(uint jarg1, float jarg2, ulong jarg3, int jarg4) { return 2; }
	public static int CSharp_SetRTPCValue__SWIG_8(string jarg1, float jarg2, ulong jarg3) { return 2; }
	public static int CSharp_SetRTPCValue__SWIG_9(string jarg1, float jarg2) { return 2; }
	public static int CSharp_SetState__SWIG_1(string jarg1, string jarg2) { return 2; }
	public static int CSharp_SetSwitch__SWIG_0(uint jarg1, uint jarg2, ulong jarg3) { return 2; }
	public static void CSharp_StopPlayingID__SWIG_0(uint jarg1, int jarg2, int jarg3) { }
	public static void CSharp_StopPlayingID__SWIG_2(uint jarg1) { }
	public static void CSharp_StopAll__SWIG_0(ulong jarg1) { }
	public static void CSharp_StopAll__SWIG_1() { }
	public static uint CSharp_GetIDFromString__SWIG_0(string jarg1) { return 0u; }
	public static int CSharp_Other(uint jarg1) { return 2; }
}
"""
ENGINE = "using UnityEngine;\npublic class AkSoundEngine\n{\n" + audio.TRACK_ANCHOR + "\t}\n}\n"
LISTENER = """using System.Collections.Generic;
public class AkAudioListener : UnityEngine.MonoBehaviour
{
	public class List { public List<AkAudioListener> ListenerList => null; }
	public static List DefaultListeners => null;
}
"""
PROJECT = """<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>netstandard2.0</TargetFramework>
<LangVersion>8.0</LangVersion><TreatWarningsAsErrors>true</TreatWarningsAsErrors></PropertyGroup>
<ItemGroup><Reference Include="{managed}/UnityEngine.CoreModule.dll" /><Reference Include="{managed}/UnityEngine.AudioModule.dll" />
<Reference Include="{managed}/UnityEngine.JSONSerializeModule.dll" /></ItemGroup></Project>"""


class InstallTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project, self.sounds = Path(temporary.name) / "project", Path(temporary.name) / "sounds"
        self.write(self.project / audio.WWISE / "AkSoundEnginePINVOKE.cs", STUB)
        self.write(self.project / audio.WWISE / "AkSoundEngine.cs", ENGINE)
        self.write(self.project / "ProjectSettings/AudioManager.asset", "AudioManager:\n  m_RealVoiceCount: 32\n  m_DisableAudio: 1\n")
        self.write(self.sounds / "sounds.json", json.dumps({"media": [{"id": 5, "seconds": 2}, {"id": 6, "seconds": 99}]}))
        self.write(self.sounds / "media/5.ogg", "a")
        self.write(self.sounds / "media/6.ogg", "b")

    @staticmethod
    def write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def read(self, name: str) -> str:
        return (self.project / name).read_text(encoding="utf-8")

    def test_check_writes_nothing_and_a_second_apply_finds_nothing(self) -> None:
        self.assertTrue(audio.install(self.project, self.sounds, apply=False))
        self.assertIn("m_DisableAudio: 1", self.read("ProjectSettings/AudioManager.asset"))
        self.assertFalse((self.project / audio.ASSETS).exists())
        audio.install(self.project, self.sounds)
        self.assertEqual(audio.install(self.project, self.sounds), [])

    def test_result(self) -> None:
        audio.install(self.project, self.sounds)
        stub = self.read(f"{audio.WWISE}/AkSoundEnginePINVOKE.cs")
        self.assertIn("SWIG_7(string jarg1, ulong jarg2) { return IamFish.Audio.GameAudio.Post(jarg1, jarg2); }", stub)
        self.assertIn("CSharp_Other(uint jarg1) { return 2; }", stub)
        self.assertIn("m_DisableAudio: 0", self.read("ProjectSettings/AudioManager.asset"))
        self.assertIn("loadType: 1", self.read(f"{audio.ASSETS}/5.ogg.meta"))
        self.assertIn("loadType: 2", self.read(f"{audio.ASSETS}/6.ogg.meta"))

    def test_a_bank_that_the_original_lacks_stays(self) -> None:
        self.write(self.project / audio.BANKS / "Mine.bnk", "x")
        audio.install(self.project, self.sounds)
        self.assertTrue((self.project / audio.BANKS / "Mine.bnk").is_file())

    def test_missing_stub_is_an_error(self) -> None:
        self.write(self.project / audio.WWISE / "AkSoundEnginePINVOKE.cs", "class Empty {}")
        with self.assertRaises(audio.InstallError):
            audio.install(self.project, self.sounds)

    @unittest.skipUnless(shutil.which("dotnet") and MANAGED.is_dir(), "needs dotnet and the Unity editor")
    def test_compiles_against_unity(self) -> None:
        audio.install(self.project, self.sounds)
        folder = self.project / audio.WWISE
        self.write(folder / "AkAudioListener.cs", LISTENER)
        self.write(folder / "Check.csproj", PROJECT.format(managed=MANAGED))
        built = subprocess.run(["dotnet", "build", "-nologo", "-v", "q", str(folder / "Check.csproj")], capture_output=True, text=True, check=False)
        self.assertEqual(built.returncode, 0, built.stdout[-5000:])


if __name__ == "__main__":
    unittest.main()
