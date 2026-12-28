#!/usr/bin/env python3
"""Convert baked GI (light probes and lightmaps) from HDRP nits to URP values, per ADR 0004.

Always reads the clean export and writes the migrated project, so repeated runs give the same
files. BC6H lightmaps are decoded, scaled and encoded again as BC6H; half-float ones are scaled.
Directional lightmaps hold directions, not radiance, and are left alone.

Args:    --clean DIR --project DIR; --check reports differences without writing (exit 2)
Output:  the project files and generated/baked-lighting-report.json
Needs:   pip install -r requirements.txt (numpy, imagecodecs)
Example: .venv/bin/python scripts/urp_baked_lighting.py
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy

from urp_bc6h import BLOCK_BYTES, decode, encode
from urp_exposure import EXPOSURE
from urp_io import Changes, write_changed

ROOT = Path(__file__).resolve().parents[1]
RGBA_HALF, BC6H = 17, 24
RGBA_HALF_BYTES = 8
COEFFICIENT = re.compile(r'(?m)^(  (?:- |  )sh\[ ?\d+\]: )(\S+)$')
PAYLOAD = re.compile(r'(?m)^(  _typelessdata: )([0-9a-f]*)$')

NAME = re.compile(r'(?m)^  m_Name:.*$')
NUMBER = re.compile(r'-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?')

def scale_probes(text):
    return COEFFICIENT.sub(lambda match: match[1] + format(float(match[2]) * EXPOSURE, '.7g'), text)


def _header(text, name):
    return int(re.search(rf'(?m)^  {name}: (\d+)$', text)[1])


def mip_sizes(width, height, count):
    return [(max(1, width >> level), max(1, height >> level)) for level in range(count)]


def scale_half(data):
    pixels = numpy.frombuffer(data, '<f2').reshape(-1, 4).astype('f4')
    pixels[:, :3] *= EXPOSURE
    return pixels.astype('<f2').tobytes(), 0.0


def scale_bc6h(data, sizes):
    """Return scaled blocks and the mean relative error of the largest mip."""
    output, offset, error = [], 0, None
    for width, height in sizes:
        size = -(-width // 4) * -(-height // 4) * BLOCK_BYTES
        target = decode(data[offset:offset + size], width, height).astype('f4') * EXPOSURE
        blocks = encode(target)
        if error is None:
            result = decode(blocks, width, height).astype('f4')
            error = float(numpy.abs(result - target).mean() / max(target.mean(), 1e-9))
        output.append(blocks)
        offset += size
    if offset != len(data):
        raise ValueError(f'Unexpected BC6H payload: {len(data)} bytes, mips use {offset}')
    return b''.join(output), error


def scale_lightmap(text):
    """Return the scaled .texture2D text and its encoding error."""
    match = PAYLOAD.search(text)
    data, kind = bytes.fromhex(match[2]), _header(text, 'm_TextureFormat')
    sizes = mip_sizes(_header(text, 'm_Width'), _header(text, 'm_Height'), _header(text, 'm_MipCount'))
    if kind == RGBA_HALF:
        if len(data) != sum(width * height for width, height in sizes) * RGBA_HALF_BYTES:
            raise ValueError('Unexpected half-float payload size')
        scaled, error = scale_half(data)
    elif kind == BC6H:
        scaled, error = scale_bc6h(data, sizes)
    else:
        raise ValueError(f'Unsupported lightmap format {kind}')
    return text[:match.start(2)] + scaled.hex() + text[match.end(2):], error


def same_values(first, second):
    """Compare two assets by value: Unity rewrites small numbers without an exponent and fills in the name."""
    if first == second:
        return True
    left, right = (re.split(r'[\s,{}\[\]]+', NAME.sub('', text)) for text in (first, second))
    if len(left) != len(right):
        return False
    return all(a == b or (NUMBER.fullmatch(a) and NUMBER.fullmatch(b) and math.isclose(float(a), float(b), rel_tol=1e-5, abs_tol=1e-12))
               for a, b in zip(left, right))


def convert(clean, project, changes):
    report = {'probe_sets': 0, 'lightmaps': 0, 'max_encoding_error': 0.0, 'missing': []}
    sources = [(path, 'probe_sets') for path in sorted(clean.rglob('LightProbes*.asset'))]
    sources += [(path, 'lightmaps') for path in sorted(clean.rglob('*_comp_light.texture2D'))]
    for path, kind in sources:
        target = project / path.relative_to(clean)
        if not target.is_file():
            report['missing'].append(str(path.relative_to(clean)))
            continue
        text = path.read_text()
        converted, error = scale_lightmap(text) if kind == 'lightmaps' else (scale_probes(text), 0.0)
        if kind == 'probe_sets' and same_values(converted, target.read_text()):
            changes.preserved.append(str(target.relative_to(project)))
        else:
            changes.write(target, converted)
        report[kind] += 1
        report['max_encoding_error'] = max(report['max_encoding_error'], error)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--clean', type=Path, default=ROOT / 'generated/hdrp-clean/Assets')
    parser.add_argument('--project', type=Path, default=ROOT / 'generated/unity_project/Assets')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for folder in (args.clean, args.project):
        if not folder.is_dir():
            parser.error(f'Missing {folder}')
    changes = Changes(args.project, args.check)
    report = convert(args.clean, args.project, changes)
    report.update(exposure=EXPOSURE, changed=changes.changed, unchanged=len(changes.preserved))
    output = ROOT / 'generated/baked-lighting-report.json'
    write_changed(output, json.dumps(report, indent=1) + '\n')
    print({key: value for key, value in report.items() if key != 'changed'}, 'changed', len(changes.changed))
    print(output)
    if report['missing']:
        return 1
    return 2 if args.check and changes.changed else 0


if __name__ == '__main__':
    sys.exit(main())
