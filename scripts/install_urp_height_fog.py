#!/usr/bin/env python3
"""Install experimental URP height fog into a Unity project, explicitly opt in.

This command never registers a renderer feature or remaps profiles by default.
Specify individual HDRP Fog asset paths with --convert to opt them in. Use only
while Unity is stopped. This includes the sky and lighting Volume classes used
by the feature. Full migration uses the same files and configures the renderer.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'urp_fog'
TARGET = 'Assets/IamFish/ExperimentalFog'
HDRP_GUID = '512aa77d8175cea7a89da2135d1a39c1'
FOG_GUID = 'ac15f3179b7c4b208c2eea9cd1b90131'
GUIDS = {'IamFishHeightFog.cs': FOG_GUID,
         'IamFishHeightFogFeature.cs': 'ac15f3179b7c4b208c2eea9cd1b90132',
         'IamFishHeightFog.shader': 'ac15f3179b7c4b208c2eea9cd1b90133',
         'IamFishSky.cs': '9849da350bd44eb39477174c5328dcd8',
         'IamFishSkyModel.cs': '9849da350bd44eb39477174c5328dcd9'}
SCRIPT = re.compile(r'(?m)^(  m_Script: \{fileID: 11500000, guid: )([0-9a-f]{32})(, type: 3\})$')


def prepare_conversion(path: Path) -> str:
    text = path.read_text(encoding='utf-8')
    matches = list(SCRIPT.finditer(text))
    if len(matches) != 1 or matches[0].group(2) not in (HDRP_GUID, FOG_GUID):
        raise ValueError(f'not an HDRP or experimental fog component: {path}')
    return SCRIPT.sub(lambda m: m.group(1) + FOG_GUID + m.group(3), text, count=1)


def install(project: Path, paths: list[Path]) -> tuple[int, int]:
    project = project.resolve(strict=True)
    assets = (project / 'Assets').resolve(strict=True)
    staged = []
    for path in paths:
        path = (project / path).resolve(strict=True)
        if not path.is_relative_to(assets) or path.suffix != '.asset':
            raise ValueError(f'fog asset must be inside project Assets: {path}')
        staged.append((path, prepare_conversion(path)))
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from urp_environment import install as install_environment
    from urp_io import Changes, write_changed
    installed = install_environment(assets, Changes(project, False), profiles=False)
    changed = 0
    for path, updated in staged:
        if path.read_text(encoding='utf-8') != updated:
            write_changed(path, updated)
            changed += 1
    return installed, changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-dir', type=Path, required=True)
    parser.add_argument('--convert', type=Path, action='append', default=[], help='Specific Fog .asset; repeat for each component')
    args = parser.parse_args()
    try:
        installed, converted = install(args.project_dir, args.convert)
    except (OSError, ValueError) as exc:
        print(f'height fog installation failed: {exc}')
        return 1
    print(f'height fog: {installed} assets installed, {converted} profiles remapped; renderer feature must be explicitly added and shader assigned in Unity')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
