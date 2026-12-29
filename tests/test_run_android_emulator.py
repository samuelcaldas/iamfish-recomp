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

        def adb(*command, **_options):
            calls.append(command[1])
            return b'picture'

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(runner, 'adb', adb), \
                mock.patch.object(runner.time, 'sleep'):
            runner.timed_shots(Path(folder), [2, 9], [5])
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ['shot_2.png', 'shot_9.png'])
        self.assertEqual(calls, ['screencap', 'input', 'screencap'])


class DeviceTests(unittest.TestCase):
    def test_a_connected_phone_is_never_chosen(self):
        for listing in ('List of devices attached\nRQC123\tdevice\n', 'List\nRQC123\tdevice\nemulator-5556\tdevice\n'):
            with mock.patch.object(runner, 'adb', lambda *_command, **_options: listing):
                self.assertTrue(runner.emulator_serial().startswith('emulator-'))


if __name__ == '__main__':
    unittest.main()
