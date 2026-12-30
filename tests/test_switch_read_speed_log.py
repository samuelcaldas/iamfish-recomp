"""The table of variants, on a log with two runs, a menu and a level."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "switch"))

import read_speed_log  # noqa: E402


def line(rate, name, triangles):
    return (f"[iamfish-speed] {rate} frames/s ({name}) at 1280x720, MultiThreaded, time x1.0; ms: PlayerLoop 9.0, "
            f"GC 0.0; Batches Count 10, SetPass Calls Count 2, Triangles Count {triangles}, Vertices Count 5\n")


LOG = ("==== new session\n" + line(50.0, "usual", 5_000_000) + "==== new session\n" + line(60.0, "usual", 100)
       + line(5.0, "usual", 5_000_000) + line(10.0, "nopost", 5_000_000) + line(4.0, "usual", 5_000_000)
       + line(5.0, "usual", 5_000_000) + line(20.0, "norender", 50))


class ReadSpeedLogTests(unittest.TestCase):
    def test_only_the_level_of_the_last_run_counts(self):
        found = read_speed_log.reports(LOG, 1_000_000, None)
        self.assertEqual([item[0] for item in found], ["usual", "nopost", "usual", "usual", "norender"])

    def test_parts_kept_off_name_the_usual_picture(self):
        text = LOG.replace("(usual)", "(noshadow)").replace("(nopost)", "(noshadow+nopost)")
        self.assertIn("| noshadow+nopost | 1 | 100 | 100 |",
                      read_speed_log.table(read_speed_log.reports(text, 1_000_000, None)))

    def test_savings_are_against_the_usual_picture(self):
        text = read_speed_log.table(read_speed_log.reports(LOG, 1_000_000, None))
        self.assertIn("| nopost | 1 | 100 | 100 | 10.0 |", text)
        self.assertIn("| usual | 3 | 200 | 0 | 5.0 |", text)


if __name__ == "__main__":
    unittest.main()
