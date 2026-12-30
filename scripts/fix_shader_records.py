#!/usr/bin/env python3
"""Correct the layout records of the OpenGL ES shaders in a built package, so that Unity can group drawing.

Purpose:
    Beside each compiled shader, Unity stores a record of what its uniform blocks hold. The Linux editor writes every
    4x4 matrix of an OpenGL ES shader into it as one vector: 16 bytes in place of 64, with all later members too early.
    Drawing is right, because the player asks the driver, but the SRP batcher believes the record and refuses every
    shader. This computes the true std140 layout from the GLSL text beside each record and writes it.

Usage:
    .venv/bin/python -I scripts/fix_shader_records.py --package IAmFish.apk [--out FIXED.apk]

Arguments:
    --package FILE   APK or OBB to read, never changed
    --out FILE       package to write, must not exist. Without it, only report. The result is not signed.

Output:
    counts on stdout. Exit 0 when nothing was wrong or --out was written, 1 when records are wrong and there is no
    --out, 2 on bad input.
"""
from __future__ import annotations

import argparse
import collections
import re
import struct
import sys
import zipfile
from pathlib import Path

import lz4.block
import UnityPy

DATA = re.compile(r"(assets/bin/Data/(?:globalgamemanagers\.assets|resources\.assets|sharedassets\d+\.assets|level\d+"
                  r"|[0-9a-f]{32}))(?:\.split(\d+))?$")
PART = 1 << 20
# The batcher refuses a shader that lists this. No shader uses it, and the desktop record leaves such members out. A
# record cannot lose an entry without moving all that follows, so the entry repeats another vector of the same length.
UNKNOWN, REPEATED = b"unity_LightmapIndex", b"unity_SpecCube0_HDR"
GLES3 = 9
BLOCK = re.compile(rb"uniform (\w+) \{(.*?)\n\};", re.S)
MEMBER = re.compile(rb"^\s*(?:UNITY_UNIFORM )?(?:(?:highp|mediump|lowp) )?(\w+) (\w+)(?:\[(\d+)\])?;", re.M)
MATRIX = re.compile(rb"hlslcc_mtx4x4(\w+)$")
SIZES = {b"float": 4, b"int": 4, b"uint": 4, b"vec2": 8, b"ivec2": 8, b"vec3": 12, b"vec4": 16, b"ivec4": 16,
         b"uvec4": 16}


class RecordError(Exception):
    """A record does not match the shader text beside it."""


def aligned(value: int, step: int) -> int:
    return (value + step - 1) // step * step


def layout(body: bytes, collapsed: bool) -> tuple[dict[bytes, tuple[int, bool]], int]:
    """Offset of each member and whether it is a matrix, then the block size; collapsed gives the editor's mistake."""
    places, end = {}, 0
    for kind, name, count in MEMBER.findall(body):
        if kind not in SIZES:
            raise RecordError(f"member type {kind.decode()}")
        matrix = MATRIX.match(name)
        size = SIZES[kind]
        start = aligned(end, 16 if count or size > 8 else size)
        vectors = 1 if matrix and collapsed else int(count or 0)
        places[matrix[1] if matrix else name] = (start, bool(matrix))
        end = start + (vectors * 16 if vectors else size)
    return places, aligned(end, 16)


def text_at(data: bytes, place: int) -> tuple[bytes, int]:
    """A stored string and the place after it."""
    size, = struct.unpack_from("<i", data, place)
    if not 0 < size < 200:
        raise RecordError("no name where one belongs")
    return bytes(data[place + 4:place + 4 + size]), place + 4 + aligned(size, 4)


def fix_record(data: bytearray, place: int, body: bytes) -> bool:
    """Correct one block record, whose size field is at place. Returns whether it was wrong.

    Raises RecordError when the record is neither right nor wrong in the known way.
    """
    wrong, wrong_size = layout(body, collapsed=True)
    right, right_size = layout(body, collapsed=False)
    size, count = struct.unpack_from("<2i", data, place)
    if size == right_size:
        return False
    if size != wrong_size:
        raise RecordError(f"size {size}, expected {wrong_size} or {right_size}")
    struct.pack_into("<i", data, place, right_size)
    place += 8
    for _ in range(count):
        name, place = text_at(data, place)
        offset, = struct.unpack_from("<i", data, place + 20)
        if name not in wrong or offset != wrong[name][0]:
            raise RecordError(f"{name.decode(errors='replace')} at {offset}")
        if name == UNKNOWN and REPEATED in right:
            name = REPEATED
            data[place - aligned(len(name), 4):place - aligned(len(name), 4) + len(name)] = name
        if right[name][1]:
            struct.pack_into("<3i", data, place + 4, 4, 4, 1)
        struct.pack_into("<i", data, place + 20, right[name][0])
        place += 24
    return True


