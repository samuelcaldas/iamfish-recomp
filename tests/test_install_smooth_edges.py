"""Tests of the anti-aliasing correction: the text it changes, one installation, and that every build runs it."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import install_smooth_edges as edges  # noqa: E402


class SmoothEdgesTests(unittest.TestCase):
    def test_refuses_another_version_of_the_file(self) -> None:
        with self.assertRaises(edges.PackageError):
            edges.smooth_first("void RenderFinalPass() {}")

    @unittest.skipUnless(edges.CHANGE.archive.is_file(), "no Unity editor")
    def test_smooths_before_it_enlarges_and_installs_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            self.assertTrue(edges.CHANGE.install(project))
            self.assertFalse(edges.CHANGE.install(project))
            text = (project / "Packages" / edges.CHANGE.name / edges.SCRIPT.target).read_text()
            last = text[text.index("void RenderFinalPass("):]
            smooth, copy = last.index("smoothed, material);"), last.index("material = m_BlitMaterial;")
            self.assertLess(smooth, copy)
            self.assertLess(copy, last.index("Matrix4x4.identity, material);\n                if (enlarge)"))
            self.assertNotIn("m_Destination.id, desc, FilterMode.Point", text)

    def test_android_build_and_shader_check_install_it(self) -> None:
        for script, call in (("build_unity_android.py", "\n    install_edges(project)\n"),
                             ("check_urp_shaders.py", "install_smooth_edges.CHANGE.install(project)")):
            self.assertIn(call, (REPO / "scripts" / script).read_text(), script)


if __name__ == "__main__":
    unittest.main()
