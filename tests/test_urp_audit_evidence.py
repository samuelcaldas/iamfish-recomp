"""Regression checks for evidence-backed URP blocker resolutions."""
import hashlib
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
        self.evidence = self.root / 'docs' / 'ui-capture.json'
        self.record = dict(asset_sha256='a' * 64, player_sha256='b' * 64, review='pass',
                           rule_version=1, scenes=['Scenes/Menu.unity'], frame_sha256='c' * 64)
        self.store_evidence()

    def store_evidence(self):
        self.evidence.write_text(json.dumps({'material:Material/fish.mat': self.record}))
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
                "evidence": "docs/ui-capture.json",
            }
        }
        gone = self.evaluate(resolution)
        self.assertEqual(gone["rows"][0]["status"], "resolved")
        still_detected = self.evaluate(resolution, unbound=[{"file": "Material/fish.mat"}])
        self.assertEqual(still_detected["rows"][0]["status"], "blocked")
        self.assertEqual(still_detected["rows"][0]["reason"], "detected_after_resolution")

    def test_generic_document_or_unreviewed_evidence_cannot_close_a_record(self):
        fixed = {'material:Material/fish.mat': dict(status='fixed', reason='Visible.', evidence='docs/ui-capture.json')}
        for invalid in ('{}', 'text', '[]', '{"unrelated": {}}'):
            self.evidence.write_text(invalid)
            self.assertEqual(self.evaluate(fixed)['rows'][0]['status'], 'blocked')
        self.record['review'] = 'pending_review'
        self.store_evidence()
        self.assertEqual(self.evaluate(fixed)['rows'][0]['status'], 'blocked')

    def test_frame_alone_does_not_prove_inapplicability(self):
        invalid = dict(status='not_applicable', reason='Not seen', evidence='docs/ui-capture.json')
        self.assertEqual(self.evaluate({'material:Material/fish.mat': invalid})['rows'][0]['status'], 'blocked')

    def test_evidenced_not_applicable_can_resolve_a_live_record(self):
        self.record.update(scan_command='python3 scripts/scan.py', scan_sha256='d' * 64,
                           serialized_consumers=[], code_consumers=[], player_consumers=[])
        self.store_evidence()
        result = self.evaluate({
            "material:Material/fish.mat": {
                "status": "not_applicable",
                "reason": "The material is used only by an editor diagnostic.",
                "evidence": ["docs/ui-capture.json"],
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
                "evidence": "docs/ui-capture.json",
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
        digest = hashlib.sha256(('\n'.join(sorted(ids)) + '\n').encode()).hexdigest()
        self.assertEqual(digest, '8a5c093a0b8625dc85d301545fa797ccde677395c72c40e893ae968d8e6c4994')
        result = baseline_evidence([], [], [], [], [], ledger_path, repo)
        self.assertEqual(result['resolution_issues'], [])
        rows = result['rows']
        resolved = {row['id'] for row in rows if row['status'] == 'resolved'}
        self.assertEqual(resolved, set(ledger['resolutions']))
        self.assertEqual({row['id'] for row in prioritized_blocker_queue(rows)}, set(ids) - resolved)
        self.assertTrue(all(row['priority'] and row['evidence_state'] == row['status'] for row in rows))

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
