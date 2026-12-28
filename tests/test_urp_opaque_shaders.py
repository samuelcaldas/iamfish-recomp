"""Contract of the shared opaque lighting template and of each ported family."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_conversion import OPAQUE_FAMILIES, SHADERS, shader_for, shader_source

PASSES = ('UniversalForward', 'ShadowCaster', 'DepthOnly', 'DepthNormals')
VARIANTS = ('LIGHTMAP_ON', 'DIRLIGHTMAP_COMBINED', 'SHADOWS_SHADOWMASK', 'LIGHTMAP_SHADOW_MIXING',
            '_MAIN_LIGHT_SHADOWS_CASCADE', '_ADDITIONAL_LIGHTS', '_ADDITIONAL_LIGHT_SHADOWS', '_SHADOWS_SOFT')


class OpaqueShaderTest(unittest.TestCase):
    def test_every_family_lights_shadows_and_writes_depth(self):
        for family in OPAQUE_FAMILIES:
            source = shader_source(family)
            with self.subTest(family=family):
                self.assertIn(f'Shader "IAmFish/{family}"', source)
                for name in PASSES:
                    self.assertIn(f'"LightMode"="{name}"', source)
                forward = source.partition('"LightMode"="UniversalForward"')[2].partition('ENDHLSL')[0]
                for keyword in VARIANTS:
                    self.assertRegex(forward, rf'#pragma multi_compile[a-z_]* .*\b{keyword}\b')
                self.assertIn('SAMPLE_GI', source)
                self.assertIn('SAMPLE_SHADOWMASK', source)
                self.assertNotIn('UsePass', source)
                self.assertNotRegex(source, r'// [A-Z]{4,}$')

    def test_material_buffer_is_shared_and_holds_every_scalar_property(self):
        for family in OPAQUE_FAMILIES:
            source = shader_source(family)
            with self.subTest(family=family):
                self.assertEqual(source.count('CBUFFER_START(UnityPerMaterial)'), 1)
                buffer = source.partition('CBUFFER_START(UnityPerMaterial)')[2].partition('CBUFFER_END')[0]
                properties = source.partition('Properties {')[2].partition('SubShader')[0]
                for name in re.findall(r'(?m)^\s*(\w+) \("[^"]*", (?:Vector|Color|Float|Range)', properties):
                    self.assertRegex(buffer, rf'\b{name}\b')

    def test_uv_offset_follows_the_object_and_not_the_clock(self):
        for family in ('Standard', 'Cutout', 'Layered', 'Dissolve'):
            self.assertNotIn('_Time', shader_source(family))
            self.assertIn('objectOffset', shader_source(family))

    def test_clipped_families_clip_in_depth_and_shadow_passes(self):
        for family in ('Cutout', 'Dissolve', 'Foliage'):
            source = shader_source(family)
            body = source.partition('void ClipSurface(')[2].partition('\n}')[0]
            self.assertIn('clip(', body)
            self.assertGreaterEqual(source.count('ClipSurface(i'), 3)

    def test_source_graphs_select_the_family(self):
        for graph, family in (('Shader Graphs_SSS_simple', 'Skin'), ('Shader Graphs_pbr_standard_opacity', 'Cutout'),
                              ('Shader Graphs_Foliage_wind', 'Foliage'), ('HDRP_TerrainLit', 'Terrain')):
            guid = 'a' * 32
            reference = {'guid_paths': {guid: f'Shader/{graph}.shader.meta'}}
            source = f'  m_Shader: {{fileID: 4800000, guid: {guid}, type: 3}}\n'
            expected = '69c1f799e772cb6438f56c23efccb782' if family == 'Terrain' else SHADERS[family]
            self.assertEqual(shader_for('Material/x.mat', source, reference), expected)


if __name__ == '__main__':
    unittest.main()
