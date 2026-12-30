#!/usr/bin/env python3
"""Estimate how far the meshes of the distant scenery can be simplified before the difference is a pixel wide.

Purpose:  joins the vertices of a small cell that face the same way and drops the triangles that collapse. Prints what is
          left for several cell sizes, beside the distance at which a cell is one pixel on the Switch screen.
Usage:    .venv/bin/python -I scripts/switch/try_far_meshes.py --archive main.obb --archive base.apk --only level5,sharedassets5.assets --name vista
Arguments: --name TEXT  part of the mesh name; --degrees N  vertical field of view of the camera (default 60); --cells LIST  metres;
           others as in census_vertices.py
Env:      none.
Output:   a table on stdout and outputs/try_far_meshes/<timestamp>.md, with the places of the objects that use the meshes.
"""
from __future__ import annotations

import argparse
import math
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy
import UnityPy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from census_textures import ROOT, serialized_files  # noqa: E402
from census_vertices import FORMAT_BYTES, outside  # noqa: E402

CELLS = "0.1,0.25,0.5,1,2"
LINES = 720
FACING_STEPS = 2
FLOATS = {0: "<f4", 1: "<f2", 5: "<i2"}
WHOLE = 32767


def three_numbers(rows: numpy.ndarray, channel) -> numpy.ndarray:
    kind = numpy.dtype(FLOATS[channel.format])
    part = rows[:, channel.offset:channel.offset + 3 * kind.itemsize]
    numbers = part.copy().view(kind).astype(numpy.float32)
    return numbers / WHOLE if kind.kind == "i" else numbers


def geometry(mesh, archives) -> tuple[numpy.ndarray, numpy.ndarray, numpy.ndarray]:
    """Places, normals and triangles. Both channels must be floats, half floats or 16-bit numbers in the first stream."""
    data = mesh.m_VertexData
    content = bytes(data.m_DataSize or b"") or outside(archives, mesh.m_StreamData)
    first = [channel for channel in data.m_Channels if channel.dimension & 0xF and channel.stream == 0]
    if any(data.m_Channels[place].format not in FLOATS or data.m_Channels[place].stream for place in (0, 1)):
        raise ValueError("place or normal is packed")
    stride = (max(channel.offset + (channel.dimension & 0xF) * FORMAT_BYTES[channel.format] for channel in first) + 3) & ~3
    rows = numpy.frombuffer(content, numpy.uint8, stride * data.m_VertexCount).reshape(-1, stride)
    place, facing = (three_numbers(rows, channel) for channel in data.m_Channels[:2])
    raw = bytes(mesh.m_IndexBuffer)
    kind = numpy.uint32 if mesh.m_IndexFormat else numpy.uint16
    parts = [numpy.frombuffer(raw, kind, part.indexCount, part.firstByte).astype(numpy.int64) + part.baseVertex
             for part in mesh.m_SubMeshes]
    return place, facing, numpy.concatenate(parts).reshape(-1, 3)


def joined(place, facing, triangles, cell: float) -> tuple[int, int]:
    """Vertices and triangles left when a cell keeps one vertex for each direction."""
    keys = numpy.hstack([numpy.floor(place / cell), numpy.round(facing * FACING_STEPS)]).astype(numpy.int32)
    _, names = numpy.unique(keys, axis=0, return_inverse=True)
    left = names.ravel()[triangles]
    # Triangles collapse by place alone: the same place with another direction has no area either.
    _, spots = numpy.unique(keys[:, :3], axis=0, return_inverse=True)
    corners = spots.ravel()[triangles]
    alive = (corners[:, 0] != corners[:, 1]) & (corners[:, 1] != corners[:, 2]) & (corners[:, 0] != corners[:, 2])
    left = left[alive]
    order = numpy.sort(left, axis=1)
    kept = numpy.unique(order, axis=0)
    return len(numpy.unique(kept)), len(kept)


def world_place(transform) -> list[float]:
    """Sum of the places up the tree; enough when the parents are not turned or scaled."""
    total = numpy.zeros(3)
    while transform is not None:
        spot = transform.m_LocalPosition
        total += (spot.x, spot.y, spot.z)
        transform = transform.m_Father.read() if transform.m_Father else None
    return [round(float(value), 1) for value in total]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", type=Path, action="append", required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("--name", required=True)
    parser.add_argument("--degrees", type=float, default=60.0)
    parser.add_argument("--cells", default=CELLS)
    options = parser.parse_args()
    archives = [zipfile.ZipFile(path) for path in options.archive]
    files = serialized_files(archives, set(filter(None, options.only.split(","))))
    pixel = 2 * math.tan(math.radians(options.degrees / 2)) / LINES
    lines = ["| Mesh | Cell m | One pixel at m | Vertices | Triangles | Left |", "|---|---|---|---|---|---|"]
    environment = UnityPy.load(*files.values())
    for item in environment.objects:
        if item.type.name != "Mesh" or options.name not in item.peek_name():
            continue
        mesh = item.read()
        place, facing, triangles = geometry(mesh, archives)
        low, high = place.min(axis=0).round(1).tolist(), place.max(axis=0).round(1).tolist()
        lines.append(f"| {mesh.m_Name} {low} to {high} | | | {len(place)} | {len(triangles)} | |")
        for cell in map(float, options.cells.split(",")):
            vertices, count = joined(place, facing, triangles, cell)
            lines.append(f"| {mesh.m_Name} | {cell} | {cell / pixel:.0f} | {vertices} | {count} | {vertices / len(place):.0%} |")
    for item in environment.objects:
        if item.type.name == "GameObject" and options.name in item.peek_name():
            thing = item.read()
            lines.append(f"\n{thing.m_Name}: about {world_place(thing.m_Transform.read())}")
    out = ROOT / "outputs/try_far_meshes" / f"{datetime.now():%Y-%m-%d_%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines), out, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
