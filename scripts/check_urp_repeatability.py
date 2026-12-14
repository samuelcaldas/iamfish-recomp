#!/usr/bin/env python3
"""Run preparation, conversion and headless Editor setup twice and compare Unity files."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from urp_io import write_changed

ROOT = Path(__file__).resolve().parents[1]


def snapshot(root):
    records = {}
    for folder in ('Assets', 'Packages', 'ProjectSettings'):
        tree = root / folder
        if not tree.is_dir():
            raise FileNotFoundError(tree)
        for path in sorted(tree.rglob('*')):
            if path.is_file():
                before = path.stat()
                with path.open('rb') as stream:
                    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                after = path.stat()
                if (after.st_mtime_ns, after.st_size) != (before.st_mtime_ns, before.st_size):
                    raise RuntimeError(f'File changed during hashing: {path}')
                records[str(path.relative_to(root))] = [digest, after.st_mtime_ns]
    return records


def compare(first, second):
    return {key: {'before': first.get(key), 'after': second.get(key)}
            for key in sorted(first.keys() | second.keys()) if first.get(key) != second.get(key)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-dir', type=Path, default=ROOT / 'generated/unity_project')
    parser.add_argument('--prepare-only', action='store_true', help='Diagnostic run without the Editor')
    parser.add_argument('--license-file', type=Path,
                        help='Unity license file forwarded to Gate B when the Editor is configured')
    args = parser.parse_args()
    project = args.project_dir.resolve()
    report = ROOT / 'generated' / ('urp-prepare-repeat.json' if args.prepare_only else 'urp-full-repeat.json')
    first = None
    for number in (1, 2):
        for script, flags in [('prepare_unity_project.py', []), ('migrate_hdrp_to_urp.py', ['--check']),
                              ('verify_unity_compile.py', ['--configure-urp'])]:
            if args.prepare_only and script == 'verify_unity_compile.py':
                continue
            if script == 'verify_unity_compile.py' and args.license_file:
                flags.extend(['--license-file', str(args.license_file.expanduser().resolve())])
            subprocess.run([sys.executable, str(ROOT / 'scripts' / script), '--project-dir', str(project), *flags],
                           cwd=ROOT, check=True)
        current = snapshot(project)
        write_changed(report.with_suffix(f'.{number}.json'), json.dumps(current, sort_keys=True))
        if first is None:
            first = current
    diff = compare(first, current)
    write_changed(report, json.dumps(dict(files=len(current), editor=not args.prepare_only, differences=diff), indent=2))
    print(f'{len(diff)} changed files; report at {report}')
    return int(bool(diff))


if __name__ == '__main__':
    raise SystemExit(main())
