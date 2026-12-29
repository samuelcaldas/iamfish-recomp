"""The renderer-hiding diagnostic must change only the chosen entries and keep the rest of the OBB."""
import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/urp_diagnostics/hide_android_renderers.py'


def load():
    spec = importlib.util.spec_from_file_location('hide_android_renderers', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(importlib.util.find_spec('UnityPy'), 'needs UnityPy')
class HideRenderersTest(unittest.TestCase):
    def setUp(self):
        self.tool = load()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.obb = Path(self.folder.name) / 'game.obb'
        with zipfile.ZipFile(self.obb, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name in ('a', 'b', 'c'):
                archive.writestr(name, name * 5000)

    def rebuilt(self, changed):
        start, tail = self.tool.replaced_tail(self.obb, changed)
        result = Path(self.folder.name) / 'result.obb'
        result.write_bytes(self.obb.read_bytes()[:start] + tail)
        return result

    def test_only_the_changed_entry_differs(self):
        with zipfile.ZipFile(self.rebuilt({'b': b'new'})) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(sorted(archive.namelist()), ['a', 'b', 'c'])
            self.assertEqual([archive.read(n) for n in 'abc'], [b'a' * 5000, b'new', b'c' * 5000])

    def test_no_change_restores_the_original_bytes(self):
        self.assertEqual(self.rebuilt({}).read_bytes(), self.obb.read_bytes())

    def test_disable_crosses_parts_and_rejects_other_bytes(self):
        blocks = [bytearray(b'\x01\x00'), bytearray(b'\x00\x01')]
        self.assertEqual(self.tool.disable(blocks, [3]), {1})
        self.assertEqual(blocks[1], b'\x00\x00')
        with self.assertRaises(ValueError):
            self.tool.disable(blocks, [1])


if __name__ == '__main__':
    unittest.main()
