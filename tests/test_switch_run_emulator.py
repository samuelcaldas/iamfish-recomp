"""The Switch emulator runner: crash detection, container script and isolation."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "switch"))

import run_emulator  # noqa: E402


class RunEmulatorTest(unittest.TestCase):
    def test_guest_crash_is_found_and_normal_lines_are_not(self):
        log = "I| Loader Start: ok\nE| Cpu InvalidAccessHandler: Invalid memory access at virtual address 0x0\n"
        self.assertEqual(len(run_emulator.crash_lines(log)), 1)
        self.assertEqual(run_emulator.crash_lines("S| ServiceAm GetAppletResourceUserId: Stubbed."), [])

    def test_shots_after_the_end_are_dropped(self):
        script = run_emulator.container_script(30, run_emulator.shot_events([55, 10]), False)
        self.assertIn("shot_10.png", script)
        self.assertNotIn("shot_55.png", script)

    def test_later_steps_wait_for_the_game_log_and_quote_its_text(self):
        script = run_emulator.container_script(30, [], False, "it's $(id)", run_emulator.shot_events([4], "shot_then_"))
        self.assertIn("grep -qF -- 'it'\"'\"'s $(id)' /data/sdcard/switch/iamfish/iamfish.log", script)
        self.assertLess(script.index("touch /out/text_found"), script.index("until_second 4; import"))
        self.assertIn("until_second 9\n", script)
        self.assertNotIn("until_second 30", script)

    def test_the_thread_dump_is_not_a_crash(self):
        self.assertEqual(run_emulator.crash_lines("GDB client connected\nInvalid memory access at 0x3C2F"), [])
        self.assertEqual(len(run_emulator.crash_lines("Invalid memory access at 0x1\nGDB client connected")), 1)

    def test_keys_are_pressed_and_released_in_order(self):
        script = run_emulator.container_script(30, run_emulator.key_events("5:Z,7:Down:2"), False)
        self.assertLess(script.index("until_second 5.0; "), script.index("until_second 5.5; xdotool keyup Z"))
        self.assertIn("until_second 9.0; xdotool keyup Down", script)
        self.assertEqual(subprocess.run(["bash", "-n"], input=script, text=True, check=False).returncode, 0)

    def test_runs_handheld_and_without_the_debugger_when_asked(self):
        slow = run_emulator.container_script(10, [], False)
        fast = run_emulator.container_script(10, [], False, threads=False, docked=True)
        self.assertIn("--enable-gdb-stub", slow)
        self.assertIn("--disable-docked-mode", slow)
        self.assertNotIn("--enable-gdb-stub", fast)
        self.assertNotIn("--disable-docked-mode", fast)
        self.assertEqual(subprocess.run(["bash", "-n"], input=fast, text=True, check=False).returncode, 0)

    def test_key_text_cannot_carry_a_command(self):
        with self.assertRaises(ValueError):
            run_emulator.key_events("5:Z;id")

    def test_plus_and_minus_get_letters_and_other_keys_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "Config.json"
            run_emulator.bind_letters(config)
            self.assertFalse(config.exists())
            config.write_text(json.dumps({"input_config": [{"left_joycon": {"button_minus": "Minus", "button_l": "E"},
                                                            "right_joycon": {"button_plus": "Plus"}}]}))
            run_emulator.bind_letters(config)
            pad = json.loads(config.read_text())["input_config"][0]
        self.assertEqual((pad["right_joycon"]["button_plus"], pad["left_joycon"]), ("P", {"button_minus": "M", "button_l": "E"}))

    def test_container_has_no_network_and_runs_as_the_user(self):
        command = run_emulator.docker_command(Path("/a.nro"), Path("/sd"), Path("/out"), "true")
        self.assertEqual(command[command.index("--network") + 1], "none")
        self.assertIn("--user", command)

    def test_nro_carries_the_metadata_the_emulator_requires(self):
        self.assertIn("--nacp=", (ROOT / "switch" / "Makefile").read_text(encoding="utf-8"))

    def test_a_finger_taps_or_drags(self) -> None:
        self.assertEqual([moment for moment, _ in run_emulator.touch_events("5:640:360")], [5.0, 5.5])
        drag = run_emulator.touch_events("5:10:20:30:40:2")
        self.assertEqual([moment for moment, _ in drag], [5.0, 5.5, 7.5])
        self.assertIn("mousemove 30 40", drag[1][1])
        with self.assertRaises(ValueError):
            run_emulator.touch_events("5:10")


if __name__ == "__main__":
    unittest.main()
