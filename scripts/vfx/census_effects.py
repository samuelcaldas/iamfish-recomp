#!/usr/bin/env python3
"""List what the game's VFX Graph effects do, from the compiled assets and from every component that uses them.

The editable graphs are gone, but each compiled effect keeps its expressions, values and task inputs. This script
writes them in readable form, and lists the values that scenes and prefabs override (textures, sizes, rates).

Args: --project (default generated/unity_project).
Output: generated/vfx-census.json (effects, components). Exit 1 when more components have no effect than in the
original game (nine dust motes in Flying_2).
Example: python3 scripts/vfx/census_effects.py
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from effect_expressions import readable_effect  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'generated/vfx-census.json'
EMPTY_IN_ORIGINAL = 9
COMPONENT = '!u!2083052967 '
GUID = re.compile(r'guid: (\w{32})')


def guid_names(assets, folders):
    names = {}
    for folder in folders:
        for meta in (assets / folder).rglob('*.meta'):
            match = GUID.search(meta.read_text(errors='replace')[:400])
            if match:
                names[match[1]] = meta.name[:-5]
    return names


def load_object(text):
    return next(iter(yaml.load(text, Loader=getattr(yaml, 'CSafeLoader', yaml.SafeLoader)).values()))


def blocks_of(path):
    """Yield (header, body) of every object in a Unity text file."""
    for part in re.split(r'(?m)^--- ', path.read_text(errors='replace'))[1:]:
        header, _, body = part.partition('\n')
        yield header, body


def overrides_of(component, names):
    values = {}
    for sheet in component['m_PropertySheet'].values():
        for entry in sheet['m_Array']:
            if entry['m_Overridden']:
                value = entry['m_Value']
                named = isinstance(value, dict) and 'guid' in value
                values[entry['m_Name']] = names.get(value['guid'], value['guid']) if named else value
    return values


def components_of(path, effects, names):
    """Return the effect components of one scene or prefab."""
    objects, found = {}, []
    for header, body in blocks_of(path):
        if header.startswith('!u!1 '):
            match = re.search(r'm_Name: (.*)', body)
            objects[header.split('&')[1].split()[0]] = (match[1], 'm_IsActive: 1' in body)
        if header.startswith(COMPONENT):
            found.append(load_object(body))
    rows = []
    for item in found:
        name, active = objects.get(str(item['m_GameObject']['fileID']), ('?', False))
        rows.append({
            'file': path.name, 'object': name, 'active': active, 'enabled': bool(item['m_Enabled']),
            'effect': effects.get(item['m_Asset'].get('guid', ''), 'missing'),
            'initial_event': item['m_InitialEventName'] if item['m_InitialEventNameOverriden'] else None,
            'overrides': overrides_of(item, names)})
    return rows


def census(project):
    assets = project / 'Assets'
    names = guid_names(assets, ('Texture2D', 'Texture3D', 'Mesh', 'Shader', 'ComputeShader'))
    effects = {guid: name[:-6] for guid, name in guid_names(assets, ('VisualEffectAsset',)).items()}
    readable = {}
    for path in sorted((assets / 'VisualEffectAsset').glob('*.asset')):
        readable[path.stem] = readable_effect(load_object(next(blocks_of(path))[1]), names)
    rows = []
    for pattern in ('*.unity', '*.prefab'):
        for path in sorted(assets.rglob(pattern)):
            rows += components_of(path, effects, names)
    return {'effects': readable, 'components': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project', type=Path, default=ROOT / 'generated/unity_project')
    result = census(parser.parse_args().project)
    OUTPUT.write_text(json.dumps(result, indent=1, default=str))
    for name, count in Counter(row['effect'] for row in result['components']).most_common():
        print(f'{count:4} {name}')
    print(f'[census_effects] {OUTPUT}')
    return int(sum(row['effect'] == 'missing' for row in result['components']) > EMPTY_IN_ORIGINAL)


if __name__ == '__main__':
    sys.exit(main())
