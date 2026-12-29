#!/usr/bin/env python3
"""Decode every converted sound with the reference Vorbis library and compare its length with the description.

Usage:
    python3 scripts/wwise/check_audio.py [--sounds DIR]

Arguments:
    --sounds   output folder of convert_banks.py (default generated/wwise)

Environment: none. Needs libvorbisfile.so.3 (package libvorbisfile3).

Output:
    <sounds>/check.json. Exit 0 when all match, 1 when one does not, 2 without the library or the input.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LIBRARY = "libvorbisfile.so.3"
FILE_STRUCT_BYTES = 4096  # OggVorbis_File is under 1 KB
READ_BYTES = 1 << 16


def decoded(path: Path) -> tuple[int, int, bool]:
    """(samples the file states, samples it gives, anything but silence)."""
    library = ctypes.CDLL(LIBRARY)
    library.ov_pcm_total.restype = ctypes.c_int64
    library.ov_read.restype = ctypes.c_long
    handle, block, stream = ctypes.create_string_buffer(FILE_STRUCT_BYTES), ctypes.create_string_buffer(READ_BYTES), ctypes.c_int()
    if library.ov_fopen(str(path).encode(), handle):
        return 0, 0, False
    stated, channels = library.ov_pcm_total(handle, -1), path_channels(path)
    total, heard = 0, False
    while (size := library.ov_read(handle, block, READ_BYTES, 0, 2, 1, ctypes.byref(stream))) > 0:
        total += size
        heard = heard or any(block.raw[:size:2])
    library.ov_clear(handle)
    return stated, total // (2 * channels) if size == 0 else -1, heard


def path_channels(path: Path) -> int:
    """Channel count from the identification header, the first packet of the file."""
    with path.open("rb") as file:
        data = file.read(64)
    return data[data.index(b"\x01vorbis") + 11]


def judge(work: tuple[Path, float]) -> dict | None:
    path, seconds = work
    with path.open("rb") as file:
        data = file.read(64)
    rate = int.from_bytes(data[data.index(b"\x01vorbis") + 12:][:4], "little")
    stated, given, heard = decoded(path)
    if stated == given == round(seconds * rate):
        return None if heard else {"file": path.name, "problem": "silent"}
    return {"file": path.name, "problem": f"stated {stated}, decoded {given}, expected {round(seconds * rate)}"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sounds", type=Path, default=REPO / "generated/wwise")
    folder = parser.parse_args().sounds
    try:
        ctypes.CDLL(LIBRARY)
        media = json.loads((folder / "sounds.json").read_text(encoding="utf-8"))["media"]
    except OSError as error:
        print(f"[check_audio] {error}", file=sys.stderr)
        return 2
    with ProcessPoolExecutor() as pool:
        found = [item for item in pool.map(judge, [(folder / f"media/{one['id']}.ogg", one["seconds"]) for one in media]) if item]
    wrong = [item for item in found if item["problem"] != "silent"]
    (folder / "check.json").write_text(json.dumps({"checked": len(media), "found": found}, indent=1), encoding="utf-8")
    print(f"[check_audio] {len(media)} sounds, {len(wrong)} wrong, {len(found) - len(wrong)} silent -> {folder / 'check.json'}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
