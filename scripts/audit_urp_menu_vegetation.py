#!/usr/bin/env python3
"""Check the known menu plant shader, atlas and alpha clip after migration."""
from __future__ import annotations

import argparse
import re
from pathlib import Path
from migrate_hdrp_to_urp import _properties, _property_scalar, _texture_reference
from urp_conversion import SHADERS

ROOT = Path(__file__).resolve().parent.parent
MATERIALS = ('leafyboiz.mat', 'leafyboiz_orange.mat', 'leafyboiz 1.mat')
ATLAS_SLOT = 'Texture2D_8ED1370B'
ATLAS_GUID = 'faffeffc9d2f2f34faf8387901d20495'


def audit(project_dir: Path) -> list[str]:
    issues: list[str] = []
    for name in MATERIALS:
        path = project_dir / 'Assets' / 'Material' / name
        if not path.is_file():
            issues.append(f'{path}: missing material')
            continue
        text = path.read_text(encoding='utf-8', errors='replace')
        lines = text.splitlines()
        shader = re.search(r'(?m)^  m_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})', text)
        if not shader or shader.group(1).lower() != SHADERS['Tree']:
            issues.append(f'{path}: shader is not IAmFish/Tree')
        tex = _properties(lines, 'm_TexEnvs')
        ref = _texture_reference(lines, tex[ATLAS_SLOT]) if ATLAS_SLOT in tex else ''
        if not ref or ATLAS_GUID not in ref.lower():
            issues.append(f'{path}: {ATLAS_SLOT} does not reference expected atlas')
        for key, value in (('_Surface', '0'), ('_AlphaClip', '1')):
            raw = _property_scalar(lines, 'm_Floats', key)
            try:
                valid = raw is not None and float(raw) == float(value)
            except ValueError:
                valid = False
            if not valid:
                issues.append(f'{path}: {key}={raw!r}, expected {value}')
        keywords = re.search(r'(?ms)^  m_ShaderKeywords:(.*?)(?=^  \w|\Z)', text)
        if not keywords or '_ALPHATEST_ON' not in keywords.group(1).split():
            issues.append(f'{path}: alpha test keyword missing')
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-dir', type=Path, default=ROOT / 'generated' / 'unity_project')
    args = parser.parse_args()
    issues = audit(args.project_dir)
    for issue in issues:
        print(issue)
    print(f'[audit_urp_menu_vegetation] materials={len(MATERIALS)} issues={len(issues)}')
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
