"""Baked GI conversion: probes, half-float lightmaps and BC6H lightmaps."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    import numpy
    import urp_baked_lighting as baked
    from urp_bc6h import decode, encode
except ImportError as error:
    raise unittest.SkipTest(f'needs requirements.txt: {error}')
from urp_exposure import EXPOSURE
from urp_io import Changes


def texture(kind, width, height, mips, data):
    return (f'%YAML 1.1\n--- !u!28 &2800000\nTexture2D:\n  m_Width: {width}\n  m_Height: {height}\n'
            f'  m_TextureFormat: {kind}\n  m_MipCount: {mips}\n  _typelessdata: {data.hex()}\n  m_StreamData:\n')


def gradient(size, peak):
    ramp = numpy.linspace(0.05, 1, size, dtype='f4')
    return numpy.stack([ramp[None] * ramp[:, None], numpy.tile(ramp, (size, 1)), numpy.full((size, size), 0.5, 'f4')], -1) * peak


class BakedLightingTests(unittest.TestCase):
    def test_encoder_reproduces_smooth_and_flat_images(self):
        for peak in (0.01, 1, 5000):
            image = gradient(64, peak)
            self.assertLess(numpy.abs(decode(encode(image), 64, 64) - image).mean() / image.mean(), 0.02)
        self.assertEqual(decode(encode(numpy.zeros((4, 4, 3), 'f4')), 4, 4).max(), 0)

    def test_encoder_limits_negative_and_overflow(self):
        image = numpy.zeros((4, 4, 3), 'f4')
        image[:2], image[2:] = -5, 1e6
        result = decode(encode(image), 4, 4)
        self.assertEqual(result.min(), 0)
        self.assertTrue(numpy.isfinite(result).all())

    def test_bc6h_lightmap_keeps_size_and_all_mips(self):
        source = b''.join(encode(gradient(size, 1000)) for size in (8, 4, 2, 1))
        text, error = baked.scale_lightmap(texture(24, 8, 8, 4, source))
        data = bytes.fromhex(baked.PAYLOAD.search(text)[2])
        self.assertEqual(len(data), len(source))
        self.assertLess(error, 0.05)
        expected = decode(source[-16:], 1, 1) * EXPOSURE
        self.assertTrue(numpy.allclose(decode(data[-16:], 1, 1), expected, rtol=0.05))

    def test_half_lightmap_scales_color_and_keeps_alpha(self):
        source = numpy.array([[2048, 1024, 0, 1]] * 4, '<f2').tobytes()
        text, _ = baked.scale_lightmap(texture(17, 2, 2, 1, source))
        pixel = numpy.frombuffer(bytes.fromhex(baked.PAYLOAD.search(text)[2]), '<f2')[:4]
        self.assertTrue(numpy.allclose(pixel, [2048 * EXPOSURE, 1024 * EXPOSURE, 0, 1], rtol=1e-3))

    def test_unknown_format_and_truncated_data_are_rejected(self):
        for kind, size in ((4, 16), (17, 8), (24, 40)):
            with self.assertRaises(ValueError):
                baked.scale_lightmap(texture(kind, 4, 4, 1, bytes(size)))

    def test_project_conversion_is_repeatable_and_reports_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            clean, project = Path(folder) / 'clean', Path(folder) / 'project'
            probes = '  - sh[ 0]: 1000\n    sh[26]: -20\n'
            for root in (clean, project):
                root.mkdir()
                (root / 'LightProbes.asset').write_text(probes)
            (clean / 'A_comp_light.texture2D').write_text(texture(17, 1, 1, 1, bytes(8)))
            first, second = Changes(project, False), Changes(project, False)
            self.assertEqual(baked.convert(clean, project, first)['missing'], ['A_comp_light.texture2D'])
            baked.convert(clean, project, second)
            self.assertEqual((len(first.changed), second.changed), (1, []))
            self.assertIn(f'sh[ 0]: {1000 * EXPOSURE:.7g}', (project / 'LightProbes.asset').read_text())
            self.assertIn(f'sh[26]: {-20 * EXPOSURE:.7g}', (project / 'LightProbes.asset').read_text())

    def test_unity_number_format_is_not_a_change(self):
        from urp_baked_lighting import same_values
        self.assertTrue(same_values('  m_Name: (Clone)\n a: -2.5E-08\n b: {}\n', '  m_Name: Probes\n a: -0.000000025\n b: []\n'))
        self.assertFalse(same_values(' a: 1\n', ' a: 2\n'))


if __name__ == '__main__':
    unittest.main()
