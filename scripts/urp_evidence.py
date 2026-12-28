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


TRANSITION_MIDPOINTS = {
    'Dissolve': [128] * 4, 'WipeRight': [255, 0, 255, 0], 'WipeLeft': [0, 255, 0, 255],
    'WipeUp': [255, 255, 0, 0], 'WipeDown': [0, 0, 255, 255],
}


def transition_matches(name, pixels):
    """Check linear black-to-white readbacks, bottom row first, against the expected wipe."""
    if name not in TRANSITION_MIDPOINTS or not isinstance(pixels, dict):
        return False
    expected = {'start': [0] * 4, 'middle': TRANSITION_MIDPOINTS[name], 'end': [255] * 4}
    return all(isinstance(pixels.get(key), list) and len(pixels[key]) == 4 and
               all(type(v) is int and 0 <= v <= 255 and abs(v - ref) <= 1
                   for v, ref in zip(pixels[key], values)) for key, values in expected.items())


def capture_status(name, context):
    """Reject captures taken while the previous scene is still being presented."""
    if not isinstance(context, dict) or context.get('scene') != name:
        return 'missing_context'
    if context.get('cameraScene') != name:
        return 'wrong_camera'
    if context.get('stable') is not True:
        return 'unstable'
    if name.endswith('_Master') and context.get('menuVisible') is not False:
        return 'menu_overlay'
    return 'pending_review'


def scene_frame(path):
    """Read the Unity camera trace next to a capture without approving it."""
    record = frame(path)
    if record['status'] != 'pending_review':
        return record
    trace = path.with_suffix('.json')
    try:
        context = json.loads(trace.read_text()) if trace.is_file() else None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {**record, 'status': 'invalid_context'}
    return {**record, 'context': context, 'status': capture_status(path.stem, context)}


def pass_gaps(script, required_resources, trace):
    """Return missing proof fields for one rendering-pass candidate."""
    if not isinstance(trace, dict):
        return ['trace']
    gaps = []
    if trace.get('script') != script:
        gaps.append('script')
    if trace.get('active') is not True:
        gaps.append('activation')
    if not trace.get('producer'):
        gaps.append('producer')
    if not isinstance(trace.get('before'), int) or not isinstance(trace.get('after'), int) or trace['before'] >= trace['after']:
        gaps.append('execution_order')
    produced = set(trace.get('produced', []))
    sampled = set(trace.get('sampled', []))
    for resource in required_resources:
        if resource not in produced:
            gaps.append('produced:' + resource)
        if resource not in sampled:
            gaps.append('sampled:' + resource)
    if not trace.get('consumer'):
        gaps.append('consumer')
    return gaps


def volume_verified(row, trace):
    """Return true only when a mapped Volume field is active and observed by URP."""
    if not isinstance(row, dict) or not isinstance(trace, dict):
        return False
    return (row.get('mapped_unverified') is True and trace.get('active') is True and
            trace.get('type') == row.get('type') and bool(trace.get('compared')) and
            set(trace.get('compared', [])) <= set(trace.get('consumed', [])))


def manifest(binary, captures, expected):
    evidence = {'settings_sha256': fingerprint(binary), 'scenes': {}}
    for name in expected:
        evidence['scenes'][name] = scene_frame(captures / (name + '.png'))
    write_changed(captures / 'manifest.json', json.dumps(evidence, indent=2))
    return evidence
