#!/usr/bin/env python3
"""Audit the migrated transparent eye-lens materials used by the fish.

Run after project preparation: python3 scripts/audit_urp_eye_gloss.py [--project-dir PATH]
The lens shader and fixed-function blend state must agree with URP alpha mode.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

from urp_conversion import SHADERS
from migrate_hdrp_to_urp import _property_scalar

ROOT = Path(__file__).resolve().parent.parent
LENS_GUID = SHADERS['Lens']
MATERIALS = ('eye_gloss.mat', 'ege_gloss.mat')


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
        if not shader or shader.group(1).lower() != LENS_GUID:
            issues.append(f'{path}: expected URP lens shader')
        for prop, expected in (('_Surface', 1), ('_SrcBlend', 5), ('_DstBlend', 10), ('_ZWrite', 0)):
            val = _property_scalar(lines, 'm_Floats', prop)
            try:
                matches = val is not None and float(val) == expected
            except ValueError:
                matches = False
            if not matches:
                issues.append(f'{path}: {prop}={val!r}, expected {expected}')
        blend = _property_scalar(lines, 'm_Floats', '_Blend')
        if blend is not None:
            try:
                matches = float(blend) == 0
            except ValueError:
                matches = False
            if not matches:
                issues.append(f'{path}: _Blend={blend!r}, expected 0 (alpha)')
        keywords = re.search(r'(?ms)^  m_ShaderKeywords:(.*?)(?=^  \w|\Z)', text)
        words = set(keywords.group(1).split()) if keywords else set()
        if '_SURFACE_TYPE_TRANSPARENT' not in words or '_ALPHAPREMULTIPLY_ON' in words:
            issues.append(f'{path}: incompatible transparent shader keywords')
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-dir', type=Path, default=ROOT / 'generated' / 'unity_project')
    args = parser.parse_args()
    issues = audit(args.project_dir)
    for issue in issues:
        print(issue)
    print(f'[audit_urp_eye_gloss] materials={len(MATERIALS)} issues={len(issues)}')
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
