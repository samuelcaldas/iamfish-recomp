#!/usr/bin/env python3
"""Replay recorded archive reads with several block sizes and count what would reach the card.

Purpose:
    Chooses the read-ahead of switch/source/android/android_parts.c without a console. The record comes from a run with
    -iamfish-read-trace, which writes switch/iamfish/reads.bin (24 bytes per read: file, position, size).

Usage:
    python3 scripts/switch/replay_reads.py --trace FILE

Arguments:
    --trace FILE    the record

Output:
    outputs/replay_reads/<timestamp>.json, and a table on the screen. The time is an estimate: 0.75 ms for each read plus
    the bytes at 90 MB/s. Both are assumptions, so use it to compare rows, not as a loading time.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from collections import Counter, OrderedDict
from datetime import datetime
from pathlib import Path

RECORD = struct.Struct("<QqQ")
KIB = 1024
SECONDS_PER_READ = 0.00075
BYTES_PER_SECOND = 90e6
OUTPUTS = Path(__file__).resolve().parents[2] / "outputs/replay_reads"


def load(path: Path) -> list[tuple[int, int, int]]:
    data = path.read_bytes()
    return list(RECORD.iter_unpack(data[:len(data) // RECORD.size * RECORD.size]))


class Plan:
    """A buffer list per open file, or one for all files. A block grows from `first` to `most` while reads follow."""

    def __init__(self, first: int, most: int, after: int, slots: int, shared: bool, align: int = 1):
        self.first, self.most, self.after, self.slots, self.shared, self.align = first, most, after, slots, shared, align
        self.buffers: dict[int, OrderedDict[int, int]] = {}
        self.follow: dict[int, tuple[int, int]] = {}
        self.reads = self.bytes = 0

    def card(self, size: int) -> None:
        self.reads += 1
        self.bytes += size

    def block(self, run: int) -> int:
        return min(self.most, self.first << max(0, min(20, run - self.after + 1))) if run >= self.after else self.first

    def read(self, file: int, position: int, size: int) -> None:
        end, run = self.follow.get(file, (-1, 0))
        run = run + 1 if position == end else 0
        self.follow[file] = (position + size, run)
        kept = self.buffers.setdefault(0 if self.shared else file, OrderedDict())
        while size > 0:
            hit = next((start for start, length in kept.items() if start <= position < start + length), None)
            if hit is not None:
                taken = min(size, hit + kept[hit] - position)
                kept.move_to_end(hit)
            else:
                want = self.block(run)
                if size >= want:
                    self.card(size)
                    return
                start = position // self.align * self.align
                self.card(want)
                kept.pop(start, None)
                kept[start] = want
                while len(kept) > self.slots:
                    kept.popitem(last=False)
                taken = min(size, start + want - position)
            position += taken
            size -= taken


def plans() -> dict[str, Plan]:
    made = {"none": Plan(0, 0, 1, 1, False), "now: 64K then 512K": Plan(64 * KIB, 512 * KIB, 1, 1, False)}
    for first in (4, 16, 32):
        for slots in (1, 8, 32):
            for after in (1, 3):
                for shared in (False, True):
                    name = f"{first}K to 512K after {after}, {slots} {'shared' if shared else 'per file'}"
                    made[name] = Plan(first * KIB, 512 * KIB, after, slots, shared, 4 * KIB)
    return made


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trace", type=Path, required=True)
    trace = parser.parse_args().trace
    if not trace.is_file():
        print(f"[replay_reads] not found: {trace}", file=sys.stderr)
        return 2
    places = load(trace)
    asked = sum(size for _, _, size in places)
    sizes = Counter(size.bit_length() for _, _, size in places)
    print(f"{len(places)} reads, {asked / 2**20:.0f} MiB asked, {len({file for file, _, _ in places})} files; "
          f"by size below 2^n: {dict(sorted(sizes.items()))}")
    rows = []
    for name, plan in plans().items():
        for place in places:
            plan.read(*place)
        seconds = plan.reads * SECONDS_PER_READ + plan.bytes / BYTES_PER_SECOND
        rows.append({"plan": name, "reads": plan.reads, "mib": round(plan.bytes / 2**20), "seconds": round(seconds, 1)})
    for row in sorted(rows, key=lambda row: row["seconds"]):
        print(f"{row['seconds']:7.1f} s {row['reads']:7d} reads {row['mib']:6d} MiB  {row['plan']}")
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    out = OUTPUTS / f"{datetime.now():%Y-%m-%d_%H%M%S}.json"
    out.write_text(json.dumps({"trace": str(trace), "reads": len(places), "asked": asked, "rows": rows}, indent=1))
    print(f"[replay_reads] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
