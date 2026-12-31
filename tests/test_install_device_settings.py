"""The settings screen for Android and Switch: its patches and its texts."""
from __future__ import annotations

import json
import re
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


class VideoOptionsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.code = (settings.SOURCE / "runtime/HandheldGraphicsSettings.cs").read_text(encoding="utf-8")

    def options(self, start: str, end: str) -> set[str]:
        part = self.code[self.code.index(start):]
        return set(re.findall(r"Option\.(\w+)", part[:part.index(end)]))

    def test_every_offered_option_has_choices_and_an_effect(self) -> None:
        offered = self.options("Defaults = new", "};")
        self.assertEqual(offered, self.options("string[] GetGraphicOptions(", "default:"))
        self.assertEqual(offered, self.options("static void Apply(", "Debug.Log"))

    def test_phones_and_the_switch_start_at_30_frames(self) -> None:
        self.assertIn("{ Option.targetFrameRate, 30 }", self.code)

    def test_an_old_frame_rate_is_set_aside_before_the_settings_load(self) -> None:
        start = self.code[self.code.index("public void Initialise()"):]
        self.assertLess(start.index("SetAsideOldFrameRate();"), start.index("LoadGraphicsSettings();"))
        aside = self.code[self.code.index("void SetAsideOldFrameRate()"):]
        self.assertLess(aside.index("SetInt(EarlierFrameRate"), aside.index("DeleteKey(key)"))

    def test_a_change_does_not_wait_for_a_button(self) -> None:
        (original, wanted), = settings.PATCHES[f"{settings.CODE}/GameSettingsVideo.cs"]
        self.assertLess(wanted.index("ChangeSetting(setting, value)"), wanted.index("return;"))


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
