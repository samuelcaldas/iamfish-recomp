import unittest
import os
import sys
import tempfile
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parents[1] / "scripts")
sys.path.insert(0, _SCRIPTS_DIR)
try:
    from test_linux_ui_flow import (
        MAP_LEVEL_PANEL_OPEN_KEY,
        MAP_LEVEL_START_KEY,
        GAMEPLAY_CUTSCENE_SKIP_CONFIRM_KEY,
        GAMEPLAY_CUTSCENE_SKIP_OPEN_KEY,
        GAMEPLAY_CUTSCENE_SKIP_SELECTION_TRACE,
        collect_internal_panel_frame,
        default_log_path,
        has_save_slots_title,
        internal_frame_is_fresh,
    )
finally:
    sys.path.remove(_SCRIPTS_DIR)


class LinuxUIFlowEvidenceTests(unittest.TestCase):
    def test_save_panel_title_is_case_and_whitespace_insensitive(self):
        self.assertTrue(has_save_slots_title("  SELECT\nSAVE   DATA  "))
        self.assertTrue(has_save_slots_title(" SELECT GAME "))
        self.assertTrue(has_save_slots_title("SELECIONAR JOGO"))

    def test_main_menu_text_does_not_count_as_open_save_panel(self):
        self.assertFalse(has_save_slots_title("PLAY GAME\nSETTINGS\nCREDITS\nEXIT"))

    def test_missing_ocr_text_does_not_count_as_open_save_panel(self):
        self.assertFalse(has_save_slots_title(None))

    def test_internal_frame_must_be_newer_than_the_previous_run(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "save-panel.png"
            path.write_bytes(b"old frame")
            old_mtime_ns = path.stat().st_mtime_ns
            self.assertFalse(internal_frame_is_fresh(path, old_mtime_ns))
            os.utime(path, ns=(old_mtime_ns + 2_000_000, old_mtime_ns + 2_000_000))
            self.assertTrue(internal_frame_is_fresh(path, old_mtime_ns))

    def test_collect_internal_panel_frame_uses_fresh_path_reported_by_unity(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "player" / "save-panel-runtime-42.png"
            destination = root / "evidence" / "save-panel.png"
            log = root / "player.log"
            source.parent.mkdir()
            source.write_bytes(b"new panel image")
            run_started_ns = source.stat().st_mtime_ns - 1
            log.write_text(
                f"[UIPanelCaptureTrace] panel=SavesMenu path={source} frame=120\n",
                encoding="utf-8",
            )

            captured = collect_internal_panel_frame(log, destination, run_started_ns)

            self.assertEqual(captured, destination)
            self.assertEqual(destination.read_bytes(), b"new panel image")
            self.assertIsNone(collect_internal_panel_frame(log, destination, source.stat().st_mtime_ns))

    def test_collect_internal_cutscene_pause_frame_uses_its_own_panel_trace(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "player" / "cutscene-pause-runtime-42.png"
            destination = root / "evidence" / "cutscene-pause.png"
            log = root / "player.log"
            source.parent.mkdir()
            source.write_bytes(b"cutscene pause image")
            run_started_ns = source.stat().st_mtime_ns - 1
            log.write_text(
                f"[UIPanelCaptureTrace] panel=CutScenePause path={source} frame=120\n",
                encoding="utf-8",
            )

            captured = collect_internal_panel_frame(
                log,
                destination,
                run_started_ns,
                panel_type="CutScenePause",
            )

            self.assertEqual(captured, destination)
            self.assertEqual(destination.read_bytes(), b"cutscene pause image")

    def test_diagnostic_runs_keep_distinct_logs(self):
        self.assertEqual(default_log_path("vulkan", "keyboard").name, "linux_ui_flow_vulkan_keyboard.log")
        self.assertEqual(default_log_path("glcore", "keyboard").name, "linux_ui_flow_glcore_keyboard.log")
        self.assertEqual(default_log_path("vulkan", "auto").name, "linux_ui_flow.log")

    def test_map_level_start_uses_verified_rewired_button_a_key(self):
        self.assertEqual(MAP_LEVEL_PANEL_OPEN_KEY, "Return")
        self.assertEqual(MAP_LEVEL_START_KEY, "Return")
        self.assertEqual(GAMEPLAY_CUTSCENE_SKIP_OPEN_KEY, "Escape")
        self.assertEqual(GAMEPLAY_CUTSCENE_SKIP_CONFIRM_KEY, "Return")
        self.assertEqual(
            GAMEPLAY_CUTSCENE_SKIP_SELECTION_TRACE,
            r"\[CutScenePauseSelectionTrace\] selected=SKIP CUTSCENE active=True",
        )


if __name__ == "__main__":
    unittest.main()
