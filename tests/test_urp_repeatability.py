"""Regression checks for reference-driven URP conversion."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import migrate_hdrp_to_urp as migration
import prepare_unity_project as prepare
from urp_reference import digest, load, scene_data
from urp_io import Changes, configure_manifest, write_changed
from urp_conversion import convert_cameras, HD_CAMERA, URP_CAMERA_DATA_GUID, LIT, transitions
from audit_urp_migration import pass_evidence, scan_unbound_material_textures, scan_texture_consumers


class TestConversion(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.assets = self.root / 'Assets'
        self.assets.mkdir()

    def test_atomic_interrupt_then_retry(self):
        path = self.assets / 'foo'
        path.write_text('old')
        with patch('urp_io.os.replace', side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                write_changed(path, 'new')
        self.assertEqual(path.read_text(), 'old')
        self.assertEqual(list(self.assets.iterdir()), [path])
        self.assertTrue(write_changed(path, 'new'))
        stamp = path.stat().st_mtime_ns
        self.assertFalse(write_changed(path, 'new'))
        self.assertEqual(path.stat().st_mtime_ns, stamp)

    def test_camera_identity(self):
        text = f"""%YAML 1.1
--- !u!1 &12
GameObject:
  m_Name: HDAdditionalCameraData
  - component: {{fileID: -30}}
--- !u!114 &-30
MonoBehaviour:
  m_GameObject: {{fileID: 12}}
  m_Script: {{fileID: 11500000, guid: {HD_CAMERA}, type: 3}}
  volumeLayerMask:
    serializedVersion: 2
    m_Bits: 1
--- !u!114 &31
MonoBehaviour:
  m_Name: VisualEnvironment
