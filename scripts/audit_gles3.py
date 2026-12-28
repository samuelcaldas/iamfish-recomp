#!/usr/bin/env python3
"""Static GLES 3.0 audit of every URP shader family and of the project's material use.

Counts, per family and per pass, the textures each stage binds (the shader's own plus the URP
library's lightmap, shadow, depth and reflection inputs), vertex texture fetches, compute and
storage use, geometry and tessellation, and the uniform budget. Families are ranked by the
materials that use them. Hard issues that are not on the allow-list fail the run.
No Unity run is needed: shader text comes from scripts/urp_conversion.py.

Args:    --assets DIR        migrated project Assets (default generated/unity_project/Assets);
                             a missing default skips the material counts
         --urp-package DIR   URP 10.5 package, read for the built-in Lit and Terrain/Lit inputs
         --allowlist FILE    documented exceptions (default scripts/gles3_allowlist.json)
         --output FILE       report (default generated/gles3-audit.json)
Env:     IAMFISH_URP_PACKAGE optional default for --urp-package
Output:  the JSON report; prints its path and each open hard issue. Exit 1 if a hard issue is
         not allow-listed, or an allow-list entry matches nothing (stale).
Example: .venv/bin/python scripts/audit_gles3.py --assets generated/unity_project/Assets
"""
import argparse
import json
import os
import sys
from pathlib import Path

import gles3_inventory as inventory
import gles3_rules as rules
import gles3_shader_parse as parse
import iamfish_storage as storage
from urp_conversion import LIT, SHADERS, TERRAIN_LIT, shader_source

REPO = Path(__file__).resolve().parents[1]
DEFAULT_ASSETS = REPO / 'generated/unity_project/Assets'
DEFAULT_ALLOWLIST = REPO / 'scripts/gles3_allowlist.json'
DEFAULT_OUTPUT = REPO / 'generated/gles3-audit.json'
HEIGHT_FOG = REPO / 'scripts/urp_fog/IamFishHeightFog.shader'
CSHARP_SOURCE = REPO / 'scripts/urp_fog'
GAME_SCRIPTS = ('IamFish', 'Scripts')
URP_BUILTIN_SHADERS = inventory.URP_BUILTIN_SHADERS
URP_PACKAGE = 'cache/unity/2020.3.9f1/de8b516596ea/Library/PackageCache/com.unity.render-pipelines.universal@10.5.0'
ASSUMPTIONS = [
    'Texture units count distinct texture objects. Unity GLES3 combines each texture with its sampler, so a shared sampler saves nothing.',
    'Worst case: lightmaps, directional lightmaps and shadow masks are treated as reachable in every lit pass.',
    'Additional-light shadows are off in URP_PipelineAsset (m_AdditionalLightShadowsSupported: 0), so _AdditionalLightsShadowmapTexture is not counted.',
    'Mobile GLES3 has 16 visible additional lights (URP ShaderLibrary/Input.hlsl); the uniform check uses that count.',
    'Limits are OpenGL ES 3.0 minimums. Real devices report more; a device-specific value needs a probe on that device.',
    'URP/Lit and Terrain/Lit are read from the package with its includes inlined; every #if branch counts, so their texture counts are upper bounds.',
    'The ES 3.0 feature checks read each family\'s own text, not URP\'s library code, which the shader gate compiles for GLES3.',
]


def family_map():
    """Shader GUID to family name, for the generated families and URP's built-in shaders."""
    guids = {guid: name for name, guid in SHADERS.items()}
    guids[LIT] = 'UrpLit'
    guids[TERRAIN_LIT] = 'UrpTerrainLit'
    return guids


def stage_worst(shader, stage):
    """Largest texture set of one stage over the drawn programs that have that entry point."""
    best, undeclared = {'total': 0, 'names': [], 'user': [], 'urp': []}, set()
    for program in shader.programs:
        entries = program.vertex_entries if stage == 'vertex' else program.fragment_entries
        if not entries or program.excluded:
            continue
        found = parse.stage_textures(program, stage, shader.declared)
        undeclared |= set(found['undeclared'])
        if found['total'] > best['total']:
            best = {'total': found['total'], 'names': list(dict.fromkeys(found['user'] + found['urp'])),
                    'user': found['user'], 'urp': found['urp']}
    return best, undeclared


def analyse_shader(name, text, api_text=None):
    """Parse one shader text into its worst-case stage counts, per-pass rows and uniform slots."""
    shader = parse.parse(name, text)
    fragment, undeclared = stage_worst(shader, 'fragment')
    vertex, vertex_undeclared = stage_worst(shader, 'vertex')
    worst = {'fragment': fragment, 'vertex': vertex, 'undeclared': sorted(undeclared | vertex_undeclared)}
    passes = [{'pass': p.pass_name or p.light_mode, 'drawn': not p.excluded,
               'fragment': _row(p, 'fragment', shader.declared), 'vertex': _row(p, 'vertex', shader.declared)} for p in shader.programs]
    slots = max((parse.global_slots(p.text) for p in shader.programs if not p.excluded), default=0)
    return worst, passes, slots, text if api_text is None else api_text


def _row(program, stage, declared):
    if not (program.fragment_entries if stage == 'fragment' else program.vertex_entries):
        return None
    found = parse.stage_textures(program, stage, declared)
    return {'total': found['total'], 'user': found['user'], 'urp': found['urp']}


