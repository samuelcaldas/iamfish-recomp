"""Tests for scripts/audit_android_runtime.py on a synthetic project."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tests'))
sys.path.insert(0, str(REPO / 'scripts'))
from android_runtime.audit import run_audit  # noqa: E402
from android_runtime_fixture import make_project  # noqa: E402


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.project = make_project(Path(cls._tmp.name) / 'unity')
        cls.report = run_audit(cls.project)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _rules(self, rule):
        return [f for f in self.report['findings'] if f['rule'] == rule]

    def test_steam_import_is_compiled_out_and_wwise_is_active(self):
        libraries = {row['library']: row for row in self.report['native_libraries']}
        self.assertEqual(libraries['steam_api64']['android_active'], 0)
        self.assertEqual(libraries['AkSoundEngine']['android_active'], 1)
        self.assertEqual(libraries['AkSoundEngine']['action'], 'stub')

    def test_windows_assembly_is_excluded_from_android(self):
        assemblies = {row['name']: row for row in self.report['assemblies']}
        self.assertFalse(assemblies['Rewired_Windows']['android'])
        self.assertTrue(assemblies['Rewired_Windows']['linux'] is False)
        libraries = {row['library']: row for row in self.report['native_libraries']}
        self.assertEqual(libraries['user32.dll']['android_active'], 0)

    def test_string_literal_is_not_a_unity_editor_reference(self):
        self.assertEqual(self._rules('platform.unity_editor_api'), [])

    def test_editor_folder_is_not_scanned_as_player_code(self):
        self.assertFalse(any('Only.cs' in f['file'] for f in self.report['findings']))

    def test_il2cpp_and_reflection_rules_fire(self):
        self.assertTrue(self._rules('il2cpp.dynamic_code'))
        self.assertTrue(self._rules('reflection.string_type'))
        targets = {t['type']: t for t in self.report['json_deserialized_types']}
        self.assertEqual(targets['Save']['declared_in'], ['Assets/Scripts/Assembly-CSharp/Native.cs'])

    def test_streaming_assets_guard_changes_severity(self):
        native = [f for f in self._rules('io.streaming_assets_file_read') if f['file'].endswith('Native.cs')]
        severities = {f['line']: f['severity'] for f in native}
        self.assertEqual(severities, {13: 'high', 14: 'medium'})

    def test_compute_guard_classification(self):
        rows = {row['file']: row for row in self.report['gpu_compute_files']}
        self.assertEqual(rows['Assets/Scripts/Assembly-CSharp/Gpu.cs']['guard'], 'supportsComputeShaders')

    def test_platform_flips_recorded(self):
        self.assertGreater(self.report['platform_flips']['totals'].get('linux_only', 0), 0)

    def test_blockers_include_wwise_and_scripting_defines(self):
        ids = {b['id'] for b in self.report['blockers']}
        self.assertIn('AkSoundEngine', ids)
        self.assertEqual(self.report['scripting_defines']['Android'], ['UNITY_POST_PROCESSING_STACK_V2 ANDROID_EXTRA'])


class CliTests(unittest.TestCase):
    def test_invalid_project_exits_2_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'audit.json'
            result = subprocess.run([sys.executable, str(REPO / 'scripts' / 'audit_android_runtime.py'),
                                     '--project', tmp, '--output', str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())

    def test_valid_project_writes_report_and_prints_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = make_project(Path(tmp) / 'unity')
            output = Path(tmp) / 'out' / 'audit.json'
            result = subprocess.run([sys.executable, str(REPO / 'scripts' / 'audit_android_runtime.py'),
                                     '--project', str(project), '--output', str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.is_file())
            self.assertEqual(result.stdout.strip().splitlines()[-1], str(output))


if __name__ == '__main__':
    unittest.main()
