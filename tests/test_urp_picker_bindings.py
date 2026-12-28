"""ProBuilder package materials should replace only known dummy shader references."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_io import Changes
from urp_pickers import bind_pickers


class PickerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.assets = self.project / 'Assets'
        self.mat = self.assets / 'Resources/materials/FacePickerHDRP.mat'
        self.mat.parent.mkdir(parents=True)
        self.shader = self.assets / 'Shader/Hidden_ProBuilder_FacePickerHDRP.shader'
        self.shader.parent.mkdir()
        self.shader.write_text('Shader "Hidden/ProBuilder/FacePickerHDRP" { // DummyShaderTextExporter\n}')
        self.shader.with_suffix('.shader.meta').write_text('guid: ' + 'a' * 32)
        self.raw = '  m_Name: FacePickerHDRP\n  m_Shader: {fileID: 4800000, guid: ' + 'a' * 32 + ', type: 3}\n  _Tint: 1\n'
        self.mat.write_text(self.raw)
        self.package = self.project / 'Library/PackageCache/com.unity.probuilder@4.5.0/Content/Shader/FacePicker.shader'
        self.package.parent.mkdir(parents=True)
        self.package.write_text('Shader "Hidden/ProBuilder/FacePicker" { SubShader {} }')
        self.package.with_suffix('.shader.meta').write_text('guid: ' + 'b' * 32)

    def test_hdrp_picker_uses_non_hdrp_package_shader_once(self):
        bind_pickers(self.assets, Changes(self.project, False))
        self.assertEqual(self.mat.read_text(), self.raw.replace('a' * 32, 'b' * 32))
        repeat = Changes(self.project, False)
        bind_pickers(self.assets, repeat)
        self.assertEqual(repeat.changed, [])
        self.assertEqual(repeat.pending, [])

    def test_no_package_or_foreign_shader_never_overwritten(self):
        self.package.unlink()
        changes = Changes(self.project, False)
        bind_pickers(self.assets, changes)
        self.assertTrue(changes.pending)
        self.assertEqual(self.mat.read_text(), self.raw)
        self.shader.write_text('Shader "Custom" {}')
        changes = Changes(self.project, False)
        bind_pickers(self.assets, changes)
        self.assertEqual(changes.changed, [])
        self.assertEqual(changes.pending, [])
