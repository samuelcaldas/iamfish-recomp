"""Checks the reviewable CSV export of the strict URP blocker queue."""

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export_urp_priority_queue import export_queue


class TestExportUrpPriorityQueue(unittest.TestCase):
    def test_empty_queue_requires_all_records_resolved(self):
        with tempfile.TemporaryDirectory() as folder:
            report, output = Path(folder) / 'audit.json', Path(folder) / 'queue.csv'
            row = {'id': 'material:pending', 'status': 'blocked'}
            report.write_text(json.dumps({'baseline': [row], 'prioritized_queue': []}))
            with self.assertRaises(ValueError):
                export_queue(report, output)
            row['status'] = 'resolved'
            report.write_text(json.dumps({'baseline': [row], 'prioritized_queue': []}))
            self.assertEqual(export_queue(report, output), 0)
            self.assertEqual(len(output.read_text().splitlines()), 1)

    def test_exports_only_open_queue_records_in_rank_order(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            report_path = root / "audit.json"
            output_path = root / "priority-queue.csv"
            report_path.write_text(json.dumps({
                "baseline": [
                    {
                        "id": "material:shared.mat", "status": "blocked", "priority": "P3", "priority_detail": "P3.2",
                        "evidence_state": "blocked", "affected_scenes": ["Scenes/Menu.unity"],
                        "shared_consumer_count": 3, "priority_basis": "shared material",
                        "reason": "detected",
                    },
                    {
                        "id": "volume:menu.asset#1", "status": "blocked", "priority": "P2", "priority_detail": "P2.1",
                        "evidence_state": "blocked", "affected_scenes": ["Scenes/Menu.unity"],
                        "shared_consumer_count": 1, "priority_basis": "menu volume",
                        "reason": "detected",
                    },
                    {"id": "material:closed.mat", "status": "resolved", "priority": "closed"},
                ],
            }), encoding="utf-8")

            count = export_queue(report_path, output_path)
            with output_path.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))

        self.assertEqual(count, 2)
        self.assertEqual([row["id"] for row in rows], ["volume:menu.asset#1", "material:shared.mat"])
        self.assertEqual([row["rank"] for row in rows], ["1", "2"])
        self.assertEqual(rows[1]["affected_scenes"], "Scenes/Menu.unity")


if __name__ == "__main__":
    unittest.main()
