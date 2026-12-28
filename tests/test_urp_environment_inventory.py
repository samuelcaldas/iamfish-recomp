"""Coverage for environment provenance and missing override assets."""
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from scripts.inventory_urp_environment import inventory, parameters
from urp_environment import HDRP_GUID, VOLUMES, install
from urp_io import Changes
from migrate_hdrp_to_urp import VOLUME_SCRIPT_MIGRATIONS


class EnvironmentInventoryTests(unittest.TestCase):
    def test_volume_mappings_use_source_export_guids(self):
        expected = {
            '884e70f1e5f1dbac114c963a05079a70',  # VisualEnvironment
            'aea17bbf022e5e00c577afeb4adeeea4',  # HDRISky
            'cc4926af1d1b3e66549417efdd75b7a0',  # GradientSky
            '08b3500920a9f2856cbafcba2eefb9df',  # PhysicallyBasedSky
            '05e9345f4553f314dc456f890d7ebc1f',  # IndirectLightingController
            'f3c83466a538e87de392c6930cca971c',  # HDShadowSettings
            'deffcd3e11e00883e3c64bf19b194a54',  # ScreenSpaceReflection
            '1e7be9fb04e6729cf11e9b0d9565b4ca',  # ScreenSpaceRefraction
            '157a5d9b89ed9df807ed57b64daee335',  # Tonemapping
        }
        self.assertEqual(set(VOLUMES), expected)
        self.assertEqual(HDRP_GUID, '512aa77d8175cea7a89da2135d1a39c1')
        self.assertEqual(set(VOLUME_SCRIPT_MIGRATIONS), {
            '5301cbabda7904e710d9da8236872c3b',  # Bloom
            '169ab9c52cd4e4fd4273dc031596ad29',  # LiftGammaGain
            '78acb0a8bca2d43db6711c8f8bc246b5',  # SplitToning
            '8dc3409383074f235decde1db484983a',  # ShadowsMidtonesHighlights
            '5810f201708766566ab831d9361013f1',  # Exposure
            '86e50549de7d5febd7d16a461c25d4f0',  # DepthOfField
            '95385f2cd1a10a1dda20cf9f3b03ec3f',  # Vignette
        })

    def test_custom_tone_curve_survives_and_older_conversions_are_repaired(self):
        clean = ('%YAML 1.1\n--- !u!114 &11400000\nMonoBehaviour:\n'
                 '  m_Script: {fileID: 11500000, guid: 157a5d9b89ed9df807ed57b64daee335, type: 3}\n  active: 1\n'
                 '  mode:\n    m_OverrideState: 1\n    m_Value: 3\n  toeStrength:\n    m_OverrideState: 1\n    m_Value: 0.65\n')
        older = clean.replace('157a5d9b89ed9df807ed57b64daee335', '97c23e3b12dc18c42a140437e53d3951').replace('m_Value: 3', 'm_Value: 2')
        for start in (clean, older):
            with tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                asset = project / 'Assets/MonoBehaviour/Tone.asset'
                asset.parent.mkdir(parents=True)
                asset.write_text(start)
                install(project / 'Assets', Changes(project, False), reference={'volumes': {'MonoBehaviour/Tone.asset': {'text': clean}}})
                self.assertEqual(asset.read_text(), clean.replace('157a5d9b89ed9df807ed57b64daee335', 'ac15f3179b7c4b208c2eea9cd1b9013c'))

    def test_clean_export_volume_guid_and_parameters_convert(self):
        source_guid = '884e70f1e5f1dbac114c963a05079a70'
        target_guid = 'ac15f3179b7c4b208c2eea9cd1b90134'
        original = (
            '%YAML 1.1\n--- !u!114 &11400000\nMonoBehaviour:\n'
            '  m_Script: {fileID: 11500000, guid: ' + source_guid + ', type: 3}\n'
            '  active: 0\n  skyType:\n    m_OverrideState: 1\n    m_Value: 0\n'
            '  foreignValue:\n    m_OverrideState: 1\n    m_Value: 9\n'
        )
        clean = original.replace('m_Value: 0', 'm_Value: 3', 1).replace('active: 0', 'active: 1')
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            assets = project / 'Assets'
            profile = assets / 'MonoBehaviour/Visual.asset'
            profile.parent.mkdir(parents=True)
            profile.write_text(original)
            install(assets, Changes(project, False), reference={
                'volumes': {'MonoBehaviour/Visual.asset': {'text': clean}}
            })
            converted = profile.read_text()
            self.assertIn(f'm_Script: {{fileID: 11500000, guid: {target_guid}, type: 3}}', converted)
            self.assertIn('  active: 1\n', converted)
            self.assertIn('m_Value: 3', converted)
            self.assertIn('foreignValue:', converted)
            self.assertIn('m_Value: 9', converted)

    def test_runtime_environment_defaults_come_from_clean_hdrp_default_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            assets = root / 'Assets'
            mono = assets / 'MonoBehaviour'
            mono.mkdir(parents=True)
            profile = mono / 'DefaultSettingsVolumeProfile.asset'
            profile.write_text(
                'components:\n'
                '  - {fileID: 11400000, guid: 11111111111111111111111111111111, type: 2}\n'
                '  - {fileID: 11400000, guid: 22222222222222222222222222222222, type: 2}\n'
                '  - {fileID: 11400000, guid: 33333333333333333333333333333333, type: 2}\n'
                + ''.join(f'  - {{fileID: 11400000, guid: {digit * 32}, type: 2}}\n' for digit in '4567'))
            for name, guid in (
                ('VisualEnvironment.asset', '11111111111111111111111111111111'),
                ('PhysicallyBasedSky.asset', '22222222222222222222222222222222'),
                ('Fog.asset', '33333333333333333333333333333333'),
                ('Tone.asset', '4' * 32), ('Shadow.asset', '5' * 32),
                ('Reflection.asset', '6' * 32), ('Refraction.asset', '7' * 32),
            ):
                (mono / f'{name}.meta').write_text(f'guid: {guid}\n')

            def source(fields):
                return ''.join(
                    f'  {name}:\n    m_OverrideState: 1\n    m_Value: {value}\n'
                    for name, value in fields.items())

            visual = source({'skyType': '4'})
            sky = source({
                'skyIntensityMode': '2', 'upperHemisphereLuxValue': '1', 'desiredLuxValue': '20000',
                'aerosolTint': '{r: 0.9, g: 0.9, b: 0.9, a: 1}', 'aerosolAnisotropy': '0',
                'alphaSaturation': '1', 'alphaMultiplier': '1',
                'groundTint': '{r: 0.09, g: 0.08, b: 0.1, a: 1}',
                'horizonTint': '{r: 0.9, g: 0.8, b: 1, a: 1}',
                'zenithTint': '{r: 1, g: 1, b: 1, a: 1}',
                'exposure': '1', 'multiplier': '2.5',
            })
            fog = source({
                'enabled': '1', 'colorMode': '1', 'color': '{r: 0.5, g: 0.5, b: 0.5, a: 1}',
                'tint': '{r: 1.6, g: 2, b: 2.4, a: 1}', 'maxFogDistance': '5000',
                'mipFogMaxMip': '0.5', 'mipFogNear': '0', 'mipFogFar': '1000',
                'baseHeight': '-100', 'maximumHeight': '120', 'meanFreePath': '62',
                'enableVolumetricFog': '1', 'albedo': '{r: 0.6, g: 1, b: 0.8, a: 1}',
                'globalLightProbeDimmer': '1', 'depthExtent': '64', 'anisotropy': '0.5',
                'sliceDistributionUniformity': '0.75',
            })
            fog = fog.replace('  albedo:\n    m_OverrideState: 1', '  albedo:\n    m_OverrideState: 0')
            sources = {
                'MonoBehaviour/VisualEnvironment.asset': {'type': 'VisualEnvironment', 'text': visual},
                'MonoBehaviour/PhysicallyBasedSky.asset': {'type': 'PhysicallyBasedSky', 'text': sky},
                'MonoBehaviour/Fog.asset': {'type': 'Fog', 'text': fog},
                'MonoBehaviour/Tone.asset': {'type': 'Tonemapping', 'text': source({
                    'mode': '3', 'toeStrength': '0.54', 'toeLength': '0.553', 'shoulderStrength': '0',
                    'shoulderLength': '0.5', 'shoulderAngle': '0', 'gamma': '1'})},
                'MonoBehaviour/Shadow.asset': {'type': 'HDShadowSettings', 'text': source({'maxShadowDistance': '80'})},
                'MonoBehaviour/Reflection.asset': {'type': 'ScreenSpaceReflection', 'text': source({
                    'enabled': '1', 'screenFadeDistance': '0.1', 'depthBufferThickness': '0.01'})},
                'MonoBehaviour/Refraction.asset': {'type': 'ScreenSpaceRefraction', 'text': source({'screenFadeDistance': '0.001'})},
            }
            (mono / 'VisualEnvironment.asset').write_text('')
            (mono / 'PhysicallyBasedSky.asset').write_text('')
            (mono / 'Fog.asset').write_text('')
            changes = Changes(root, False)
            install(assets, changes, reference={'volumes': sources})

            target = assets / 'IamFish/ExperimentalFog'
            self.assertIn('NoInterpIntParameter(4)', (target / 'IamFishEnvironment.cs').read_text())
            atmosphere = (target / 'IamFishAtmosphere.cs').read_text()
            self.assertIn('FloatParameter(2.5f)', atmosphere)
            self.assertIn('skyIntensityMode = new NoInterpIntParameter(2)', atmosphere)
            for sky_class in ('IamFishAtmosphere', 'IamFishGradient', 'IamFishHdri'):
                sky_script = (target / f'{sky_class}.cs').read_text()
                self.assertIn('NoInterpIntParameter skyIntensityMode', sky_script)
                self.assertIn('FloatParameter desiredLuxValue', sky_script)
                self.assertIn('FloatParameter upperHemisphereLuxValue', sky_script)
            fog_code = (target / 'IamFishHeightFog.cs').read_text()
            self.assertIn('BoolParameter(true)', fog_code)
            self.assertIn('MinFloatParameter(62f, 1f)', fog_code)
            self.assertIn('IamFishFogColorMode.SkyColor', fog_code)
            self.assertIn('toeStrength = new FloatParameter(0.54f)', (target / 'IamFishTone.cs').read_text())
            self.assertIn('maxShadowDistance = new FloatParameter(80f)', (target / 'IamFishShadow.cs').read_text())
            # A value that the profile has but does not switch on never reached HDRP's stack.
            self.assertIn('ColorParameter albedo = new ColorParameter(Color.white)', fog_code)
            mapping = changes.details['runtime_environment_defaults']
            self.assertEqual(mapping['status'], 'mapped')
            self.assertEqual(mapping['components']['IamFishAtmosphere']['source_asset'],
                             'MonoBehaviour/PhysicallyBasedSky.asset')

            again = Changes(root, False)
            install(assets, again, reference={'volumes': sources})
            self.assertEqual(again.changed, [])

    def test_parameter_override_and_value_remain_distinct(self):
        source = ('  meanFreePath:\n    m_OverrideState: 1\n    m_Value: 10\n'
                  '  tint:\n    m_OverrideState: 0\n    m_Value: {r: 1, g: 2, b: 3, a: 1}\n')
        self.assertEqual(parameters(source), {
            'meanFreePath': {'override': True, 'value': '10'},
            'tint': {'override': False, 'value': '{r: 1, g: 2, b: 3, a: 1}'},
        })

    def test_profiles_identify_attached_volume_and_missing_override(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            (assets / 'Scenes').mkdir()
            (assets / 'MonoBehaviour').mkdir()
            scene = assets / 'Scenes/Test.unity'
            scene.write_text(''.join(f'  {field}: 0\n' for field in (
                'm_Fog', 'm_FogColor', 'm_FogMode', 'm_FogDensity',
                'm_LinearFogStart', 'm_LinearFogEnd', 'm_AmbientMode', 'm_SkyboxMaterial')) +
                '--- !u!114 &19\nMonoBehaviour:\n'
                '  m_Enabled: 1\n  m_GameObject: {fileID: 7}\n'
                '  m_Script: {fileID: 11500000, guid: 172515602e62fb746b5d573b38a5fe58, type: 3}\n'
                '  isGlobal: 1\n  priority: 2\n  weight: 1\n  blendDistance: 0\n'
                '  sharedProfile: {fileID: 11400000, guid: 0123456789abcdef0123456789abcdef, type: 2}\n')
            (assets / 'MonoBehaviour/Profile.asset.meta').write_text('guid: 0123456789abcdef0123456789abcdef\n')
            component = assets / 'MonoBehaviour/Fog.asset'
            component.write_text('  active: 1\n  enabled:\n    m_OverrideState: 1\n    m_Value: 1\n')
            audit = {'scene_inventory': [{'scene': 'Scenes/Test.unity'}], 'volume_profile_audit': {
                'profiles': [{'profile': 'MonoBehaviour/Profile.asset', 'scenes': ['Scenes/Test.unity'],
                              'components': [{'type': 'HDRP Fog', 'asset': 'MonoBehaviour/Fog.asset'}]}]}}
            report = inventory(audit, assets)
            self.assertEqual(report['errors'], [])
            self.assertEqual(report['scenes'][0]['profiles'][0]['urp_volume_file_ids'], ['19'])
            self.assertEqual(report['scenes'][0]['urp_volumes'][0]['priority'], '2')
            component.unlink()
            self.assertIn('missing component: MonoBehaviour/Fog.asset', inventory(audit, assets)['errors'])

    def test_nine_types_and_local_global_consumers_survive_source_comparison(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            audit = self.create_profiles(assets)
            report = inventory(audit, assets)
            scene = report['scenes'][0]
            self.assertEqual(scene['profiles'][0]['urp_volume_file_ids'], ['10', '11'])
            self.assertEqual([v['is_global'] for v in scene['urp_volumes']], ['1', '0'])
            self.assertEqual(scene['urp_volumes'][1]['weight'], '0.25')
            self.assertEqual(scene['urp_volumes'][1]['blend_distance'], '2.5')
            self.assertEqual(len(scene['profiles'][0]['components']), 9)

    @staticmethod
    def create_profiles(assets):
        settings = ''.join(f'  {field}: 0\n' for field in (
            'm_Fog', 'm_FogColor', 'm_FogMode', 'm_FogDensity',
            'm_LinearFogStart', 'm_LinearFogEnd', 'm_AmbientMode', 'm_SkyboxMaterial'))
        volume = ('--- !u!114 &ID\nMonoBehaviour:\n  m_Enabled: 1\n'
                  '  m_Script: {fileID: 11500000, guid: 172515602e62fb746b5d573b38a5fe58, type: 3}\n'
                  '  isGlobal: GLOBAL\n  priority: 1\n  weight: 0.25\n  blendDistance: 2.5\n'
                  '  sharedProfile: {fileID: 11400000, guid: 0123456789abcdef0123456789abcdef, type: 2}\n')
        (assets / 'Test.unity').write_text(settings + volume.replace('&ID', '&10').replace('GLOBAL', '1')
                                          + volume.replace('&ID', '&11').replace('GLOBAL', '0'))
        (assets / 'Profile.asset.meta').write_text('guid: 0123456789abcdef0123456789abcdef\n')
        types = ['HDRP Fog', 'VisualEnvironment', 'PhysicallyBasedSky', 'HDRI Sky', 'Gradient Sky',
                 'IndirectLightingController', 'HDShadowSettings', 'HDRP Screen Space Reflection',
                 'HDRP Screen Space Refraction']
        components = [{'asset': f'{name}.asset', 'type': name} for name in types]
        for component in components:
            (assets / component['asset']).write_text('  active: 1\n  enabled:\n    m_OverrideState: 1\n    m_Value: 1\n')
        profile = {'profile': 'Profile.asset', 'scenes': ['Test.unity'], 'components': components}
        return {'scene_inventory': [{'scene': 'Test.unity'}], 'volume_profile_audit': {'profiles': [profile]}}

    def test_compare_active_overrides_against_clean_reference_and_consumer(self):
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            audit = self.create_profiles(assets)
            profile = audit['volume_profile_audit']['profiles'][0]
            profile['components'] = profile['components'][:1]
            path = assets / 'HDRP Fog.asset'
            clean = (path.read_text() + '  tint:\n    m_OverrideState: 0\n    m_Value: 7\n'
                     '  depthExtent:\n    m_OverrideState: 1\n    m_Value: 64\n'
                     '  denoisingMode:\n    m_OverrideState: 1\n    m_Value: 2\n')
            path.write_text(clean.replace('m_Value: 64', 'm_Value: 8').replace('m_Value: 7', 'm_Value: 6'))
            reference = {'volumes': {path.name: {'type': 'Fog', 'text': clean}}}
            feature = assets / 'IamFish/ExperimentalFog/IamFishHeightFogFeature.cs'
            feature.parent.mkdir(parents=True)
            feature.write_text('var fog = stack.GetComponent<IamFishHeightFog>();\n'
                               'bool enabled = fog.enabled.value; // fog.depthExtent.value\n')
            report = inventory(audit, assets, reference)
            component = report['scenes'][0]['profiles'][0]['components'][0]
            self.assertEqual(component['source_parameters']['depthExtent']['value'], '64')
            self.assertEqual(component['parameters']['depthExtent']['value'], '8')
            self.assertEqual(component['unmanaged_overrides'], ['denoisingMode'])
            self.assertEqual(component['unread_overrides'], ['depthExtent'])
            self.assertEqual(component['differences'], ['depthExtent'])
            self.assertTrue(report['errors'])
            path.write_text(clean.replace('active: 1', 'active: 0'))
            next_report = inventory(audit, assets, reference)
            record = next_report['scenes'][0]['profiles'][0]['components'][0]
            self.assertEqual(record['differences'], ['active'])
            self.assertIn('missing source: HDRP Fog.asset', inventory(audit, assets, {'volumes': {}})['errors'])


if __name__ == '__main__':
    unittest.main()