"""
        fixed, issues, count = convert_cameras(text, {'12': 17})
        self.assertEqual((issues, count), ([], 1))
        for token in ('HDAdditionalCameraData', 'VisualEnvironment', 'm_Bits: 17',
                      URP_CAMERA_DATA_GUID, 'fileID: -30'):
            self.assertIn(token, fixed)
        self.assertEqual(convert_cameras(fixed, {'12': 17})[0], fixed)
        self.assertTrue(convert_cameras(text.replace('fileID: -30', 'fileID: 30'), {})[1])

    def camera_pair(self, linked):
        source = "%YAML 1.1\n--- !u!1 &7\nGameObject:\n  m_Component:\n"
        source += ''.join(f'  - component: {{fileID: {key}}}\n' for key in ['21', *linked])
        source += '--- !u!20 &21\nCamera:\n  m_GameObject: {fileID: 7}\n'
        for key, mask in [('-50', 17), ('55', 1)]:
            source += f'--- !u!114 &{key}\nMonoBehaviour:\n  m_GameObject: {{fileID: 7}}\n  m_Enabled: 1\n'
            source += f'  m_Script: {{fileID: 11500000, guid: {HD_CAMERA}, type: 3}}\n'
            source += f'  volumeLayerMask:\n    serializedVersion: 2\n    m_Bits: {mask}\n'
        return source

    def run_camera_migration(self, scene, target):
        path = self.assets / 'level.unity'
        path.write_text(target)
        changes = Changes(self.root, False)
        reports = migration.migrate_cameras(self.assets, {'scenes': {path.name: scene}}, changes)
        return path.read_text(), changes.pending, reports[path.name]

    def test_only_reciprocally_linked_source_controls_volume_mask(self):
        target = self.camera_pair(['-50']).partition('--- !u!114 &55')[0].replace('m_Bits: 17', 'm_Bits: 99')
        for key, mask in [('-50', 17), ('55', 1)]:
            scene = scene_data(self.camera_pair([key]), HD_CAMERA)
            fixed, pending, report = self.run_camera_migration(scene, target.replace('-50', '71'))
            self.assertEqual(pending, [])
            self.assertIn(f'm_Bits: {mask}\n', fixed)
            self.assertEqual(report['camera_identities']['7']['linked_data_ids'], [key])
            self.assertEqual(self.run_camera_migration(scene, fixed)[:2], (fixed, []))

    def test_two_live_links_do_not_choose_by_mask_order_or_reused_target_id(self):
        scene = scene_data(self.camera_pair(['55', '-50']), HD_CAMERA)
        target = self.camera_pair(['-50']).partition('--- !u!114 &55')[0].replace('m_Bits: 17', 'm_Bits: 99')
        fixed, pending, report = self.run_camera_migration(scene, target)
        self.assertEqual(pending, ['level.unity: ambiguous source camera 7'])
        self.assertIn('m_Bits: 99\n', fixed)
        self.assertIn('camera_identities', report)
        identity = report['camera_identities']['7']
        self.assertEqual(identity['source_camera_ids'], ['21'])
        self.assertCountEqual(identity['linked_data_ids'], ['55', '-50'])
        self.assertEqual(identity['target_camera_ids'], ['21'])

    def test_reference_does_not_publish_last_conflicting_mask_as_the_camera_default(self):
        source = self.camera_pair(['-50', '55'])
        self.assertIsNone(scene_data(source, HD_CAMERA)['cameras']['7'])
        disabled = source.replace('m_Enabled: 1', 'm_Enabled: 0', 1)
        self.assertEqual(scene_data(disabled, HD_CAMERA)['cameras']['7'], 1)

    def test_missing_or_changed_camera_link_remains_pending(self):
        source = self.camera_pair(['-50'])
        target = source.partition('--- !u!114 &55')[0]
        scene = scene_data(source, HD_CAMERA)
        mismatched = target.replace('fileID: 21', 'fileID: 23').replace('&21', '&23')
        self.assertTrue(self.run_camera_migration(scene, mismatched)[1])
        scene.pop('camera_links', None)
        self.assertTrue(self.run_camera_migration(scene, target)[1])

    def test_reference_links_source_camera_and_components_by_owner(self):
        source = self.camera_pair(['-50'])
        scene = scene_data(source, HD_CAMERA)
        identity = scene['camera_links']['7']
        self.assertEqual(identity['camera_ids'], ['21'])
        self.assertIn('-50', identity['component_ids'])
        target = self.camera_pair(['-50']).partition('--- !u!114 &55')[0].replace('m_Bits: 17', 'm_Bits: 99')
        fixed, pending, report = self.run_camera_migration(scene, target)
        self.assertEqual(pending, [])
        self.assertEqual(report['camera_identities']['7']['linked_data_ids'], ['-50'])
        self.assertIn('m_Bits: 17\n', fixed)

    def test_manifest_preserves_registry(self):
        data = {'scopedRegistries': ['local'], 'dependencies': {'com.unity.render-pipelines.high-definition': '10'}}
        result = configure_manifest(data)
        self.assertEqual(result['scopedRegistries'], ['local'])
        self.assertEqual(configure_manifest(result), result)
        self.assertNotIn('high-definition', str(result))

    def test_manual_drift_and_foreign_fields(self):
        path = self.assets / 'fish.mat'
        path.write_text(f"""Material:
  m_Name: fish
  m_Shader: {{fileID: 4800000, guid: {LIT}, type: 3}}
  m_ShaderKeywords: USER
    USER _NORMALMAP
  m_SavedProperties:
    m_TexEnvs:
      _BaseMap:
        m_Texture: {{fileID: 0}}
    m_Floats:
      _Surface: 0
      _Smoothness: 0.9
      _User: 111
    m_Colors:
      _BaseColor: {{r: 1, g: 1, b: 1, a: 0}}
