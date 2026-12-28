#!/usr/bin/env python3
"""Fail when a scene capture is almost one flat colour, which means that something covers or saturates the image.

The smoke test only looks for crashes: it passed a player in which 14 scenes were one flat color.

Args:    CAPTURE_DIR with one PNG per scene; --limit FRACTION of pixels close to the median colour (default 0.8)
Env:     none
Output:  CAPTURE_DIR/flatness.json; exit 1 when a scene is over the limit
Needs:   Pillow and numpy (in .venv)
Example: .venv/bin/python scripts/check_captures.py /tmp/captures
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

NEAR = 12
SCREENS_WITHOUT_A_SCENE = {'DefaultLoadingScreen', 'UIPanels'}


def flatness(pixels):
    """Fraction of the pixels in the upper half close to its median. The lower half holds the console and HUD."""
    half = pixels[:pixels.shape[0] // 2].reshape(-1, 3).astype(int)
    return float((np.abs(half - np.median(half, 0)).max(1) <= NEAR).mean())


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('captures', type=Path)
    parser.add_argument('--limit', type=float, default=0.8)
    args = parser.parse_args()
    scores = {path.stem: round(flatness(np.asarray(Image.open(path).convert('RGB'))), 3)
              for path in sorted(args.captures.glob('*.png')) if path.stem not in SCREENS_WITHOUT_A_SCENE}
    if not scores:
        parser.error(f'no captures in {args.captures}')
    flat = [name for name, score in scores.items() if score > args.limit]
    (args.captures / 'flatness.json').write_text(json.dumps({'limit': args.limit, 'scores': scores, 'flat': flat}, indent=1))
    print(f"{'FAILED' if flat else 'PASSED'}: {len(scores)} scenes, flat {flat}")
    return int(bool(flat))


if __name__ == '__main__':
    sys.exit(main())
