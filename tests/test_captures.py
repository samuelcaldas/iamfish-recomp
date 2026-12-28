"""The capture gate must reject covered screens and accept scenes."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    import numpy as np
    from check_captures import flatness
except ImportError as error:
    raise unittest.SkipTest(f'needs requirements.txt: {error}')


class CaptureTests(unittest.TestCase):
    def test_flat_screen_scores_high_even_with_a_console_below(self):
        image = np.full((100, 100, 3), 245, np.uint8)
        image[60:, :50] = 30
        self.assertGreater(flatness(image), 0.95)

    def test_varied_scene_scores_low(self):
        self.assertLess(flatness(np.random.default_rng(1).integers(0, 255, (100, 100, 3), np.uint8)), 0.2)


if __name__ == '__main__':
    unittest.main()
