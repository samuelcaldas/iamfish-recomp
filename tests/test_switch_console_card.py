"""The console card tool, against a folder that stands for the card."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "switch"))

import console_card  # noqa: E402


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ConsoleCardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.package, self.card, self.output = base / "package", base / "mtp:host=Nintendo_X" / "SD Card", base / "out"
        game = self.package / console_card.GAME
        for name in ("lib/libunity.so", "obb/main.obb", "base.apk", "package.txt", "manifest.json", "iamfish.nro"):
            put(game / name, name)
        put(game / "iamfish.log", "log of the emulator")
        put(game / "saves/slot", "save of the emulator")
        put(self.card / "atmosphere/crash_reports/old.log", "old")
        put(self.card / "switch/prod.keys", "secret")
        self.output.mkdir()
        known = mock.patch.object(console_card, "KNOWN", base / "known.json")
        known.start()
        self.addCleanup(known.stop)
        copier = mock.patch.object(console_card.subprocess, "run",
                                   lambda command, check: Path(command[3]).write_bytes(Path(command[2]).read_bytes()))
        copier.start()
        self.addCleanup(copier.stop)

    def test_installs_only_game_files_and_keeps_saves(self):
        put(self.card / console_card.GAME / "saves/slot", "save of the player")
        self.assertEqual(console_card.install(self.package, self.card), [])
        game = self.card / console_card.GAME
        self.assertFalse((game / "iamfish.log").exists())
        self.assertEqual((game / "saves/slot").read_text(), "save of the player")
        self.assertEqual((game / "lib/libunity.so").read_text(), "lib/libunity.so")

    def test_files_on_the_card_are_never_read_in_place(self):
        read = console_card.digest

        def refuse_card(path):
            if self.card in path.parents:
                raise OSError(5, "Input/output error")
            return read(path)

        with mock.patch.object(console_card, "digest", refuse_card):
            self.assertEqual(console_card.install(self.package, self.card), [])

    def test_same_size_library_is_copied_again(self):
        put(self.card / console_card.GAME / "lib/libunity.so", "LIB/LIBUNITY.SO")
        self.assertEqual(console_card.install(self.package, self.card), [])

    def test_collects_the_log_and_only_new_reports(self):
        console_card.install(self.package, self.card)
        put(self.card / console_card.GAME / "iamfish.log", "log of the console")
        put(self.card / "atmosphere/crash_reports/new.log", "new")
        console_card.collect(self.card, self.output)
        self.assertEqual(sorted(path.name for path in self.output.iterdir()), ["iamfish.log", "new.log"])

    def test_incomplete_package_and_missing_console_are_refused(self):
        (self.package / console_card.GAME / "base.apk").unlink()
        with self.assertRaises(console_card.CardError):
            console_card.install(self.package, self.card)
        with self.assertRaises(console_card.CardError):
            console_card.find_card(self.package)


if __name__ == "__main__":
    unittest.main()
