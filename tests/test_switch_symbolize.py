"""Checks for scripts/switch/symbolize.py that need no Unity editor."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/switch"))
import symbolize  # noqa: E402

GAME_LOG = "[iamfish] libunity.so: bias 0xd31b4c000 size 0x2472000\n"
EMULATOR_LOG = "Loading image 0 at 0x0000000008500000...\nBreak hit on thread 28 at pc 0000000d31b4c010 0x0000000d31b4c010\n"


class SymbolizeTest(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(symbolize, "name_of", lambda module, offset: f"function_{offset:x}")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_only_addresses_after_the_crash_are_named(self) -> None:
        self.assertEqual(symbolize.symbolize(GAME_LOG, EMULATOR_LOG),
                         ["0xd31b4c010 libunity.so+0x10 function_10"])

    def test_thread_dump_keeps_unknown_lines(self) -> None:
        dump = "thread 1\n  0x0000000d31b4c020\n  0x0000000000000000\n"
        named = symbolize.name_threads(GAME_LOG, EMULATOR_LOG, dump).splitlines()
        self.assertEqual(named[0], "thread 1")
        self.assertIn("libunity.so+0x20 function_20", named[1])
        self.assertEqual(named[2].strip(), "0x0000000000000000")


if __name__ == "__main__":
    unittest.main()
