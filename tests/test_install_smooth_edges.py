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
            edges.smooth("half4 Frag(Varyings input) : SV_Target { return 0; }")

    @unittest.skipUnless(edges.CHANGE.archive.is_file(), "no Unity editor")
    def test_reads_no_whole_pixels_and_installs_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            self.assertTrue(edges.CHANGE.install(project))
            self.assertFalse(edges.CHANGE.install(project))
            package = project / "Packages" / edges.CHANGE.name
            text = (package / edges.SHADER.target).read_text()
            self.assertNotIn("Load(positionSS", text)
            self.assertEqual(text.count("Fetch(positionNDC"), 9)

    @unittest.skipUnless(edges.CHANGE.archive.is_file(), "no Unity editor")
    def test_repairs_a_package_that_has_only_the_shader(self) -> None:
        """OpenGL ES takes the filter from the texture, so package F with only the shader changed still had blocks."""
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            edges.CHANGE.install(project)
            script = project / "Packages" / edges.CHANGE.name / edges.PICTURE.target
            script.write_text(script.read_text().replace(edges.BILINEAR, edges.POINT))
            self.assertTrue(edges.CHANGE.install(project))
            self.assertIn(edges.BILINEAR, script.read_text())

    def test_android_build_and_shader_check_install_it(self) -> None:
        for script, call in (("build_unity_android.py", "\n    install_edges(project)\n"),
                             ("check_urp_shaders.py", "install_smooth_edges.CHANGE.install(project)")):
            self.assertIn(call, (REPO / "scripts" / script).read_text(), script)


if __name__ == "__main__":
    unittest.main()
