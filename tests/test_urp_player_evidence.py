"""Linux player capture eligibility and pixel-probe regressions."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import urp_evidence as evidence


class PlayerEvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.binary = self.root / 'Player.x86_64'
        data = self.root / 'Player_Data'
        data.mkdir()
        (data / 'globalgamemanagers').write_bytes(b'player')
        self.image = self.root / 'Gold_1_Master.png'
        self.image.write_bytes(b'\x89PNG\r\n\x1a\n' + bytes(8) + bytes.fromhex('00000500000002d0'))
        self.trace = self.image.with_suffix('.json')

    def status(self):
        report = evidence.manifest(self.binary, self.root, ['Gold_1_Master'])
        return report['scenes']['Gold_1_Master']['status']

    def test_file_without_camera_context_is_not_a_controlled_frame(self):
        self.assertEqual(self.status(), 'missing_context')

    def test_stale_menu_camera_and_visible_menu_block_level_review(self):
        self.trace.write_text('{"scene":"Gold_1_Master","cameraScene":"MainMenuEnvironment","stable":true}')
        self.assertEqual(self.status(), 'wrong_camera')
        self.trace.write_text('{"scene":"Gold_1_Master","cameraScene":"Gold_1_Master","stable":true,"menuVisible":true}')
        self.assertEqual(self.status(), 'menu_overlay')

    def test_stable_matching_camera_only_enters_review(self):
        self.trace.write_text('{"scene":"Gold_1_Master","cameraScene":"Gold_1_Master","stable":true,"menuVisible":false}')
        self.assertEqual(self.status(), 'pending_review')
        self.image.write_bytes(self.image.read_bytes()[:-4] + bytes.fromhex('00000200'))
        self.assertEqual(self.status(), 'wrong_size')

    def test_transition_pixels_verify_both_endpoints_and_direction(self):
        pixels = {'start': [0] * 4, 'middle': [255, 0, 255, 0], 'end': [255] * 4}
        self.assertTrue(evidence.transition_matches('WipeRight', pixels))
        self.assertFalse(evidence.transition_matches('WipeLeft', pixels))
        self.assertFalse(evidence.transition_matches('Dissolve', pixels))
        pixels['middle'] = [128] * 4
        self.assertTrue(evidence.transition_matches('Dissolve', pixels))
        pixels['start'] = [255] * 4
        self.assertFalse(evidence.transition_matches('Dissolve', pixels))
