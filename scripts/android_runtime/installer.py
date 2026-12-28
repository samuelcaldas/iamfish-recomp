"""Run the Android runtime fixes against a Unity project and summarise them.

`install_android_runtime(project, apply)` is importable so the Android build
script can call it after prepare_unity_project.py on every build. With
`apply=False` it only reads the project.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from android_runtime.fixes import FIXES, STATUSES, FixResult

BLOCKING_STATUSES = ("anchor_missing", "conflict")


def validate_project(project: Path) -> str | None:
    """Return a reason the project cannot be patched, or None when it can."""
    if not (project / "Assets" / "Scripts").is_dir():
        return f"missing Assets/Scripts under {project}; run prepare_unity_project.py first"
    if not (project / "ProjectSettings" / "ProjectSettings.asset").is_file():
        return f"missing ProjectSettings/ProjectSettings.asset under {project}"
    return None


def install_android_runtime(project: Path, apply: bool = False) -> dict[str, Any]:
    """Check (or with `apply=True`, write) every Android fix and return a report.

    Raises ValueError before touching anything when the project layout is invalid.
    """
    reason = validate_project(project)
    if reason is not None:
        raise ValueError(reason)
    results: list[FixResult] = [fix(project, apply) for fix in FIXES]
    for result in results:
        assert result.status in STATUSES, result.status
    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "project": str(project),
        "mode": "apply" if apply else "check",
        "ok": all(r.status in ("installed", "applied", "not_applicable") for r in results),
        "fixes": [asdict(r) for r in results],
    }


def exit_code(report: dict[str, Any]) -> int:
    """0 when everything is in place, 1 when fixes are pending, 2 on anchor or conflict problems."""
    statuses = {fix["status"] for fix in report["fixes"]}
    if statuses & set(BLOCKING_STATUSES):
        return 2
    if "pending" in statuses:
        return 1
    return 0
