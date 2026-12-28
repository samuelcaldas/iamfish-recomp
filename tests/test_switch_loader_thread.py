"""Host test of the thread block: attach is idempotent, the guard is at +0x28, threads get their own block."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import switch_loader_harness as harness  # noqa: E402


class ThreadBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        harness.skip_without_compiler(cls)
        cls.tmp = harness.make_temp_dir()
        cls.probe = harness.build_thread_probe(Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_attach_detach_contract(self):
        import subprocess
        out = subprocess.run([str(self.probe)], capture_output=True, text=True, timeout=60, check=True).stdout
        facts = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        self.assertEqual(facts["before_attach"], "0")
        self.assertEqual(facts["attach_rc"], "0,0")
        self.assertEqual(facts["idempotent"], "1")
        self.assertEqual(facts["nonzero"], "1")
        self.assertEqual(facts["guard"], "0x2b6e8a1d4f93c507")
        self.assertEqual(facts["guard_same"], "1")
        self.assertEqual(facts["other_thread_distinct"], "1")
        self.assertEqual(facts["after_detach"], "0")


if __name__ == "__main__":
    unittest.main()
