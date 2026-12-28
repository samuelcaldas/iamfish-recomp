"""Reflection probes return in HDR, bound to URP's own component."""
import importlib.util
import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
READY = all(importlib.util.find_spec(name) for name in ('numpy', 'PIL'))
if READY:
    import numpy as np
    from urp_reflection_probes import bind_probes, exr, find_original, hdr_meta, matches, scene_probes

GUID = 'a' * 32
FIELDS = '  m_Mode: 0\n  m_IntensityMultiplier: 1\n  m_Importance: 1\n  m_CustomBakedTexture: {fileID: 0}\n'


def probe(key, owner, size, multiplier):
    return (f'--- !u!215 &{key}\nReflectionProbe:\n  m_GameObject: {{fileID: {owner}}}\n'
            f'  m_BoxSize: {{x: {size}, y: 1, z: 1}}\n{FIELDS}'
            f'--- !u!114 &{key}9\nMonoBehaviour:\n  m_GameObject: {{fileID: {owner}}}\n  m_ProbeSettings:\n'
            f'    lighting:\n      multiplier: {multiplier}\n    m_BakedTexture: {{fileID: 8900000, guid: {GUID}, type: 3}}\n')


def decode(data, height, width):
    """Minimal reader for the ZIP files that exr() writes."""
    start = data.index(b'screenWindowWidth')
    start = data.index(struct.pack('<f', 1) + b'\0', start) + 5
    rows = []
    for offset in struct.unpack_from(f'<{-(-height // 16)}Q', data, start):
        top, size = struct.unpack_from('<ii', data, offset)
        count = min(16, height - top)
        block = data[offset + 8:offset + 8 + size]
        if size < count * width * 6:
            split = np.frombuffer(zlib.decompress(block), np.uint8).astype(int)
            split = ((np.cumsum(split) - 128 * np.arange(len(split))) & 255).astype(np.uint8)
            raw = np.empty_like(split)
            raw[0::2], raw[1::2] = split[:(len(split) + 1) // 2], split[(len(split) + 1) // 2:]
            block = raw.tobytes()
        rows.append(np.frombuffer(block, '<f2').reshape(count, 3, width).transpose(0, 2, 1)[..., ::-1])
    return np.concatenate(rows)


@unittest.skipUnless(READY, 'needs numpy and Pillow')
class ReflectionProbes(unittest.TestCase):
    def test_probe_gets_its_cubemap_multiplier_and_small_boxes_win(self):
        scene = '%YAML 1.1\n' + probe(2, 1, 100, 0.2) + probe(3, 4, 5, 1)
        bound, missing = bind_probes(scene, scene_probes(scene))
        large, small = bound.split('--- !u!215')[1:]
        self.assertEqual(missing, [])
        self.assertIn(f'm_CustomBakedTexture: {{fileID: 8900000, guid: {GUID}, type: 3}}', large)
        self.assertIn('m_IntensityMultiplier: 0.2', large)
        self.assertIn('m_Mode: 2', large)
        self.assertIn('m_Importance: 1', large)
        self.assertIn('m_Importance: 2', small)
        self.assertEqual(bind_probes(bound, scene_probes(scene))[0], bound)

    def test_missing_component_is_reported(self):
        scene = probe(2, 1, 1, 1)
        self.assertEqual(bind_probes('%YAML 1.1\n', scene_probes(scene))[1], ['2'])

    def test_original_is_chosen_by_content_not_only_by_name(self):
        right, wrong = np.full((6, 1, 3), 0.5, np.float32), np.zeros((6, 1, 3), np.float32)
        files = {2: {'P': wrong}, 1: {}, 0: {'P': right * 1}}
        self.assertIs(find_original('P', right * 255, 2, files.get), files[0]['P'])
        self.assertIsNone(find_original('Q', right * 255, 2, files.get))
        self.assertTrue(matches(np.full((6, 1, 3), 900.0), np.full((6, 1, 3), 255.0)))

    def test_exr_round_trip_and_is_stable(self):
        pixels = np.random.default_rng(1).random((20, 5, 3)).astype(np.float32) * 9
        data = exr(pixels)
        self.assertEqual(data, exr(pixels))
        np.testing.assert_allclose(decode(data, 20, 5), pixels, rtol=2e-3, atol=1e-4)

    def test_importer_becomes_linear_and_filtered(self):
        text = 'T:\n    enableMipMap: 0\n    sRGBTexture: 1\n  cubemapConvolution: 0\n  seamlessCubemap: 0\n'
        self.assertEqual(hdr_meta(text), 'T:\n    enableMipMap: 1\n    sRGBTexture: 0\n  cubemapConvolution: 1\n  seamlessCubemap: 1\n')
        with self.assertRaises(ValueError):
            hdr_meta('T:\n')


if __name__ == '__main__':
    unittest.main()
