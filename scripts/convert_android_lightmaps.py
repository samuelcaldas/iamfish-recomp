#!/usr/bin/env python3
"""Convert the baked lightmaps to formats that Android and Switch GPUs read.

Purpose:
    Android GPUs do not read BC6H and BC7, so Unity expands them in memory. This writes converted copies: colour
    to RGB9E5, direction and shadow masks to ASTC 4x4. The project is never changed: the Android build shows the
    copies to Unity in place of the originals (docs/specs/hdrp-urp-visual-remediation/gles3-readiness.md).
    A copy newer than its source is kept, so only changed lightmaps are converted again.

Usage:
    .venv/bin/python scripts/convert_android_lightmaps.py --output DIR [--assets DIR] [--workers N]

Arguments:
    --output    folder for the copies (same relative paths as in Assets)
    --assets    Assets folder of the project (default generated/unity_project/Assets)
    --workers   parallel conversions (default: half of the processors)

Environment: none.

Output:
    The copies, and generated/android-lightmap-report.json (count, bytes before and after, largest mean error).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from multiprocessing import Pool
from pathlib import Path

import imagecodecs
import numpy
import texture2ddecoder
from astc_encoder import (ASTCConfig, ASTCConfigFlags, ASTCContext, ASTCImage, ASTCProfile, ASTCQualityPreset, ASTCSwizzle,
                          ASTCType)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from android_texture_inventory import list_files, native_kind  # noqa: E402
from urp_baked_lighting import PAYLOAD, _header, mip_sizes  # noqa: E402

REPORT = ROOT / "generated/android-lightmap-report.json"
ARGB4444, RGBA32, RGBA_HALF, RGB9E5, BC6H, BC7, ASTC_4X4 = 2, 4, 17, 22, 24, 25, 48
MANTISSA_BITS, EXPONENT_BIAS, EXPONENT_MAX = 9, 15, 31
SHARED_MAX = 65408.0


def block_bytes(width: int, height: int) -> int:
    return -(-width // 4) * -(-height // 4) * 16


def mip_bytes(kind: int, width: int, height: int) -> int:
    texel = {ARGB4444: 2, RGBA32: 4, RGBA_HALF: 8}
    return width * height * texel[kind] if kind in texel else block_bytes(width, height)


def pixels_of(data: bytes, kind: int, width: int, height: int) -> numpy.ndarray:
    """One mip as (height, width, channels): float RGB for light, bytes RGBA for the others."""
    if kind == RGBA_HALF:
        return numpy.frombuffer(data, "<f2").reshape(height, width, 4)[:, :, :3].astype("f4")
    if kind == RGBA32:
        return numpy.frombuffer(data, "u1").reshape(height, width, 4)
    if kind == ARGB4444:
        packed = numpy.frombuffer(data, "<u2").reshape(height, width)
        return numpy.stack([(packed >> shift & 15) * 17 for shift in (8, 4, 0, 12)], axis=2).astype("u1")
    padded = (-(-height // 4) * 4, -(-width // 4) * 4)
    if kind == BC6H:
        return imagecodecs.bcn_decode(data, 6, shape=(*padded, 3))[:height, :width].astype("f4")
    if kind == BC7:
        return imagecodecs.bcn_decode(data, 7, shape=(*padded, 4))[:height, :width]
    raise ValueError(f"Unsupported lightmap format {kind}")


def to_shared_exponent(pixels: numpy.ndarray) -> bytes:
    """RGB9E5 as the OpenGL ES 3.0 specification defines it (section 3.8.3.2)."""
    colour = numpy.clip(numpy.nan_to_num(pixels, nan=0.0), 0.0, SHARED_MAX).astype("f8")
    largest = colour.max(axis=2)
    exponent = numpy.floor(numpy.log2(numpy.maximum(largest, 2.0 ** (-EXPONENT_BIAS - 1)))) + 1 + EXPONENT_BIAS
    step = 2.0 ** (exponent - EXPONENT_BIAS - MANTISSA_BITS)
    exponent += numpy.floor(largest / step + 0.5) == 1 << MANTISSA_BITS
    step = 2.0 ** (exponent - EXPONENT_BIAS - MANTISSA_BITS)
    red, green, blue = numpy.moveaxis(numpy.floor(colour / step[:, :, None] + 0.5).astype("u4"), 2, 0)
    packed = red | green << 9 | blue << 18 | exponent.astype("u4") << 27
    return packed.astype("<u4").tobytes()


def from_shared_exponent(data: bytes, width: int, height: int) -> numpy.ndarray:
    packed = numpy.frombuffer(data, "<u4").reshape(height, width)
    step = 2.0 ** ((packed >> 27).astype("f8") - EXPONENT_BIAS - MANTISSA_BITS)
    return numpy.stack([(packed >> shift & 511) * step for shift in (0, 9, 18)], axis=2)


def to_astc(pixels: numpy.ndarray) -> bytes:
    height, width = pixels.shape[:2]
    config = ASTCConfig(ASTCProfile.LDR, 4, 4, 1, float(ASTCQualityPreset.MEDIUM), ASTCConfigFlags(0))
    image = ASTCImage(ASTCType.U8, width, height, 1, pixels.astype("u1").tobytes())
    return ASTCContext(config).compress(image, ASTCSwizzle.from_str("RGBA"))


def from_astc(data: bytes, width: int, height: int) -> numpy.ndarray:
    decoded = numpy.frombuffer(texture2ddecoder.decode_astc(data, width, height, 4, 4), "u1").reshape(height, width, 4)
    return decoded[:, :, [2, 1, 0, 3]]


def convert_text(text: str) -> tuple[str, float]:
    """The .texture2D with its pixels in the new format, and the relative error of the largest mip."""
    match = PAYLOAD.search(text)
    data, kind = bytes.fromhex(match[2]), _header(text, "m_TextureFormat")
    light = kind in (RGBA_HALF, BC6H)
    offset, output, error = 0, [], None
    for width, height in mip_sizes(_header(text, "m_Width"), _header(text, "m_Height"), _header(text, "m_MipCount")):
        size = mip_bytes(kind, width, height)
        pixels = pixels_of(data[offset:offset + size], kind, width, height)
        encoded = to_shared_exponent(pixels) if light else to_astc(pixels)
        if error is None:
            decoded = (from_shared_exponent if light else from_astc)(encoded, width, height)
            error = float(numpy.abs(decoded - pixels.astype("f8")).mean() / max(float(pixels.mean()), 1e-9))
        output.append(encoded)
        offset += size
    if offset != len(data):
        raise ValueError(f"Unexpected payload: {len(data)} bytes, the mips use {offset}")
    result = b"".join(output)
    text = text[:match.start(2)] + result.hex() + text[match.end(2):]
    for name, value in (("m_TextureFormat", RGB9E5 if light else ASTC_4X4), ("m_CompleteImageSize", len(result)),
                        ("image data", len(result))):
        text, count = re.subn(rf"(?m)^(  {name}: )\d+$", rf"\g<1>{value}", text)
        if count != 1:
            raise ValueError(f"Expected one {name}, found {count}")
    return text, error


def convert_file(job: tuple[Path, Path]) -> dict:
    source, target = job
    text = source.read_text(encoding="utf-8")
    converted, error = convert_text(text)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".partial")
    partial.write_text(converted, encoding="utf-8")
    partial.replace(target)
    return {"asset": source.name, "error": error, "before": _header(text, "image data"), "after": _header(converted, "image data")}


def pending(assets: Path, output: Path) -> tuple[list[tuple[Path, Path]], int]:
    """Lightmaps without an up-to-date copy, and the number of all lightmaps."""
    jobs = [(path, output / path.relative_to(assets)) for path in list_files(assets, ".texture2D")
            if native_kind(path.name) != "other"]
    newest_code = Path(__file__).stat().st_mtime
    old = [(source, target) for source, target in jobs
           if not target.is_file() or target.stat().st_mtime < max(source.stat().st_mtime, newest_code)]
    return old, len(jobs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--assets", type=Path, default=ROOT / "generated/unity_project/Assets")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    options = parser.parse_args(argv)
    if not options.assets.is_dir():
        parser.error(f"Missing {options.assets}")
    jobs, total = pending(options.assets.resolve(), options.output.resolve())
    with Pool(options.workers) as pool:
        rows = pool.map(convert_file, jobs, chunksize=1)
    report = {"lightmaps": total, "converted_now": len(rows), "bytes_before": sum(row["before"] for row in rows),
              "bytes_after": sum(row["after"] for row in rows), "largest_error": max((row["error"] for row in rows), default=0.0),
              "files": rows}
    REPORT.write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"[convert_android_lightmaps] {len(rows)} of {total} converted, {report['bytes_before'] / 2**20:.0f} MiB -> "
          f"{report['bytes_after'] / 2**20:.0f} MiB, largest error {report['largest_error']:.3f} -> {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
