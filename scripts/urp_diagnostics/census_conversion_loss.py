#!/usr/bin/env python3
"""Measure what the HDRP->URP conversion loses, grouped by root cause and not by ledger ID.

Read-only. Compares the clean HDRP export with the migrated project:
- materials: source shader family -> target shader, texture slots the target samples;
- lights: current intensity against the physical value cd|lux * exposure / pi;
- baked GI: light probe magnitude in the HDRP source and lightmap counts per scene. This sizes the
  problem; it does not check the migrated project, whose lighting data is binary.

Args:    --clean DIR --project DIR --reference-ev FLOAT (EV100 minus compensation)
Output:  generated/conversion-loss.json
Example: python3 scripts/urp_diagnostics/census_conversion_loss.py
"""
import argparse
import collections
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOLERANCE = 0.01
LIT_GUID = "933532a4fcc9baf4fa0491de14d08ed7"
LIT_TEXTURES = {"_BaseMap", "_BumpMap", "_MetallicGlossMap", "_OcclusionMap", "_EmissionMap", "_SpecGlossMap"}
TEXTURE = re.compile(r"(?m)^ +(?:- )?([^\s:]+):\n +m_Texture: \{fileID: (-?\d+)")
SHADER = re.compile(r"m_Shader: \{fileID: -?\d+, guid: (\w+)")
GUID = re.compile(r"guid: (\w+)")


def read(path):
    return path.read_text(errors="replace")


def shader_names(assets):
    names = {GUID.search(read(meta))[1]: meta.name[:-12] for meta in assets.rglob("*.shader.meta")}
    return {**names, LIT_GUID: "URP/Lit"}


def sampled(assets, name, cache):
    if name not in cache:
        path = assets / "Shader" / f"{name}.shader"
        code = read(path) if path.is_file() else ""
        cache[name] = LIT_TEXTURES if name == "URP/Lit" else set(re.findall(r"SAMPLE_TEXTURE2D\w*\(\s*(\w+)", code))
    return cache[name]


def textures(text):
    return {name for name, file_id in TEXTURE.findall(text) if file_id != "0"}


def family(text, names):
    match = SHADER.search(text)
    return names.get(match[1], match[1]) if match else "none"


def materials(clean, project):
    source_names, target_names, cache = shader_names(clean), shader_names(project), {}
    report = collections.defaultdict(lambda: collections.Counter())
    for path in clean.rglob("*.mat"):
        target = project / path.relative_to(clean)
        if not target.is_file():
            continue
        before, after = read(path), read(target)
        shader = family(after, target_names)
        row = report[f"{family(before, source_names)} -> {shader}"]
        bound = textures(after) & sampled(project, shader, cache)
        row["materials"] += 1
        row["source_textures"] += len(textures(before))
        row["sampled_textures"] += len(bound)
        row["samples_nothing"] += bool(textures(before)) and not bound
        row["lit_without_base_map"] += shader == "URP/Lit" and bool(textures(before)) and "_BaseMap" not in bound
    return {key: dict(row) for key, row in sorted(report.items(), key=lambda item: -item[1]["materials"])}


def intensities(scene):
    if not scene.is_file():
        return []
    docs = [doc for doc in read(scene).split("\n--- !u!") if doc.startswith("108 &")]
    return [float(re.search(r"\n  m_Intensity: (\S+)", doc)[1]) for doc in docs]


def lights(source, target, exposure):
    ratios = [now / (was * exposure / math.pi) for was, now in zip(intensities(source), intensities(target)) if was > 0]
    if not ratios:
        return {"lights": 0}
    return {"lights": len(ratios), "median_ratio": round(statistics.median(ratios), 3),
            "over_2x": sum(ratio > 2 for ratio in ratios), "under_half": sum(ratio < 0.5 for ratio in ratios),
            "off_target": sum(abs(ratio - 1) > TOLERANCE for ratio in ratios)}


def baked(scene, clean, guids, exposure):
    data = scene.with_suffix("") / "LightingData.asset"
    text = read(data) if data.is_file() else ""
    probes = re.search(r"m_LightProbes: \{fileID: \d+, guid: (\w+)", text)
    path = guids.get(probes[1]) if probes else None
    values = [float(v) for v in re.findall(r"sh\[ 0\]: (\S+)", read(path))] if path else []
    result = {"lightmaps": len(re.findall(r"m_Lightmap: \{fileID: \d+, guid", text)), "probes": len(values)}
    if values:
        result.update(median_nits=round(statistics.median(values), 1), median_exposed=round(statistics.median(values) * exposure, 3))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--clean", type=Path, default=ROOT / "generated/hdrp-clean/Assets")
    parser.add_argument("--project", type=Path, default=ROOT / "generated/unity_project/Assets")
    parser.add_argument("--reference-ev", type=float, default=11.0)
    args = parser.parse_args()
    for folder in (args.clean, args.project):
        if not folder.is_dir():
            parser.error(f"Missing {folder}")
    exposure = 1 / (1.2 * 2 ** args.reference_ev)
    guids = {GUID.search(read(meta))[1]: meta.with_suffix("") for meta in args.clean.rglob("LightProbes*.asset.meta")}
    scenes = {scene.stem: {"lights": lights(scene, args.project / scene.relative_to(args.clean), exposure),
                           "baked": baked(scene, args.clean, guids, exposure)}
              for scene in sorted((args.clean / "Scenes").rglob("*.unity"))}
    report = {"reference_ev": args.reference_ev, "materials": materials(args.clean, args.project), "scenes": scenes}
    output = ROOT / "generated/conversion-loss.json"
    output.write_text(json.dumps(report, indent=1))
    total = collections.Counter()
    for row in report["materials"].values():
        total.update(row)
    print(dict(total))
    print(output)


if __name__ == "__main__":
    sys.exit(main())
