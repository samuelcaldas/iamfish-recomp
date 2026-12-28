#!/usr/bin/env python3
"""Report authored HDRP environment overrides attached to audited scene profiles.

Run the URP migration audit first. Compare --project-dir against --reference
(checksummed HDRP v2) using --audit-report. No environment variables required.
Writes --report (generated/urp-environment-inventory.json by default). A field
read by the renderer feature does not prove that the effect renders correctly.
Example: python3 scripts/inventory_urp_environment.py --audit-report generated/urp-audit-report.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import urp_reference
from urp_conversion import resolve_texture
from urp_environment import VOLUMES, SOURCE

ROOT = Path(__file__).resolve().parent.parent
TYPES = {
    'HDRP Fog': 'IamFishHeightFog', 'VisualEnvironment': 'IamFishEnvironment',
    'PhysicallyBasedSky': 'IamFishAtmosphere', 'HDRI Sky': 'IamFishHdri',
    'Gradient Sky': 'IamFishGradient', 'IndirectLightingController': 'IamFishIndirect',
    'HDShadowSettings': 'IamFishShadow', 'HDRP Screen Space Reflection': 'IamFishReflection',
    'HDRP Screen Space Refraction': 'IamFishRefraction',
}
MANAGED = {name: set(fields) for name, _, fields in VOLUMES.values()}
MANAGED['IamFishHeightFog'] = set(re.findall(r'public \w+Parameter (\w+) = ', (SOURCE / 'IamFishHeightFog.cs').read_text()))
PARAM = re.compile(r"(?m)^  ([A-Za-z_][A-Za-z_0-9]*):[ \t]*\n(?P<body>(?:    [^\n]*(?:\n|$))+)")
OVERRIDE = re.compile(r"(?m)^    m_OverrideState:\s*(\d+)\s*$")
VALUE = re.compile(r"(?m)^    m_Value:\s*(.*?)\s*$")
VOLUME_GUID = '172515602e62fb746b5d573b38a5fe58'
DOC = re.compile(r'(?ms)^--- !u!114 &(\d+)\nMonoBehaviour:\n(.*?)(?=^--- !u!|\Z)')
PROFILE = re.compile(r'(?m)^  sharedProfile: \{fileID: 11400000, guid: ([0-9a-f]{32}), type: 2\}')


def parameters(text: str) -> dict[str, dict[str, object]]:
    result = {}
    for match in PARAM.finditer(text):
        state, value = OVERRIDE.search(match['body']), VALUE.search(match['body'])
        if state and value:
            result[match.group(1)] = {'override': state.group(1) == '1', 'value': value.group(1)}
    return result


def _renderer_reads(assets):
    path = assets / 'IamFish/ExperimentalFog/IamFishHeightFogFeature.cs'
    code = re.sub(r'(?s)/\*.*?\*/|//[^\n]*', '', path.read_text() if path.is_file() else '')
    declarations = re.findall(r'var (\w+) = stack.GetComponent<(\w+)>\(\)', code)
    return {kind: set(re.findall(rf'\b{name}\.(\w+)\.value\b', code)) for name, kind in declarations}


def _different(source, target, reference, assets):
    if not source or not target or source['override'] != target['override']:
        return True
    if not source['override']:
        return False
    return resolve_texture(source['value'], reference, assets) != target['value']


def _compare(record, source, reference, assets, reads):
    kind = TYPES[record['type']]
    fields = parameters(source['text'])
    active = bool(re.search(r'(?m)^  active: 1\s*$', source['text']))
    overridden = {name for name, item in fields.items() if active and item['override']}
    managed = MANAGED[kind]
    names = managed & (fields.keys() | record['parameters'].keys())
    differences = {key for key in names if _different(fields.get(key), record['parameters'].get(key), reference, assets)}
    if active != record['active']:
        differences.add('active')
    record.update(source_type=source['type'], source_active=active, source_parameters=fields,
                  unmanaged_overrides=sorted(overridden - managed), differences=sorted(differences),
                  unread_overrides=sorted((overridden & managed) - reads.get(kind, set())))


def _check_reference(record, reference, assets, reads, errors):
    asset = record['asset']
    source = reference['volumes'].get(asset)
    if not source:
        errors.append(f'missing source: {asset}')
        return
    if source['type'] != record['type'].removeprefix('HDRP ').replace(' ', ''):
        errors.append(f'source type mismatch: {asset}')
        return
    _compare(record, source, reference, assets, reads)
    if record['differences']:
        errors.append(f"{asset}: changed Volume fields: {', '.join(record['differences'])}")


def inventory(audit: dict, assets: Path, reference: dict | None = None) -> dict:
    """Index audited profiles by scene, optionally reporting source and renderer differences."""
    reads = _renderer_reads(assets) if reference is not None else {}
    scenes = {item['scene']: {'scene': item['scene'], 'profiles': [], 'render_settings': {}, 'urp_volumes': []}
              for item in audit['scene_inventory']}
    errors = []
    for name in ('missing_profiles', 'missing_components'):
        errors.extend(f'audit {name}: {entry}' for entry in audit['volume_profile_audit'].get(name, []))
    for scene, record in scenes.items():
        path = assets / scene
        if not path.is_file():
            errors.append(f'missing scene: {scene}')
            continue
        txt = path.read_text(encoding='utf-8', errors='replace')
        for doc in DOC.finditer(txt):
            body = doc.group(2)
            if VOLUME_GUID not in body:
                continue
            profile = PROFILE.search(body)
            def field(name: str) -> str | None:
                match = re.search(rf'(?m)^  {name}:\s*(.*?)\s*$', body)
                return match.group(1) if match else None
            record['urp_volumes'].append({
                'file_id': doc.group(1), 'game_object': field('m_GameObject'),
                'enabled': field('m_Enabled'), 'is_global': field('isGlobal'),
                'priority': field('priority'), 'weight': field('weight'),
                'blend_distance': field('blendDistance'),
                'profile_guid': profile.group(1) if profile else None,
            })
        for key in ('m_Fog', 'm_FogColor', 'm_FogMode', 'm_FogDensity',
                    'm_LinearFogStart', 'm_LinearFogEnd', 'm_AmbientMode', 'm_SkyboxMaterial'):
            matches = re.findall(rf'(?m)^  {key}:\s*(.*?)\s*$', txt)
            if len(matches) != 1:
                errors.append(f'{scene}: expected one {key}, found {len(matches)}')
            else:
                record['render_settings'][key] = matches[0]
    for profile in audit['volume_profile_audit']['profiles']:
        components = []
        for comp in profile['components']:
            if comp['type'] not in TYPES:
                continue
            path = assets / comp['asset']
            if not path.is_file():
                errors.append(f"missing component: {comp['asset']}")
                continue
            txt = path.read_text(encoding='utf-8', errors='replace')
            fields = parameters(txt)
            if not fields:
                errors.append(f"no parameters: {comp['asset']}")
            components.append({'asset': comp['asset'], 'type': comp['type'],
                               'active': bool(re.search(r'(?m)^  active: 1\s*$', txt)),
                               'parameters': fields})
            if reference is not None:
                _check_reference(components[-1], reference, assets, reads, errors)
        if components:
            meta_path = assets / (profile['profile'] + '.meta')
            meta = meta_path.read_text(encoding='utf-8', errors='replace') if meta_path.is_file() else ''
            guid = re.search(r'(?m)^guid: ([0-9a-f]{32})\s*$', meta)
            if not guid:
                errors.append(f"missing profile GUID: {profile['profile']}")
            for scene in profile['scenes']:
                if scene not in scenes:
                    errors.append(f"unknown scene {scene} in {profile['profile']}")
                    continue
                profile_guid = guid.group(1) if guid else None
                volumes = [v['file_id'] for v in scenes[scene]['urp_volumes']
                           if v['profile_guid'] == profile_guid and profile_guid]
                scenes[scene]['profiles'].append({'asset': profile['profile'], 'guid': profile_guid,
                                                  'urp_volume_file_ids': volumes, 'components': components})
    return {'scenes': list(scenes.values()), 'errors': errors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-dir', type=Path, default=ROOT / 'generated/unity_project')
    parser.add_argument('--audit-report', type=Path, default=ROOT / 'generated/urp-audit-report.json')
    parser.add_argument('--report', type=Path, default=ROOT / 'generated/urp-environment-inventory.json')
    parser.add_argument('--reference', type=Path, default=urp_reference.DEFAULT)
    args = parser.parse_args()
    try:
        reference = urp_reference.load(args.reference)
        if reference['version'] not in (2, 3, 4):
            raise ValueError('environment comparison requires a v2 or newer HDRP reference')
        report = inventory(json.loads(args.audit_report.read_text()), args.project_dir / 'Assets', reference)
    except (OSError, KeyError, ValueError) as exc:
        print(f'environment inventory failed: {exc}')
        return 1
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    count = sum(len(profile['components']) for scene in report['scenes'] for profile in scene['profiles'])
    print(f"environment inventory: scenes={len(report['scenes'])} associations={count} errors={len(report['errors'])} -> {args.report}")
    for error in report['errors']:
        print(f'  {error}')
    return bool(report['errors'])


if __name__ == '__main__':
    raise SystemExit(main())
