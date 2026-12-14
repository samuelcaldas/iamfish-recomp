#!/usr/bin/env python3
"""Report authored HDRP environment overrides attached to audited scene profiles.

Run the URP migration audit first. The report records source parameter values and
whether each was overridden; it does not claim that URP renders these effects.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TYPES = {"HDRP Fog", "VisualEnvironment", "PhysicallyBasedSky", "HDRI Sky", "Gradient Sky"}
PARAM = re.compile(r"(?m)^  ([A-Za-z_][A-Za-z_0-9]*):\s*\n(?P<body>(?:    .*\n)+)")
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


def inventory(audit: dict, assets: Path) -> dict:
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
    args = parser.parse_args()
    try:
        report = inventory(json.loads(args.audit_report.read_text()), args.project_dir / 'Assets')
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
