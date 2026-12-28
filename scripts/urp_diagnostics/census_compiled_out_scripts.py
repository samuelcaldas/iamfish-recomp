#!/usr/bin/env python3
"""List game scripts disabled by `#if UNITY_PIPELINE_HDRP` and the scenes/prefabs that still use them.

Read-only. A disabled MonoBehaviour appears in the player log as "The referenced script ... is missing".

Args:    --clean DIR (HDRP export, used for consumers) --project DIR (migrated project, used for guards)
Output:  generated/compiled-out-scripts.json
Example: python3 scripts/urp_diagnostics/census_compiled_out_scripts.py
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUARD = re.compile(r"\s*#if\s+UNITY_PIPELINE_HDRP\b")
SCRIPT = re.compile(r"m_Script: \{fileID: -?\d+, guid: (\w+)")
CONSUMERS = ("*.unity", "*.prefab")


def disabled(project):
    """Return {guid: script name} for files whose whole body sits behind the HDRP guard."""
    result = {}
    for path in (project / "Scripts").rglob("*.cs"):
        meta = path.with_name(path.name + ".meta")
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if GUARD.match(text) and "#else" not in text and meta.is_file():
            result[re.search(r"guid: (\w+)", meta.read_text())[1]] = path.stem
    return result


def consumers(clean, guids):
    usage = collections.defaultdict(collections.Counter)
    for pattern in CONSUMERS:
        for path in clean.rglob(pattern):
            for guid in SCRIPT.findall(path.read_text(errors="replace")):
                if guid in guids:
                    usage[guids[guid]][str(path.relative_to(clean))] += 1
    return usage


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clean", type=Path, default=ROOT / "generated/hdrp-clean/Assets")
    parser.add_argument("--project", type=Path, default=ROOT / "generated/unity_project/Assets")
    args = parser.parse_args()
    for folder in (args.clean, args.project):
        if not folder.is_dir():
            parser.error(f"Missing {folder}")
    guids = disabled(args.project)
    usage = consumers(args.clean, guids)
    report = {name: {"instances": sum(files.values()), "files": dict(files)} for name, files in usage.items()}
    output = ROOT / "generated/compiled-out-scripts.json"
    output.write_text(json.dumps({"disabled": sorted(guids.values()), "used": report}, indent=1))
    print(f"disabled={len(guids)} used={len(report)}")
    for name, row in sorted(report.items(), key=lambda item: -item[1]["instances"]):
        print(f"{row['instances']:5} in {len(row['files']):3} files  {name}")
    print(output)


if __name__ == "__main__":
    sys.exit(main())
