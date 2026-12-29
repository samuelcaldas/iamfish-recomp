#!/usr/bin/env python3
"""Import converted reflection probes in a scratch Unity project and compare the result with their EXR sources.

The shaders read what Unity's importer stores, not the EXR. A first conversion had correct files, yet every
imported texel was saturated and whole scenes turned white. The game project is only read.

Args:    --probe STEM (repeatable; default: three probes of different sizes) --set FIELD=VALUE (importer
         override for experiments) --license-file PATH --timeout SECONDS
Env:     none
Inputs:  generated/unity_project/Assets/Cubemap, installed Unity 2020.3.9f1, managed storage root,
         the scratch project that scripts/check_urp_shaders.py creates
Output:  generated/probe-import-report.json, generated/logs/probe_import.log; exit 1 on a mismatch
Needs:   UnityPy and numpy (in .venv), ffmpeg
Example: .venv/bin/python scripts/check_probe_import.py
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import UnityPy

import iamfish_storage as storage
from urp_bc6h import decode

REPO = Path(__file__).resolve().parents[1]
CUBEMAPS = REPO / 'generated/unity_project/Assets/Cubemap'
LOGS = REPO / 'generated/logs'
REPORT = REPO / 'generated/probe-import-report.json'
PROBES = ('ReflectionProbe-0_5', 'ReflectionProbe-0_0', 'ReflectionProbe-4_2')
UnityPy.config.FALLBACK_UNITY_VERSION = '2020.3.9f1'
FOLDER = 'Assets/Probes'
BC6H, TOLERANCE = 24, 0.15


def source_mean(path):
    """Mean of an EXR, decoded by an independent program."""
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(path), '-pix_fmt', 'gbrpf32le', '-f', 'rawvideo', '-'],
                         capture_output=True, check=True).stdout
    return float(np.frombuffer(raw, '<f4').mean())


def imported(library, names, since):
    """Mean brightness and mip count of each cubemap imported after a point in time."""
    found = {}
    for path in (library / 'Artifacts').rglob('*'):
        if not path.is_file() or path.suffix in ('.info', '.resS') or path.stat().st_mtime < since:
            continue
        if not any(name.encode() in path.read_bytes() for name in names):
            continue
        for item in UnityPy.load(str(path)).objects:
            if item.type.name != 'Cubemap':
                continue
            cube = item.read()
            size, data = cube.m_Width, cube.image_data
            if cube.m_StreamData.size:
                stream = path.with_name(path.name + '.resS')
                data = stream.read_bytes()[cube.m_StreamData.offset:][:cube.m_StreamData.size]
            if cube.m_TextureFormat != BC6H:
                raise ValueError(f'{cube.m_Name}: unexpected texture format {cube.m_TextureFormat}')
            face = len(data) // 6
            pixels = [decode(data[side * face:side * face + size * size], size, size) for side in range(6)]
            found[cube.m_Name] = (float(np.mean(np.asarray(pixels, 'f8'))), cube.m_MipCount)
    return found


def prepare(project, names, overrides):
    """Put the probes in the scratch project of check_urp_shaders.py, whose packages are already imported."""
    if not (project / 'Library').is_dir():
        raise SystemExit('run scripts/check_urp_shaders.py once first')
    folder = project / FOLDER
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copy(CUBEMAPS / f'{name}.exr', folder)
        meta = (CUBEMAPS / f'{name}.exr.meta').read_text()
        for field, value in overrides:
            meta = re.sub(rf'(?m)^(\s+){field}: \S+$', rf'\g<1>{field}: {value}', meta, count=1)
        (folder / f'{name}.exr.meta').write_text(meta)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--probe', action='append')
    parser.add_argument('--set', action='append', default=[])
    parser.add_argument('--license-file', type=Path, default=Path.home() / '.local/share/unity3d/Unity/Unity_lic.ulf')
    parser.add_argument('--timeout', type=int, default=900)
    args = parser.parse_args()
    if not args.license_file.is_file():
        parser.error(f'missing Unity license: {args.license_file}')
    names = args.probe or PROBES
    project = storage.check(storage.FAST / 'cache/shader-check')
    prepare(project, names, [item.split('=') for item in args.set])
    command = storage.local_prefix(project, project, LOGS, args.license_file, temp='shader-check') + [
        '/opt/unity/Editor/Unity', '-batchmode', '-nographics', '-quit', '-projectPath', '/work/unity_project',
        '-buildTarget', 'Linux64', '-logFile', '/src/generated/logs/probe_import.log']
    since = time.time() - 1
    status = subprocess.run(command, timeout=args.timeout, check=False).returncode
    found, rows = imported(project / 'Library', names, since), []
    for name in names:
        wanted = source_mean(CUBEMAPS / f'{name}.exr')
        got, mips = found.get(name, (None, 0))
        good = got is not None and mips > 1 and abs(got - wanted) <= TOLERANCE * wanted
        rows.append({'probe': name, 'source_mean': wanted, 'imported_mean': got, 'mips': mips, 'passed': good})
        print(rows[-1])
    REPORT.write_text(json.dumps({'editor_exit': status, 'probes': rows}, indent=1))
    print(REPORT)
    return 0 if status == 0 and all(row['passed'] for row in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
