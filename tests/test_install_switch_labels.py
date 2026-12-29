"""Tests of the Switch button labels: the pictures, the installer, and the labels that the game really has."""
from __future__ import annotations

import re
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from PIL import Image

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import install_switch_labels as labels  # noqa: E402

TEMPLATE = "fileFormatVersion: 2\nguid: aa\nTextureImporter:\n  alignment: 9\n  spritePivot: {x: 1, y: 1}\n    spriteID: bb\n"
GAME_PICTURES = REPO / "generated/unity_project/Assets/Sprite"


def png(side: int = 128, colour: int = 6) -> bytes:
    header = struct.pack(">IIBBBBB", side, side, 8, colour, 0, 0, 0)
    body = b"IHDR" + header
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + body + struct.pack(">I", zlib.crc32(body))


class SwitchLabelTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        template = self.project / labels.TEMPLATE
        template.parent.mkdir(parents=True)
        template.write_text(TEMPLATE)

    def test_installs_once_and_then_changes_nothing(self) -> None:
        with mock.patch.object(labels, "picture_bytes", return_value=png()):
            self.assertEqual(len(labels.install(self.project, apply=False)), 13)
            self.assertFalse((self.project / labels.PICTURES).exists())
            labels.install(self.project, apply=True)
            self.assertEqual(labels.install(self.project, apply=True), [])
        metas = sorted((self.project / labels.PICTURES).glob("*.meta"))
        self.assertEqual(len({re.search(r"guid: (\w+)", meta.read_text())[1] for meta in metas}), len(labels.NAMES))

    def test_refuses_a_missing_opaque_or_resized_picture(self) -> None:
        for data in (None, b"text", png(side=64), png(colour=2)):
            with tempfile.TemporaryDirectory() as name:
                if data is not None:
                    (Path(name) / "pad.png").write_bytes(data)
                with self.assertRaises(labels.LabelError):
                    labels.picture_bytes("pad", Path(name))

    def test_the_versioned_pictures_are_complete(self) -> None:
        for name in labels.NAMES:
            labels.picture_bytes(name)
            alpha = Image.open(labels.SOURCE / "pictures" / f"{name}.png").getchannel("A")
            corners = [alpha.getpixel(point) for point in ((0, 0), (127, 0), (0, 127), (127, 127))]
            solid = sum(alpha.histogram()[200:]) / labels.SIDE ** 2
            self.assertLess(max(corners), 40, f"{name}: the background is not transparent")
            self.assertTrue(0.2 < solid < 0.9, f"{name}: {solid:.0%} of the picture is solid")

    def test_the_code_names_only_known_pictures(self) -> None:
        code = (labels.SOURCE / "SwitchLabels.cs").read_text()
        pairs = dict(re.findall(r'\{ "(\w+)", "(button_\w+|pad)" \}', code))
        self.assertEqual(sorted(pairs.values()), sorted(labels.NAMES))
        if not GAME_PICTURES.is_dir():
            self.skipTest("no extracted project")
        for original in pairs:
            self.assertTrue((GAME_PICTURES / f"{original}.asset").is_file(), original)


if __name__ == "__main__":
    unittest.main()
