#!/usr/bin/env python3
"""Compute what walls hide in each level and link the result to the scene files (docs/specs/occlusion/spec.md).

Uses the Android Library and the local editor of build_unity_android.py. The editor does not save the scenes; this script
changes only the link to the data in each scene file. Do not run it beside a build.

Usage: python3 scripts/bake_occlusion.py --scenes 6,15 [--survey] [--license-file PATH] [--timeout 7200]
  --scenes  positions in the enabled scenes of the build settings, or "all"
  --survey  only log where the objects of each scene are and how large, to choose the limits
Output: OcclusionCullingData.asset beside each scene, generated/occlusion-report.json, generated/logs/occlusion_bake.log
Env: UNITY_LICENSE_FILE (optional). Exit 1 when a level failed, 3 when the project or the editor is not ready.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import build_unity_android as android  # noqa: E402
import iamfish_storage as storage  # noqa: E402
from prepare_unity_project import ensure_cs_with_meta  # noqa: E402

SOURCE = REPO / "scripts/occlusion/IamFishOcclusionBake.cs"
LOG = REPO / "generated/logs/occlusion_bake.log"
REPORT = REPO / "generated/occlusion-report.json"
DATA = "OcclusionCullingData.asset"
DATA_FILE_ID = 36300000
LINE = re.compile(r"\[IamFishOcclusionBake\] (\S+) (.*)")
GUID = re.compile(r"(?m)^guid: ([0-9a-f]{32})")
SETTINGS = re.compile(r"(OcclusionCullingSettings:\n(?:  .*\n)*?)  m_SceneGUID: \w+\n  m_OcclusionCullingData: \{[^}]*\}\n")


class OcclusionError(Exception):
    """A scene or its data is not as expected."""


def linked(scene: str, scene_guid: str, data_guid: str) -> str:
    """A scene file that uses the data with this GUID. Raises OcclusionError."""
    link = (f"  m_SceneGUID: {scene_guid}\n"
            f"  m_OcclusionCullingData: {{fileID: {DATA_FILE_ID}, guid: {data_guid}, type: 2}}\n")
    text, count = SETTINGS.subn(lambda found: found[1] + link, scene, count=1)
    if count != 1:
        raise OcclusionError("the scene has no occlusion settings")
    return text


def guid_of(asset: Path) -> str:
    found = GUID.search(asset.with_name(asset.name + ".meta").read_text(encoding="utf-8"))
    if found is None:
        raise OcclusionError(f"no GUID for {asset}")
    return found[1]


def link_scene(project: Path, name: str) -> None:
    scene = project / name
    data = scene.with_suffix("") / DATA
    if f"&{DATA_FILE_ID}".encode() not in data.read_bytes()[:4096]:
        raise OcclusionError(f"unexpected content in {data}")
    text = scene.read_bytes().decode("utf-8")
    # The data names its scene as Unity stores a GUID in text.
    scene.write_bytes(linked(text, guid_of(scene), guid_of(data)).encode("utf-8"))


def chosen_scenes(project: Path, spec: str) -> list[str]:
    text = (project / "ProjectSettings/EditorBuildSettings.asset").read_text(encoding="utf-8")
    enabled = re.findall(r"- enabled: 1\n    path: (.+)", text)
    return enabled if spec == "all" else [enabled[int(token)] for token in spec.split(",")]


def bake(project: Path, scenes: list[str], license_file: Path, timeout: int, extra: list[str]) -> tuple[int, dict[str, str]]:
    """Run the editor. Returns its exit code and what it said about each scene."""
    ensure_cs_with_meta(project / "Assets/Editor/IamFishOcclusionBake.cs", SOURCE.read_text(encoding="utf-8"))
    overlay, settings, lightmaps, _ = android.prepare_project(project, license_file)
    LOG.unlink(missing_ok=True)
    command = storage.local_prefix(project, overlay, android.LOGS_DIR, license_file, temp="android",
                                   overrides={"ProjectSettings": settings}, asset_copies=lightmaps) + [
        str(android.UNITY_EDITOR_PATH), "-batchmode", "-nographics", "-projectPath", "/work/unity_project",
        "-buildTarget", "Android", "-executeMethod", "IamFishOcclusionBake.Bake",
        "-iamfishOcclusionScenes", ";".join(scenes), "-logFile", f"/src/generated/logs/{LOG.name}", *extra]
    code, _ = android.run_editor(command, timeout)
    return code, dict(LINE.findall(LOG.read_text(encoding="utf-8", errors="replace")) if LOG.is_file() else ())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenes", required=True)
    parser.add_argument("--survey", action="store_true")
    parser.add_argument("--license-file", type=Path)
    parser.add_argument("--timeout", type=int, default=7200)
    options = parser.parse_args(argv)
    project = Path(android.DEFAULT_PROJECT_DIR).resolve()
    try:
        scenes = chosen_scenes(project, options.scenes)
        with storage.locked():
            code, said = bake(project, scenes, android.resolve_license(options), options.timeout,
                              ["-iamfishOcclusionSurvey"] if options.survey else [])
            done = [name for name in scenes if "computed=True" in said.get(name, "") and "data=True" in said[name]]
            for name in done:
                link_scene(project, name)
    except (OcclusionError, android.PreconditionError, storage.StorageError, OSError, IndexError) as error:
        print(f"[bake_occlusion] {error}", file=sys.stderr)
        return 3
    REPORT.write_text(json.dumps({"editor_exit": code, "linked": done, "scenes": said}, indent=1))
    print("\n".join([*(f"{name} {text}" for name, text in said.items()), f"[bake_occlusion] {len(done)} of {len(scenes)} -> {REPORT}"]))
    return int(len(done) != len(scenes))


if __name__ == "__main__":
    sys.exit(main())
