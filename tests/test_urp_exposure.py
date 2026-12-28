"""ADR 0004: one reference exposure for lights, light scripts and volumes."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from urp_exposure import (EXPOSURE, HDRP_LIGHT_DATA, LIGHT_SCRIPTS, convert_exposure_volume, convert_flare_script, convert_light_clip, convert_light_scripts,
                          light_intensity, light_scripts, post_exposure)
from audit_urp_migration import audit_exposure_migration, URP_COLOR_ADJUSTMENTS_SCRIPT_GUID
from migrate_hdrp_to_urp import convert_emission
from urp_opaque import dissolve_shader, layered_shader, standard_shader
from urp_reference import scene_data

DISTANCE = next(guid for guid, rule in LIGHT_SCRIPTS.items() if rule['unit'] == 'authored')
FLASH = next(guid for guid, rule in LIGHT_SCRIPTS.items() if '_fullIntensity' in rule['fields'])
SCENE = f"""%YAML 1.1
--- !u!1 &1
GameObject:
  m_Name: Lamp
--- !u!108 &2
Light:
  m_GameObject: {{fileID: 1}}
  m_Intensity: 1000
--- !u!114 &3
MonoBehaviour:
  m_GameObject: {{fileID: 1}}
  m_Script: {{fileID: 11500000, guid: aa, type: 3}}
  m_Intensity: 4000
  m_LightUnit: 0
--- !u!114 &4
MonoBehaviour:
  m_GameObject: {{fileID: 1}}
  m_Script: {{fileID: 11500000, guid: {DISTANCE}, type: 3}}
  _minIntensity: 25
  _maxIntensity: 9000000