""")
        clean = path.read_text().replace('_Smoothness: 0.9', '_Smoothness: 0.3').replace('_User: 111', '_User: 5')
        clean = clean.replace('_BaseMap:', '_BaseColorMap:').replace('fileID: 0}', 'fileID: 2800000, guid: ' + 'a'*32 + ', type: 3}')
        (self.assets / 'tex.png').touch()
        (self.assets / 'tex.png.meta').write_text('guid: ' + 'b'*32)
        ref = {'materials': {path.name: clean}, 'guid_paths': {'a'*32: 'tex.png.meta'}}
        check = Changes(self.root, True)
        migration.migrate_material(path, self.assets, ref, check)
        self.assertEqual(check.changed, ['Assets/fish.mat'])
        self.assertIn('_Smoothness: 0.9', path.read_text())
        changes = Changes(self.root, False)
        migration.migrate_material(path, self.assets, ref, changes)
        fixed = path.read_text()
        for token in ('_User: 111', '_Smoothness: 0.3', 'b'*32):
            self.assertIn(token, fixed)
        self.assertEqual(fixed.count('USER'), 1)
        stamp = path.stat().st_mtime_ns
        self.assertIsNone(migration.migrate_material(path, self.assets, ref, changes))
        self.assertEqual(path.stat().st_mtime_ns, stamp)

    def test_target_collision_preserves_neighbor(self):
        lines = ['    m_Floats:', '      _Surface: 0', '      _User: 8', '      _SurfaceType: 1', '      _Other: 7']
        migration._rename_property(lines, 'm_Floats', '_SurfaceType', '_Surface')
        self.assertEqual(lines[1:], ['      _Surface: 1', '      _User: 8', '      _Other: 7'])

    def test_shared_texture_and_disabled_variant(self):
        path = self.assets / 'sample.mat'
        path.write_text(f"""  m_Shader: {{fileID: 4800000, guid: {LIT}, type: 3}}
    m_TexEnvs:
    - _DetailCustom:
        m_Texture: {{fileID: 8}}
    - _BumpMap:
        m_Texture: {{fileID: 9}}
""")
        self.assertEqual(len(scan_unbound_material_textures(self.assets)), 1)
        issues = scan_texture_consumers(self.assets, {LIT: {}})
        self.assertEqual(issues[0]['unverified'], ['_BumpMap', '_DetailCustom'])

    def test_unrelated_feature_does_not_resolve_water(self):
        path = self.assets / 'Settings/URP_ForwardRenderer.asset'
        write_changed(path, '  m_RendererFeatures:\n  - {fileID: 1234}\n')
        features, blockers = pass_evidence(self.assets, ['WaterDepthPrePass.cs'])
        self.assertEqual(features, ['1234'])
        self.assertEqual(len(blockers), 1)

    def test_reference_corruption(self):
        path = self.root / 'reference.json'
        for version in (1, 2, 3):
            data = {'version': version}
            path.write_text(json.dumps(dict(data=data, sha256=digest(data))))
            self.assertEqual(load(path), data)
        path.write_text(path.read_text().replace(digest(data), '0' * 64))
        with self.assertRaises(ValueError):
            load(path)

    def test_transition_preserves_meta(self):
        path = self.assets / 'Resources/transitions/wellfiredwipeup.shader'
        write_changed(path, 'Shader "WellFired/WipeUp" {\n //DummyShaderTextExporter')
        meta = path.with_suffix('.shader.meta')
        meta.write_text('original')
        changes = Changes(self.root, False)
        transitions(self.assets, changes)
        transitions(self.assets, changes)
        self.assertEqual(len(changes.changed), 1)
        self.assertIn('tex2D(_SecondTex', path.read_text())
        self.assertEqual(meta.read_text(), 'original')


class TestVisualRules(unittest.TestCase):
    def test_all_scene_lights_and_repeat(self):
        from urp_conversion import LIGHTING
        self.assertEqual(len(LIGHTING), 21)
        self.assertEqual(sum(s['light_count'] for s in LIGHTING.values()), 1555)
        settings = LIGHTING['Scenes/Game/Menus/MainMenuEnvironment.unity']
        yaml = '%YAML 1.1\n--- !u!108 &4\nLight:\n  m_GameObject: {fileID: 1}\n  m_Intensity: 999\n'
        fixed, issues, _ = convert_cameras(yaml, {}, {'1': '46000'}, settings)
        self.assertEqual(issues, [])
        self.assertIn('m_Intensity: 5.95795\n', fixed)
        self.assertEqual(fixed, convert_cameras(fixed, {}, {'1': '46000'}, settings)[0])

    def test_urp_environment_bindings_and_binary_exclusion(self):
        from urp_environment import install, MAPPING
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets = root / 'Assets'
            mono = assets / 'MonoBehaviour'
            mono.mkdir(parents=True)
            binary = mono / 'binary.asset'
            binary.write_bytes(b'\x80\xff')
            for src in MAPPING:
                (mono / (src + '.asset')).write_text(
                    f'%YAML 1.1\n  m_Script: {{fileID: 11500000, guid: {src}, type: 3}}\n  active: 1\n')
            self.assertEqual(len(install(assets, Changes(root, False))), 10)
            for src, target in MAPPING.items():
                self.assertIn(target, (mono / (src + '.asset')).read_text())
            self.assertEqual(binary.read_bytes(), b'\x80\xff')
            again = Changes(root, False)
            install(assets, again)
            self.assertEqual(again.changed, [])

    def test_dynamic_fallback(self):
        from urp_tmp import dynamic_binding
        text = """--- !u!21 &4
