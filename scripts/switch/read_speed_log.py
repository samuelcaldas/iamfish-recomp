#!/usr/bin/env python3
"""Compare the variants of one run: what each part of the picture costs.

Purpose:  reads the "[iamfish-speed]" lines that -iamfish-speed-probe with -iamfish-cycle writes, and gives the median
          of each variant against the usual picture. Only the last run in the log counts.
Usage:    python3 scripts/switch/read_speed_log.py LOG [--triangles 1000000] [--last 60]
Arguments: --triangles  skip reports with fewer triangles in the usual picture, such as menus and loading
           --last       use only the last N reports, for example those after a cutscene
Env:      none.
Output:   the table, also in outputs/read_speed_log/<timestamp>.md. Exit 1 when no report is left.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
SESSION = "==== new session"
REPORT = re.compile(r"iamfish-speed\] ([\d.]+) frames/s \(([\w+]+)\).*?PlayerLoop ([\d.]+).*?Batches Count (\d+)"
                    r".*?Triangles Count (\d+)")


def last_run(text: str) -> str:
    return text.rsplit(SESSION, 1)[-1]


def usual_name(names: list[str]) -> str:
    """Every second phase shows the usual picture, so it is the most common. -iamfish-try gives it another name."""
    return Counter(names).most_common(1)[0][0] if names else ""


def reports(text: str, triangles: int, last: int | None) -> list[tuple[str, float, int, int]]:
    """Variant, frame time in ms, draws and triangles of each report."""
    found = [(name, 1000 / float(rate), int(draws), int(count))
             for rate, name, _, draws, count in REPORT.findall(last_run(text)) if float(rate) > 0]
    usual = usual_name([item[0] for item in found])
    start = next((place for place, item in enumerate(found) if item[0] == usual and item[3] >= triangles), len(found))
    return found[start:][-last:] if last else found[start:]


def table(found: list[tuple[str, float, int, int]]) -> str:
    groups = defaultdict(list)
    for name, *values in found:
        groups[name].append(values)
    middle = {name: [median(column) for column in zip(*rows)] for name, rows in groups.items()}
    usual = middle[usual_name([item[0] for item in found])][0]
    lines = ["| Variant | Reports | Frame ms | Saves ms | Frames/s | Draws | Triangles |", "|---|---|---|---|---|---|---|"]
    for name, (time, draws, triangles) in sorted(middle.items(), key=lambda item: item[1][0]):
        lines.append(f"| {name} | {len(groups[name])} | {time:.0f} | {usual - time:.0f} | {1000 / time:.1f} "
                     f"| {draws:.0f} | {triangles:.0f} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    parser.add_argument("--triangles", type=int, default=1_000_000)
    parser.add_argument("--last", type=int)
    options = parser.parse_args(argv)
    found = reports(options.log.read_text(encoding="utf-8", errors="replace"), options.triangles, options.last)
    if not found:
        print("no speed report in this run", file=sys.stderr)
        return 1
    text = table(found)
    output = ROOT / "outputs/read_speed_log" / f"{datetime.now():%Y-%m-%d_%H%M%S}.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(f"{options.log}\n\n{text}\n", encoding="utf-8")
    print(f"{text}\n{output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
