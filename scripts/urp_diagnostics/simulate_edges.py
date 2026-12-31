#!/usr/bin/env python3
"""Compare ways to smooth edges at half resolution, with the formulas of Unity's FinalPost.shader, on a real picture.

Purpose: choose an order of smoothing and enlarging without a build (docs/specs/settings-screen/spec.md).
Usage:   .venv/bin/python scripts/urp_diagnostics/simulate_edges.py --picture CAPTURE.png [--box X Y WIDTH HEIGHT]
         CAPTURE: full resolution, anti-aliasing off. Every second pixel of it is the small picture.
Output:  outputs/simulate_edges/<timestamp>.png: enlarged only | smoothed while enlarging, whole pixels | the same,
         interpolated | smoothed small, then enlarged; and the error of each against the full picture on stdout.
"""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path

import numpy
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SPAN, REDUCE, REDUCE_LEAST = 8.0, 1 / 8, 1 / 128
WEIGHTS = numpy.array([0.2126729, 0.7151522, 0.0721750])


def whole(picture: numpy.ndarray, x: numpy.ndarray, y: numpy.ndarray) -> numpy.ndarray:
    """The pixel that holds each place; places are in pixels of the picture."""
    height, width = picture.shape[:2]
    return picture[numpy.clip(numpy.floor(y).astype(int), 0, height - 1), numpy.clip(numpy.floor(x).astype(int), 0, width - 1)]


def between(picture: numpy.ndarray, x: numpy.ndarray, y: numpy.ndarray) -> numpy.ndarray:
    left, top = numpy.floor(x - 0.5), numpy.floor(y - 0.5)
    right, down = (x - 0.5 - left)[..., None], (y - 0.5 - top)[..., None]
    upper = whole(picture, left, top) * (1 - right) + whole(picture, left + 1, top) * right
    lower = whole(picture, left, top + 1) * (1 - right) + whole(picture, left + 1, top + 1) * right
    return upper * (1 - down) + lower * down


def places(width: int, height: int, scale: float) -> tuple[numpy.ndarray, numpy.ndarray]:
    x, y = numpy.meshgrid(numpy.arange(width) + 0.5, numpy.arange(height) + 0.5)
    return x * scale, y * scale


def smooth(picture: numpy.ndarray, x: numpy.ndarray, y: numpy.ndarray, read, fetch) -> numpy.ndarray:
    """The FXAA of FinalPost.shader: `read` gives the centre and corners, `fetch` the blur along the edge."""
    centre = read(picture, x, y)
    nw, ne, sw, se = (read(picture, x + a, y + b) @ WEIGHTS for a, b in ((-1, -1), (1, -1), (-1, 1), (1, 1)))
    across, along = -((nw + ne) - (sw + se)), (nw + sw) - (ne + se)
    reduce = numpy.maximum((nw + ne + sw + se) * 0.25 * REDUCE, REDUCE_LEAST)
    factor = 1 / (numpy.minimum(abs(across), abs(along)) + reduce)
    across, along = (numpy.clip(value * factor, -SPAN, SPAN) for value in (across, along))
    far0, near0, near1, far1 = (fetch(picture, x + across * step, y + along * step) for step in (-1 / 2, -1 / 6, 1 / 6, 1 / 2))
    short = 0.5 * (near0 + near1)
    long = short * 0.5 + 0.25 * (far0 + far1)
    middle, light = centre @ WEIGHTS, long @ WEIGHTS
    corners = numpy.stack([middle, nw, ne, sw, se])
    outside = (light < corners.min(0)) | (light > corners.max(0))
    return numpy.where(outside[..., None], short, long)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare ways to smooth edges at half resolution.")
    parser.add_argument("--picture", type=Path, required=True)
    parser.add_argument("--box", type=int, nargs=4, default=(1050, 510, 200, 120))
    args = parser.parse_args()
    full = numpy.asarray(Image.open(args.picture).convert("RGB"), dtype=float) / 255
    small = full[::2, ::2]
    height, width = full.shape[:2]
    screen, own = places(width, height, 0.5), places(width // 2, height // 2, 1.0)
    results = {
        "enlarged only": between(small, *screen),
        "while enlarging, whole pixels": smooth(small, *screen, whole, whole),
        "while enlarging, interpolated": smooth(small, *screen, between, between),
        "small first, then enlarged": between(smooth(small, *own, whole, between), *screen),
    }
    left, top, wide, high = args.box
    crops = []
    for name, picture in results.items():
        print(f"{name}: error {numpy.sqrt(((picture - full) ** 2).mean()):.4f}")
        crop = Image.fromarray((picture[top:top + high, left:left + wide] * 255).clip(0, 255).astype("uint8"))
        crops.append(numpy.asarray(crop.resize((wide * 4, high * 4), Image.NEAREST)))
    target = ROOT / f"outputs/simulate_edges/{datetime.datetime.now():%Y-%m-%d_%H%M%S}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = [numpy.hstack(crops[:2]), numpy.hstack(crops[2:])]
    Image.fromarray(numpy.vstack(rows)).save(target)
    print(target)


if __name__ == "__main__":
    main()
