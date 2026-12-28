"""Regression tests for material slots, shader consumption and source-owned bindings."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audit_urp_migration as audit
import migrate_hdrp_to_urp as migration
from urp_conversion import LIT, SHADERS, install_shaders, shader_for
from urp_io import Changes

SHADER = 'd' * 32
TEXTURE = 'b' * 32
NORMAL_TEXTURE = 'c' * 32
SDF = '    m_Floats:\n      _GradientScale: 6\n      _TextureWidth: 512\n      _TextureHeight: 512\n'


class TextureBindings(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.assets = self.root / 'Assets'
        self.material = self.assets / 'Material' / 'font.mat'
        self.material.parent.mkdir(parents=True)
        self.index = {LIT: {}}

    def write_material(self, *slots, guid=SHADER, keywords='', extra=''):
        text = (f'  m_Shader: {{fileID: 4800000, guid: {guid}, type: 3}}\n'
                f'  m_ShaderKeywords: {keywords}\n  m_SavedProperties:\n    m_TexEnvs:\n')
        for slot in slots:
            text += f'      {slot}:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}\n'
        self.material.write_text(text + extra)

    def write_shader(self, properties, code, name='IAmFish/Test'):
        shader = self.assets / 'sample.shader'
        shader.write_text(f'Shader "{name}" {{\nProperties {{\n{properties}\n}}\nSubShader {{\n{code}\n}} }}\n')
        shader.with_suffix('.shader.meta').write_text(f'guid: {SHADER}\n')
        self.index[SHADER] = {'is_placeholder': False, 'file': 'Assets/sample.shader'}

    def test_tmp_sdf_outside_resources_uses_sampled_atlas_only(self):
        self.write_material('_MainTex', '_Other', extra=SDF)
        self.write_shader('_MainTex ("Font Atlas", 2D) = "white" {}',
                          'return tex2D(_MainTex, uv);', 'TextMeshPro/Mobile/Distance Field')
        self.assertEqual(audit.scan_unbound_material_textures(self.assets)[0]['texture_properties'], ['_Other'])
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index)[0]['unverified'], ['_Other'])
        self.write_material('_MainTex', extra=SDF)
        self.assertEqual(audit.scan_unbound_material_textures(self.assets), [])
        self.assertEqual(audit.scan_tmp_font_material_bindings(self.assets), [])
        self.write_material('_Other', extra=SDF)
        self.assertEqual(audit.scan_tmp_font_material_bindings(self.assets)[0]['reason'], 'missing_maintex')

    def source_reference(self, graph, clean):
        (self.assets / 'map.png').touch()
        (self.assets / 'map.png.meta').write_text(f'guid: {TEXTURE}\n')
        return {'guid_paths': {SHADER: f'Shader/{graph}.shader.meta', TEXTURE: 'map.png.meta'},
                'materials': {'Material/font.mat': clean}}

    def migrate_twice(self, graph, clean):
        reference = self.source_reference(graph, clean)
        changes = Changes(self.root, False)
        install_shaders(self.assets, changes)
        self.material.write_text(clean.replace(SHADER, LIT))
        migration.migrate_material(self.material, self.assets, reference, changes)
        self.assertEqual(changes.pending, [])
        self.assertIsNone(migration.migrate_material(self.material, self.assets, reference, changes))
        self.assertEqual(audit.scan_texture_consumers(self.assets, audit.collect_shader_asset_index(self.root)), [])
        return self.material.read_text()

    def test_two_texture_lerp_keeps_both_maps_and_runtime_control(self):
        self.write_material('_BaseColorMap', '_BaseColorMapB', '_NormalMap', '_MaskMap',
                            extra='    m_Floats:\n      _BaseTextureLerp: 0.4\n      _SurfaceType: 0\n')
        clean = '  m_Name: font\n' + self.material.read_text()
        result = self.migrate_twice('IamFish_Misc_LitDiffuseTextureLerp', clean)
        self.assertIn(SHADERS['TextureLerp'], result)
        self.assertIn('_BaseTextureLerp: 0.4', result)
        self.assertIn('_BaseColorMapB:', result)
        self.assertIn('_OcclusionMap:', result)
        shader = (self.assets / 'Shader/IamFishTextureLerp.shader').read_text()
        self.assertIn('saturate(_BaseTextureLerp)', shader)

    def test_cutout_graphs_consume_separate_masks_with_authored_threshold(self):
        for graph, key in [('opacity', 'Texture2D_EE867E53'), ('alpha', 'Texture2D_B5D032B4')]:
            self.write_material('_baseColour', '_normalMap', '_mgoeMap', '_tintMask', key,
                                extra='    m_Floats:\n      _SurfaceType: 0\n      _AlphaCutoffEnable: 1\n      _alphaClip: 0.619\n')
            clean = '  m_Name: font\n' + self.material.read_text()
            result = self.migrate_twice(f'Shader Graphs_pbr_standard_{graph}', clean)
            self.assertIn(SHADERS['Cutout'], result)
            self.assertIn('_alphaClip: 0.619', result)
            self.assertIn('_AlphaClip: 1', result)
            self.assertNotIn('_BaseMap:', result)

    def test_transparent_graph_does_not_use_opaque_cutout(self):
        self.write_material('Texture2D_B5D032B4', extra='    m_Floats:\n      _SurfaceType: 1\n')
        clean = self.material.read_text()
        reference = self.source_reference('Shader Graphs_pbr_standard_alpha', clean)
        self.assertEqual(shader_for('Material/font.mat', clean, reference), LIT)

    def test_wrapped_tmp_subasset_reference_is_bound(self):
        self.write_material('_MainTex', extra=SDF)
        text = self.material.read_text().replace(', type: 3}', ',\n          type: 3}', 2)
        self.material.write_text(text.replace(f'{SHADER},\n          type:', f'{SHADER}, type:'))
        self.write_shader('_MainTex ("Font Atlas", 2D) = "white" {}',
                          'return tex2D(_MainTex, uv);', 'TextMeshPro/Mobile/Distance Field')
        self.assertEqual(audit.scan_unbound_material_textures(self.assets), [])

    def test_only_known_graph_base_aliases_share_texture_and_uv(self):
        for slot in ('_baseColourMap', '_UnlitColorMap', '_baseColourMaskAlpha'):
            self.write_material('_BaseMap', slot, guid=LIT)
            self.assertEqual(audit.scan_texture_consumers(self.assets, self.index), [])

    def test_generated_graph_shaders_consume_source_slot_not_stale_lit_copy(self):
        install_shaders(self.assets, Changes(self.root, False))
        for family, slot in [('Layered', '_lyr00BaseColour'), ('Foliage', '_baseColourMaskAlpha')]:
            self.write_material('_BaseMap', slot, guid=SHADERS[family])
            self.assertEqual(audit.scan_texture_consumers(self.assets, audit.collect_shader_asset_index(self.root)), [])

    def test_fonts_folder_does_not_exempt_unsampled_slots(self):
        self.material = self.assets / 'Resources' / 'fonts & materials' / 'unknown.mat'
        self.material.parent.mkdir(parents=True)
        self.write_material('_Unknown')
        self.assertTrue(audit.scan_unbound_material_textures(self.assets))
        self.assertTrue(audit.scan_texture_consumers(self.assets, self.index))

    def test_declaration_and_sample_must_both_be_in_shader(self):
        self.write_material('_Unused', '_NotDeclared')
        self.write_shader('_Unused ("Unused", 2D) = "white" {}\n/*\n_NotDeclared ("No", 2D) = "white" {}\n*/',
                          'return tex2D(_NotDeclared, uv); // tex2D(_Unused, uv)')
        expected = ['_NotDeclared', '_Unused']
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index),
                         [{'file': 'Material/font.mat', 'unverified': expected}])
        self.assertEqual(audit.scan_unbound_material_textures(self.assets)[0]['texture_properties'], expected)

    def test_lit_alias_must_match_semantics_active_variant_and_uv(self):
        self.write_material('_baseColour', '_BaseMap', '_BumpMap', '_normalMap', '_Other', guid=LIT)
        issues = audit.scan_texture_consumers(self.assets, self.index)
        self.assertEqual(issues, [{'file': 'Material/font.mat', 'unverified': ['_BumpMap', '_Other', '_normalMap']}])
        self.write_material('_normalMap', '_BumpMap', guid=LIT, keywords='_NORMALMAP')
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index), [])
        self.material.write_text(self.material.read_text() + '        m_Scale: {x: 2, y: 1}\n')
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index)[0]['unverified'], ['_normalMap'])

    def test_premultiplied_bubble_bindings_are_scoped_to_the_source_shader(self):
        self.write_material(
            'Texture2D_CDA70B61', 'Texture2D_D362E804', '_BaseMap', '_BumpMap',
            guid=SHADER, extra=(
                '    m_Floats:\n'
                '      _Surface: 1\n'
                '      _AlphaClip: 0\n'
                '      _SrcBlend: 1\n'
                '      _DstBlend: 10\n'
                '      _ZWrite: 0\n'
            ),
        )
        text = self.material.read_text().replace(
            f'      _BaseMap:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}',
            '      _BaseMap:\n        m_Texture: {fileID: 0}',
        ).replace(
            f'      _BumpMap:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}',
            '      _BumpMap:\n        m_Texture: {fileID: 0}',
        )
        self.material.write_text(text)
        clean = '  m_Name: font\n' + text
        reference = self.source_reference('IamFish_VFX_vfx_premultiplied_bubble', clean)
        changes = Changes(self.root, False)
        install_shaders(self.assets, changes)

        self.material.write_text(clean.replace(SHADER, LIT))
        migration.migrate_material(self.material, self.assets, reference, changes)
        result = self.material.read_text()

        self.assertIn(f'_BaseMap:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}', result)
        self.assertIn(f'_BumpMap:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}', result)
        keywords = next(line for line in result.splitlines() if line.startswith('  m_ShaderKeywords:'))
        self.assertTrue({'_SURFACE_TYPE_TRANSPARENT', '_ALPHAPREMULTIPLY_ON', '_NORMALMAP'}
                        <= set(keywords.split(':', 1)[1].split()))
        self.assertIn('Texture2D_CDA70B61:', result)
        self.assertIn('Texture2D_D362E804:', result)
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index), [
            {'file': 'Material/font.mat', 'unverified': ['Texture2D_CDA70B61', 'Texture2D_D362E804']}
        ])
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index, reference), [])
        self.assertIsNone(migration.migrate_material(self.material, self.assets, reference, changes))

    def test_bread_collectible_diffuse_and_normal_bind_to_lit_slots(self):
        diffuse = 'Texture2D_7f49436ac46542be995c35a789bd803f'
        normal = 'Texture2D_ce499e3d047c4fc38bc6dcf1beecdd6e'
        self.write_material(diffuse, normal, guid=SHADER)
        self.material.write_text(self.material.read_text().replace(
            f'{normal}:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}',
            f'{normal}:\n        m_Texture: {{fileID: 2800000, guid: {NORMAL_TEXTURE}, type: 3}}',
        ))
        clean = '  m_Name: font\n' + self.material.read_text()
        reference = self.source_reference(
            'Shader Graphs_BreadCollectible_Shader Graph', clean
        )
        (self.assets / 'normal.png').touch()
        (self.assets / 'normal.png.meta').write_text(f'guid: {NORMAL_TEXTURE}\n')
        reference['guid_paths'][NORMAL_TEXTURE] = 'normal.png.meta'
        changes = Changes(self.root, False)
        install_shaders(self.assets, changes)

        self.material.write_text(clean.replace(SHADER, LIT))
        migration.migrate_material(self.material, self.assets, reference, changes)
        result = self.material.read_text()

        self.assertIn(f'_BaseMap:\n        m_Texture: {{fileID: 2800000, guid: {TEXTURE}, type: 3}}', result)
        self.assertIn(f'_BumpMap:\n        m_Texture: {{fileID: 2800000, guid: {NORMAL_TEXTURE}, type: 3}}', result)
        keywords = next(line for line in result.splitlines() if line.startswith('  m_ShaderKeywords:'))
        self.assertIn('_NORMALMAP', keywords)
        self.assertIn(f'{diffuse}:', result)
        self.assertIn(f'{normal}:', result)
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index, reference), [])
        self.assertIsNone(migration.migrate_material(self.material, self.assets, reference, changes))

    def test_premultiplied_particle_binds_only_base_and_normal_inputs(self):
        distortion = 'Texture2D_4F237303'
        base = 'Texture2D_CDA70B61'
        normal = 'Texture2D_D362E804'
        sparkle = '_sgvfxsparkle_1f6bdae3d7ed808db5a811fd0fb4c346_Texture2D7EEC065E_2039622641'
        self.write_material(distortion, base, normal, sparkle, guid=SHADER, extra=(
            '    m_Floats:\n'
            '      _Surface: 1\n'
            '      _BlendMode: 4\n'
            '      _SrcBlend: 1\n'
            '      _DstBlend: 10\n'
            '      _ZWrite: 0\n'
        ))
        clean = '  m_Name: font\n' + self.material.read_text()
        reference = self.source_reference('IamFish_VFX_vfx_premultiplied_particle', clean)
        changes = Changes(self.root, False)
        install_shaders(self.assets, changes)

        self.material.write_text(clean.replace(SHADER, LIT))
        migration.migrate_material(self.material, self.assets, reference, changes)
        result = self.material.read_text()

        self.assertIn('_BaseMap:', result)
        self.assertIn('_BumpMap:', result)
        keywords = next(line for line in result.splitlines() if line.startswith('  m_ShaderKeywords:'))
        self.assertTrue({'_SURFACE_TYPE_TRANSPARENT', '_ALPHAPREMULTIPLY_ON', '_NORMALMAP'}
                        <= set(keywords.split(':', 1)[1].split()))
        self.assertIn(f'{distortion}:', result)
        self.assertIn(f'{sparkle}:', result)
        self.assertEqual(audit.scan_texture_consumers(self.assets, self.index, reference), [
            {'file': 'Material/font.mat', 'unverified': [distortion, sparkle]}
        ])
        self.assertIsNone(migration.migrate_material(self.material, self.assets, reference, changes))

    def test_tree_graph_color_maps_to_base_color_only_with_its_bound_texture(self):
        source_color = '{r: 0.25, g: 0.5, b: 0.125, a: 0}'
        for existing_base, expected_alpha in [('      _BaseColor: {r: 1, g: 1, b: 1, a: 0.7}\n', '0.7'), ('', '1')]:
            with self.subTest(existing_base=bool(existing_base)):
                self.write_material(
                    'Texture2D_8ED1370B',
                    extra=(
                        '    m_Floats:\n'
                        '      _SurfaceType: 0\n'
                        '    m_Colors:\n'
                        f'      Color_12311D30: {source_color}\n'
                        f'{existing_base}'
                    ),
                )
                clean = '  m_Name: font\n' + self.material.read_text()
                reference = self.source_reference('Shader Graphs_Tree', clean)
                changes = Changes(self.root, False)
                install_shaders(self.assets, changes)
                self.material.write_text(clean.replace(SHADER, LIT))
                migration.migrate_material(self.material, self.assets, reference, changes)
                self.assertEqual(changes.pending, [])
                result = self.material.read_text()
                colors = migration._properties(result.splitlines(), 'm_Colors')
                base = colors['_BaseColor']
                line = result.splitlines()[base[0]]
                self.assertIn('{r: 0.25, g: 0.5, b: 0.125, a: ' + expected_alpha + '}', line)
                self.assertEqual(audit.scan_texture_consumers(self.assets, self.index, reference), [])
                self.assertIsNone(migration.migrate_material(self.material, self.assets, reference, changes))

    def test_tree_graph_color_binding_does_not_cross_shader_identity(self):
        self.write_material(
            'Texture2D_8ED1370B',
            extra=(
                '    m_Floats:\n'
                '      _SurfaceType: 0\n'
                '    m_Colors:\n'
                '      Color_12311D30: {r: 0.25, g: 0.5, b: 0.125, a: 0}\n'
                '      _BaseColor: {r: 1, g: 1, b: 1, a: 1}\n'
            ),
        )
        clean = '  m_Name: font\n' + self.material.read_text()
        reference = self.source_reference('Unrelated_Tree_Like_Graph', clean)
        changes = Changes(self.root, False)
        install_shaders(self.assets, changes)
        self.material.write_text(clean.replace(SHADER, LIT))
        migration.migrate_material(self.material, self.assets, reference, changes)
        colors = migration._properties(self.material.read_text().splitlines(), 'm_Colors')
        line = self.material.read_text().splitlines()[colors['_BaseColor'][0]]
        self.assertIn('{r: 1, g: 1, b: 1, a: 1}', line)
