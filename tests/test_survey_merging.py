"""The merging survey reads the editor's log lines, and a recorded frame is summarised right."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "scripts/switch")]

import read_gl_frame as frame  # noqa: E402
import survey_merging as merging  # noqa: E402

CALLS = """glBindFramebuffer 8d40 5 0 0 0
glUseProgram 1 0 0 0 0
glDrawElements 4 3 0 0 0
glBindTexture de1 7 0 0 0
glDrawElements 4 3 0 0 0
glUseProgram 2 0 0 0 0
glDrawBuffers 1 0 0 0 0
glDrawArrays 4 0 3 0 0""".splitlines()


class SurveyTest(unittest.TestCase):
    def test_reads_a_fact_of_the_log(self) -> None:
        found = merging.LINE.findall("[IamFishMergeSurvey] Gold_1_Master | objects: 6077 shown\nother line")
        self.assertEqual(found, [("Gold_1_Master", "objects", "6077 shown")])

    def test_the_editor_class_only_reads(self) -> None:
        source = merging.SOURCE.read_text(encoding="utf-8")
        for call in ("SaveScene", "SaveAssets", "CreateAsset", "MarkSceneDirty"):
            self.assertNotIn(call, source)


class JoinTest(unittest.TestCase):
    def test_the_build_installs_every_class(self) -> None:
        installer = (REPO / "scripts/build_unity_android.py").read_text(encoding="utf-8")
        self.assertIn('MERGING_CS.glob("*.cs")', installer)

    def test_joins_only_in_an_android_build(self) -> None:
        source = (merging.SOURCES / "IamFishJoinStillObjects.cs").read_text(encoding="utf-8")
        self.assertIn("if (report != null && android && ", source)

    def test_the_mesh_and_the_shader_agree_on_the_place_of_the_texture_shift(self) -> None:
        mesh = (merging.SOURCES / "JoinedMesh.cs").read_text(encoding="utf-8")
        shader = (REPO / "scripts/urp_shaders/Opaque.shader.in").read_text(encoding="utf-8")
        self.assertIn("PlaceOffset = VertexAttribute.TexCoord7", mesh)
        self.assertIn("float placeOffset : TEXCOORD7", shader)

    def test_areas_that_hide_objects_still_have_their_list(self) -> None:
        rules = (merging.SOURCES / "JoinRules.cs").read_text(encoding="utf-8")
        found = list((REPO / "generated/unity_project/Assets/Scripts").rglob("VisualsAreaTrigger.cs"))
        if not found:
            self.skipTest("needs the extracted project")
        self.assertIn('AreaList = "_objectsToEffect"', rules)
        self.assertIn("GameObject[] _objectsToEffect;", found[0].read_text(encoding="utf-8"))


class FrameTest(unittest.TestCase):
    def test_counts_draws_and_program_changes(self) -> None:
        (only,) = [frame.summary(entry) for entry in frame.passes(CALLS)]
        self.assertEqual((only["target"], only["draws"], only["distinct_programs"], only["program_changes"]), ("5", 3, 2, 1))
        self.assertEqual(only["calls_between_same"], {"glBindTexture": 1})

    def test_a_frame_without_draws_is_empty(self) -> None:
        self.assertEqual(frame.passes(["glClear 1 0 0 0 0"]), [])


if __name__ == "__main__":
    unittest.main()
