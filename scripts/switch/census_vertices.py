#!/usr/bin/env python3
"""Find vertex work that the meshes of a built game could save.

Purpose:  the graphics chip is the limit on Switch (docs/specs/switch-performance/spec.md). For each mesh this counts
          equal vertices, vertices that no triangle uses, bytes of a vertex by channel, and how often the chip works a
          vertex out again because the triangles are in a bad order (cache of 32 vertices, first in first out).
Usage:    .venv/bin/python -I scripts/switch/census_vertices.py --archive main.obb --archive base.apk --only sharedassets5.assets
Arguments: --archive FILE  OBB or APK (zip); repeat for more
           --only NAMES    comma-separated serialized files (level5 and sharedassets5.assets are Gold_1 in the test package)
           --top N         meshes listed (default 25, by triangles)
Env:      none.
Output:   outputs/census_vertices/<timestamp>.json and a table on stdout. Exit 0, or 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

import numpy
import UnityPy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from census_textures import DATA, ROOT, serialized_files  # noqa: E402

CACHE = 32
FORMAT_BYTES = {0: 4, 1: 2, 2: 1, 3: 1, 4: 2, 5: 2, 6: 1, 7: 1, 8: 2, 9: 2, 10: 4, 11: 4}
CHANNELS = ("position", "normal", "tangent", "colour", "uv0", "uv1", "uv2", "uv3", "uv4", "uv5", "uv6", "uv7", "weights", "bones")


def outside(archives: list[zipfile.ZipFile], stream) -> bytes:
    """Mesh data kept in a file beside the serialized one, whole or in Unity's pieces."""
    name = stream.path.rsplit("/", 1)[-1]
    found = [(int(entry.partition(".split")[2] or 0), archive, entry) for archive in archives
             for entry in archive.namelist() if entry.partition(".split")[0] == DATA + name]
    content = b"".join(archive.read(entry) for _, archive, entry in sorted(found, key=lambda item: item[0]))
    return content[stream.offset:stream.offset + stream.size]


def vertex_rows(count: int, channels: list, content: bytes) -> tuple[numpy.ndarray, dict[str, int]]:
    """One row of bytes for each vertex, and the bytes of each channel."""
    sizes, strides = {}, {}
    for place, channel in enumerate(channels):
        width = channel.dimension & 0xF
        if width:
            sizes[CHANNELS[place]] = width * FORMAT_BYTES[channel.format]
            strides[channel.stream] = max(strides.get(channel.stream, 0), channel.offset + sizes[CHANNELS[place]])
    parts, start = [], 0
    for stream in sorted(strides):
        stride = (strides[stream] + 3) & ~3
        parts.append(numpy.frombuffer(content, numpy.uint8, stride * count, start).reshape(count, stride))
        start = (start + stride * count + 15) & ~15
    return numpy.hstack(parts), sizes


def transforms(indices: numpy.ndarray) -> int:
    """How many vertices the chip works out, with a first in, first out cache."""
    entered: dict[int, int] = {}
    clock = 0
    for index in indices.tolist():
        if clock - entered.get(index, -CACHE) >= CACHE:
            entered[index] = clock
            clock += 1
    return clock


def census(mesh, archives: list[zipfile.ZipFile]) -> dict | None:
    data = mesh.m_VertexData
    count = data.m_VertexCount
    raw = bytes(mesh.m_IndexBuffer or b"")
    if not count or not raw:
        return None
    content = bytes(data.m_DataSize or b"")
    stream = getattr(mesh, "m_StreamData", None)
    if not content and stream is not None and stream.size:
        content = outside(archives, stream)
    indices = numpy.frombuffer(raw, numpy.uint32 if mesh.m_IndexFormat else numpy.uint16)
    if mesh.m_IndexFormat == 0:
        indices = numpy.concatenate([numpy.frombuffer(raw, numpy.uint16, part.indexCount, part.firstByte) + part.baseVertex
                                     for part in mesh.m_SubMeshes]).astype(numpy.uint32)
    rows, sizes = vertex_rows(count, data.m_Channels, content)
    packed = rows.view(numpy.dtype((numpy.void, rows.shape[1]))).ravel()
    unique, renamed = numpy.unique(packed, return_inverse=True)
    return {"name": mesh.m_Name, "triangles": len(indices) // 3, "vertices": count, "unique": len(unique),
            "used": len(numpy.unique(indices)), "stride": rows.shape[1], "channels": sizes,
            "transforms": transforms(indices), "transforms_joined": transforms(renamed.ravel()[indices])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--archive", type=Path, action="append", required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("--top", type=int, default=25)
    options = parser.parse_args()
    if not all(path.is_file() for path in options.archive):
        print("[census_vertices] an archive is missing", file=sys.stderr)
        return 2
    archives = [zipfile.ZipFile(path) for path in options.archive]
    rows, unread = [], []
    for name, content in serialized_files(archives, set(filter(None, options.only.split(",")))).items():
        for item in UnityPy.load(content).objects:
            if item.type.name != "Mesh":
                continue
            mesh = item.read()
            try:
                row = census(mesh, archives)
            except (ValueError, KeyError, AttributeError, IndexError) as error:
                unread.append(f"{name}:{mesh.m_Name}: {error!r}")
                continue
            if row:
                rows.append({"file": name, **row})
    rows.sort(key=lambda row: -row["triangles"])
    keys = ("triangles", "vertices", "unique", "used", "transforms", "transforms_joined")
    total = {key: sum(row[key] for row in rows) for key in keys}
    out = ROOT / "outputs/census_vertices" / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"total": total, "meshes": rows, "unread": unread}, indent=1), encoding="utf-8")
    for row in rows[:options.top]:
        print(" ".join(f"{key} {row[key]}" for key in keys), f"stride {row['stride']}", row["name"][:50])
    print(f"{len(rows)} meshes, unread {len(unread)} {unread[:3]}\ntotal {total}\n[census_vertices] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
