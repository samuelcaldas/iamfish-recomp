"""Bring back the HDR reflection probes that AssetRipper clipped to 8 bits.

Reads each half-float cubemap from the original game, multiplies it by the reference
exposure (ADR 0004) and replaces the clipped PNG with an EXR under the same GUID. Unity
then filters it for roughness and picks a format per target. Each scene probe is bound to
its cubemap, because HDRP kept that link in a component that URP does not have.

Args:    --clean DIR (untouched export) --project DIR --original DIR (IAmFish_Data) --report FILE
         --check (report only; exit 1 when something would change)
Env:     none
Output:  Cubemap/*.exr and scenes in --project; generated/reflection-probe-report.json
Needs:   UnityPy, numpy, Pillow and imagecodecs (in .venv). The output derives from game data: never commit it.
Run it after scripts/migrate_hdrp_to_urp.py, never while a player build runs.
Example: .venv/bin/python scripts/urp_reflection_probes.py --check
"""
import argparse
import json
import re
import struct
import sys
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from urp_exposure import EXPOSURE
from urp_io import Changes

ROOT = Path(__file__).resolve().parents[1]
CUBEMAPS = 'Cubemap'
HALF_RGBA, BC6H = 17, 24
HALF_MAX = 65504.0
ROWS_PER_BLOCK = 16
CUSTOM_MODE = 2
CLIPPED_TOLERANCE = 4
# Without mips Unity's roughness filter stores the largest half float in every texel.
META_CHANGES = {'enableMipMap': 1, 'sRGBTexture': 0, 'cubemapConvolution': 1, 'seamlessCubemap': 1}
DOCUMENT = re.compile(r'(?ms)^--- !u!(\d+) &(-?\d+)[^\n]*\n(.*?)(?=^--- !u!|\Z)')
BAKED = re.compile(r'm_BakedTexture: \{fileID: 8900000, guid: (\w{32})')


def _attribute(name, kind, value):
    return name.encode() + b'\0' + kind.encode() + b'\0' + struct.pack('<i', len(value)) + value


def _zip_block(raw):
    """Apply the EXR predictor and deflate one block, or keep it raw when that is smaller."""
    data = np.frombuffer(raw, np.uint8)
    split = np.concatenate([data[0::2], data[1::2]]).astype(np.int16)
    split[1:] = (split[1:] - split[:-1] + 128) & 255
    packed = zlib.compress(split.astype(np.uint8).tobytes(), 6)
    return packed if len(packed) < len(raw) else raw


def exr(pixels):
    """Encode a (height, width, 3) float array as a half-float ZIP scanline EXR."""
    height, width, _ = pixels.shape
    half = np.clip(pixels, 0, HALF_MAX).astype('<f2')
    channels = b''.join(name + b'\0' + struct.pack('<iBxxxii', 1, 0, 1, 1) for name in (b'B', b'G', b'R')) + b'\0'
    window = struct.pack('<4i', 0, 0, width - 1, height - 1)
    header = struct.pack('<ii', 20000630, 2) + b''.join((
        _attribute('channels', 'chlist', channels), _attribute('compression', 'compression', b'\x03'),
        _attribute('dataWindow', 'box2i', window), _attribute('displayWindow', 'box2i', window),
        _attribute('lineOrder', 'lineOrder', b'\0'), _attribute('pixelAspectRatio', 'float', struct.pack('<f', 1)),
        _attribute('screenWindowCenter', 'v2f', struct.pack('<2f', 0, 0)),
        _attribute('screenWindowWidth', 'float', struct.pack('<f', 1)))) + b'\0'
    blocks = []
    for top in range(0, height, ROWS_PER_BLOCK):
        rows = half[top:top + ROWS_PER_BLOCK, :, ::-1].transpose(0, 2, 1)
        packed = _zip_block(rows.tobytes())
        blocks.append(struct.pack('<ii', top, len(packed)) + packed)
    offset, table = len(header) + 8 * len(blocks), []
    for block in blocks:
        table.append(offset)
        offset += len(block)
    return header + struct.pack(f'<{len(table)}Q', *table) + b''.join(blocks)


