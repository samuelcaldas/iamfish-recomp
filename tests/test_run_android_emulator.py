import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import run_android_emulator as runner  # noqa: E402

MOUNT = f'D/Unity ( 1): [VFS] Mount /storage/{runner.OBB_NAME}\n'


class SummaryTests(unittest.TestCase):
    def test_clean_run_passes(self):
        self.assertEqual(runner.summarize(MOUNT, alive=True)['status'], 'PASSED')

    def test_missing_obb_fails(self):
        self.assertEqual(runner.summarize('', alive=True)['status'], 'FAILED')

    def test_exceptions_are_counted_and_fail(self):
        line = '01:00 E/Unity   ( 5236): NullReferenceException: Object reference not set\n'
        report = runner.summarize(MOUNT + line * 2, alive=True)
        self.assertEqual(report['status'], 'FAILED')
        self.assertEqual(list(report['exceptions'].values()), [2])

    def test_crash_while_quitting_after_the_smoke_summary_is_not_a_game_crash(self):
        text = MOUNT + '[SmokeTest] SUMMARY status=OK\n' + f'Process {runner.PACKAGE} has died\n'
        self.assertEqual(runner.summarize(text, alive=True)['status'], 'PASSED')
        self.assertEqual(runner.summarize(MOUNT + f'Process {runner.PACKAGE} has died\n', True)['status'], 'FAILED')

    def test_dead_process_fails(self):
        self.assertEqual(runner.summarize(MOUNT, alive=False)['status'], 'FAILED')


class PressTests(unittest.TestCase):
    def test_presses_and_screenshots_run_in_order_of_time(self):
        calls = []

        def adb(*command, **options):
            calls.append(command[1])
            return b'picture' if options.get('binary') else 'memory'

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(runner, 'adb', adb), \
                mock.patch.object(runner.time, 'sleep'):
            runner.timed_shots(Path(folder), [2, 9], [(5.0, runner.PRESS)])
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ['memory_2.txt', 'memory_9.txt', 'shot_2.png', 'shot_9.png'])
        self.assertEqual(calls, ['screencap', 'dumpsys', 'input', 'screencap', 'dumpsys'])


class DisplayTests(unittest.TestCase):
    def test_a_pc_without_a_display_gets_a_virtual_one(self):
        command = runner.emulator_command(Path('/sdk'), 4096, '')
        self.assertEqual(command[:3], ['xvfb-run', '-a', '/sdk/emulator/emulator'])
        self.assertEqual(command[-2:], ['-memory', '4096'])

    def test_a_display_is_used_as_it_is(self):
        command = runner.emulator_command(Path('/sdk'), 0, ':0')
        self.assertEqual(command[0], '/sdk/emulator/emulator')
        self.assertNotIn('-memory', command)


class FingerTests(unittest.TestCase):
    def test_places_are_parts_of_the_screen(self):
        steps = runner.finger_steps('3:tap:0.5:0.25,4:drag:0:0:1:1:800', '5:0:4.9:8.5', (1280, 720))
        self.assertEqual(steps[0], (3.0, ['shell', 'input', 'touchscreen', 'tap', '640', '180']))
        self.assertEqual(steps[1][1][3:], ['swipe', '0', '0', '1280', '720', '800'])
        self.assertEqual(steps[2][1], ['emu', 'sensor', 'set', 'acceleration', '0.0:4.9:8.5'])

    def test_refuses_places_outside_and_unknown_kinds(self):
        for bad in ('1:tap:2:0', '1:push:0:0', '1:drag:0:0:1:1'):
            with self.assertRaises(ValueError):
                runner.finger_steps(bad, '', (1280, 720))


class DeviceTests(unittest.TestCase):
    def test_a_connected_phone_is_never_chosen(self):
        for listing in ('List of devices attached\nRQC123\tdevice\n', 'List\nRQC123\tdevice\nemulator-5556\tdevice\n'):
            with mock.patch.object(runner, 'adb', lambda *_command, **_options: listing):
                self.assertTrue(runner.emulator_serial().startswith('emulator-'))

    def test_open_notifications_are_not_the_game(self):
        game = "  mCurrentFocus=Window{1 u0 com.example.iamfishport/com.unity3d.player.UnityPlayerActivity}"
        self.assertTrue(runner.focused(game))
        for other in ("", "  mCurrentFocus=null", "  mCurrentFocus=Window{2 u0 NotificationShade}",
                      game + "\n  mCurrentFocus=Window{2 u0 NotificationShade}"):
            self.assertFalse(runner.focused(other))

    def test_own_log_cannot_tell_if_the_data_is_mounted(self):
        self.assertEqual(runner.summarize("", True)["status"], "FAILED")
        self.assertEqual(runner.summarize("", True, own_log_only=True)["status"], "PASSED")
        self.assertEqual(runner.summarize("", False, own_log_only=True)["status"], "FAILED")

    def test_a_loaded_scene_proves_the_data_of_a_release_build(self):
        self.assertEqual(runner.summarize("I/Unity (1): SceneSuccessfullyLoaded", True)["status"], "PASSED")


if __name__ == '__main__':
    unittest.main()