Material:
    - _MainTex:
        m_Texture: {fileID: 0}
--- !u!114 &5
MonoBehaviour:
  material: {fileID: 4}
  m_AtlasPopulationMode: 1
  m_SourceFontFile: {fileID: 12800000, guid: 1234567890abcdef1234567890abcdef, type: 3}
  m_AtlasTextures:
  - {fileID: 0}
  m_AtlasTextureIndex: 0
--- !u!28 &7
Texture2D:
  m_IsReadable: 1
"""
        repaired = dynamic_binding(text)
        self.assertEqual(repaired.count('{fileID: 7}'), 2)
        self.assertEqual(dynamic_binding(repaired), repaired)
        self.assertIsNone(dynamic_binding(text.replace('m_IsReadable: 1', 'm_IsReadable: 0')))

    def test_shaders_and_meta_files(self):
        from urp_conversion import SHADERS, install_shaders
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets = root / 'Assets'
            install_shaders(assets, Changes(root, False))
            again = Changes(root, False)
            install_shaders(assets, again)
            self.assertFalse(again.changed)
            for name, guid in SHADERS.items():
                path = assets / 'Shader' / f'IamFish{name}.shader'
                self.assertIn(guid, path.with_suffix('.shader.meta').read_text())
                self.assertIn('UniversalForward', path.read_text())
            self.assertIn('_lyr03MGOE', (assets / 'Shader/IamFishLayered.shader').read_text())
            self.assertIn('SampleSceneDepth', (assets / 'Shader/IamFishWater.shader').read_text())

    def test_mtime_and_meta_gate(self):
        from check_urp_repeatability import snapshot, compare
        import os
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ('Assets', 'Packages', 'ProjectSettings'):
                (root / name).mkdir()
            path = root / 'Assets/fish.mat.meta'
            path.write_text('same bytes')
            first = snapshot(root)
            os.utime(path, ns=(1, 1))
            self.assertEqual(list(compare(first, snapshot(root))), ['Assets/fish.mat.meta'])

    def test_shader_error_with_successful_editor_exit(self):
        from verify_unity_compile import parse_unity_editor_log
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / 'editor.log'
            log.write_text("Shader error in 'IAmFish/Water': bad token\nExiting batchmode successfully now!\n")
            self.assertEqual(len(parse_unity_editor_log(log)['shader_errors']), 1)

    def test_environment_registration(self):
        from audit_urp_migration import audit_environment_feature
        from urp_environment import install
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets = root / 'Assets'
            install(assets, Changes(root, False))
            path = assets / 'Settings/URP_ForwardRenderer.asset'
            write_changed(path, """%YAML 1.1
