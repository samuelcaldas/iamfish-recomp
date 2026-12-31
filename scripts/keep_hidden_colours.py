#!/usr/bin/env python3
"""Keep the colours that the game stores where a texture's alpha is zero.

The game packs masks and metal, gloss and occlusion maps into all four channels. The extracted project imports pictures
with "alpha is transparency", and then Unity paints new colours wherever alpha is zero. Colour masks turned black there, so
three of four roof tiles lost their tint. The extracted pictures already hold the final pixels, so the setting goes off.
Finding: docs/specs/hdrp-urp-visual-remediation/root-causes.md#colours-lost-under-zero-alpha. Safe to run again.

Usage: python3 scripts/keep_hidden_colours.py [--check | --apply] [--project DIR]
  --check (default) changes nothing; exit 1 when a texture would lose colours.
Output: the import settings in the project, and generated/hidden-colours-report.json. Needs Pillow. No environment variables.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[1]
REPORT = REPO / "generated/hidden-colours-report.json"
PAINTED = "  alphaIsTransparency: 1\n"
KEPT = "  alphaIsTransparency: 0\n"
WORKERS = 6


def has_zero_alpha(picture: Path) -> bool:
    with Image.open(picture) as image:
        if "A" not in image.getbands() and "transparency" not in image.info:
            return False
        return image.convert("RGBA").getchannel("A").getextrema()[0] == 0


def loses_colours(meta: Path) -> bool:
    return PAINTED in meta.read_text(encoding="utf-8") and has_zero_alpha(meta.with_suffix(""))


def find(project: Path) -> list[Path]:
    """Import settings of every picture that Unity would repaint."""
    metas = sorted(meta for meta in (project / "Assets").rglob("*.png.meta") if meta.with_suffix("").is_file())
    with ProcessPoolExecutor(WORKERS) as pool:
        return [meta for meta, loses in zip(metas, pool.map(loses_colours, metas, chunksize=20)) if loses]


def keep(metas: list[Path]) -> None:
    for meta in metas:
        meta.write_text(meta.read_text(encoding="utf-8").replace(PAINTED, KEPT), encoding="utf-8")


def install_for_build(project: Path) -> int:
    metas = find(project)
    keep(metas)
    return len(metas)


def main() -> int:
    parser = argparse.ArgumentParser(description="Keep the colours stored under zero alpha.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--project", type=Path, default=REPO / "generated/unity_project")
    args = parser.parse_args()
    if not (args.project / "Assets").is_dir():
        print(f"[keep_hidden_colours] no Unity project: {args.project}", file=sys.stderr)
        return 2
    metas = find(args.project)
    if args.apply:
        keep(metas)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    names = [str(meta.relative_to(args.project).with_suffix("")) for meta in metas]
    REPORT.write_text(json.dumps({"applied": args.apply, "textures": names}, indent=2) + "\n", encoding="utf-8")
    print(f"[keep_hidden_colours] {len(metas)} textures {'corrected' if args.apply else 'lose colours'} -> {REPORT}")
    return 1 if metas and not args.apply else 0


if __name__ == "__main__":
    sys.exit(main())