def fix_programs(data: bytearray, counts: collections.Counter) -> bool:
    """Correct every record in one uncompressed piece of a shader. Returns whether anything changed."""
    changed = False
    blocks = [found for found in BLOCK.finditer(bytes(data)) if b"hlslcc_mtx4x4" in found[2]]
    for index, found in enumerate(blocks):
        name = found[1]
        if name.startswith(b"UnityInstancing"):
            continue
        stored = struct.pack("<i", len(name)) + name + bytes(-len(name) % 4)
        following = [other.start() for other in blocks[index + 1:] if other[1] == name]
        place = data.find(stored, found.end(), following[0] if following else len(data))
        if place < 0:
            counts["text without record"] += 1
            continue
        wrong = fix_record(data, place + len(stored), found[2])
        counts[f"{name.decode()} {'wrong' if wrong else 'right'}"] += 1
        changed |= wrong
    return changed


def pieces(tree: dict):
    """(platform index, piece index, start, compressed size, size) of each piece of the shader's programs."""
    for platform, number in enumerate(tree["platforms"]):
        if number != GLES3:
            continue
        rows = tree["offsets"][platform], tree["compressedLengths"][platform], tree["decompressedLengths"][platform]
        for piece, (start, packed, size) in enumerate(zip(*rows)):
            yield platform, piece, start, packed, size


def fix_shader(tree: dict, counts: collections.Counter) -> bool:
    """Correct the records of one shader object. Returns whether anything changed."""
    if len(tree["platforms"]) != 1:
        raise RecordError("a mobile package with more than one graphics interface")
    blob, output, changed = bytes(tree["compressedBlob"]), bytearray(), False
    for platform, piece, start, packed, size in pieces(tree):
        stored = blob[start:start + packed]
        data = bytearray(lz4.block.decompress(stored, uncompressed_size=size))
        if fix_programs(data, counts):
            stored = lz4.block.compress(bytes(data), mode="high_compression", store_size=False)
            changed = True
        tree["offsets"][platform][piece] = len(output)
        tree["compressedLengths"][platform][piece] = len(stored)
        output += stored
    if changed:
        tree["compressedBlob"] = type(tree["compressedBlob"])(output)
    return changed


def fix_file(data: bytes, counts: collections.Counter) -> bytes | None:
    """A Unity data file with correct records, or None when it needs no change."""
    environment, changed = UnityPy.load(data), False
    for item in environment.objects:
        if item.type.name != "Shader":
            continue
        tree = item.read_typetree()
        name = tree["m_ParsedForm"]["m_Name"]
        try:
            wrong = fix_shader(tree, counts)
        except RecordError as problem:
            raise RecordError(f"{name}: {problem}") from problem
        if wrong:
            counts["shaders corrected"] += 1
            item.save_typetree(tree)
            changed = True
    return environment.file.save() if changed else None


def fixed_entries(package: zipfile.ZipFile, counts: collections.Counter) -> dict[str, bytes | None]:
    """New content of each entry that changes; None for a part that is no longer needed."""
    files = collections.defaultdict(list)
    for name in package.namelist():
        found = DATA.match(name)
        if found:
            files[found[1]].append((int(found[2] or 0), name))
    entries = {}
    for base, parts in sorted(files.items()):
        names = [name for _, name in sorted(parts)]
        data = fix_file(b"".join(package.read(name) for name in names), counts)
        if data is None:
            continue
        if names == [base]:
            entries[base] = data
            continue
        entries.update(dict.fromkeys(names))
        for part in range(aligned(len(data), PART) // PART):
            entries[f"{base}.split{part}"] = data[part * PART:(part + 1) * PART]
    return entries


def write(package: zipfile.ZipFile, target: Path, entries: dict[str, bytes | None]) -> None:
    """Copy the package with the changed entries."""
    waiting = dict(entries)
    with zipfile.ZipFile(target, "x", allowZip64=True) as after:
        for entry in package.infolist():
            data = waiting.pop(entry.filename) if entry.filename in waiting else package.read(entry)
            if data is not None:
                after.writestr(entry, data, entry.compress_type)
        for name, data in waiting.items():
            after.writestr(name, data, zipfile.ZIP_STORED)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not args.package.is_file() or (args.out and args.out.exists()):
        print("[fix_shader_records] need an existing --package and a new --out", file=sys.stderr)
        return 2
    counts: collections.Counter = collections.Counter()
    with zipfile.ZipFile(args.package) as package:
        try:
            entries = fixed_entries(package, counts)
        except RecordError as problem:
            print(f"[fix_shader_records] {problem}", file=sys.stderr)
            return 2
        if args.out:
            write(package, args.out, entries)
    for name, count in sorted(counts.items()):
        print(f"[fix_shader_records] {name}: {count}")
    return int(bool(entries) and not args.out)


if __name__ == "__main__":
    sys.exit(main())
