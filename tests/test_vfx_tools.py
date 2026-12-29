"""Tests of the readers of the original VFX Graph effects (scripts/vfx)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/vfx'))
from effect_expressions import readable_effect  # noqa: E402
from program_text import readable  # noqa: E402


def item(operation, *data):
    padded = [*data, -1, -1, -1, -1]
    return {'op': operation, **{f'data[{i}]': padded[i] for i in range(4)}}


class ExpressionText(unittest.TestCase):
    def test_exposed_value_keeps_its_name(self):
        info = {'m_InitialEventName': 'OnPlay', 'm_PreWarmStepCount': 0, 'm_PreWarmDeltaTime': 0.05,
                'm_Expressions': {'m_Expressions': [item(1), item(1), item(42, 0, 1)]},
                'm_ExposedExpressions': [{'nameId': 'Rate', 'index': 0}],
                'm_PropertySheet': {'m_Float': {'m_Array': [{'m_ExpressionIndex': 0, 'm_Value': 5.0},
                                                           {'m_ExpressionIndex': 1, 'm_Value': 0.0}]}}}
        system = {'name': 'Spawn', 'type': 0, 'capacity': 0, 'buffers': [], 'tasks': [
            {'processor': {'fileID': 0}, 'type': 1, 'values': [{'nameId': 'Rate', 'index': 2}]}]}
        effect = readable_effect({'m_Infos': info, 'm_Systems': [system]}, {})
        self.assertEqual(effect['systems'][0]['tasks'][0]['values']['Rate'], 'Max(<Rate=5.0>, 0.0)')
        self.assertEqual(effect['exposed'], {'Rate': 5.0})


class ProgramText(unittest.TestCase):
    def test_names_parameters_and_random_draws(self):
        glsl = '''void main()
{
    r0.x = intBitsToFloat((1664525 * floatBitsToInt(r0.x)) + 1013904223);
    r1.x = uintBitsToFloat(floatBitsToUint(r0.x) >> 9u);
    r1.x = intBitsToFloat(floatBitsToInt(r1.x) + 1065353216);
    r1.x += (-1.0);
    r1.x = fma(r1.x, 0.39999997615814208984375, cb0_0._m0[1u].y);
}'''
        buffers = [{'name': 'parameters', 'params': [
            {'name': 'Life', 'offset': 20, 'rowCount': 1, 'colCount': 1}]}]
        text = readable(glsl, buffers)
        self.assertIn('r1.x = RANDOM;', text)
        self.assertIn('fma(r1.x, 0.4, {Life})', text)


if __name__ == '__main__':
    unittest.main()
