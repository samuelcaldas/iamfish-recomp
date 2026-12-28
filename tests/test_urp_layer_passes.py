import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from migrate_hdrp_to_urp import _disable_pass  # noqa: E402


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


if __name__ == '__main__':
    unittest.main()
