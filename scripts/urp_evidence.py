"""Tie captured frames to the Unity build with the serialized player settings fingerprint."""
import hashlib
import json
from pathlib import Path

from urp_io import write_changed


def fingerprint(binary):
    settings = binary.parent / (binary.stem + '_Data') / 'globalgamemanagers'
    if not settings.is_file():
        return None
    return hashlib.sha256(settings.read_bytes()).hexdigest()


def frame(path):
    if not path.is_file():
        return {'status': 'missing'}
    raw = path.read_bytes()
    if not raw.startswith(b'\x89PNG\r\n\x1a\n') or len(raw) < 24:
        return {'status': 'invalid'}
    size = [int.from_bytes(raw[n:n+4], 'big') for n in (16, 20)]
    return {'status': 'pending_review' if size == [1280, 720] else 'wrong_size',
            'file': str(path), 'size': size, 'sha256': hashlib.sha256(raw).hexdigest()}


def manifest(binary, captures, expected):
    evidence = {'settings_sha256': fingerprint(binary), 'scenes': {}}
    for name in expected:
        evidence['scenes'][name] = frame(captures / (name + '.png'))
    write_changed(captures / 'manifest.json', json.dumps(evidence, indent=2))
    return evidence
