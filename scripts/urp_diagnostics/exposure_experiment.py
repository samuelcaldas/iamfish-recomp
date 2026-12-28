#!/usr/bin/env python3
"""Prove the exposure root cause on an existing player, without a Unity rebuild.

Creates a copy of a Linux player (symlinks plus rewritten assets) in which baked light
probes and lightmaps are multiplied by the HDRP exposure E = 1/(1.2 * 2^EV), and lights
use source_intensity * E / pi, including SetLightIntensityDistance values. Everything
else stays identical, so a capture difference has this single cause.
Diagnostic only: BC6H lightmaps are zeroed instead of scaled. Not visual acceptance.

Args:    --player DIR (complete player) --output DIR (new) --reference-ev FLOAT (EV100 - compensation)
Env:     IAMFISH_ORIGINAL_DATA (default: original/I Am Fish/IAmFish_Data)
Output:  the patched player in --output and a summary in <output>/experiment.json
Needs:   pip install UnityPy numpy (in .venv)
Example: .venv/bin/python scripts/urp_diagnostics/exposure_experiment.py --player generated/builds/linux --output tmp/exposure-player
"""
import argparse
import collections
import json
import math
import os
import re
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "generated/hdrp-clean"
ORIGINAL = Path(os.environ.get("IAMFISH_ORIGINAL_DATA") or ROOT / "original/I Am Fish/IAmFish_Data")
RGBA_HALF = 17
SCRIPT_MAX_BYTES = 100
SCRIPT_FIELDS_OFFSET = 28
PHYSICAL_RANGE = (1e4, 1e9)


def clone(player, output):
    data = output / "IAmFish_Data"
    data.mkdir(parents=True)
    for item in player.iterdir():
        if item.is_file():
            shutil.copy2(item, output)
    for item in (player / "IAmFish_Data").iterdir():
        (data / item.name).symlink_to(item.resolve())
    return data


def replace(path, content):
    path.unlink(missing_ok=True)
    path.write_bytes(content)


def serialized(environment):
    return next(iter(environment.files.values())).save()


def scale_probes(item, exposure):
    tree = item.read_typetree()
    for coefficients in tree["m_BakedCoefficients"]:
        for key in coefficients:
            coefficients[key] *= exposure
    item.save_typetree(tree)


def scale_lightmap(item, data, exposure, name, stream):
    import numpy
    tree = item.read_typetree()
    source = tree["m_StreamData"]
    content = bytes(source["size"])
    if tree["m_TextureFormat"] == RGBA_HALF:
        pixels = numpy.fromfile(data / Path(source["path"]).name, "<f2", source["size"] // 2, offset=source["offset"])
        pixels = pixels.reshape(-1, 4).astype("f4")
        pixels[:, :3] *= exposure
        content = pixels.astype("<f2").tobytes()
    source.update(offset=len(stream), path=name)
    stream.extend(content)
    item.save_typetree(tree)
    return "lightmaps_scaled" if tree["m_TextureFormat"] == RGBA_HALF else "lightmaps_zeroed"


def patch_shared(path, data, exposure, stats):
    import UnityPy
    environment, stream = UnityPy.load(str(path.resolve())), bytearray()
    before, name = sum(stats.values()), f"experiment_{path.stem}.resS"
    for item in environment.objects:
        if item.type.name == "LightProbes":
            scale_probes(item, exposure)
            stats["probe_sets"] += 1
        if item.type.name == "Texture2D" and "_comp_light" in item.peek_name():
            stats[scale_lightmap(item, data, exposure, name, stream)] += 1
    if sum(stats.values()) == before:
        return
    replace(path, serialized(environment))
    if stream:
        (data / name).write_bytes(stream)


def source_lights(scene):
    """Return {(name, range): candela or lux} and {name: light units -> candela ratio}."""
    documents = {}
    for chunk in scene.read_text(errors="replace").split("\n--- !u!")[1:]:
        header, body = chunk.split("\n", 1)
        documents[header.split("&")[1].split()[0]] = (header, body)
    intensity, ratio = {}, {}
    for header, body in documents.values():
        name = re.search(r"\n  m_Name: (.*)", body)
        if not header.startswith("1 ") or not name:
            continue
        owned = [documents[key] for key in re.findall(r"component: \{fileID: (-?\d+)", body) if key in documents]
        light = next((text for kind, text in owned if kind.startswith("108 ")), None)
        if light is None:
            continue
        label = name[1].strip("\"'")
        value = float(re.search(r"m_Intensity: (\S+)", light)[1])
        intensity[label, round(float(re.search(r"m_Range: (\S+)", light)[1]), 1)] = value
        authored = next((text for _, text in owned if "m_LightUnit" in text), None)
        units = float(re.search(r"\n  m_Intensity: (\S+)", authored)[1]) if authored else 0
        if units:
            ratio[label] = value / units
    return intensity, ratio


def patch_script(item, names, ratio, factor):
    raw = bytearray(item.get_raw_data())
    if len(raw) >= SCRIPT_MAX_BYTES:
        return False
    scale = ratio.get(names.get(struct.unpack_from("<q", raw, 4)[0]))
    if scale is None:
        return False
    changed = False
    for offset in range(SCRIPT_FIELDS_OFFSET, len(raw) - 3, 4):
        value = struct.unpack_from("<f", raw, offset)[0]
        if PHYSICAL_RANGE[0] <= value < PHYSICAL_RANGE[1]:
            struct.pack_into("<f", raw, offset, value * scale * factor)
            changed = True
    if changed:
        item.set_raw_data(bytes(raw))
    return changed


def patch_level(path, scene, factor, stats):
    import UnityPy
    intensity, ratio = source_lights(scene)
    environment = UnityPy.load(str(path.resolve()))
    names = {item.path_id: item.read_typetree()["m_Name"] for item in environment.objects if item.type.name == "GameObject"}
    for item in environment.objects:
        if item.type.name == "MonoBehaviour":
            stats["script_lights"] += patch_script(item, names, ratio, factor)
        if item.type.name != "Light":
            continue
        tree = item.read_typetree()
        key = (names.get(tree["m_GameObject"]["m_PathID"]), round(tree["m_Range"], 1))
        stats["lights" if key in intensity else "lights_unmatched"] += 1
        tree["m_Intensity"] = intensity.get(key, tree["m_Intensity"] / factor) * factor
        item.save_typetree(tree)
    replace(path, serialized(environment))


def scene_paths():
    import UnityPy
    settings = next(item for item in UnityPy.load(str(ORIGINAL / "globalgamemanagers")).objects
                    if item.type.name == "BuildSettings")
    return settings.read_typetree()["scenes"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--player", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference-ev", type=float, default=11.0)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"Output already exists: {args.output}")
    if not (args.player / "IAmFish_Data/globalgamemanagers").is_file() or not CLEAN.is_dir():
        parser.error("A complete player and generated/hdrp-clean are required")
    exposure, stats = 1 / (1.2 * 2 ** args.reference_ev), collections.Counter()
    data = clone(args.player, args.output)
    for path in sorted(data.glob("sharedassets*.assets")):
        patch_shared(path, data, exposure, stats)
    for index, scene in enumerate(scene_paths()):
        patch_level(data / f"level{index}", CLEAN / scene, exposure / math.pi, stats)
    summary = args.output / "experiment.json"
    summary.write_text(json.dumps({"reference_ev": args.reference_ev, "exposure": exposure, **stats}, indent=1))
    print(dict(stats))
    print(summary)


if __name__ == "__main__":
    sys.exit(main())
