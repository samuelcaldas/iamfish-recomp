"""Pictures with colours under zero alpha keep them; all others stay as they are."""
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import keep_hidden_colours as K  # noqa: E402

SETTINGS = "TextureImporter:\n  alphaUsage: 1\n  alphaIsTransparency: 1\n"


class HiddenColoursTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        (self.project / "Assets").mkdir()
        self.mask = self.picture("mask", "RGBA", (255, 0, 0, 0))
        self.solid = self.picture("solid", "RGBA", (255, 0, 0, 255))
        self.plain = self.picture("plain", "RGB", (255, 0, 0))

    def picture(self, name, mode, colour):
        path = self.project / "Assets" / f"{name}.png"
        Image.new(mode, (2, 2), colour).save(path)
        meta = path.with_name(path.name + ".meta")
        meta.write_text(SETTINGS, encoding="utf-8")
        return meta

    def test_only_a_picture_with_zero_alpha_changes(self):
        self.assertEqual(K.install_for_build(self.project), 1)
        self.assertIn(K.KEPT, self.mask.read_text(encoding="utf-8"))
        for meta in (self.solid, self.plain):
            self.assertEqual(meta.read_text(encoding="utf-8"), SETTINGS)

    def test_a_second_run_changes_nothing(self):
        K.install_for_build(self.project)
        self.assertEqual(K.install_for_build(self.project), 0)


if __name__ == "__main__":
    unittest.main()
