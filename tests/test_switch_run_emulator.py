"""The Switch emulator runner: crash detection, container script and isolation."""
import sys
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
        script = run_emulator.container_script(30, [55, 10], False)
        self.assertIn("shot_10.png", script)
        self.assertNotIn("shot_55.png", script)

    def test_container_has_no_network_and_runs_as_the_user(self):
        command = run_emulator.docker_command(Path("/a.nro"), Path("/sd"), Path("/out"), "true")
        self.assertEqual(command[command.index("--network") + 1], "none")
        self.assertIn("--user", command)

    def test_nro_carries_the_metadata_the_emulator_requires(self):
        self.assertIn("--nacp=", (ROOT / "switch" / "Makefile").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
