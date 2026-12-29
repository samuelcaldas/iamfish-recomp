import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from migrate_hdrp_to_urp import _disable_pass, _order_vehicle_water  # noqa: E402


class LayerPassTests(unittest.TestCase):
    def test_pass_is_disabled_once_and_restored(self):
        lines = ['  disabledShaderPasses: []', '  m_SavedProperties:']
        _disable_pass(lines, 'UNIVERSALFORWARDONLY', True)
        _disable_pass(lines, 'UNIVERSALFORWARDONLY', True)
        self.assertEqual(lines, ['  disabledShaderPasses:', '  - UNIVERSALFORWARDONLY', '  m_SavedProperties:'])
        _disable_pass(lines, 'UNIVERSALFORWARDONLY', False)
        self.assertEqual(lines, ['  disabledShaderPasses: []', '  m_SavedProperties:'])

    def test_other_disabled_passes_stay(self):
        lines = ['  disabledShaderPasses:', '  - MOTIONVECTORS', '  m_SavedProperties:']
        _disable_pass(lines, 'UNIVERSALFORWARDONLY', True)
        self.assertEqual(lines[1:3], ['  - MOTIONVECTORS', '  - UNIVERSALFORWARDONLY'])


class VehicleWaterOrderTests(unittest.TestCase):
    def queue(self, floats):
        lines = ['  m_CustomRenderQueue: 3000', '  m_SavedProperties:', '    m_Floats:']
        lines += [f'    - {name}: {value}' for name, value in floats.items()]
        _order_vehicle_water(lines)
        return int(lines[0].split()[-1])

    def test_walls_are_marked_before_the_surface_is_tested(self):
        back = self.queue({'_SurfaceStencilComp': 8, '_SurfaceStencilRef': 128})
        front = self.queue({'_SurfaceStencilComp': 8, '_SurfaceStencilRef': 64})
        top = self.queue({'_SurfaceStencilComp': 3, '_SurfaceStencilRef': 128})
        self.assertLess(back, front)
        self.assertLess(front, top)
        self.assertEqual(self.queue({'_CustomStencilWriteValue': 128}), back)
        self.assertEqual(self.queue({'_CustomStencilWriteValue': 64}), front)


if __name__ == '__main__':
    unittest.main()
