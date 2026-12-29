"""Tests for the Android texture plan: meta patching, formats, the memory model and the CLI on temp copies."""
import json
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'scripts'))
import android_texture_budget as budget  # noqa: E402
import android_texture_inventory as inventory  # noqa: E402
import android_texture_policy as policy  # noqa: E402
import prepare_android_textures as cli  # noqa: E402

META = """fileFormatVersion: 2
guid: 0123456789abcdef0123456789abcdef
TextureImporter:
  serializedVersion: 10
  platformSettings:
  - serializedVersion: 3
    buildTarget: DefaultTexturePlatform
    maxTextureSize: 2048
    resizeAlgorithm: 0
    textureFormat: -1
    textureCompression: 2
    compressionQuality: 50
    overridden: 0
    androidETC2FallbackOverride: 0
    forceMaximumCompressionQuality_BC6H_BC7: 0
  spriteSheet:
    serializedVersion: 2
    sprites: []
  userData:
"""


def png_bytes(width, height, colour_type=2):
    """Minimal PNG header: signature, IHDR chunk with size and colour type, no image data."""
    ihdr = struct.pack('>II', width, height) + bytes([8, colour_type, 0, 0, 0])
    return b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + ihdr + b'\x00\x00\x00\x00'


class MetaPatch(unittest.TestCase):
    def test_adds_overridden_android_block_and_keeps_linux(self):
        new, changed = policy.patch_android(META, 2048, policy.format_for('color', False))
        self.assertTrue(changed)
        self.assertIn('buildTarget: Android\n', new)
        self.assertIn('    textureFormat: 50\n    textureCompression: 1\n', new)
        self.assertIn('overridden: 1', new)
        self.assertEqual(policy.linux_entry(new), policy.linux_entry(META))

    def test_second_run_is_a_no_op(self):
        once, _ = policy.patch_android(META, 2048, 50)
        twice, changed = policy.patch_android(once, 2048, 50)
        self.assertFalse(changed)
        self.assertEqual(once, twice)

    def test_changed_policy_rewrites_only_the_android_entry(self):
        once, _ = policy.patch_android(META, 2048, 50)
        again, changed = policy.patch_android(once, 1024, 48)
        self.assertTrue(changed)
        self.assertIn('maxTextureSize: 1024', again)
        self.assertEqual(policy.linux_entry(again), policy.linux_entry(META))

    def test_undecided_format_is_refused(self):
        with self.assertRaises(ValueError):
            policy.patch_android(META, 256, None)

    def test_meta_without_platform_list_is_refused(self):
        with self.assertRaises(ValueError):
            policy.patch_android('TextureImporter:\n  serializedVersion: 10\n', 2048, 50)

    def test_alpha_does_not_change_the_astc_value(self):
        self.assertEqual(policy.format_for('color', True), policy.format_for('color', False))
        self.assertEqual(policy.format_for('color', True), 50)
        self.assertEqual(policy.format_for('normal', False), 49)

    def test_hdr_cubes_are_planned_as_rgba_half(self):
        self.assertEqual(policy.format_for('hdr_cube', False), 17)

    def test_cubes_are_not_capped_below_their_size(self):
        self.assertGreaterEqual(policy.POLICY['hdr_cube']['max_size'], 768)


class FixedRoles(unittest.TestCase):
    @staticmethod
    def meta(**values):
        settings = {'enableMipMap': 1, 'isReadable': 0, 'textureType': 0, 'textureCompression': 2, 'textureFormat': 12}
        return ''.join(f'  {name}: {value}\n' for name, value in {**settings, **values}.items())

    def test_scenery_is_decided_by_its_material(self):
        self.assertIsNone(inventory.fixed_role(self.meta()))

    def test_font_atlas_and_data_read_by_scripts_stay_exact(self):
        self.assertEqual(inventory.fixed_role(self.meta(textureCompression=0)), 'exact')
        self.assertEqual(inventory.fixed_role(self.meta(isReadable=1, textureFormat=62)), 'exact')
        self.assertIsNone(inventory.fixed_role(self.meta(isReadable=1)))

    def test_interface_keeps_its_size(self):
        self.assertEqual(inventory.fixed_role(self.meta(textureType=8)), 'interface')
        self.assertEqual(inventory.fixed_role(self.meta(enableMipMap=0)), 'interface')
        self.assertIsNone(inventory.fixed_role(self.meta(enableMipMap=0, textureType=1)))
        self.assertEqual(policy.POLICY['interface']['max_size'], 2048)


