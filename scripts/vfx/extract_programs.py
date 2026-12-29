#!/usr/bin/env python3
"""Recover the simulation programs of the original VFX Graph effects.

The compiled effects keep only part of their numbers in the asset. Speeds, spawn shapes and forces that no designer
exposed are inside the compute programs. This writes each program with the names and offsets of its parameters.

Args:    --effect NAME (repeatable; default: all)
Env:     IAMFISH_ORIGINAL_DATA (default: original/I Am Fish/IAmFish_Data), read only
Output:  generated/vfx_programs/<effect>/<system>_<stage>.{dxbc,glsl,txt,json} (txt is the one to read). Derived from the game: never commit it
Needs:   UnityPy (.venv), vkd3d-compiler and spirv-cross on PATH
Example: .venv/bin/python -I scripts/vfx/extract_programs.py --effect vfx_BreadSparkle
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from program_text import readable  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get('IAMFISH_ORIGINAL_DATA') or ROOT / 'original/I Am Fish/IAmFish_Data')
OUTPUT = ROOT / 'generated/vfx_programs'
NAME = re.compile(r'\[(?P<effect>[^\]]+)\] \[(?P<system>[^\]]+)\] (?P<stage>Initialize|Update) Particle')


def run(*command):
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True, check=False)
    if done.returncode:
        print(f'[extract_programs] {command[0]}: {done.stderr.strip()[:200]}', file=sys.stderr)
    return done


def write_program(tree, match):
    variant = tree['variants'][0]
    program = variant['kernels'][0]['variantMap'][0][1]
    folder = OUTPUT / match['effect']
    folder.mkdir(parents=True, exist_ok=True)
    base = folder / f"{match['system']}_{match['stage']}".replace(' ', '_')
    dxbc, spirv = base.with_suffix('.dxbc'), base.with_suffix('.spv')
    dxbc.write_bytes(bytes(program['code']))
    details = {key: value for key, value in program.items() if key != 'code'}
    base.with_suffix('.json').write_text(json.dumps(
        {'program': details, 'constant_buffers': variant['constantBuffers']}, indent=1, default=str))
    if run('vkd3d-compiler', '-x', 'dxbc-tpf', '-b', 'spirv-binary', '-o', spirv, dxbc).returncode == 0:
        glsl = run('spirv-cross', spirv, '--version', '450').stdout
        base.with_suffix('.glsl').write_text(glsl)
        base.with_suffix('.txt').write_text(readable(glsl, variant['constantBuffers']))
        spirv.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--effect', action='append')
    wanted = parser.parse_args().effect
    import UnityPy
    count = 0
    for path in sorted(DATA.glob('sharedassets*.assets')) + [DATA / 'resources.assets']:
        for item in UnityPy.load(str(path)).objects:
            if item.type.name != 'ComputeShader':
                continue
            tree = item.read_typetree()
            match = NAME.match(tree['m_Name'])
            if match and (not wanted or match['effect'] in wanted):
                write_program(tree, match)
                count += 1
    print(f'[extract_programs] {count} programs in {OUTPUT}')
    return int(count == 0)


if __name__ == '__main__':
    sys.exit(main())
