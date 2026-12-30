#!/usr/bin/env python3
"""Take the icon out of the original game's program, for the Android and Switch editions.

Purpose:  both editions show the game's own icon. It is game content, so it is made at build time and never committed.
          Both builds run this script.
Usage:    .venv/bin/python scripts/extract_game_icon.py [--program FILE] [--output DIR]
Arguments: --program  original program (default: original/I Am Fish/IAmFish.exe, only read)
           --output   folder of the pictures (default: generated/icon)
Env:      none.
Output:   generated/icon/: icon.jpg (256x256, Switch; the format that its menus read), and for Android icon.png
          (512x512) with front.png and back.png, the two layers of an adaptive icon. A phone cuts that icon to its own
          shape and shows only the middle two thirds, so the picture is made smaller in front.png. Exit 1 when the program or an icon of at least 128x128 is missing.
"""
from __future__ import annotations

import argparse
import io
import struct
import sys
from pathlib import Path

import pefile
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "original/I Am Fish/IAmFish.exe"
OUTPUT = ROOT / "generated/icon"
PNG_SIDE, JPG_SIDE, SMALLEST = 512, 256, 128
LAYER_SIDE, LAYER_VISIBLE = 432, 288
BACKGROUND = (255, 255, 255)


class IconError(Exception):
    """The program has no usable icon."""


def pictures(program: Path) -> list[bytes]:
    """The raw pictures of all icons in a Windows program."""
    image = pefile.PE(str(program), fast_load=True)
    image.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    entries = getattr(image, "DIRECTORY_ENTRY_RESOURCE", None)
    kinds = [kind for kind in (entries.entries if entries else []) if kind.id == pefile.RESOURCE_TYPE["RT_ICON"]]
    return [image.get_data(place.data.struct.OffsetToData, place.data.struct.Size)
            for kind in kinds for name in kind.directory.entries for place in name.directory.entries]


def as_icon_file(picture: bytes) -> bytes:
    """One picture with the file header that a program leaves out."""
    if picture.startswith(b"\x89PNG"):
        return picture
    width, _, _, bits = struct.unpack_from("<iiHH", picture, 4)
    side = width % 256
    return struct.pack("<HHHBBBBHHII", 0, 1, 1, side, side, 0, 0, 1, bits, len(picture), 22) + picture


def largest(found: list[bytes]) -> Image.Image:
    images = [Image.open(io.BytesIO(as_icon_file(picture))).convert("RGBA") for picture in found]
    best = max(images, key=lambda image: image.width, default=None)
    if best is None or best.width < SMALLEST:
        raise IconError("no icon of at least 128x128 in the program")
    return best


def on_background(icon: Image.Image) -> Image.Image:
    """JPEG has no transparency."""
    flat = Image.new("RGB", icon.size, BACKGROUND)
    flat.paste(icon, mask=icon.getchannel("A"))
    return flat


def layers(icon: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Front and back of the adaptive icon. The back takes the colour of the picture's corner."""
    front = Image.new("RGBA", (LAYER_SIDE, LAYER_SIDE), (0, 0, 0, 0))
    place = (LAYER_SIDE - LAYER_VISIBLE) // 2
    front.paste(icon.resize((LAYER_VISIBLE, LAYER_VISIBLE), Image.LANCZOS), (place, place))
    return front, Image.new("RGB", (LAYER_SIDE, LAYER_SIDE), on_background(icon).getpixel((0, 0)))


def extract(program: Path, output: Path) -> Image.Image:
    if not program.is_file():
        raise IconError(f"missing program: {program}")
    icon = largest(pictures(program))
    output.mkdir(parents=True, exist_ok=True)
    icon.resize((PNG_SIDE, PNG_SIDE), Image.LANCZOS).save(output / "icon.png")
    on_background(icon.resize((JPG_SIDE, JPG_SIDE), Image.LANCZOS)).save(output / "icon.jpg", quality=92, progressive=False)
    front, back = layers(icon)
    front.save(output / "front.png")
    back.save(output / "back.png")
    return icon


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--program", type=Path, default=PROGRAM)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    options = parser.parse_args(argv)
    try:
        icon = extract(options.program, options.output)
    except (IconError, OSError, pefile.PEFormatError) as error:
        print(f"[extract_game_icon] {error}", file=sys.stderr)
        return 1
    print(f"[extract_game_icon] {icon.width}x{icon.height} -> {options.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