class Budget(unittest.TestCase):
    def item(self, role='color', width=1024, height=1024, alpha=False, mipmaps=False):
        return {'asset': 'T/a.png', 'role': role, 'width': width, 'height': height, 'alpha': alpha, 'mipmaps': mipmaps}

    def test_zero_and_one_texture_edges(self):
        # Sub-block textures are not rounded up to one ASTC block; the error is below 16 bytes.
        self.assertLess(budget.planned_bytes(self.item(width=1, height=1)), 16)
        self.assertEqual(budget.baseline_bytes(self.item(width=1, height=1)), 0)

    def test_mip_chain_adds_a_third(self):
        flat = budget.baseline_bytes(self.item())
        mipped = budget.baseline_bytes(self.item(mipmaps=True))
        self.assertEqual(mipped, int(flat * 4 / 3))

    def test_cap_reduces_planned_size(self):
        big = budget.planned_bytes(self.item(role='color', width=4096, height=4096))
        capped = budget.planned_bytes(self.item(role='color', width=2048, height=2048))
        self.assertEqual(big, capped)

    def test_planned_format_is_smaller_than_etc2_baseline_for_color(self):
        item = self.item(width=2048, height=2048)
        self.assertLess(budget.planned_bytes(item), budget.baseline_bytes(item))

    def test_scene_roll_up_takes_peak_scene_and_union(self):
        items = [{'asset': 'T/a.png', 'role': 'color', 'width': 512, 'height': 512, 'alpha': False, 'mipmaps': False},
                 {'asset': 'T/b.png', 'role': 'color', 'width': 512, 'height': 512, 'alpha': False, 'mipmaps': False},
                 {'asset': 'T/c.png', 'role': 'color', 'width': 512, 'height': 512, 'alpha': False, 'mipmaps': False}]
        reach = {'T/a.png': {'affected_scenes': ['Scenes/Game/Levels/A/x.unity', 'Scenes/Game/Levels/A/y.unity']},
                 'T/b.png': {'affected_scenes': ['Scenes/Game/Levels/A/x.unity']}, 'T/c.png': {'affected_scenes': []}}
        result = budget.budget(items, reach)
        self.assertEqual(result['unscoped']['textures'], 1)
        cls = result['classes']['Scenes/Game/Levels']
        self.assertEqual(cls['scenes'], 2)
        self.assertEqual(cls['union_textures'], 2)
        self.assertEqual(cls['peak_scene'], 'Scenes/Game/Levels/A/x.unity')


class Roles(unittest.TestCase):
    def test_layer_base_colour_is_color_and_layer_mask_is_data(self):
        self.assertEqual(inventory.slot_roles_from_text('- _lyr00BaseColour:\n  m_Texture: {fileID: 2800000, guid: ' + 'a' * 32 + ', type: 3}\n')['a' * 32], 'color')
        self.assertEqual(inventory.slot_roles_from_text('- _lyr00TintMask:\n  m_Texture: {fileID: 2800000, guid: ' + 'b' * 32 + ', type: 3}\n')['b' * 32], 'data')

    def test_shader_graph_slot_without_underscore_is_read(self):
        found = inventory.slot_roles_from_text('- Texture2D_de65cdccc62040f28bf1363eefaf12cd:\n  m_Texture: {fileID: 2800000, guid: ' + 'c' * 32 + ', type: 3}\n')
        self.assertEqual(found['c' * 32], 'color')

    def test_normal_map_type_in_importer_wins_over_color_slot(self):
        self.assertEqual(inventory.role_of('1', 'color'), 'normal')
        self.assertEqual(inventory.role_of('0', 'data'), 'data')
        self.assertEqual(inventory.role_of(None, None), 'color')

    def test_native_kind_from_suffix(self):
        self.assertEqual(inventory.native_kind('Lightmap-0_comp_light.texture2D'), 'light')
        self.assertEqual(inventory.native_kind('Lightmap-0_comp_dir.texture2D'), 'dir')
        self.assertEqual(inventory.native_kind('Lightmap-0_comp_shadowmask.texture2D'), 'shadowmask')
        self.assertEqual(inventory.native_kind('Other.texture2D'), 'other')


