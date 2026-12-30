#!/usr/bin/env python3
"""Report how far the objects of each level could be joined into fewer draws (docs/specs/switch-performance/spec.md).

Opens the scenes in the local editor of build_unity_android.py joins the objects as an Android build does, and saves nothing. Do not run it beside a build.

Usage: python3 scripts/survey_merging.py --scenes 6,15 [--license-file PATH] [--timeout 3600]
  --scenes  positions in the enabled scenes of the build settings, or "all"
Output: generated/merging-survey.json, generated/logs/merging_survey.log
Env: UNITY_LICENSE_FILE (optional). Exit 1 when the editor failed, 3 when the project or the editor is not ready.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import bake_occlusion as levels  # noqa: E402
import build_unity_android as android  # noqa: E402
import iamfish_storage as storage  # noqa: E402
from prepare_unity_project import ensure_cs_with_meta  # noqa: E402

SOURCES = REPO / "scripts/merging"
SOURCE = SOURCES / "IamFishMergeSurvey.cs"
LOG = REPO / "generated/logs/merging_survey.log"
REPORT = REPO / "generated/merging-survey.json"
LINE = re.compile(r"\[(?:IamFishMergeSurvey|IamFishJoin)\] (\S+) \| ([^:]+): (.*)")


def survey(project: Path, scenes: list[str], license_file: Path, timeout: int) -> tuple[int, dict[str, dict[str, str]]]:
    """Run the editor. Returns its exit code and the facts of each scene."""
    for source in sorted(SOURCES.glob("*.cs")):
        ensure_cs_with_meta(project / "Assets/Editor" / source.name, source.read_text(encoding="utf-8"))
    overlay, settings, lightmaps, _ = android.prepare_project(project, license_file)
    LOG.unlink(missing_ok=True)
    command = storage.local_prefix(project, overlay, android.LOGS_DIR, license_file, temp="android",
                                   overrides={"ProjectSettings": settings}, asset_copies=lightmaps) + [
        str(android.UNITY_EDITOR_PATH), "-batchmode", "-nographics", "-projectPath", "/work/unity_project",
        "-buildTarget", "Android", "-executeMethod", "IamFishMergeSurvey.Run",
        "-iamfishLevels", ";".join(scenes), "-logFile", f"/src/generated/logs/{LOG.name}"]
    code, _ = android.run_editor(command, timeout)
    facts: dict[str, dict[str, str]] = {}
    for scene, about, text in LINE.findall(LOG.read_text(encoding="utf-8", errors="replace")) if LOG.is_file() else ():
        facts.setdefault(scene, {})[about] = text
    return code, facts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenes", required=True)
    parser.add_argument("--license-file", type=Path)
    parser.add_argument("--timeout", type=int, default=3600)
    options = parser.parse_args(argv)
    project = Path(android.DEFAULT_PROJECT_DIR).resolve()
    try:
        scenes = levels.chosen_scenes(project, options.scenes)
        with storage.locked():
            code, facts = survey(project, scenes, android.resolve_license(options), options.timeout)
    except (android.PreconditionError, storage.StorageError, OSError, IndexError) as error:
        print(f"[survey_merging] {error}", file=sys.stderr)
        return 3
    REPORT.write_text(json.dumps(facts, indent=1), encoding="utf-8")
    for scene, about in facts.items():
        print(scene, *(f"  {name}: {text}" for name, text in about.items()), sep="\n")
    print(f"[survey_merging] {len(facts)} of {len(scenes)} -> {REPORT}")
    return int(code != 0 or len(facts) != len(scenes))


if __name__ == "__main__":
    sys.exit(main())
