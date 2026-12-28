"""Bind exported ProBuilder dummy pickers to installed non-HDRP package shaders."""
import re

from urp_reference import GUID

PICKERS = ('FacePicker', 'VertexPicker', 'EdgePicker')
SHADER = re.compile(r'(?m)^  m_Shader: \{fileID: 4800000, guid: ([a-f0-9]{32}), type: 3\}$')


def _guid(shader):
    meta = shader.with_suffix('.shader.meta')
    match = GUID.search(meta.read_text()) if meta.is_file() else None
    return match[1] if match else ''


def _package_shader(assets, name):
    cache = assets.parent / 'Library/PackageCache'
    path = cache / 'com.unity.probuilder@4.5.0/Content/Shader' / (name + '.shader')
    if not path.is_file():
        return ''
    text = path.read_text()
    if f'Shader "Hidden/ProBuilder/{name}"' not in text or 'DummyShaderTextExporter' in text:
        return ''
    return _guid(path)


def _bind(path, assets, stubs, changes):
    original = path.read_text()
    match = SHADER.search(original)
    if not match or match[1] not in stubs:
        return
    name = 'HideVertices' if path.stem == 'InvisibleFace' else path.stem.removesuffix('HDRP')
    if not stubs[match[1]].startswith('Hidden_ProBuilder_' + name):
        return
    target = _package_shader(assets, name)
    if not target:
        changes.pending.append(f'{path.name}: missing ProBuilder package shader {name}')
        return
    changes.write(path, original[:match.start(1)] + target + original[match.end(1):])


def bind_pickers(assets, changes):
    """Keep material identity and tint; replace only matching exported placeholder GUIDs."""
    stubs = {_guid(shader): shader.stem for shader in (assets / 'Shader').glob('Hidden_ProBuilder_*.shader')
             if 'DummyShaderTextExporter' in shader.read_text()}
    names = ['InvisibleFace', *PICKERS, *(name + 'HDRP' for name in PICKERS)]
    for name in names:
        path = assets / 'Resources/materials' / (name + '.mat')
        if path.is_file():
            _bind(path, assets, stubs, changes)
