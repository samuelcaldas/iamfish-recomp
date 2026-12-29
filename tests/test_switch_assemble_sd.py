"""The SD card assembly replaces the game files and never touches what the game wrote."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/switch"))
import assemble_sd  # noqa: E402


def fake_package(argv: list[str]) -> int:
    out = Path(argv[argv.index("--out") + 1])
    (out / "lib").mkdir(parents=True)
    (out / "lib/libunity.so").write_text("new")
    (out / "base.apk").write_text("new")
    return 0


class AssembleTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.build = self.root / "build"
        self.build.mkdir()
        (self.build / "game.apk").write_text("a")
        (self.build / "main.obb").write_text("o")
        self.nro = self.root / "iamfish.nro"
        self.nro.write_text("nro")
        self.game = self.root / "sd/switch/iamfish"

    def run_main(self, package=fake_package) -> int:
        with mock.patch.object(assemble_sd.package_data, "main", side_effect=package):
            return assemble_sd.main(["--build", str(self.build), "--sd", str(self.root / "sd"), "--nro", str(self.nro)])

    def test_saves_survive_and_old_game_files_do_not(self) -> None:
        for name, text in {"saves/slot.sav": "mine", "lib/libold.so": "old", "base.apk.part000": "old"}.items():
            path = self.game / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.assertEqual(self.run_main(), 0)
        self.assertEqual((self.game / "saves/slot.sav").read_text(), "mine")
        self.assertEqual((self.game / "base.apk").read_text(), "new")
        self.assertEqual((self.game / "iamfish.nro").read_text(), "nro")
        self.assertFalse((self.game / "lib/libold.so").exists())
        self.assertFalse((self.game / "base.apk.part000").exists())

    def test_a_refused_package_leaves_the_card_as_it_was(self) -> None:
        self.game.mkdir(parents=True)
        (self.game / "base.apk").write_text("old")
        self.assertEqual(self.run_main(lambda argv: 2), 2)
        self.assertEqual((self.game / "base.apk").read_text(), "old")

    def test_two_packages_in_the_build_folder_are_refused(self) -> None:
        (self.build / "other.apk").write_text("a")
        self.assertEqual(self.run_main(), 2)


if __name__ == "__main__":
    unittest.main()