def builtin_analysis(package, name):
    """URP built-in shader read from the package, with its includes inlined; feature checks use the file itself."""
    raw = (package / URP_BUILTIN_SHADERS[name]).read_text(encoding='utf-8', errors='ignore')
    return analyse_shader(name, inventory.expand_includes(package, raw), api_text=raw)


def family_records(package, families):
    """Every family with its analysis, then its issues before material counts are attached."""
    records = []
    for name in sorted(SHADERS):
        text = shader_source(name)
        records.append((name, 'generated', SHADERS[name], analyse_shader(name, text)))
    fog_text = HEIGHT_FOG.read_text()
    records.append(('HeightFog', 'handwritten', None, analyse_shader('HeightFog', fog_text)))
    if package is not None:
        records.append(('UrpLit', 'urp_builtin_upper_bound', LIT, builtin_analysis(package, 'UrpLit')))
        records.append(('UrpTerrainLit', 'urp_builtin_upper_bound', TERRAIN_LIT, builtin_analysis(package, 'UrpTerrainLit')))
    return records


def build_family(name, kind, guid, analysis, materials):
    worst, passes, slots, text = analysis
    counts = materials.get(name, {'materials': 0, 'max_bound_textures': 0})
    family = {'name': name, 'kind': kind, 'shader_guid': guid, **counts,
              'worst': worst, 'passes': passes, 'uniform_user_slots': slots}
    family['issues'] = rules.family_issues(name, text, worst, slots)
    if kind != 'generated' and kind != 'handwritten':
        # URP library code: macro parameters look undeclared, so that check does not apply.
        family['issues'] = [item for item in family['issues'] if item['rule'] != 'undeclared_texture_sample']
    for item in family['issues']:
        item['materials'] = counts['materials']
    return family


def load_allowlist(path):
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding='utf-8')).get('entries', [])


def apply_allowlist(issues, entries):
    """Mark matching issues as allowed; return the entries that matched nothing."""
    used = set()
    for entry in entries:
        key = (entry['rule'], entry['family'])
        for item in issues:
            if (item['rule'], item['family']) == key:
                item['allowed'] = entry['reason']
                used.add(key)
    return [entry for entry in entries if (entry['rule'], entry['family']) not in used]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--assets', type=Path, default=None)
    parser.add_argument('--urp-package', type=Path, default=None)
    parser.add_argument('--allowlist', type=Path, default=DEFAULT_ALLOWLIST)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    assets = args.assets or (DEFAULT_ASSETS if DEFAULT_ASSETS.is_dir() else None)
    if args.assets and not args.assets.is_dir():
        parser.error(f'missing Assets folder: {args.assets}')
    package = args.urp_package or Path(os.environ.get('IAMFISH_URP_PACKAGE') or storage.ROOT / URP_PACKAGE)
    if not package.is_dir():
        print(f'note: URP package not found at {package}; URP/Lit and Terrain/Lit are not audited')
        package = None
    families = family_map()
    materials, project_names = {}, {}
    if assets:
        project_names = inventory.project_shader_names(assets)
        materials = inventory.material_counts(assets, families, project_names)
    by_name = {key: value for key, value in materials.items() if not key.startswith(('unknown:', 'project:'))}
    unmapped = {key: value for key, value in materials.items() if key.startswith(('unknown:', 'project:'))}
    records = [build_family(name, kind, guid, analysis, by_name)
               for name, kind, guid, analysis in family_records(package, families)]
    issues = [item for family in records for item in family['issues']]
    roots = [assets / folder for folder in GAME_SCRIPTS] if assets else [CSHARP_SOURCE]
    for finding in inventory.csharp_findings(roots):
        issues.append({'rule': finding['rule'], 'severity': finding['severity'], 'family': 'csharp',
                       'detail': f"{finding['detail']}; {finding['count']} files, first: {finding['files'][:8]}",
                       'value': finding['count'], 'limit': None, 'materials': 0})
    issues.sort(key=lambda item: (rules.SEVERITY_RANK[item['severity']], -item['materials'], item['family']))
    stale = apply_allowlist(issues, load_allowlist(args.allowlist))
    open_hard = [item for item in issues if item['severity'] == rules.HARD and 'allowed' not in item]
    passed = not open_hard and not stale
    report = {
        'generated_by': 'scripts/audit_gles3.py', 'limits': rules.LIMITS,
        'urp_reserve_slots': rules.URP_RESERVE_SLOTS, 'assumptions': ASSUMPTIONS,
        'inputs': {'assets': str(assets) if assets else None, 'urp_package': str(package) if package else None,
                   'allowlist': str(args.allowlist)},
        'summary': {'families': len(records), 'hard_open': len(open_hard),
                    'hard_allowed': sum(1 for i in issues if i['severity'] == rules.HARD and 'allowed' in i),
                    'warnings': sum(1 for i in issues if i['severity'] == rules.WARNING),
                    'stale_allowlist_entries': len(stale), 'passed': passed},
        'issues': issues, 'stale_allowlist_entries': stale, 'families': records,
        'unmapped_material_shaders': unmapped,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    for item in open_hard:
        print(f"HARD {item['rule']} {item['family']}: {item['detail']}")
    for entry in stale:
        print(f"STALE allow-list entry: {entry['rule']} {entry['family']}")
    print(f"{'PASSED' if passed else 'FAILED'}: {len(records)} families, {len(open_hard)} open hard, "
          f"{report['summary']['warnings']} warnings; report: {args.output}")
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
