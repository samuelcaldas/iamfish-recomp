"""Vegetation Studio plants must be drawable without compute or an instance buffer."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from migrate_hdrp_to_urp import convert_vegetation
from urp_conversion import SHADERS, shader_for, shader_source
from urp_vegetation import instanced_package, transmittance

GRAPH = 'Shader/IamFish_Instanced Indirect_Lit Translucent(graph)_Lit-Translucent-Crossfade-Multi-Pivot.shader'
MATERIAL = ('Material:\n  m_SavedProperties:\n    m_Floats:\n    - _DiffusionProfileHash: 3.3108578\n'
            '    - _Thickness: 1\n    m_Colors:\n    - _BaseColor: {r: 1, g: 1, b: 1, a: 1}\n')


class VegetationTest(unittest.TestCase):
    def test_indirect_items_become_instanced_and_other_modes_stay(self):
        text = '    VegetationRenderMode: 2\n    VegetationRenderMode: 1\n    VegetationType: 2\n'
        expected = '    VegetationRenderMode: 0\n    VegetationRenderMode: 1\n    VegetationType: 2\n'
        self.assertEqual(expected, instanced_package(text))
        self.assertEqual(expected, instanced_package(expected))

    def test_thin_leaves_transmit_and_thick_ones_less(self):
        self.assertEqual((1, 1, 1), transmittance(3.3108578, 0))
        red, _, blue = transmittance(3.3108578, 1)
        self.assertTrue(0 < blue < red < 1)

    def test_no_profile_is_opaque_and_unregistered_profile_is_hdrp_green(self):
        self.assertEqual((0, 0, 0), transmittance(0, 0))
        self.assertEqual((0, 1, 0), transmittance(3.5648174, 0))

    def test_material_receives_transmittance_and_pivot_mode_once(self):
        lines = MATERIAL.splitlines()
        convert_vegetation(MATERIAL, lines, GRAPH)
        once = list(lines)
        convert_vegetation(MATERIAL, lines, GRAPH)
        self.assertEqual(once, lines)
        self.assertIn('    - _MultiPivot: 1', lines)
        self.assertEqual(1, sum('_Transmittance:' in line for line in lines))

    def test_graph_routes_to_a_shader_with_instancing_cutout_and_transmission(self):
        reference = {'guid_paths': {'a' * 32: GRAPH + '.meta'}}
        material = 'm_Shader: {fileID: 4800000, guid: ' + 'a' * 32 + ', type: 3}'
        self.assertEqual(SHADERS['Vegetation'], shader_for('Material/x.mat', material, reference))
        source = shader_source('Vegetation')
        for text in ('multi_compile_instancing', '- _Cutoff', 'TransmittedLight(data', '_LodShrinkPivotOffset2 ("_LodShrinkPivotOffset2", Vector)'):
            self.assertIn(text, source)
        self.assertNotIn('TransmittedLight', shader_source('Standard'))


if __name__ == '__main__':
    unittest.main()
