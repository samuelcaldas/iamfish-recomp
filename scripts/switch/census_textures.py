#!/usr/bin/env python3
"""Measure the texture and mesh memory each serialized file of a built game asks for.

Purpose:
    Shows what fills the console's memory, by texture format and by asset, from the packaged data itself.
    Sizes are those stored in the file. A format the GPU cannot sample costs more, since the driver expands it.
    `readable` is the part that scripts may read: Unity keeps a second copy of it in the processor's memory.

Usage:
    .venv/bin/python -I scripts/switch/census_textures.py --archive main.obb [--archive base.apk] [--only sharedassets5.assets]

Arguments:
    --archive FILE   OBB or APK (zip) with assets/bin/Data; repeat for more than one
    --only NAMES     comma-separated serialized file names (default: all)
    --top N          largest assets listed per file (default 15)

Environment: none.

Output:
    outputs/census_textures/<timestamp>.json and a table on stdout. Exit 0, or 2 on bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import UnityPy

ROOT = Path(__file__).resolve().parents[2]
DATA = "assets/bin/Data/"
MIB = 1024 * 1024


def serialized_files(archives: list[zipfile.ZipFile], only: set[str]) -> dict[str, bytes]:
    """Whole serialized files by name, with the pieces Unity makes on Android (NAME.splitN) joined."""
    pieces: dict[str, list[tuple[int, zipfile.ZipFile, str]]] = defaultdict(list)
    for archive in archives:
        for name in archive.namelist():
            base = name.removeprefix(DATA)
            stem, _, index = base.partition(".split")
            is_data = stem.endswith(".assets") or stem.startswith("level")
            if name.startswith(DATA) and is_data and (not only or stem in only):
                pieces[stem].append((int(index or 0), archive, name))
    return {stem: b"".join(archive.read(name) for _, archive, name in sorted(found, key=lambda item: item[0]))
            for stem, found in pieces.items()}


def texture_row(data) -> dict:
    stream = getattr(data, "m_StreamData", None)
    size = max(len(data.image_data or b""), getattr(stream, "size", 0) or 0, data.m_CompleteImageSize)
    return {"name": data.m_Name, "bytes": size, "format": int(data.m_TextureFormat),
            "size": f"{data.m_Width}x{data.m_Height}", "readable": bool(data.m_IsReadable)}


def mesh_row(data) -> dict:
    stream = getattr(data, "m_StreamData", None)
    size = len(data.m_IndexBuffer or b"") + max(len(data.m_VertexData.m_DataSize or b""), getattr(stream, "size", 0) or 0)
    return {"name": data.m_Name, "bytes": size, "format": "mesh", "size": "",
            "readable": bool(data.m_IsReadable)}


READERS = {"Texture2D": texture_row, "Cubemap": texture_row, "Mesh": mesh_row}


def census(content: bytes, top: int) -> dict:
    rows, failed = [], 0
    for item in UnityPy.load(content).objects:
        reader = READERS.get(item.type.name)
        if reader is None:
            continue
        try:
            rows.append(reader(item.read()))
        except (AttributeError, ValueError, TypeError, EOFError):
            failed += 1
    by_format: dict[str, int] = defaultdict(int)
    for row in rows:
        by_format[str(row["format"])] += row["bytes"]
    rows.sort(key=lambda row: -row["bytes"])
    return {"total_mib": round(sum(row["bytes"] for row in rows) / MIB, 1), "unread": failed, "count": len(rows),
            "readable_mib": round(sum(row["bytes"] for row in rows if row["readable"]) / MIB, 1),
            "by_format_mib": {key: round(value / MIB, 1) for key, value in sorted(by_format.items(), key=lambda i: -i[1])},
            "largest": rows[:top]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Texture and mesh memory of a built game.")
    parser.add_argument("--archive", type=Path, action="append", required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()
    if not all(path.is_file() for path in args.archive):
        print("[census_textures] an archive is missing", file=sys.stderr)
        return 2
    archives = [zipfile.ZipFile(path) for path in args.archive]
    files = serialized_files(archives, set(filter(None, args.only.split(","))))
    report = {name: census(content, args.top) for name, content in sorted(files.items())}
    out = ROOT / "outputs/census_textures" / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, entry in sorted(report.items(), key=lambda item: -item[1]["total_mib"])[:12]:
        print(f"{name}: {entry['total_mib']} MiB in {entry['count']} assets, readable {entry['readable_mib']} MiB, unread {entry['unread']}, {entry['by_format_mib']}")
    print(f"[census_textures] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
