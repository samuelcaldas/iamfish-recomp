#!/usr/bin/env python3
"""Summarise a frame recorded by the Switch layer (-iamfish-gl-probe -iamfish-gl-frames).

Usage: python3 scripts/switch/read_gl_frame.py FILE [--out FILE.json]
Prints for each render target: draws, program changes, distinct programs, runs of draws with one program, and which
calls happen between two draws of the same program and between two programs. Output: JSON beside the input by default.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path


def passes(lines: list[str]) -> list[dict]:
    """One entry for each stretch of draws into one framebuffer."""
    found: list[dict] = []
    current = {"target": "?", "draws": 0, "programs": []}
    program = "?"
    since: collections.Counter = collections.Counter()
    for line in lines:
        name, *arguments = line.split()
        if name == "glBindFramebuffer" and arguments[0] in ("8d40", "8ca9"):
            if current["draws"]:
                found.append(current)
            current = {"target": arguments[1], "draws": 0, "programs": [], "same": collections.Counter(), "other": collections.Counter()}
            since = collections.Counter()
        elif name == "glUseProgram":
            program = arguments[0]
            since[name] += 1
        elif name.startswith("glDraw") and name != "glDrawBuffers":
            same = bool(current["programs"]) and current["programs"][-1] == program
            if "same" in current:
                current["same" if same else "other"].update(since)
            current["draws"] += 1
            current["programs"].append(program)
            since = collections.Counter()
        else:
            since[name] += 1
    return found + ([current] if current["draws"] else [])


def summary(entry: dict) -> dict:
    programs = entry["programs"]
    changes = sum(1 for before, after in zip(programs, programs[1:]) if before != after)
    rebinds = entry.get("same", collections.Counter())["glUseProgram"]
    return {"target": entry["target"], "draws": entry["draws"], "distinct_programs": len(set(programs)), "program_changes": changes,
            "same_program_set_again": rebinds, "calls_between_same": dict(entry.get("same", collections.Counter()).most_common(12)),
            "calls_between_other": dict(entry.get("other", collections.Counter()).most_common(12)),
            "most_used": collections.Counter(programs).most_common(12)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args(argv)
    if not options.file.is_file():
        print(f"[read_gl_frame] no file {options.file}", file=sys.stderr)
        return 2
    result = [summary(entry) for entry in passes(options.file.read_text(encoding="utf-8").splitlines())]
    out = options.out or options.file.with_suffix(".json")
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    for entry in result:
        print(json.dumps(entry))
    print(f"[read_gl_frame] {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
