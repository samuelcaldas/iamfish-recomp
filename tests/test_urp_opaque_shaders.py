"""Contract of the shared opaque lighting template and of each ported family."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_conversion import (
    GLOW_FAMILIES, OPAQUE_FAMILIES, PROP_FAMILIES, UNLIT_FAMILIES, WATER_FAMILIES, SHADERS, shader_for, shader_source)
from urp_opaque import HDR_COLOURS

PASSES = ('UniversalForward', 'ShadowCaster', 'DepthOnly', 'DepthNormals')
VARIANTS = ('LIGHTMAP_ON', 'DIRLIGHTMAP_COMBINED', 'SHADOWS_SHADOWMASK', 'LIGHTMAP_SHADOW_MIXING',
            '_MAIN_LIGHT_SHADOWS_CASCADE', '_ADDITIONAL_LIGHTS', '_ADDITIONAL_LIGHT_SHADOWS', '_SHADOWS_SOFT')

LIT_FAMILIES = (*OPAQUE_FAMILIES, *WATER_FAMILIES, *PROP_FAMILIES)
LAYERED_PASSES = Path(__file__).resolve().parents[1] / 'scripts/vfx/runtime/LayeredPasses.cs'
UNLIT = (*UNLIT_FAMILIES, *GLOW_FAMILIES)


class OpaqueShaderTest(unittest.TestCase):
    def test_every_family_lights_shadows_and_writes_depth(self):
        for family in LIT_FAMILIES:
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
        for family in (*LIT_FAMILIES, *UNLIT):
            source = shader_source(family)
            with self.subTest(family=family):
                self.assertEqual(source.count('CBUFFER_START(UnityPerMaterial)'), 1)
                buffer = source.partition('CBUFFER_START(UnityPerMaterial)')[2].partition('CBUFFER_END')[0]
                properties = source.partition('Properties {')[2].partition('SubShader')[0]
                for name in re.findall(r'(?m)^\s*(\w+) \("[^"]*", (?:Vector|Color|Float|Range)', properties):
                    self.assertRegex(buffer, rf'\b{name}\b')

    def test_colours_are_declared_as_colours_so_unity_converts_them_to_linear(self):
        for family in (*LIT_FAMILIES, *UNLIT):
            properties = shader_source(family).partition('Properties {')[2].partition('SubShader')[0]
            for hdr, name, kind in re.findall(r'(?m)^\s*(\[HDR\] )?(\w+) \("[^"]*", (Vector|Color)\)', properties):
                colour = re.search(r'(?i)tint[RGBA]$|colou?r|^_waterCol$|^_emissive_col$|_cubemapTint|^Color_|^_uvMaskEmission', name) is not None
                with self.subTest(family=family, name=name):
                    self.assertEqual(kind == 'Color', colour)
                    self.assertEqual(bool(hdr), name in HDR_COLOURS)

    def test_unlit_families_cancel_exposure_and_weight_colour_by_alpha(self):
        for family in UNLIT:
            source = shader_source(family)
            with self.subTest(family=family):
                self.assertIn('_IamFishUnlitScale', source)
                self.assertIn('_BlendMode < 1.5 ? shown.a : 1', source)
                self.assertNotRegex(source, r'// [A-Z]{4,}$')

    def test_lens_flare_places_its_quads_and_cancels_exposure(self):
        source = shader_source('LensFlare')
        self.assertEqual(source.count('float2(', source.index('SAMPLES[32]'), source.index('};', source.index('SAMPLES[32]'))), 32)
        self.assertIn('Blend One OneMinusSrcAlpha', source)
        self.assertIn('_IamFishUnlitScale', source)
        self.assertNotIn('TransformObjectToWorld', source)

    def test_soft_particles_fade_against_scene_depth(self):
        for family in ('ParticleSoft', 'ParticleFoam', 'ParticleSpark', 'ParticleBubble', 'ParticleUnlit'):
            self.assertIn('DepthBehind(i.pos, i.world)', shader_source(family))

    def test_water_composites_the_scene_and_leaves_no_placeholder(self):
        for family in WATER_FAMILIES:
            source = shader_source(family)
            with self.subTest(family=family):
                self.assertIn('SceneThroughWater(i, data.normalWS, data.viewDirectionWS) * (1 - surface.alpha), 1)', source)
                self.assertNotRegex(source, r'// SHEET|FOAM_(AXIS|SCALE|COVER|RIPPLE)|= CONTACT;')

    def test_cutout_emission_ignores_an_intensity_its_graphs_do_not_have(self):
        self.assertNotIn('_emissiveColourIntensity', shader_source('Cutout'))

    def test_texture_lerp_reads_its_plain_rgb_normal_like_the_original(self):
        self.assertNotIn('UnpackNormal(SAMPLE_TEXTURE2D(_BumpMap', shader_source('TextureLerp'))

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
                              ('Shader Graphs_Foliage_wind', 'Foliage'), ('HDRP_TerrainLit', 'Terrain'),
                              ('IamFish_Lighting_unlit-billboard', 'Billboard'),
                              ('Shader Graphs_Tree', 'Tree'), ('Shader Graphs_ss2_uv_mask', 'UvMask'),
                              ('Shader Graphs_ParticleUnlitSoft', 'ParticleUnlit'), ('HDRP_Unlit', 'Unlit'),
                              ('Shader Graphs_pbr_standard_transparent', 'Glass'),
                              ('arbitrary_water_graph_unlit-stencilonly', 'StencilOnly'),
                              ('Shader Graphs_bridge_pbr_standard_lerp_bc_opacity', 'Painted')):
            guid = 'a' * 32
            reference = {'guid_paths': {guid: f'Shader/{graph}.shader.meta'}}
            source = f'  m_Shader: {{fileID: 4800000, guid: {guid}, type: 3}}\n'
            expected = '69c1f799e772cb6438f56c23efccb782' if family == 'Terrain' else SHADERS[family]
            self.assertEqual(shader_for('Material/x.mat', source, reference), expected)


    def test_only_transparent_lit_sources_become_clear(self):
        guid = 'a' * 32
        source = f'  m_Shader: {{fileID: 4800000, guid: {guid}, type: 3}}\n    - _SurfaceType: SURFACE\n'
        for graph in ('HDRP_Lit', 'Shader Graphs_WaterDepthTestLit_MaskMap'):
            reference = {'guid_paths': {guid: f'Shader/{graph}.shader.meta'}}
            self.assertEqual(shader_for('Material/x.mat', source.replace('SURFACE', '1'), reference), SHADERS['ClearLit'])
            self.assertNotEqual(shader_for('Material/x.mat', source.replace('SURFACE', '0'), reference), SHADERS['ClearLit'])


class UnlitExposureTest(unittest.TestCase):
    FEATURE = Path(__file__).resolve().parents[1] / 'scripts/urp_fog/IamFishHeightFogFeature.cs'

    def test_globals_are_set_before_the_vulkan_only_exit(self):
        source = self.FEATURE.read_text()
        self.assertLess(source.index('renderer.EnqueuePass(lighting);'), source.index('!SupportsEnvironmentPass('))
        self.assertIn('"_IamFishUnlitScale"', source)

    def test_billboard_cancels_post_exposure_and_keeps_every_authored_fade(self):
        source = shader_source('Billboard')
        self.assertIn('_IamFishUnlitScale', source)
        for keyword in ('DEPTHFADE_ON', 'DISTFADE_ON', 'DISTSCALE_ON'):
            self.assertIn(f'#pragma shader_feature_local {keyword}', source)
        self.assertIn('"DisableBatching"="True"', source)


class RelatedFamiliesTest(unittest.TestCase):
    def test_only_conveyors_scroll_with_time(self):
        self.assertIn('_UVs * float4(1,1,1,_Time.y)', shader_source('Conveyor'))
        for name in ('Standard', 'Glass', 'Gradient', 'Painted'):
            self.assertNotIn('_Time', shader_source(name).split('ReadSurface')[1])

    def test_glass_keeps_highlights_and_ignores_opacity_when_opaque(self):
        source = shader_source('Glass')
        self.assertIn('#define _ALPHAPREMULTIPLY_ON 1', source)
        self.assertIn('Cubemap_4E94A0C2 ("Cubemap_4E94A0C2", Cube)', source)
        self.assertIn('_Surface != 0 ? Vector1_722C94D3 : 1', source)

    def test_clear_glass_keeps_its_opacity_and_adds_reflections(self):
        """URP opacity grows with metal, which would hide the fish inside a metallic bowl."""
        source = shader_source('ClearLit')
        self.assertLess(source.index('UniversalFragmentPBR(data'), source.index('lit.a = surface.transmittance.x;'))
        self.assertIn('ShadowVertex(Attributes a) { return (DepthVaryings)0; }', source)
        self.assertIn('ColorMask 0', shader_source('StencilOnly'))

    def test_gles3_draws_the_top_layers_in_a_second_pass_with_every_map(self):
        source = shader_source('Layered')
        self.assertEqual(source.count('{'), source.count('}'))
        desktop, small = source.split('    SubShader {')[1:]
        self.assertNotIn('exclude_renderers', source)
        # The first form reads every map at once; the limit set on phones must lie between it and all other shaders.
        for layer in range(4):
            self.assertIn(f'SAMPLE_TEXTURE2D(_lyr0{layer}BaseColour', desktop)
        limit = int(re.search(r'TwoPassLevel = (\d+);', LAYERED_PASSES.read_text(encoding='utf-8')).group(1))
        level = int(re.search(r'LOD (\d+)', desktop).group(1))
        self.assertTrue(400 < limit < level)
        self.assertNotIn('LOD ', small)
        bottom, top = small.split('Name "UpperLayers"')
        self.assertNotIn('SAMPLE_TEXTURE2D(_lyr02', bottom)
        for name in ('BaseColour', 'TintMask', 'MGOE', 'NormalMap', 'VBMM'):
            self.assertIn(f'SAMPLE_TEXTURE2D(_lyr03{name}', top)
        self.assertIn('ZTest Equal', top)
        # A name that URP draws by itself would mix the two programs object by object.
        self.assertIn('"LightMode"="IamFishUpperLayers"', top)
        self.assertNotIn('UniversalForwardOnly', source)

    def test_a_joined_object_keeps_the_texture_places_of_its_parts(self):
        """scripts/merging/JoinedMesh.cs writes the difference to TEXCOORD7."""
        for name in ('Layered', 'Standard'):
            source = shader_source(name)
            self.assertIn('float placeOffset : TEXCOORD7;', source)
            self.assertNotIn('o.objectOffset = ObjectOffset();', source)

    def test_normals_have_unit_length_on_every_target(self):
        for name in SHADERS:
            self.assertNotIn('= NormalizeNormalPerPixel(', shader_source(name), name)

    def test_bowl_water_follows_the_simulated_surface(self):
        source = shader_source('BowlWater')
        self.assertIn('Blend One OneMinusSrcAlpha ZWrite Off', source)
        self.assertIn('Stencil { Ref [_SurfaceStencilRef] Comp [_SurfaceStencilComp]', source)
        self.assertIn('Comp Always Pass Replace', shader_source('StencilOnly'))
        self.assertIn('clip(middle + (height * 2 - 1) * _FluidExtents.y - i.world.y)', source)
        self.assertIn('a.position.y = (height + a.position.y) * 2 * _FluidExtents.y', source)

    def test_tree_cards_face_the_camera_in_every_pass(self):
        source = shader_source('Tree')
        self.assertLess(source.index('GradientNoise((leaf.xz'), source.index('DepthVaryings DepthOf'))

    def test_uv_mask_covers_ten_bands_without_gaps(self):
        source = shader_source('UvMask')
        self.assertIn('if (band <= 0.1)', source)
        self.assertEqual(10, source.count('bandColour = _uvMaskBaseColour'))


if __name__ == '__main__':
    unittest.main()
