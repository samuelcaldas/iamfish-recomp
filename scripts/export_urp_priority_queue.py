#!/usr/bin/env python3
"""Export the strict URP audit's open blocker queue as a reviewable CSV."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from audit_urp_migration import prioritized_blocker_queue

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = ROOT / "generated/urp-audit-p1-ledger-report.json"
DEFAULT_OUTPUT = ROOT / "docs/specs/hdrp-urp-visual-remediation/priority-queue.csv"
FIELDS = (
    "rank", "id", "priority_detail", "evidence_state", "runtime_reachability",
    "shared_consumer_count", "source_guid", "source_file_id", "affected_scenes",
    "priority_basis", "reason",
)


def export_queue(report_path: Path, output_path: Path) -> int:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    baseline = report.get("baseline")
    if not isinstance(baseline, list):
        raise ValueError("audit report is missing baseline rows")
    queue = report.get("prioritized_queue")
    if not isinstance(queue, list):
        queue = prioritized_blocker_queue(baseline)
    baseline_by_id = {row["id"]: row for row in baseline if isinstance(row, dict) and "id" in row}
    ids = [row.get("id") for row in queue if isinstance(row, dict)]
    open_ids = {key for key, row in baseline_by_id.items() if row.get('status') == 'blocked'}
    if len(baseline_by_id) != len(baseline) or len(ids) != len(queue) or len(ids) != len(set(ids)) or set(ids) != open_ids:
        raise ValueError('prioritized queue must contain exactly the open baseline IDs once')

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for rank, queue_row in enumerate(queue, start=1):
            row = baseline_by_id[queue_row["id"]]
            writer.writerow({
                "rank": rank,
                "id": row["id"],
                "priority_detail": queue_row.get("priority_detail", row.get("priority", "P5")),
                "evidence_state": row.get("evidence_state", row.get("status", "blocked")),
                "runtime_reachability": row.get("runtime_reachability", "unverified"),
                "shared_consumer_count": row.get("shared_consumer_count", 0),
                "source_guid": row.get("source_guid") or "",
                "source_file_id": row.get("source_file_id") or "",
                "affected_scenes": ";".join(row.get("affected_scenes", [])),
                "priority_basis": queue_row.get("priority_basis", row.get("priority_basis", "")),
                "reason": row.get("reason", ""),
            })
    return len(queue)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        count = export_queue(args.report, args.output)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"[export_urp_priority_queue] {exc}", file=sys.stderr)
        return 1
    print(f"[export_urp_priority_queue] rows={count} -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
