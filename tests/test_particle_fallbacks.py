"""Tests of the particle fallbacks: scene editing, recipe coverage, and a compile against the editor's libraries."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "scripts/vfx")]

import check_merging_compile as base  # noqa: E402
import fallback_components as fallback  # noqa: E402

RUNTIME = REPO / "scripts/vfx/runtime"
RECIPES = [*sorted(RUNTIME.glob("Recipes*.cs")), RUNTIME / "CheckpointScale.cs"]
MANAGED = Path.home() / "Unity/Hub/Editor/2020.3.9f1/Editor/Data/Managed/UnityEngine"
EFFECT, IMAGE = "a" * 32, "b" * 32
SCENE = f"""%YAML 1.1
--- !u!1 &10
GameObject:
  m_Component:
  - component: {{fileID: 11}}
  - component: {{fileID: 12}}
  m_Name: Fumes
--- !u!4 &11
Transform:
  m_GameObject: {{fileID: 10}}
--- !u!2083052967 &12
VisualEffect:
  m_GameObject: {{fileID: 10}}
  m_Asset: {{fileID: 1, guid: {EFFECT}, type: 2}}
  m_InitialEventName: OnPlay
  m_InitialEventNameOverriden: 0
  m_PropertySheet:
    m_Float:
      m_Array:
      - m_Value: 1.25
        m_Name: Size_Multiply
        m_Overridden: 1
      - m_Value: 9
        m_Name: Alpha_Multiply
        m_Overridden: 0
"""
PROJECT = """<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>netstandard2.0</TargetFramework>
<LangVersion>8.0</LangVersion><TreatWarningsAsErrors>true</TreatWarningsAsErrors></PropertyGroup>
<ItemGroup>{references}</ItemGroup></Project>"""
MODULES = ("CoreModule", "VFXModule", "ParticleSystemModule")
# The UI package is not part of the editor's libraries; an earlier Android build has it.
UI_LIBRARY = base.GAME.parent / "UnityEngine.UI.dll"
COUNTER_MODULES = ("CoreModule", "UIModule", "UIElementsModule", "TextRenderingModule")


def library(effect: str = "vfx_car_exhaust") -> fallback.EffectLibrary:
    made = object.__new__(fallback.EffectLibrary)
    made.needs = fallback.needed_assets(RECIPES)
    made.names = {EFFECT: effect}
    made.references = {effect: {"vfx_car_fumes_5x5": {"fileID": 2800000, "guid": IMAGE, "type": 3}}}
    return made


class SceneTest(unittest.TestCase):
    def test_component_is_added_once_with_the_scene_values(self) -> None:
        placed: Counter[str] = Counter()
        text = fallback.add_fallbacks(SCENE, library(), placed)
        self.assertEqual(placed, {"vfx_car_exhaust": 1})
        self.assertEqual(text.count(fallback.SCRIPT_GUID), 1)
        self.assertIn("- Name: Size_Multiply\n    Value: {x: 1.25, y: 0, z: 0, w: 0}", text)
        self.assertNotIn("- Name: Alpha_Multiply", text)
        self.assertIn(f"guid: {IMAGE}", text)
        self.assertEqual(text.count("  - component:"), 3)
        self.assertEqual(fallback.add_fallbacks(text, library(), placed), text)
        self.assertEqual(fallback.without_fallbacks(text), SCENE)

    def test_a_taken_number_is_skipped(self) -> None:
        self.assertEqual(fallback.free_number(12, {"8000000000000000012"}), "8000000000000000013")

    def test_effect_without_recipe_or_image_is_an_error(self) -> None:
        with self.assertRaises(fallback.AssetError):
            fallback.add_fallbacks(SCENE, library("vfx_new"), Counter())
        poor = library()
        poor.references = {"vfx_car_exhaust": {}}
        with self.assertRaises(fallback.AssetError):
            fallback.add_fallbacks(SCENE, poor, Counter())

    def test_images_of_helper_functions_are_found(self) -> None:
        needs = fallback.needed_assets(RECIPES)
        self.assertEqual(needs["vfx_dustimpact_radial"], {"vfx_dust_cloud_01", "vfx_radial_impact_01"})
        self.assertEqual(len(needs), 21)


class RecipeTest(unittest.TestCase):
    def test_colour_ramps_fit_a_unity_gradient(self) -> None:
        """Unity gradients hold eight keys and ignore the rest."""
        for path in RECIPES:
            for ramp in re.findall(r"new\[\] \{( Ramps\.At.*?) \}", path.read_text(encoding="utf-8")):
                self.assertLessEqual(ramp.count("Ramps.At("), 8, ramp)

    @unittest.skipUnless(shutil.which("dotnet") and MANAGED.is_dir(), "needs dotnet and the Unity editor")
    def test_compiles_against_unity(self) -> None:
        # These use the game's own classes or packages, which are not here; the Unity build compiles them.
        elsewhere = {RUNTIME / f"{name}.cs" for name in ("FrameCounter", "PlayerProbe", "SpeedProbe", "SpeedTrials")}
        assert_compiles(self, set(RUNTIME.glob("*.cs")) - elsewhere, engine(MODULES))


class FrameCounterTest(unittest.TestCase):
    source = (RUNTIME / "FrameCounter.cs").read_text(encoding="utf-8")

    def test_only_a_debug_build_starts_it_and_an_argument_stops_it(self) -> None:
        guard = "if (!Debug.isDebugBuild || Environment.GetCommandLineArgs().Contains(Argument))"
        self.assertIn('const string Argument = "-iamfish-no-frame-counter";', self.source)
        self.assertIn(guard, self.source)
        self.assertEqual(self.source.count("new GameObject(\"Frame counter\""), 1)
        self.assertLess(self.source.index(guard), self.source.index("new GameObject(\"Frame counter\""))
        self.assertEqual(self.source.count("RuntimeInitializeOnLoadMethod"), 1)

    def test_log_line_and_no_immediate_drawing(self) -> None:
        self.assertIn('"[iamfish-frames] "', self.source)
        self.assertIn("raycastTarget = false", self.source)
        self.assertNotIn("OnGUI", self.source)

    @unittest.skipUnless(shutil.which("dotnet") and MANAGED.is_dir() and UI_LIBRARY.is_file(),
                         "needs dotnet, the Unity editor and an earlier Android build")
    def test_compiles_against_unity(self) -> None:
        assert_compiles(self, [RUNTIME / "FrameCounter.cs"], [*engine(COUNTER_MODULES), UI_LIBRARY])


def engine(modules: tuple[str, ...]) -> list[Path]:
    return [MANAGED / f"UnityEngine.{module}.dll" for module in modules]


def assert_compiles(case: unittest.TestCase, sources: Iterable[Path], libraries: list[Path]) -> None:
    with tempfile.TemporaryDirectory() as name:
        for source in sources:
            shutil.copy(source, name)
        references = "".join(f'<Reference Include="{library}" />' for library in libraries)
        project = Path(name) / "Check.csproj"
        project.write_text(PROJECT.format(references=references), encoding="utf-8")
        built = subprocess.run(["dotnet", "build", "-nologo", "-v", "q", str(project)],
                               capture_output=True, text=True, check=False)
        case.assertEqual(built.returncode, 0, built.stdout[-5000:])


if __name__ == "__main__":
    unittest.main()
