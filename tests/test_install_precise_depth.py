"""Tests of the depth correction: the text it changes, one installation, and the size of the error it removes."""
from __future__ import annotations

import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import install_precise_depth as depth  # noqa: E402

NEAR, FAR = 0.01, 1000.0


def single(value: float) -> float:
    """The value as a graphics card keeps it, in 32 bits."""
    return struct.unpack("f", struct.pack("f", value))[0]


def product(row: list[float], point: list[float]) -> float:
    total = 0.0
    for factor, value in zip(row, point):
        total = single(total + single(single(factor) * single(value)))
    return single(total + single(row[3]))


def distance(clip_z: float, clip_w: float) -> float:
    return 2 * FAR * NEAR / ((FAR + NEAR) - clip_z / clip_w * (FAR - NEAR))


class PreciseDepthTests(unittest.TestCase):
    def test_refuses_another_version_of_the_file(self) -> None:
        with self.assertRaises(depth.PackageError):
            depth.precise("float4 TransformWorldToHClip(float3 positionWS) { return 0; }")

    @unittest.skipUnless((depth.EDITOR / depth.ARCHIVE).is_file(), "no Unity editor")
    def test_installs_the_package_once(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            self.assertTrue(depth.install(project))
            self.assertFalse(depth.install(project))
            package = project / "Packages" / depth.NAME
            self.assertTrue((package / "package.json").is_file())
            self.assertEqual((package / depth.TARGET).read_text().count("return IamFishPreciseDepth("), 2)
            self.assertEqual([item.name for item in project.iterdir()], ["Packages"])

    def test_depth_from_distance_keeps_the_eyelid_over_the_eye(self) -> None:
        """A camera beside x=331, z=269 that looks along a diagonal, as in the opening scene of Gold_1."""
        scale, offset = -(FAR + NEAR) / (FAR - NEAR), -2 * FAR * NEAR / (FAR - NEAR)
        axis, camera = (0.6, 0.0, 0.8), (331.3, -4.2, 269.6)
        row_w = [*axis, -sum(a * c for a, c in zip(axis, camera))]
        row_z = [-scale * value for value in row_w[:3]] + [-scale * row_w[3] + offset]
        source, before, after = random.Random(1), [], []
        for _ in range(2000):
            point = [single(c + a * 0.5 + source.uniform(-0.05, 0.05)) for a, c in zip(axis, camera)]
            true = sum(r * v for r, v in zip(row_w, point)) + row_w[3]
            clip_w = product(row_w, point)
            before.append(abs(distance(product(row_z, point), clip_w) - true))
            after.append(abs(distance(single(offset - single(scale * clip_w)), clip_w) - true))
        self.assertGreater(max(before), 0.0003)
        self.assertLess(max(after), 0.00006)


if __name__ == "__main__":
    unittest.main()
