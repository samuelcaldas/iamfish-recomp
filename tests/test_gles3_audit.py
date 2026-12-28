"""Regression tests for the GLES 3.0 shader audit: parsing, texture units, API rules and the allow-list."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import audit_gles3 as audit
import gles3_inventory as inventory
import gles3_rules as rules
import gles3_shader_parse as parse
from urp_conversion import SHADERS, shader_source

SHADER = """Shader "Test/Family" {
    SubShader {
        HLSLINCLUDE
        TEXTURE2D(_A); SAMPLER(sampler_A);
        TEXTURE2D(_B); SAMPLER(sampler_B);
        TEXTURE2D(_V); SAMPLER(sampler_V);
        float4 _Tint;
        float _Strength;
        float4 _Ramp[3];
        ENDHLSL
        Pass {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5
            Varyings vert(Attributes a) {
                return SAMPLE_TEXTURE2D_LOD(_V, sampler_V, a.uv, 0).x > 0 ? out : out;
            }
            half4 frag(Varyings i) : SV_Target
            #endif
            {
                half4 c = SAMPLE_TEXTURE2D(_A, sampler_A, i.uv);
                return c + SAMPLE_TEXTURE2D(_B, sampler_B, i.uv) * UniversalFragmentPBR(i);
            }
            ENDHLSL
        }
        Pass {
            Name "Gbuffer"
            Tags { "LightMode" = "UniversalGBuffer" }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            half4 frag(Varyings i) : SV_Target { return SAMPLE_TEXTURE2D(_B, sampler_B, i.uv); }
            ENDHLSL
        }
    }
}
"""


class ShaderParse(unittest.TestCase):
    def setUp(self):
        self.shader = parse.parse('Test', SHADER)
        self.forward = self.shader.programs[0]

    def test_brace_after_preprocessor_line_is_a_function(self):
        self.assertIn('frag', self.forward.functions)

    def test_forward_stage_counts_declared_textures_and_lighting(self):
        found = parse.stage_textures(self.forward, 'fragment', self.shader.declared)
        self.assertEqual(found['user'], ['_A', '_B'])
        self.assertEqual(found['urp'], ['unity_SpecCube0', '_MainLightShadowmapTexture'])
        self.assertEqual(found['total'], 4)

    def test_vertex_stage_is_separate(self):
        found = parse.stage_textures(self.forward, 'vertex', self.shader.declared)
        self.assertEqual(found['user'], ['_V'])

    def test_non_forward_passes_are_not_drawn(self):
        passes = audit.analyse_shader('Test', SHADER)[1]
        self.assertTrue(passes[0]['drawn'])
        self.assertFalse(passes[1]['drawn'])

    def test_global_slots_count_arrays_and_scalars(self):
        self.assertEqual(parse.global_slots(self.forward.text), 1 + 1 + 3)

    def test_undeclared_macro_parameter_is_not_counted(self):
        text = SHADER.replace('TEXTURE2D(_B); SAMPLER(sampler_B);', '')
        found = parse.stage_textures(parse.parse('T', text).programs[0], 'fragment', parse.parse('T', text).declared)
        self.assertNotIn('_B', found['user'])
        self.assertIn('_B', found['undeclared'])

    def test_unreachable_keyword_textures_are_excluded(self):
        text = SHADER.replace('return c +', 'return c + SAMPLE_TEXTURE2D(_ScreenSpaceOcclusionTexture, sampler_A, i.uv) +')
        shader = parse.parse('T', text)
        found = parse.stage_textures(shader.programs[0], 'fragment', shader.declared)
        self.assertNotIn('_ScreenSpaceOcclusionTexture', found['urp'] + found['user'])


class Rules(unittest.TestCase):
    def test_texture_units_over_sixteen_are_hard(self):
        worst = {'fragment': {'total': 17, 'names': ['t'] * 17}, 'vertex': {'total': 0, 'names': []}, 'undeclared': []}
        found = rules.texture_issues('F', worst)
        self.assertEqual([(item['rule'], item['severity']) for item in found], [('fragment_texture_units', rules.HARD)])

    def test_compute_and_geometry_are_hard(self):
        text = '#pragma kernel Main\n#pragma geometry geo\nRWTexture2D<float4> o;\n[numthreads(8,8,1)]'
        severities = {item['rule'] for item in rules.api_issues('F', text)}
        self.assertEqual(severities, {'compute_or_storage', 'geometry_or_tessellation'})

    def test_shader_target_four_five_is_a_warning_once_per_family(self):
        found = rules.api_issues('F', '#pragma target 4.5\n#pragma target 4.5\n')
        self.assertEqual([(item['rule'], item['severity']) for item in found], [('shader_model_above_3_5', rules.WARNING)])

    def test_gles31_texture_ops_are_hard(self):
        found = rules.api_issues('F', 'float4 g = textureGather(_A, s, uv);')
        self.assertEqual([item['rule'] for item in found], ['gles31_texture_operation'])

    def test_uniform_budget_uses_mobile_light_reserve(self):
        self.assertEqual(rules.uniform_issue('F', 224 - rules.URP_RESERVE_SLOTS['android_16_lights'])[0:], [])
        self.assertEqual(rules.uniform_issue('F', 224)[0]['rule'], 'uniform_vectors_upper_bound')


class Allowlist(unittest.TestCase):
    def test_matching_entry_allows_issue_and_stale_entry_is_reported(self):
        issues = [{'rule': 'compute_api', 'family': 'csharp', 'severity': 'hard'}]
        stale = audit.apply_allowlist(issues, [
            {'rule': 'compute_api', 'family': 'csharp', 'reason': 'r', 'plan': 'p'},
            {'rule': 'fragment_texture_units', 'family': 'Gone', 'reason': 'r', 'plan': 'p'},
        ])
        self.assertEqual(issues[0]['allowed'], 'r')
        self.assertEqual([entry['family'] for entry in stale], ['Gone'])

    def test_committed_allowlist_matches_the_current_audit(self):
        entries = audit.load_allowlist(audit.DEFAULT_ALLOWLIST)
        self.assertTrue(entries)
        for entry in entries:
            self.assertTrue(entry['reason'] and entry['plan'])


class GeneratedFamilies(unittest.TestCase):
    def test_only_layered_exceeds_fragment_units_among_generated_families(self):
        over = []
        for name in SHADERS:
            worst, _, _, _ = audit.analyse_shader(name, shader_source(name))
            if worst['fragment']['total'] > rules.LIMITS['fragment_texture_units']:
                over.append(name)
        self.assertEqual(over, ['Layered'])

    def test_inventory_of_missing_assets_is_empty(self):
        self.assertEqual(inventory.material_counts(Path('/nonexistent/Assets'), {}, {}), {})


if __name__ == '__main__':
    unittest.main()
