"""Runtime diagnostics must not block the release smoke path by default."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import prepare_unity_project


class ProbeGateTests(unittest.TestCase):
    def test_transition_probe_requires_explicit_diagnostic_switch(self):
        source = (Path(__file__).parents[1] / 'scripts/urp_probes/TransitionProbe.cs').read_text()
        self.assertIn('"-iamfish-transition-probe"', source)
        self.assertIn('if (!enabled || string.IsNullOrEmpty(folder))', source)

    def test_interactive_ui_probe_raises_background_loading_priority_only_on_flag(self):
        runner = prepare_unity_project.LINUX_SMOKE_TEST_RUNNER_CS
        self.assertIn('"-iamfish-ui-test"', runner)
        self.assertIn('Application.backgroundLoadingPriority = UnityEngine.ThreadPriority.High;', runner)
        self.assertIn('if (uiTest)', runner)
        flow = (Path(__file__).parents[1] / 'scripts/test_linux_ui_flow.py').read_text()
        self.assertIn('"-iamfish-ui-test"', flow)

    def test_scene_probe_closes_stale_menu_before_level_capture(self):
        probe = (Path(__file__).parents[1] / 'scripts/urp_probes/SceneProbe.cs').read_text()
        self.assertIn('!string.Equals(scene, "MainMenuEnvironment"', probe)
        self.assertIn('Shell.Instance.UIService.PanelManager?.HideAllPanels();', probe)
        self.assertIn('GameObject.Find("MainMenus") != null || GameObject.Find("SelectGame") != null', probe)
        self.assertIn('menu={view.menuVisible}', probe)
