"""Regression checks for evidence-backed URP blocker resolutions."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_urp_migration import baseline_evidence, enrich_baseline_rows, prioritized_blocker_queue


class TestBaselineEvidence(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "docs").mkdir()
        self.evidence = self.root / "docs" / "ui-capture.md"
        self.evidence.write_text("Observed in a Linux player capture.\n", encoding="utf-8")
        self.ledger = self.root / "baseline.json"

    def evaluate(self, resolutions=None, *, unbound=()):
        self.ledger.write_text(
            json.dumps({
                "material": ["Material/fish.mat"],
                "volume": [],
                "shader": [],
                "pass": [],
                "resolutions": resolutions or {},
            }),
            encoding="utf-8",
        )
        return baseline_evidence(
            list(unbound), [], [], [], [], self.ledger, self.root,
        )

    def test_unresolved_record_stays_blocked_and_disappearance_needs_player_evidence(self):
        detected = self.evaluate(unbound=[{"file": "Material/fish.mat"}])
        self.assertEqual(detected["rows"][0]["status"], "blocked")
        self.assertEqual(detected["rows"][0]["reason"], "detected")
        self.assertEqual(detected["rows"][0]["priority"], "P3")
        self.assertEqual(detected["rows"][0]["evidence_state"], "blocked")
        missing = self.evaluate()
        self.assertEqual(missing["rows"][0]["status"], "blocked")
        self.assertEqual(missing["rows"][0]["reason"], "requires player evidence")
        self.assertEqual(missing["rows"][0]["priority"], "P5")

    def test_disappeared_material_stays_blocked_but_keeps_scene_impact_priority(self):
        result = self.evaluate()
        usage = {
            "Material/fish.mat": {
                "priority_detail": "P3.1",
                "priority_basis": "serialized consumer in MainMenuEnvironment",
                "affected_scenes": ["Scenes/Game/Menus/MainMenuEnvironment.unity"],
                "shared_consumer_count": 1,
                "runtime_reachability": "serialized_scene",
            }
        }
        enrich_baseline_rows(result["rows"], self.root / "Assets", usage, [], [], [], [], [])

        row = result["rows"][0]
        self.assertEqual(row["status"], "blocked")
        self.assertEqual(row["reason"], "requires player evidence")
        self.assertEqual(row["priority_detail"], "P3.1")
        self.assertIn("player evidence remains required", row["priority_basis"])
        self.assertEqual(prioritized_blocker_queue(result["rows"])[0]["id"], "material:Material/fish.mat")

    def test_fixed_resolution_requires_item_to_disappear(self):
        resolution = {
            "material:Material/fish.mat": {
                "status": "fixed",
                "reason": "Texture is bound and renders in the menu.",
                "evidence": "docs/ui-capture.md",
            }
        }
        gone = self.evaluate(resolution)
        self.assertEqual(gone["rows"][0]["status"], "resolved")
        still_detected = self.evaluate(resolution, unbound=[{"file": "Material/fish.mat"}])
        self.assertEqual(still_detected["rows"][0]["status"], "blocked")
        self.assertEqual(still_detected["rows"][0]["reason"], "detected_after_resolution")

    def test_evidenced_not_applicable_can_resolve_a_live_record(self):
        result = self.evaluate({
            "material:Material/fish.mat": {
                "status": "not_applicable",
                "reason": "The material is used only by an editor diagnostic.",
                "evidence": ["docs/ui-capture.md"],
            }
        }, unbound=[{"file": "Material/fish.mat"}])
        self.assertEqual(result["rows"][0]["status"], "resolved")
        self.assertEqual(result["not_applicable_ids"], {"material:Material/fish.mat"})

    def test_invalid_evidence_and_unknown_ids_are_reported(self):
        result = self.evaluate({
            "material:Material/fish.mat": {
                "status": "fixed",
                "reason": "Claim without repository evidence.",
                "evidence": "generated/screenshot.png",
            },
            "material:Material/unknown.mat": {
                "status": "not_applicable",
                "reason": "Unknown record.",
                "evidence": "docs/ui-capture.md",
            },
        })
        self.assertEqual(result["rows"][0]["reason"], "requires player evidence")
        self.assertEqual(len(result["resolution_issues"]), 2)
        self.assertEqual(
            {issue["reason"] for issue in result["resolution_issues"]},
            {"unknown baseline ID", "evidence must reference existing repository docs"},
        )

    def test_repository_ledger_has_588_unique_prioritized_records(self):
        repo = Path(__file__).resolve().parents[1]
        ledger_path = repo / "docs/specs/hdrp-urp-visual-remediation/baseline.json"
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        ids = [
            category + ":" + key
            for category, records in ledger.items()
            if category != "resolutions"
            for key in records
        ]
        self.assertEqual(len(ids), 588)
        self.assertEqual(len(set(ids)), 588)
        report_rows = baseline_evidence([], [], [], [], [], ledger_path, repo)["rows"]
        self.assertEqual(len(report_rows), 588)
        self.assertTrue(all(row["priority"] and row["evidence_state"] == "blocked" for row in report_rows))

    def test_queue_orders_fine_priority_then_shared_consumers_and_skips_closed_rows(self):
        rows = [
            {"id": "material:single", "status": "blocked", "priority_detail": "P3.2", "shared_consumer_count": 1},
            {"id": "material:shared", "status": "blocked", "priority_detail": "P3.2", "shared_consumer_count": 4},
            {"id": "volume:menu", "status": "blocked", "priority_detail": "P2.1", "shared_consumer_count": 1},
            {"id": "material:closed", "status": "resolved", "priority_detail": "closed", "shared_consumer_count": 9},
        ]
        queue = prioritized_blocker_queue(rows)
        self.assertEqual(
            [row["id"] for row in queue],
            ["volume:menu", "material:shared", "material:single"],
        )


if __name__ == "__main__":
    unittest.main()
