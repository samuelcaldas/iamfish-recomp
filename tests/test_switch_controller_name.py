"""The controller name that the Switch layer reports must have a map in the game that reads every button it sends."""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MAPS = REPO / "generated/unity_project/Assets/MonoBehaviour"
LAYER = REPO / "switch/source/android/android_java_input.c"
KEY_CODE = "3"
# Unity numbers Android's buttons from A = 0; Rewired adds one.
BUTTONS = {"A": 1, "B": 2, "X": 3, "Y": 4, "Left Shoulder": 5, "Right Shoulder": 6, "Start": 11, "Select": 12}


def android_sources(text: str) -> dict[str, tuple[str, str]]:
    """Element name to (source type, button) in the Android part of a Rewired joystick map."""
    names = dict(re.findall(r"_id: (\d+)\n\s+_name: (.*)", text[:text.index("fallback_")]))
    part = text[text.index("\n  fallback_Android:"):text.index("\n  fallback_iOS:")]
    found = {}
    for block in re.split(r"\n\s+(?:- )?elementIdentifier: ", part)[1:]:
        number = re.match(r"-?\d+", block)[0]
        source = re.search(r"sourceType: (\S+)", block)
        button = re.search(r"sourceButton: (\S+)", block)
        if source and button:
            found.setdefault(names.get(number, number), (source[1], button[1]))
    return found


@unittest.skipUnless((MAPS / "RazerServal.asset").is_file(), "project not extracted")
class ControllerNameTests(unittest.TestCase):
    def test_the_reported_pad_reads_the_buttons_that_the_layer_sends(self):
        name = re.search(r'#define DEVICE_NAME "(.*)"', LAYER.read_text())[1]
        asset = MAPS / f"{name.replace(' ', '')}.asset"
        text = asset.read_text(errors="ignore")
        self.assertIn(f"- {name}\n", text)
        sources = android_sources(text)
        for button, number in BUTTONS.items():
            self.assertEqual(sources[button], ("0", str(number)), button)

    def test_the_xbox_360_pad_waits_for_the_back_key(self):
        sources = android_sources((MAPS / "MicrosoftXbox360.asset").read_text(errors="ignore"))
        self.assertEqual(sources["Back"][0], KEY_CODE)


if __name__ == "__main__":
    unittest.main()
