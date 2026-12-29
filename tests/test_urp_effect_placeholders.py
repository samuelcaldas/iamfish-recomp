"""Exported effect stubs must not reach the screen: on OpenGL ES they draw giant white triangles."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_effect_placeholders import hide_effect_stubs, invisible_effect
from urp_io import Changes

STUB = 'Shader "Hidden/VFX/spark/Output" {\n//DummyShaderTextExporter\nreturn float4(1.0, 1.0, 1.0, 1.0);\n}'


class EffectPlaceholderTests(unittest.TestCase):
    def test_stub_keeps_its_name_and_draws_nothing(self):
        shader = invisible_effect(STUB)
        self.assertTrue(shader.startswith('Shader "Hidden/VFX/spark/Output" {'))
        self.assertIn('ColorMask 0', shader)
        self.assertNotIn('1.0, 1.0', shader)

    def test_real_shader_is_untouched(self):
        self.assertEqual(invisible_effect('Shader "Hidden/VFX/real" {}'), 'Shader "Hidden/VFX/real" {}')

    def test_only_effect_shaders_change_and_only_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'Shader').mkdir()
            effect, other = root / 'Shader/Hidden_VFX_spark.shader', root / 'Shader/Other.shader'
            effect.write_text(STUB)
            other.write_text(STUB)
            hide_effect_stubs(root, Changes(root, False))
            second = Changes(root, False)
            hide_effect_stubs(root, second)
            self.assertEqual(second.changed, [])
            self.assertEqual(other.read_text(), STUB)
            self.assertIn('IamFishInvisibleEffect', effect.read_text())


if __name__ == '__main__':
    unittest.main()