"""


def volume(mode=0, fixed='12.43', compensation='1', override=1):
    return (f"MonoBehaviour:\n  active: 1\n  m_AdvancedMode: 0\n  mode:\n    m_OverrideState: 1\n    m_Value: {mode}\n"
            f"  fixedExposure:\n    m_OverrideState: 1\n    m_Value: {fixed}\n"
            f"  compensation:\n    m_OverrideState: {override}\n    m_Value: {compensation}\n")


class ExposureTests(unittest.TestCase):
    def test_reference_multiplier_and_light(self):
        self.assertAlmostEqual(EXPOSURE, 1 / (1.2 * 2 ** 11))
        self.assertAlmostEqual(float(light_intensity('46000')), 46000 * EXPOSURE / math.pi, places=3)
        self.assertEqual(light_intensity('0'), '0')

    def test_small_and_large_values_are_not_clamped(self):
        self.assertLess(float(light_intensity('3')), 0.001)
        self.assertGreater(float(light_intensity('1000000')), 100)

    def test_volume_offset(self):
        self.assertAlmostEqual(post_exposure(12.43, 1), -0.43)
        self.assertAlmostEqual(post_exposure(11, 0), 0)

    def test_volume_conversion_is_repeatable(self):
        once, value, issue = convert_exposure_volume(volume())
        self.assertIn('  postExposure:\n    m_OverrideState: 1\n    m_Value: -0.43\n', once)
        self.assertEqual((round(value, 2), issue), (-0.43, None))
        self.assertEqual(convert_exposure_volume(once)[0], once)

    def test_missing_compensation_override_uses_hdrp_default(self):
        _, value, issue = convert_exposure_volume(volume(fixed='9.6', override=0))
        self.assertAlmostEqual(value, 11 - 9.6)
        self.assertIn('compensation', issue)

    def test_physical_camera_mode_stays_neutral_and_is_reported(self):
        text, value, issue = convert_exposure_volume(volume(mode=3))
        self.assertIsNone(value)
        self.assertIn('mode 3', issue)
        self.assertIn('  postExposure:\n    m_OverrideState: 0\n    m_Value: 0\n', text)

    def test_audit_flags_only_volumes_off_the_reference(self):
        head = f"MonoBehaviour:\n  m_Script: {{fileID: 11500000, guid: {URP_COLOR_ADJUSTMENTS_SCRIPT_GUID}, type: 3}}\n"
        with tempfile.TemporaryDirectory() as folder:
            mono = Path(folder) / 'MonoBehaviour'
            mono.mkdir()
            (mono / 'Exposure_1.asset').write_text(head + volume())
            self.assertEqual(audit_exposure_migration(Path(folder))['off_reference_exposure_count'], 1)
            (mono / 'Exposure_1.asset').write_text(head + convert_exposure_volume(volume())[0])
            self.assertEqual(audit_exposure_migration(Path(folder))['off_reference_exposure_count'], 0)

    def test_reference_keeps_authored_script_values_in_candela(self):
        found = light_scripts(SCENE)
        self.assertEqual(found, {'4': {'_minIntensity': 6.25, '_maxIntensity': 2250000.0}})
        self.assertEqual(scene_data(SCENE, 'x')['light_scripts'], found)

    def test_script_conversion_is_repeatable(self):
        source = light_scripts(SCENE)
        once, issues = convert_light_scripts(SCENE, source)
        self.assertEqual(issues, [])
        self.assertIn('_maxIntensity: ' + light_intensity('2250000'), once)
        self.assertEqual(convert_light_scripts(once, source)[0], once)

    def test_candela_script_needs_no_unit_ratio(self):
        text = SCENE.replace(DISTANCE, FLASH).replace('_maxIntensity: 9000000', '_fullIntensity: 750')
        self.assertEqual(light_scripts(text), {'4': {'_fullIntensity': 750.0}})

    def test_emission_follows_the_exposure_weight(self):
        material = ('Material:\n  m_ShaderKeywords: \n  m_SavedProperties:\n    m_Floats:\n'
                    '    - _EmissiveExposureWeight: {}\n    m_Colors:\n    - _EmissiveColor: {{r: {}, g: 0, b: 0, a: 1}}\n')
        for weight, red, expected in ((1, 4096, 4096 * EXPOSURE), (0, 70, 70), (1, 0, 0)):
            target = '  m_ShaderKeywords: _EMISSION\n  m_SavedProperties:\n    m_Colors:\n    - _EmissionColor: {r: 9, g: 9, b: 9, a: 1}'.splitlines()
            convert_emission(material.format(weight, red), target)
            self.assertIn(f'r: {expected:.6g},', target[3])
            self.assertEqual('_EMISSION' in target[0], red > 0)

    def test_shaders_expand_the_reference_exposure(self):
        for shader in (standard_shader(), layered_shader(), dissolve_shader()):
            self.assertNotIn('REFERENCE_EXPOSURE', shader)
            self.assertIn(format(EXPOSURE, '.8g'), shader)

    def test_light_clip_is_rebound_scaled_once_and_leaves_other_curves(self):
        curve = ('  - curve:\n      m_Curve:\n      - time: 1\n        value: {v}\n        inSlope: -6e+03\n'
                 '    attribute: {a}\n    path: \n    classID: 114\n    script: {{fileID: 11500000, guid: {g}, type: 3}}\n')
        text = ('  m_FloatCurves:\n' + curve.format(v=6000, a='m_Intensity', g=HDRP_LIGHT_DATA)
                + curve.format(v=7, a='other', g='b' * 32) + '    - path: 0\n      script: '
                + f'{{fileID: 11500000, guid: {HDRP_LIGHT_DATA}, type: 3}}\n      typeID: 114\n')
        once = convert_light_clip(text, 2)
        self.assertIn('value: ' + light_intensity(12000), once)
        self.assertIn('inSlope: ' + light_intensity(-12000), once)
        self.assertIn('classID: 108\n    script: {fileID: 0}', once)
        self.assertIn('typeID: 108', once)
        self.assertIn('value: 7\n        inSlope: -6e+03', once)
        self.assertNotIn(HDRP_LIGHT_DATA, once)
        self.assertEqual(convert_light_clip(once, 2), once)

    def test_lens_flare_reads_the_authored_intensity_once(self):
        once = convert_flare_script('flare.Color * m_Light.color * m_Light.intensity;')
        factor = float(once.split('intensity * ')[1].rstrip('f;'))
        self.assertAlmostEqual(float(light_intensity(731.7871)) * factor, 731.7871, places=1)
        self.assertEqual(convert_flare_script(once), once)
        with self.assertRaises(ValueError):
            convert_flare_script('no light here')

    def test_missing_target_component_is_reported(self):
        self.assertTrue(convert_light_scripts('%YAML 1.1\n', light_scripts(SCENE))[1])


if __name__ == '__main__':
    unittest.main()
