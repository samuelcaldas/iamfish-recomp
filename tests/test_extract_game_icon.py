"""The icon of both editions: the choice of picture, and the formats that the two systems read."""
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    import extract_game_icon
    from PIL import Image
except ImportError:
    extract_game_icon = None


def png(side, colour):
    stream = io.BytesIO()
    Image.new("RGBA", (side, side), colour).save(stream, "PNG")
    return stream.getvalue()


@unittest.skipIf(extract_game_icon is None, "needs pefile and Pillow")
class GameIconTests(unittest.TestCase):
    def test_largest_picture_in_the_formats_of_both_systems(self):
        found = [png(32, (255, 0, 0, 255)), png(256, (0, 0, 200, 255))]
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(extract_game_icon, "pictures", lambda _: found):
            output = Path(folder)
            extract_game_icon.extract(Path(__file__), output)
            switch = Image.open(output / "icon.jpg")
            self.assertEqual((switch.format, switch.size, switch.mode), ("JPEG", (256, 256), "RGB"))
            self.assertNotIn("progressive", switch.info)
            self.assertEqual(Image.open(output / "icon.png").size, (512, 512))
            front, back = Image.open(output / "front.png"), Image.open(output / "back.png")
            self.assertEqual((front.getpixel((0, 0))[3], front.getpixel((216, 216))[3]), (0, 255))
            self.assertEqual(back.getpixel((0, 0)), (0, 0, 200))

    def test_small_or_missing_icon_is_an_error(self):
        with self.assertRaises(extract_game_icon.IconError):
            extract_game_icon.largest([png(32, (255, 0, 0, 255))])
        with self.assertRaises(extract_game_icon.IconError):
            extract_game_icon.extract(Path("/does/not/exist"), Path("/does/not/exist"))


if __name__ == "__main__":
    unittest.main()
