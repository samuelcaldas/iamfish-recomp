"""The settings screen for Android and Switch: its patches and its texts."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import install_device_settings as settings  # noqa: E402

ENGLISH = settings.BOM + '"fish.a"|"Touch Sensitivity Tilt to Steer"\r\n'.encode()


class PatchTest(unittest.TestCase):
    def test_each_patch_is_applied_once(self) -> None:
        for name, pairs in settings.PATCHES.items():
            once = settings.patched(name, "".join(original + "\n" for original, _ in pairs))
            self.assertEqual(settings.patched(name, once), once)
            for _, wanted in pairs:
                self.assertEqual(once.count(wanted), 1)

    def test_refuses_an_unknown_class(self) -> None:
        for name in settings.PATCHES:
            with self.assertRaises(settings.SettingsError):
                settings.patched(name, "class Other {}")


class TextTest(unittest.TestCase):
    def setUp(self) -> None:
        self.phrases = json.loads((settings.SOURCE / "phrases.json").read_text(encoding="utf-8"))

    def test_eleven_languages_have_every_text(self) -> None:
        self.assertEqual(len(self.phrases), 11)
        for texts in self.phrases.values():
            self.assertEqual(len([text for text in texts if text]), len(settings.PHRASES))

    def test_adds_the_texts_once_and_keeps_the_format(self) -> None:
        once = settings.with_phrases(ENGLISH, self.phrases["en-GB"])
        self.assertTrue(once.startswith(ENGLISH))
        self.assertIn(b'\r\n"iamfish.settings.tilt"|"Tilt to Steer"\r\n', once)
        self.assertEqual(once.count(b"\n"), once.count(b"\r\n"))
        self.assertEqual(settings.with_phrases(once, self.phrases["en-GB"]), once)

    def test_refuses_a_character_that_the_language_never_uses(self) -> None:
        with self.assertRaises(settings.SettingsError):
            settings.with_phrases(ENGLISH, ["触", "a", "a", "a"])


if __name__ == "__main__":
    unittest.main()
