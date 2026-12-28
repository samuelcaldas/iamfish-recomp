"""Resolve conflicting HDRP masks only through reciprocal Camera and GameObject links."""
import re
from collections import defaultdict

DOCUMENT = re.compile(r'\n--- !u!(1|20) &(-?\d+)\n')
COMPONENT = re.compile(r'(?m)^  - component: \{fileID: (-?\d+)\}$')
OWNER = re.compile(r'(?m)^  m_GameObject: \{fileID: (-?\d+)\}$')


def _documents(text, owners):
    # A scene can exceed 300 MB. Only materialize documents needed by camera owners.
    for header in DOCUMENT.finditer(text):
        if header[1] == '1' and header[2] not in owners:
            continue
        end = text.find('\n--- !u!', header.end())
        yield header[1], header[2], text[header.end():end if end != -1 else None]


def camera_links(text, owners):
    """Index only the requested camera owners, retaining both directions of each link."""
    if not owners:
        return {}
    members, cameras = defaultdict(list), defaultdict(list)
    for kind, key, body in _documents(text, owners):
        if kind == '1':
            members[key].extend(COMPONENT.findall(body))
            continue
        owner = OWNER.search(body)
        if owner and owner[1] in owners:
            cameras[owner[1]].append(key)
    return {key: {'camera_ids': [item for item in cameras[key] if members[key].count(item) == 1],
                  'component_ids': members[key]} for key in owners}


def _identity(source, target, candidates):
    members = source.get('component_ids', [])
    linked = [row['file_id'] for row in candidates if members.count(row['file_id']) == 1]
    return {'source_camera_ids': source.get('camera_ids', []), 'target_camera_ids': target['camera_ids'],
            'linked_data_ids': linked}


def _unique_binding(identity):
    source = identity['source_camera_ids']
    return len(source) == 1 and source == identity['target_camera_ids'] and len(identity['linked_data_ids']) == 1


def _enabled_by_owner(rows):
    enabled = defaultdict(list)
    for row in rows:
        if row.get('enabled', True):
            enabled[row['owner']].append(row)
    return enabled


def source_masks(scene, text):
    """Return selected masks, unresolved owners and structural evidence for conflicting masks."""
    expected = scene.get('cameras', {}).copy()
    enabled = _enabled_by_owner(scene.get('components', []))
    masks = {key: {row['mask'] for row in rows} for key, rows in enabled.items()}
    expected.update({key: next(iter(values)) for key, values in masks.items() if len(values) == 1})
    conflicts = sorted(key for key, values in masks.items() if len(values) > 1)
    targets = camera_links(text, conflicts)
    sources = scene.get('camera_links', {})
    identities = {key: _identity(sources.get(key, {}), targets[key], enabled[key]) for key in conflicts}
    unresolved = _resolve_conflicts(expected, enabled, identities)
    return expected, unresolved, identities


def _resolve_conflicts(expected, enabled, identities):
    unresolved = []
    for key, identity in identities.items():
        expected.pop(key, None)
        if not _unique_binding(identity):
            unresolved.append(key)
            continue
        selected = identity['linked_data_ids'][0]
        expected[key] = next(row['mask'] for row in enabled[key] if row['file_id'] == selected)
    return unresolved
