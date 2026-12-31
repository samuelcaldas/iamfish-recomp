"""Show what a finished Android or Switch package holds for one texture, beside the picture it was imported from.

Purpose: prove whether the import changed a texture, without starting the game. Reads only.
Usage: .venv/bin/python -I scripts/read_built_texture.py --archive OBB --archive APK --name tint_mask_default
Output: outputs/read_built_texture/<timestamp>/NAME.png; prints size, format and the four quadrant centres (RGBA).
Exit code 1 when no archive holds the texture. Needs UnityPy.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import UnityPy

ROOT = Path(__file__).resolve().parents[1]
DATA = "assets/bin/Data/"


def whole_files(archives: list[zipfile.ZipFile]) -> dict[str, list[tuple[int, zipfile.ZipFile, str]]]:
    """Files by name, with the pieces that Unity makes on Android (NAME.splitN) together."""
    pieces = defaultdict(list)
    for archive in archives:
        for entry in archive.namelist():
            if entry.startswith(DATA) and not entry.endswith((".resource", ".resS", ".so", ".dat", ".dll")):
                stem, _, index = entry.partition(".split")
                pieces[stem].append((int(index or 0), archive, entry))
    return pieces


def find(archives: list[zipfile.ZipFile], name: str):
    for pieces in whole_files(archives).values():
        content = b"".join(archive.read(entry) for _, archive, entry in sorted(pieces, key=lambda piece: piece[0]))
        if name.encode() not in content:
            continue
        for item in UnityPy.load(content).objects:
            if item.type.name == "Texture2D" and item.peek_name() == name:
                return item.read()
    return None


def load_pixels(archives: list[zipfile.ZipFile], texture) -> None:
    stream = texture.m_StreamData
    if not stream.path:
        return
    entry = DATA + stream.path.rsplit("/", 1)[-1]
    archive = next(item for item in archives if entry in item.namelist())
    texture.image_data = archive.read(entry)[stream.offset:stream.offset + stream.size]
    stream.path = ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Read one texture of a finished package.")
    parser.add_argument("--archive", type=Path, action="append", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    archives = [zipfile.ZipFile(path) for path in args.archive]
    texture = find(archives, args.name)
    if texture is None:
        print(f"[read_built_texture] not found: {args.name}", file=sys.stderr)
        return 1
    load_pixels(archives, texture)
    picture = texture.image.convert("RGBA")
    width, height = picture.size
    centres = [picture.getpixel((x * width // 4, y * height // 4)) for y in (1, 3) for x in (1, 3)]
    out = ROOT / "outputs/read_built_texture" / f"{datetime.now():%Y-%m-%d_%H%M%S}" / f"{args.name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    picture.save(out)
    print(f"{args.name}: {width}x{height}, format {int(texture.m_TextureFormat)}, quadrants {centres}")
    print(f"[read_built_texture] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
