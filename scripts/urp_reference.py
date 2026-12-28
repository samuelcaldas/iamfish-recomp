"""Seal an independent AssetRipper export. Never write to either Unity project."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from urp_camera_identity import OWNER, camera_links
from urp_exposure import light_scripts
from urp_io import write_changed

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / 'generated/hdrp-reference-v4.json'
GUID = re.compile(r'(?m)^guid: ([0-9a-f]{32})$')
SCRIPT = re.compile(r'(?m)^  m_Script: \{fileID: 11500000, guid: ([a-f0-9]{32}), type: 3\}$')
MASK = re.compile(r'(?m)^  (?:volumeLayerMask|m_VolumeLayerMask):\n    serializedVersion: \d+\n    m_Bits: (-?\d+)')


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def load(path):
    envelope = json.loads(path.read_text())
    if digest(envelope['data']) != envelope['sha256'] or envelope['data']['version'] not in (1, 2, 3, 4):
        raise ValueError('Invalid HDRP reference checksum or version')
    return envelope['data']


def scene_data(text, camera_guid):
    cameras, masks, lights = {}, {}, {}
    components = []
    for doc in text.split('\n--- !u!')[1:]:
        kind, _, rest = doc.partition(' &')
        if kind not in ('20', '114', '108'):
            continue
        owner = OWNER.search(rest)
        if not owner:
            continue
        key = owner[1]
        if kind == '20':
            cameras[key] = rest.partition('\n')[0]
        elif kind == '108':
            intensity = re.search(r'(?m)^  m_Intensity: (.+)$', rest)
            if intensity:
                lights[key] = intensity[1]
        elif camera_guid in rest:
            script, bits = SCRIPT.search(rest), MASK.search(rest)
            if script and script[1] == camera_guid and bits:
                components.append(dict(owner=key, file_id=rest.partition('\n')[0], mask=int(bits[1]), enabled='  m_Enabled: 1\n' in rest))
                masks[key] = int(bits[1])
    enabled_masks = {}
    for row in components:
        if not row['enabled']:
            continue
        enabled_masks.setdefault(row['owner'], set()).add(row['mask'])
    camera_masks = {key: next(iter(values)) if len(values) == 1 else None
                    for key, values in enabled_masks.items()}
    return {'components': components, 'cameras': {key: camera_masks.get(key) for key in cameras},
            'camera_links': camera_links(text, cameras), 'lights': lights,
            'light_scripts': light_scripts(text)}


def capture(source, output):
    if output.exists() or output.is_relative_to(source):
        raise ValueError('Choose a new reference outside the clean project')
    assets = source / 'Assets'
    guid_paths = {}
    camera_guid = None
    for meta in assets.rglob('*.meta'):
        match = GUID.search(meta.read_text(errors='replace'))
        if match:
            guid_paths[match[1]] = str(meta.relative_to(assets))
            if meta.name == 'HDAdditionalCameraData.cs.meta':
                camera_guid = match[1]
    if not camera_guid:
        raise ValueError('Clean HDRP camera script missing')
    scenes = {str(p.relative_to(assets)): scene_data(p.read_text(), camera_guid)
              for p in (assets / 'Scenes').rglob('*.unity')}
    materials = {str(p.relative_to(assets)): p.read_text() for p in assets.rglob('*.mat')}
    if len(scenes) != 21 or not materials:
        raise ValueError('Incomplete HDRP extraction')
    volumes = {}
    for path in (assets / 'MonoBehaviour').glob('*.asset'):
        raw = path.read_bytes()
        if not raw.startswith(b'%YAML'):
            continue
        text = raw.decode()
        script = SCRIPT.search(text)
        meta = guid_paths.get(script[1], '') if script else ''
        if '/Unity.RenderPipelines.HighDefinition.Runtime/' in meta:
            volumes[str(path.relative_to(assets))] = {'type': Path(meta).name.split('.')[0], 'text': text}
    data = dict(version=4, scenes=scenes, volumes=volumes, materials=materials, guid_paths=guid_paths)
    write_changed(output, json.dumps(dict(data=data, sha256=digest(data))))
    output.chmod(0o444)
    print(len(materials), 'materials,', sum(len(s['cameras']) for s in scenes.values()), 'cameras')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, default=DEFAULT)
    args = parser.parse_args()
    capture(args.source.resolve(), args.output.resolve())
