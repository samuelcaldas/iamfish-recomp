#!/usr/bin/env python3
"""Recover the original D3D11 shader programs that AssetRipper exported as dummies.

Reads the serialized Shader objects from the original game, writes each pixel/vertex
DXBC program with its keyword indices and the property -> register/offset table that
Unity stores after the program. With vkd3d-compiler and spirv-cross on PATH it also
writes readable GLSL. The output derives from game binaries: never commit it.

Args:    --shader NAME (repeatable, e.g. "Shader Graphs/pbr_standard"; default: coverage only)
         --passes NAME,NAME (default: GBuffer,Forward,ForwardOnly)
Env:     IAMFISH_ORIGINAL_DATA (default: original/I Am Fish/IAmFish_Data)
Output:  generated/original_shaders/{coverage.json,<shader>/<pass>_<stage>_<n>.{dxbc,json,glsl}}
Needs:   pip install UnityPy (in .venv)
Example: .venv/bin/python scripts/urp_diagnostics/extract_original_shaders.py --shader "Shader Graphs/pbr_standard"
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("IAMFISH_ORIGINAL_DATA") or ROOT / "original/I Am Fish/IAmFish_Data")
OUTPUT = ROOT / "generated/original_shaders"
IDENTIFIER = re.compile(rb"[A-Za-z_][A-Za-z0-9_]{2,}")
D3D11 = 4
COLOR, HIDDEN, HDR = 0, 1, 16  # serialized property type and flags; the dummies lose both


def first(value):
    return value[0] if isinstance(value[0], int) else value[0][0]


def decompress(tree):
    from UnityPy.helpers import CompressionHelper
    start, size = first(tree["offsets"]), first(tree["compressedLengths"])
    blob = bytes(tree["compressedBlob"])[start:start + size]
    return CompressionHelper.decompress_lz4(blob, first(tree["decompressedLengths"]))


def split_program(raw, index):
    """Return (dxbc, parameter table bytes) of one blob entry."""
    offset, length, _ = struct.unpack_from("<iii", raw, 4 + 12 * index)
    entry = raw[offset:offset + length]
    start = entry.find(b"DXBC")
    if start < 0:
        return None, b""
    size = struct.unpack_from("<I", entry, start + 24)[0]
    return entry[start:start + size], entry[start + size:]


def parameters(table):
    """Names in serialized order; the last int of a constant record is its byte offset."""
    rows = []
    for match in IDENTIFIER.finditer(table):
        end = match.end() + (-len(match[0])) % 4
        if end + 24 > len(table) or struct.unpack_from("<i", table, max(0, match.start() - 4))[0] != len(match[0]):
            continue
        rows.append({"name": match[0].decode(), "fields": struct.unpack_from("<6i", table, end)})
    return rows


def to_glsl(path):
    if not (shutil.which("vkd3d-compiler") and shutil.which("spirv-cross")):
        return
    spirv = path.with_suffix(".spv")
    subprocess.run(["vkd3d-compiler", "-x", "dxbc-tpf", "-b", "spirv-binary", "-o", spirv, path], check=True)
    glsl = subprocess.run(["spirv-cross", spirv, "--version", "450"], check=True, capture_output=True, text=True)
    path.with_suffix(".glsl").write_text(glsl.stdout)
    spirv.unlink()


def dump(tree, passes):
    form, raw = tree["m_ParsedForm"], decompress(tree)
    folder = OUTPUT / re.sub(r"[/:]", "_", form["m_Name"])
    folder.mkdir(parents=True, exist_ok=True)
    for shader_pass in form["m_SubShaders"][0]["m_Passes"]:
        name = shader_pass["m_State"]["m_Name"]
        if name not in passes:
            continue
        for stage, key in (("ps", "progFragment"), ("vs", "progVertex")):
            for number, program in enumerate(shader_pass[key]["m_SubPrograms"]):
                dxbc, table = split_program(raw, program["m_BlobIndex"])
                if not dxbc:
                    continue
                path = folder / f"{name}_{stage}_{number:03}.dxbc"
                path.write_bytes(dxbc)
                path.with_suffix(".json").write_text(json.dumps({
                    "global_keywords": program["m_GlobalKeywordIndices"],
                    "local_keywords": program["m_LocalKeywordIndices"],
                    "parameters": parameters(table)}, indent=1))
                to_glsl(path)
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shader", action="append", default=[])
    parser.add_argument("--passes", default="GBuffer,Forward,ForwardOnly")
    args = parser.parse_args()
    if not DATA.is_dir():
        parser.error(f"Original data not found: {DATA}")
    import UnityPy
    OUTPUT.mkdir(parents=True, exist_ok=True)
    coverage, found = {}, set()
    for path in sorted(DATA.glob("*.assets")):
        for item in UnityPy.load(str(path)).objects:
            if item.type.name != "Shader" or item.assets_file.name != path.name:
                continue
            tree = item.read_typetree()
            form = tree["m_ParsedForm"]
            coverage[form["m_Name"]] = {
                "file": path.name, "d3d11": tree["platforms"] == [D3D11],
                "colors": {p["m_Name"]: "HDR" if p["m_Flags"] & HDR else "Color" for p in form["m_PropInfo"]["m_Props"]
                           if p["m_Type"] == COLOR and not p["m_Flags"] & HIDDEN},
                "passes": [p["m_State"]["m_Name"] for s in form["m_SubShaders"][:1] for p in s["m_Passes"]]}
            if form["m_Name"] in args.shader and form["m_Name"] not in found:
                found.add(form["m_Name"])
                print(dump(tree, set(args.passes.split(","))))
    (OUTPUT / "coverage.json").write_text(json.dumps(coverage, indent=1, sort_keys=True))
    print(f"{len(coverage)} shaders; report: {OUTPUT / 'coverage.json'}")
    missing = set(args.shader) - found
    if missing:
        print(f"Not found: {sorted(missing)}", file=sys.stderr)
    return bool(missing)


if __name__ == "__main__":
    sys.exit(main())
