"""Tests for the Android runtime installer on a synthetic project (never the real project)."""
import hashlib
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tests'))
sys.path.insert(0, str(REPO / 'scripts'))
from android_runtime.defines import LINUX_PLAYER_DEFINES, active_lines  # noqa: E402
from android_runtime.fixes import REWIRED_PATCH  # noqa: E402
from android_runtime.installer import exit_code, install_android_runtime  # noqa: E402
from android_runtime_fixture import make_project, write  # noqa: E402

RELATIVE = {
    'wwise': 'Assets/Scripts/IAF.Wwise/Guard.cs',
    'rewired': 'Assets/Scripts/IAF.Plugins/Rewired/InputManager.cs',
}


def snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.md5(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob('*')) if p.is_file()}


def linux_code(path: Path) -> list[str]:
    lines = path.read_text(encoding='utf-8').splitlines()
    flags = active_lines(lines, LINUX_PLAYER_DEFINES)
    return [text for text, on in zip(lines, flags) if on and text.strip()]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_project(Path(self._tmp.name) / 'unity')

    def tearDown(self):
        self._tmp.cleanup()

    def test_documented_check_flag_runs_read_only(self):
        before = snapshot(self.root)
        run = subprocess.run([sys.executable, str(REPO / 'scripts/install_android_runtime.py'), '--check',
                              '--project', str(self.root), '--output', str(Path(self._tmp.name) / 'out.json')],
                             capture_output=True, text=True, check=False)
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertEqual(snapshot(self.root), before)

    def test_check_is_read_only_and_reports_pending(self):
        before = snapshot(self.root)
        report = install_android_runtime(self.root, apply=False)
        self.assertEqual(snapshot(self.root), before)
        statuses = {fix['fix_id']: fix['status'] for fix in report['fixes']}
        self.assertEqual(statuses['link_xml'], 'pending')
        self.assertEqual(statuses['wwise_native_opt_in'], 'pending')
        self.assertEqual(statuses['android_plugin_meta'], 'not_applicable')
        self.assertEqual(exit_code(report), 1)

    def test_installed_link_xml_is_valid_for_the_unity_linker(self):
        install_android_runtime(self.root, apply=True)
        link = next(self.root.rglob('link.xml'))
        self.assertEqual(ElementTree.parse(link).getroot().tag, 'linker')

    def test_apply_is_idempotent(self):
        first = install_android_runtime(self.root, apply=True)
        self.assertEqual(exit_code(first), 0)
        after_first = snapshot(self.root)
        second = install_android_runtime(self.root, apply=True)
        self.assertEqual(snapshot(self.root), after_first)
        self.assertTrue(all(fix['status'] in ('installed', 'not_applicable') for fix in second['fixes']))

    def test_wwise_guard_becomes_opt_in_and_linux_code_is_unchanged(self):
        path = self.root / RELATIVE['wwise']
        before = linux_code(path)
        install_android_runtime(self.root, apply=True)
        self.assertIn('IAMFISH_WWISE_NATIVE', path.read_text(encoding='utf-8'))
        self.assertEqual(linux_code(path), before)

    def test_rewired_patch_keeps_linux_code_unchanged(self):
        path = self.root / RELATIVE['rewired']
        before = linux_code(path)
        install_android_runtime(self.root, apply=True)
        self.assertEqual(linux_code(path), before)
        self.assertIn('Platform.Android', path.read_text(encoding='utf-8'))

    def test_missing_anchor_is_reported_and_blocks(self):
        write(self.root / RELATIVE['rewired'], 'class Changed {}\n')
        report = install_android_runtime(self.root, apply=True)
        statuses = {fix['fix_id']: fix['status'] for fix in report['fixes']}
        self.assertEqual(statuses['rewired_android_platform'], 'anchor_missing')
        self.assertEqual(exit_code(report), 2)

    def test_existing_unmarked_link_xml_is_a_conflict_and_is_kept(self):
        link = write(self.root / 'Assets' / 'link.xml', '<linker/>\n')
        report = install_android_runtime(self.root, apply=True)
        statuses = {fix['fix_id']: fix['status'] for fix in report['fixes']}
        self.assertEqual(statuses['link_xml'], 'conflict')
        self.assertEqual(link.read_text(encoding='utf-8'), '<linker/>\n')
        self.assertEqual(exit_code(report), 2)

    def test_android_plugin_gets_arm64_meta_once(self):
        write(self.root / 'Assets' / 'Plugins' / 'Android' / 'libnative.so', 'binary-placeholder')
        install_android_runtime(self.root, apply=True)
        meta = (self.root / 'Assets' / 'Plugins' / 'Android' / 'libnative.so.meta').read_text(encoding='utf-8')
        self.assertIn('Android: Android', meta)
        self.assertIn('CPU: ARM64', meta)
        self.assertNotIn('{guid}', meta)
        after = snapshot(self.root)
        install_android_runtime(self.root, apply=True)
        self.assertEqual(snapshot(self.root), after)

    def test_invalid_project_raises_before_any_write(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(ValueError):
                install_android_runtime(Path(empty), apply=True)
            self.assertEqual(list(Path(empty).iterdir()), [])


class InstallerCliTests(unittest.TestCase):
    def test_cli_check_exit_codes_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = make_project(Path(tmp) / 'unity')
            output = Path(tmp) / 'install.json'
            cli = [sys.executable, str(REPO / 'scripts' / 'install_android_runtime.py'),
                   '--project', str(project), '--output', str(output)]
            result = subprocess.run(cli, capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(result.stdout.strip().splitlines()[-1], str(output))
            self.assertTrue(output.is_file())
            bad = subprocess.run(cli[:2] + ['--project', tmp, '--output', str(output)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)


if __name__ == '__main__':
    unittest.main()
