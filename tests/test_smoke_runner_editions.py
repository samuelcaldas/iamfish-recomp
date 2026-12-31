"""The start test must accept the settings and input classes of Android and Switch, or it reports a failure on every run."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from prepare_unity_project import LINUX_SMOKE_TEST_RUNNER_CS as RUNNER  # noqa: E402

CLASSES = {
    "HandheldGraphicsSettings": ROOT / "scripts/settings_screen/runtime/HandheldGraphicsSettings.cs",
    "TouchInputSystem": ROOT / "scripts/touch_controls/runtime/TouchInputSystem.cs",
}


class SmokeRunnerEditionsTest(unittest.TestCase):
    def test_accepted_names_are_real_classes(self):
        accepted = set(re.findall(r'GetType\(\)\.Name == "(\w+)"', RUNNER))
        self.assertEqual(accepted, set(CLASSES))
        for name, path in CLASSES.items():
            self.assertIn(f"class {name} ", path.read_text(encoding="utf-8"))

    def test_android_expects_its_own_graphics(self):
        self.assertIn("GraphicsDeviceType.OpenGLES3 : GraphicsDeviceType.Vulkan", RUNNER)


if __name__ == "__main__":
    unittest.main()
