#!/usr/bin/env python3
"""List water and glass renderers that no camera draws, per scene.

HDRP drew some layers from custom passes that URP does not have. A renderer on a layer
that its scene's main camera leaves out is therefore invisible. Also counts renderers
that are disabled or inactive in the scene file, since scripts may enable those.

Args:    --project PATH (default: generated/unity_project), --scene NAME (repeatable, file name without .unity)
         --output PATH (default: generated/hidden-transparents.json)
Env:     none
Output:  the JSON report; a table on stdout
Example: python3 scripts/urp_diagnostics/census_hidden_transparents.py --scene Gold_1_Master
"""
import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = re.compile(r"^--- !u!(\d+) &(-?\d+)[^\n]*\n", re.M)
TRANSPARENT_QUEUE = 2501


def first(pattern, text, default=None):
    found = re.search(pattern, text, re.M)
    return found[1] if found else default


def transparent_materials(assets):
    """guid -> (name, shader guid) for every material drawn in the transparent queue."""
    found = {}
    for path in (assets / "Material").glob("*.mat"):
        text = path.read_text(errors="replace")
        if int(first(r"m_CustomRenderQueue: (-?\d+)", text, "-1")) >= TRANSPARENT_QUEUE:
            guid = first(r"^guid: (\w+)", Path(f"{path}.meta").read_text())
            found[guid] = path.stem
    return found


def documents(text):
    marks = list(DOCUMENT.finditer(text))
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        yield mark[1], mark[2], text[mark.end():end]


def active_in_scene(owner, objects, transforms):
    """False when the object or any parent is inactive."""
    while owner in objects:
        if objects[owner]["active"] != "1":
            return False
        owner = transforms.get(transforms.get(("of", owner)), {}).get("parent_object")
    return True


def read_scene(text, materials):
    objects, renderers, cameras, raw = {}, [], [], {}
    for kind, name, body in documents(text):
        owner = first(r"m_GameObject: \{fileID: (-?\d+)", body)
        if kind == "1":
            objects[name] = {"name": first(r"m_Name: (.*)", body, ""), "layer": int(first(r"m_Layer: (\d+)", body, "0")),
                             "active": first(r"m_IsActive: (\d)", body, "1"), "tag": first(r"m_TagString: (.*)", body, "")}
        elif kind in ("4", "224"):
            raw[name] = (owner, first(r"m_Father: \{fileID: (-?\d+)", body))
        elif kind == "20":
            cameras.append((owner, int(first(r"m_CullingMask:\s+serializedVersion: 2\s+m_Bits: (\d+)", body, "4294967295")),
                            first(r"m_Enabled: (\d)", body, "1")))
        elif kind in ("23", "137", "199"):
            used = [materials[g] for g in re.findall(r"guid: (\w+)", body.split("m_Materials:")[-1].split("m_StaticBatch")[0]) if g in materials]
            if used:
                renderers.append((owner, first(r"m_Enabled: (\d)", body, "1"), used))
    transforms = {("of", owner): name for name, (owner, _) in raw.items()}
    for name, (_, father) in raw.items():
        transforms[name] = {"parent_object": raw.get(father, (None,))[0]}
    return objects, transforms, cameras, renderers


def survey(text, materials, layers):
    objects, transforms, cameras, renderers = read_scene(text, materials)
    main = [mask for owner, mask, _ in cameras if objects.get(owner, {}).get("tag") == "MainCamera"]
    mask = main[0] if main else (cameras[0][1] if cameras else 0xFFFFFFFF)
    rows = collections.Counter()
    for owner, enabled, used in renderers:
        layer = objects.get(owner, {}).get("layer", 0)
        state = "culled" if not mask >> layer & 1 else "disabled" if enabled != "1" else \
            "inactive" if not active_in_scene(owner, objects, transforms) else "drawn"
        for material in used:
            rows[(state, layers[layer] or str(layer), material)] += 1
    hidden = [layers[i] or str(i) for i in range(32) if not mask >> i & 1]
    return {"camera_mask": mask, "layers_left_out": hidden,
            "renderers": [{"state": s, "layer": l, "material": m, "count": n} for (s, l, m), n in rows.most_common()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--project", type=Path, default=ROOT / "generated/unity_project")
    parser.add_argument("--scene", action="append")
    parser.add_argument("--output", type=Path, default=ROOT / "generated/hidden-transparents.json")
    args = parser.parse_args()
    assets = args.project / "Assets"
    materials = transparent_materials(assets)
    layers = [line.strip()[1:].strip() for line in (args.project / "ProjectSettings/TagManager.asset").read_text()
              .split("layers:")[1].split("m_SortingLayers")[0].strip().splitlines()]
    report = {}
    for path in sorted((assets / "Scenes").rglob("*.unity")):
        if args.scene and path.stem not in args.scene:
            continue
        found = report[path.stem] = survey(path.read_text(errors="replace"), materials, layers)
        totals = collections.Counter()
        for row in found["renderers"]:
            totals[row["state"]] += row["count"]
        print(path.stem, dict(totals), "left out:", found["layers_left_out"])
    args.output.write_text(json.dumps(report, indent=1) + "\n")
    print(args.output)


if __name__ == "__main__":
    main()
