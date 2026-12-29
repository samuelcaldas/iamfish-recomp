#!/usr/bin/env python3
"""Count what the game's Wwise sound banks hold, to size a player that needs no Wwise library.

Purpose:
    Reads the original .bnk and .wem files (read only) and counts codecs, sound object types and event actions.

Usage:
    ionice -c3 python3 scripts/wwise/census_banks.py [--banks DIR]

Arguments:
    --banks DIR   folder with Init.bnk (default: found below original/)

Environment: none.

Output:
    generated/wwise-census.json and a summary on stdout. Exit 0, or 2 without banks.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "generated/wwise-census.json"
# Object types of bank version 120 to 145.
OBJECT_TYPES = {1: "State", 2: "Sound", 3: "Action", 4: "Event", 5: "RandomSequence", 6: "Switch", 7: "ActorMixer",
                8: "AudioBus", 9: "Layer", 10: "MusicSegment", 11: "MusicTrack", 12: "MusicSwitch",
                13: "MusicPlaylist", 14: "Attenuation", 15: "DialogueEvent", 16: "FxShareSet", 17: "FxCustom",
                18: "AuxBus", 19: "Lfo", 20: "Envelope", 21: "AudioDevice", 22: "TimeMod"}
CODECS = {0x0001: "PCM", 0x0002: "ADPCM", 0xFFFE: "PCM", 0xFFFF: "Vorbis", 0x3039: "OpusNX", 0x3040: "Opus",
          0x3041: "OpusWEM", 0x8311: "PTADPCM"}


def sections(data: bytes) -> Iterator[tuple[str, int, int]]:
    """(name, offset, size) of each chunk of a bank."""
    at = 0
    while at + 8 <= len(data):
        name, size = struct.unpack_from("<4sI", data, at)
        yield name.decode("latin-1"), at + 8, size
        at += 8 + size


def wem_format(data: bytes, at: int) -> str:
    """Codec, channels and rate from the fmt chunk of a RIFF .wem."""
    if data[at:at + 4] != b"RIFF":
        return "not RIFF"
    position = at + 12
    while data[position:position + 4] != b"fmt ":
        position += 8 + struct.unpack_from("<I", data, position + 4)[0]
    tag, channels, rate = struct.unpack_from("<HHI", data, position + 8)
    return f"{CODECS.get(tag, hex(tag))} {channels}ch {rate}"


def read_bank(path: Path) -> dict:
    data = path.read_bytes()
    chunks = {name: (offset, size) for name, offset, size in sections(data)}
    result = {"version": struct.unpack_from("<I", data, chunks["BKHD"][0])[0], "objects": Counter(),
              "actions": Counter(), "media": Counter(), "media_bytes": 0}
    if "DIDX" in chunks and "DATA" in chunks:
        offset, size = chunks["DIDX"]
        for _, start, length in struct.iter_unpack("<III", data[offset:offset + size]):
            result["media"][wem_format(data, chunks["DATA"][0] + start)] += 1
            result["media_bytes"] += length
    if "HIRC" in chunks:
        at = chunks["HIRC"][0]
        count = struct.unpack_from("<I", data, at)[0]
        at += 4
        for _ in range(count):
            kind, size = struct.unpack_from("<BI", data, at)
            result["objects"][OBJECT_TYPES.get(kind, str(kind))] += 1
            if kind == 3:
                result["actions"][hex(struct.unpack_from("<H", data, at + 9)[0])] += 1
            at += 5 + size
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Count the content of the Wwise banks.")
    parser.add_argument("--banks", type=Path)
    args = parser.parse_args()
    folder = args.banks or next((path.parent for path in (ROOT / "original").rglob("Init.bnk")), None)
    if folder is None or not folder.is_dir():
        print("[census_banks] no banks found", file=sys.stderr)
        return 2
    banks = {path.stem: read_bank(path) for path in sorted(folder.glob("*.bnk"))}
    loose = Counter(wem_format(path.read_bytes()[:4096], 0) for path in folder.rglob("*.wem"))
    total = {key: sum((bank[key] for bank in banks.values()), Counter()) for key in ("objects", "actions", "media")}
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"folder": str(folder), "total": total, "loose": loose, "banks": banks}, indent=1))
    print("versions", {bank["version"] for bank in banks.values()})
    for key, value in total.items():
        print(key, dict(value.most_common()))
    print("loose .wem", dict(loose))
    print(f"[census_banks] {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
