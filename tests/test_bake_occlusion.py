"""The link between a scene file and its occlusion data."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import bake_occlusion as occlusion  # noqa: E402

SCENE = """--- !u!29 &1
OcclusionCullingSettings:
  m_ObjectHideFlags: 0
  m_OcclusionBakeSettings:
    smallestOccluder: 5
  m_SceneGUID: 00000000000000000000000000000000
  m_OcclusionCullingData: {fileID: 0}
--- !u!104 &2
RenderSettings:
  m_Fog: 1
"""


class LinkTest(unittest.TestCase):
    def test_changes_only_the_link(self) -> None:
        text = occlusion.linked(SCENE, "a" * 32, "b" * 32)
        changed = [line for line in text.split("\n") if line not in SCENE.split("\n")]
        self.assertEqual(changed, [f"  m_SceneGUID: {'a' * 32}",
                                   f"  m_OcclusionCullingData: {{fileID: 36300000, guid: {'b' * 32}, type: 2}}"])
        self.assertEqual(occlusion.linked(text, "a" * 32, "b" * 32), text)

    def test_refuses_a_scene_without_settings(self) -> None:
        with self.assertRaises(occlusion.OcclusionError):
            occlusion.linked("RenderSettings:\n", "a" * 32, "b" * 32)


if __name__ == "__main__":
    unittest.main()
