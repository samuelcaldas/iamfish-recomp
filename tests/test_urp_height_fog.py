"""Safety and serialization tests for opt-in fog installation."""
import tempfile
import unittest
from pathlib import Path
from scripts.install_urp_height_fog import FOG_GUID, HDRP_GUID, install


class FogInstallerTests(unittest.TestCase):
    def test_explicit_conversion_preserves_other_serialized_data_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            assets = project / 'Assets'
            assets.mkdir()
            fog = assets / 'Fog.asset'
            original = ('MonoBehaviour:\n'
                        f'  m_Script: {{fileID: 11500000, guid: {HDRP_GUID}, type: 3}}\n'
                        '  meanFreePath:\n    m_OverrideState: 1\n    m_Value: 4\n'
                        '  enableVolumetricFog:\n    m_OverrideState: 1\n    m_Value: 1\n')
            fog.write_text(original)
            self.assertEqual(install(project, []), (11, 0))
            self.assertEqual(fog.read_text(), original)
            self.assertEqual(install(project, [fog]), (11, 1))
            self.assertEqual(fog.read_text(), original.replace(HDRP_GUID, FOG_GUID))
            self.assertEqual(install(project, [fog]), (11, 0))

    def test_invalid_selection_is_rejected_before_installing_anything(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / 'Assets').mkdir()
            fog = project / 'Assets/Fog.asset'
            fog.write_text('not a fog component')
            with self.assertRaises(ValueError):
                install(project, [fog])
            self.assertFalse((project / 'Assets/IamFish/ExperimentalFog').exists())

    def test_foreign_collision_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            target = project / 'Assets/IamFish/ExperimentalFog'
            target.mkdir(parents=True)
            asset = target / 'IamFishHeightFog.cs'
            asset.write_text('user data')
            with self.assertRaises(ValueError):
                install(project, [])
            self.assertEqual(asset.read_text(), 'user data')


if __name__ == '__main__':
    unittest.main()