--- !u!114 &-123
  m_Script: {fileID: 11500000, guid: ac15f3179b7c4b208c2eea9cd1b90132, type: 3}
  m_Active: 1
  shader: {fileID: 4800000, guid: ac15f3179b7c4b208c2eea9cd1b90133, type: 3}
""")
            self.assertTrue(audit_environment_feature(assets, ['-123'])['passed'])
            self.assertFalse(audit_environment_feature(assets, ['-123', '-123'])['passed'])
            write_changed(path, path.read_text().replace('m_Active: 1', 'm_Active: 0'))
            self.assertFalse(audit_environment_feature(assets, ['-123'])['passed'])


class TestPackagePolicy(unittest.TestCase):
    class CaptureLog:
        def info(self, _message):
            pass

    def test_prepare_removes_orphaned_embedded_hdrp_idempotently(self):
        with tempfile.TemporaryDirectory() as folder:
            packages = Path(folder) / 'Packages'
            hdrp = packages / prepare.HDRP_PACKAGE
            hdrp.mkdir(parents=True)
            (hdrp / 'package.json').write_text(
                '{"name":"com.unity.render-pipelines.high-definition"}'
            )
            (packages / 'manifest.json').write_text(json.dumps({
                'dependencies': {
                    'com.unity.render-pipelines.universal': '10.5.0',
                    'com.example.keep': '1.0.0',
                },
            }))
            lock_path = packages / 'packages-lock.json'
            lock_path.write_text(json.dumps({
                'dependencies': {
                    prepare.HDRP_PACKAGE: {
                        'version': 'file:com.unity.render-pipelines.high-definition',
                        'dependencies': {
                            prepare.HDRP_CONFIG_PACKAGE: '10.5.0',
                        },
                    },
                    prepare.HDRP_CONFIG_PACKAGE: {'version': '10.5.0'},
                    'com.example.keep': {'version': '1.0.0'},
                },
            }, indent=2) + '\n')

            changes = prepare.remove_embedded_hdrp_package(packages, self.CaptureLog())
            self.assertFalse(hdrp.exists())
            lock = json.loads(lock_path.read_text())['dependencies']
            self.assertNotIn(prepare.HDRP_PACKAGE, lock)
            self.assertNotIn(prepare.HDRP_CONFIG_PACKAGE, lock)
            self.assertIn('com.example.keep', lock)
            self.assertEqual(len(changes), 2)
            stamp = lock_path.stat().st_mtime_ns

            self.assertEqual(
                prepare.remove_embedded_hdrp_package(packages, self.CaptureLog()), []
            )
            self.assertEqual(lock_path.stat().st_mtime_ns, stamp)

    def test_prepare_keeps_hdrp_config_lock_if_another_package_needs_it(self):
        with tempfile.TemporaryDirectory() as folder:
            packages = Path(folder) / 'Packages'
            packages.mkdir()
            (packages / 'manifest.json').write_text(json.dumps({'dependencies': {}}))
            lock_path = packages / 'packages-lock.json'
            lock_path.write_text(json.dumps({
                'dependencies': {
                    prepare.HDRP_PACKAGE: {
                        'dependencies': {prepare.HDRP_CONFIG_PACKAGE: '10.5.0'},
                    },
                    prepare.HDRP_CONFIG_PACKAGE: {'version': '10.5.0'},
                    'com.example.keep': {
                        'dependencies': {prepare.HDRP_CONFIG_PACKAGE: '10.5.0'},
                    },
                },
            }, indent=2) + '\n')

            prepare.remove_embedded_hdrp_package(packages, self.CaptureLog())
            lock = json.loads(lock_path.read_text())['dependencies']
            self.assertNotIn(prepare.HDRP_PACKAGE, lock)
            self.assertIn(prepare.HDRP_CONFIG_PACKAGE, lock)