def _raw_pixels(cubemap, folder):
    if cubemap.image_data:
        return bytes(cubemap.image_data)
    stream = cubemap.m_StreamData
    with open(folder / Path(stream.path).name, 'rb') as source:
        source.seek(stream.offset)
        return source.read(stream.size)


def _faces(cubemap, folder):
    """Decode the first mip of all six faces, or None for formats that no probe uses."""
    size, layout, data = cubemap.m_Width, int(cubemap.m_TextureFormat), _raw_pixels(cubemap, folder)
    if layout == HALF_RGBA:
        return np.frombuffer(data, '<f2').reshape(6 * size, size, 4)[..., :3]
    if layout != BC6H:
        return None
    from urp_bc6h import BLOCK_BYTES, decode
    stride, first = len(data) // 6, (size // 4) ** 2 * BLOCK_BYTES
    return np.concatenate([decode(data[face * stride:face * stride + first], size, size) for face in range(6)])


def matches(pixels, clipped):
    """Tell whether the exported 8-bit image is a clipped copy of these pixels."""
    if pixels is None or pixels.shape != clipped.shape:
        return False
    return float(np.abs(np.clip(pixels, 0, 1) * 255 - clipped).mean()) < CLIPPED_TOLERANCE


def find_original(name, clipped, scene_index, load):
    """Look in the scene's own file first, then in the files loaded before it."""
    for index in range(scene_index, -1, -1):
        pixels = load(index).get(name)
        if matches(pixels, clipped):
            return pixels
    return None


def original_probes(folder, scene_index):
    """Return {name: strip of six faces} for the scene's own asset file."""
    import UnityPy
    path = folder / f'sharedassets{scene_index}.assets'
    result = {}
    for item in UnityPy.load(str(path)).objects if path.is_file() else ():
        if item.type.name != 'Cubemap':
            continue
        cubemap = item.read()
        faces = _faces(cubemap, folder)
        if faces is not None:
            result[cubemap.m_Name] = faces.astype(np.float32)
    return result


def scene_probes(text):
    """Return {probe component: (cubemap GUID, multiplier, box volume)} from an untouched scene."""
    components, links = {}, {}
    for kind, key, body in DOCUMENT.findall(text):
        owner = re.search(r'm_GameObject: \{fileID: (-?\d+)', body)
        baked = BAKED.search(body)
        if kind == '215' and owner:
            size = re.search(r'm_BoxSize: \{x: (\S+), y: (\S+), z: (\S+)\}', body)
            components[owner[1]] = (key, float(np.prod([float(edge) for edge in size.groups()])))
        if kind == '114' and owner and baked:
            links[owner[1]] = (baked[1], float(re.search(r'lighting:\n\s+multiplier: (\S+)', body)[1]))
    return {components[owner][0]: (*link, components[owner][1]) for owner, link in links.items() if owner in components}


def bind_probes(text, probes):
    """Point URP's own probe component at the cubemap; small boxes win over the large ones around them."""
    order = {key: rank for rank, key in enumerate(sorted(probes, key=lambda key: -probes[key][2]), 1)}
    pending = set(probes)

    def bind(match):
        key = match[2]
        if match[1] != '215' or key not in probes:
            return match[0]
        guid, multiplier, _ = probes[key]
        document = match[0]
        for field, value in (('m_Mode', CUSTOM_MODE), ('m_IntensityMultiplier', format(multiplier, 'g')), ('m_Importance', order[key]),
                             ('m_CustomBakedTexture', f'{{fileID: 8900000, guid: {guid}, type: 3}}')):
            document, count = re.subn(rf'(?m)^  {field}: .*$', f'  {field}: {value}', document)
            if count != 1:
                raise ValueError(f'ReflectionProbe {key}: {field} found {count} times')
        pending.discard(key)
        return document

    return DOCUMENT.sub(bind, text), sorted(pending)


