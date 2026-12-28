"""Main cameras must draw the TransparentFX layer, and only they change."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_camera_masks import draw_transparent_layer  # noqa: E402

SCENE = '''%YAML 1.1
--- !u!1 &1
GameObject:
  m_Component:
  - component: {fileID: 2}
  m_TagString: MainCamera
--- !u!20 &2
Camera:
  m_CullingMask:
    serializedVersion: 2
    m_Bits: 1024
--- !u!1 &3
GameObject:
  m_Component:
  - component: {fileID: 4}
  m_TagString: Untagged
--- !u!20 &4
Camera:
  m_CullingMask:
    serializedVersion: 2
    m_Bits: 1024
'''


class CameraLayerTest(unittest.TestCase):
    def test_main_camera_gains_the_layer_once_and_others_stay(self):
        changed = draw_transparent_layer(SCENE)
        self.assertEqual(changed.count('m_Bits: 1026'), 1)
        self.assertEqual(changed.count('m_Bits: 1024'), 1)
        self.assertLess(changed.index('m_Bits: 1026'), changed.index('m_Bits: 1024'))
        self.assertEqual(draw_transparent_layer(changed), changed)


if __name__ == '__main__':
    unittest.main()
