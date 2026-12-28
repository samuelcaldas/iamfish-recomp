"""The shader gate must see every compiler message and every material variant."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_urp_shaders import every_variant, log_messages, summarize

LOG = """Compiling shader "IAmFish/Billboard" pass "Pass 0" (vp)
Shader error in 'IAmFish/Billboard': undeclared identifier 'SRGBToLinear' at line 85 (on vulkan)
Shader warning in 'Hidden/Fog': use of potentially uninitialized variable (skyColor) at line 28 (on gles3)
Shader error in 'IAmFish/Bare': no line given
"""


class ShaderGate(unittest.TestCase):
    def test_errors_found_only_in_the_log_fail_the_gate(self):
        report = summarize([['ok', 'Assets/A.shader', '', '0', '']] + log_messages(LOG), ['A.shader'])
        self.assertEqual([row[0] for row in report['errors']], ['Bare', 'Billboard'])
        self.assertEqual(report['errors'][1][2], '85')
        self.assertEqual(len(report['warnings']), 1)

    def test_a_clean_log_reports_nothing(self):
        self.assertEqual(log_messages('Compiling shader\n'), [])

    def test_material_features_are_always_compiled(self):
        self.assertEqual(every_variant('#pragma shader_feature_local A_ON'), '#pragma multi_compile_local A_ON')


if __name__ == '__main__':
    unittest.main()