def hdr_meta(text):
    """Turn the PNG importer settings into linear, roughness-filtered cubemap settings."""
    for field, value in META_CHANGES.items():
        text, count = re.subn(rf'(?m)^(\s+){field}: \d+$', rf'\g<1>{field}: {value}', text)
        if count != 1:
            raise ValueError(f'{field} found {count} times in the cubemap importer')
    return text


def _write_bytes(path, data, changes):
    if path.is_file() and path.read_bytes() == data:
        return
    changes.changed.append(str(path.relative_to(changes.root)))
    if not changes.check:
        path.write_bytes(data)


def _replace_texture(assets, clean, stem, pixels, changes):
    target = assets / CUBEMAPS / f'{stem}.exr'
    _write_bytes(target, exr(pixels * EXPOSURE), changes)
    changes.write(target.with_suffix('.exr.meta'), hdr_meta((clean / CUBEMAPS / f'{stem}.png.meta').read_text()))
    for old in (target.with_suffix('.png'), target.with_suffix('.png.meta')):
        if old.is_file():
            changes.changed.append(str(old.relative_to(changes.root)))
            if not changes.check:
                old.unlink()


def convert(clean, project, original, changes):
    """Convert every scene of the build and return one report row per probe."""
    assets, source = project / 'Assets', clean / 'Assets'
    stems = {re.search(r'guid: (\w+)', path.read_text())[1]: path.name[:-len('.png.meta')]
             for path in (source / CUBEMAPS).glob('*.png.meta')}
    scenes = re.findall(r'path: (Assets/.*\.unity)', (clean / 'ProjectSettings/EditorBuildSettings.asset').read_text())
    load = lru_cache(maxsize=None)(lambda index: original_probes(original, index))
    rows = []
    for index, scene in enumerate(scenes):
        probes = scene_probes((clean / scene).read_text(errors='replace'))
        if not probes:
            continue
        for key, (guid, multiplier, _) in probes.items():
            stem = stems[guid]
            clipped = np.asarray(Image.open(source / CUBEMAPS / f'{stem}.png').convert('RGB'), np.float32)
            pixels = find_original(re.sub(r'_\d+$', '', stem), clipped, index, load)
            row = {'scene': Path(scene).stem, 'probe': key, 'texture': stem, 'multiplier': multiplier}
            if pixels is None:
                changes.pending.append(f"{row['scene']}: {stem} has no matching original up to sharedassets{index}")
                continue
            _replace_texture(assets, source, stem, pixels, changes)
            rows.append({**row, 'mean_nits': round(float(pixels.mean()), 2), 'max_nits': round(float(pixels.max()), 2)})
        text, missing = bind_probes((project / scene).read_text(errors='replace'), probes)
        changes.pending += [f'{Path(scene).stem}: probe component {key} missing' for key in missing]
        changes.write(project / scene, text)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--clean', type=Path, default=ROOT / 'generated/hdrp-clean')
    parser.add_argument('--project', type=Path, default=ROOT / 'generated/unity_project')
    parser.add_argument('--original', type=Path, default=ROOT / 'original/I Am Fish/IAmFish_Data')
    parser.add_argument('--report', type=Path, default=ROOT / 'generated/reflection-probe-report.json')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    for folder in (args.clean / 'Assets', args.project / 'Assets', args.original):
        if not folder.is_dir():
            parser.error(f'missing directory: {folder}')
    changes = Changes(args.project, args.check)
    rows = convert(args.clean, args.project, args.original, changes)
    args.report.write_text(json.dumps({'probes': rows, 'changed': changes.changed, 'pending': changes.pending}, indent=1))
    print(f'{len(rows)} probes, {len(changes.changed)} files changed, {len(changes.pending)} pending; report: {args.report}')
    return 1 if changes.pending or (args.check and changes.changed) else 0


if __name__ == '__main__':
    sys.exit(main())
