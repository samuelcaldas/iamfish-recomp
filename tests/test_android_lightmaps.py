"""Tests of scripts/convert_android_lightmaps.py on small images."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import convert_android_lightmaps as lightmaps  # noqa: E402

HEADER = "  m_Width: {0}\n  m_Height: {0}\n  m_CompleteImageSize: {1}\n  m_TextureFormat: {2}\n  m_MipCount: {3}\n  image data: {1}\n  _typelessdata: {4}\n"


def asset(size: int, kind: int, mips: list[bytes]) -> str:
    data = b"".join(mips)
    return HEADER.format(size, len(data), kind, len(mips), data.hex())


class LightmapTest(unittest.TestCase):
    def test_shared_exponent_keeps_dark_and_bright_values(self) -> None:
        pixels = numpy.array([[[0.0, 0.0, 0.0], [0.01, 0.5, 1.0], [1.0, 2.0, 1001.0], [70000.0, -1.0, 3.0]]], "f4")
        result = lightmaps.from_shared_exponent(lightmaps.to_shared_exponent(pixels), 4, 1)
        numpy.testing.assert_array_equal(result[0, 0], [0, 0, 0])
        numpy.testing.assert_allclose(result[0, 1], pixels[0, 1], atol=1 / 512)
        numpy.testing.assert_allclose(result[0, 2], pixels[0, 2], atol=1.01)
        self.assertEqual(result[0, 3, 0], lightmaps.SHARED_MAX)
        self.assertEqual(result[0, 3, 1], 0)

    def test_half_float_light_with_mips(self) -> None:
        mips = [numpy.full((side, side, 4), 2.5, "<f2").tobytes() for side in (8, 4, 2, 1)]
        text, error = lightmaps.convert_text(asset(8, lightmaps.RGBA_HALF, mips))
        self.assertIn(f"m_TextureFormat: {lightmaps.RGB9E5}\n", text)
        self.assertIn(f"image data: {(64 + 16 + 4 + 1) * 4}\n", text)
        self.assertLess(error, 0.002)

    def test_direction_keeps_channel_order(self) -> None:
        pixels = numpy.zeros((8, 8, 4), "u1")
        pixels[:] = (200, 100, 50, 255)
        text, error = lightmaps.convert_text(asset(8, lightmaps.RGBA32, [pixels.tobytes()]))
        self.assertIn(f"m_TextureFormat: {lightmaps.ASTC_4X4}\n", text)
        self.assertIn("image data: 64\n", text)
        self.assertLess(error, 0.02)

    def test_shadow_mask_channels(self) -> None:
        packed = numpy.full((4, 4), 0xF842, "<u2").tobytes()
        self.assertEqual(list(lightmaps.pixels_of(packed, lightmaps.ARGB4444, 4, 4)[0, 0]), [136, 68, 34, 255])

    def test_block_compressed_sources(self) -> None:
        block = bytes([0x40]) + bytes(15)
        self.assertEqual(lightmaps.pixels_of(block, lightmaps.BC7, 2, 1).shape, (1, 2, 4))

    def test_wrong_size_is_an_error(self) -> None:
        with self.assertRaises(ValueError):
            lightmaps.convert_text(asset(4, lightmaps.RGBA32, [bytes(64 + 4)]))


if __name__ == "__main__":
    unittest.main()