class ScenePeaks(unittest.TestCase):
    def test_natives_join_by_scene_folder(self):
        items = [{'asset': 'T/a.png', 'role': 'color', 'width': 512, 'height': 512, 'alpha': False, 'mipmaps': False}]
        result = budget.budget(items, {'T/a.png': {'affected_scenes': ['Scenes/Game/Levels/F/Fly_Master.unity']}})
        natives = [{'asset': 'Scenes/Game/Levels/F/Fly_Master/Lightmap-0_comp_light.texture2D', 'width': 256,
                    'height': 256, 'format': 17, 'mips': 1, 'kind': 'light'}]
        row = budget.scene_peaks(result, natives)[0]
        self.assertEqual(row['scene'], 'Scenes/Game/Levels/F/Fly_Master.unity')
        self.assertEqual(row['natives_planned'], 256 * 256 * 4)
        self.assertEqual(row['planned'], row['importer_planned'] + row['natives_planned'])


class Inventory(unittest.TestCase):
    def test_png_size_and_alpha_from_ihdr(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'a.png')
            path.write_bytes(png_bytes(64, 32, colour_type=6))
            self.assertEqual(inventory.image_size(path), (64, 32, True))

    def test_exr_size_from_data_window(self):
        header = (b'\x76\x2f\x31\x01\x02\x00\x00\x00' + b'dataWindow\x00box2i\x00' + struct.pack('<i', 16)
                  + struct.pack('<iiii', 0, 0, 127, 63) + b'\x00')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, 'sky.exr')
            path.write_bytes(header)
            self.assertEqual(inventory.image_size(path), (128, 64, True))

    def test_bytes_for_caps_and_handles_one_pixel(self):
        self.assertEqual(inventory.bytes_for(4096, 2048, False, 1.0, 1024), 1024 * 512)
        self.assertEqual(inventory.bytes_for(1, 1, False, 8.0), 8)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.assets = self.tmp / 'Assets'
        (self.assets / 'Texture2D').mkdir(parents=True)
        (self.assets / 'Texture2D' / 'a.png').write_bytes(png_bytes(256, 256))
        (self.assets / 'Texture2D' / 'a.png.meta').write_text(META.replace('0123456789abcdef0123456789abcdef', 'a' * 32))
        self.report = self.tmp / 'plan.json'
        self.original = (self.assets / 'Texture2D' / 'a.png.meta').read_bytes()
        self._cache = cli.REACHABILITY_CACHE
        cli.REACHABILITY_CACHE = self.tmp / 'reach.json'
        cli.REACHABILITY_CACHE.write_text(json.dumps({'Texture2D/a.png': {'affected_scenes': []}}))

    def tearDown(self):
        cli.REACHABILITY_CACHE = self._cache
        shutil.rmtree(self.tmp)

    def test_check_reports_pending_and_leaves_metas_untouched(self):
        code = cli.main(['--assets', str(self.assets), '--report', str(self.report)])
        self.assertEqual(code, cli.EXIT_PENDING)
        self.assertEqual((self.assets / 'Texture2D' / 'a.png.meta').read_bytes(), self.original)
        plan = json.loads(self.report.read_text())
        self.assertEqual(plan['summary']['metas_needing_change'], 1)

    def test_apply_writes_android_block_and_second_check_is_clean(self):
        cli.main(['--assets', str(self.assets), '--report', str(self.report), '--apply'])
        meta = self.assets / 'Texture2D' / 'a.png.meta'
        self.assertIn(b'buildTarget: Android', meta.read_bytes())
        code = cli.main(['--assets', str(self.assets), '--report', str(self.report)])
        self.assertEqual(code, 0)

    def test_missing_assets_aborts_before_work(self):
        code = cli.main(['--assets', str(self.tmp / 'nope'), '--report', str(self.report)])
        self.assertEqual(code, cli.EXIT_BAD_INPUT)
        self.assertFalse(self.report.exists())


if __name__ == '__main__':
    unittest.main()
