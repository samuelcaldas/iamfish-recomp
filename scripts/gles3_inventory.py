"""Inventories for the GLES3 audit: material counts per shader family, URP built-in texture
declarations, and C# features that ES 3.0 lacks.

Reads the migrated project (read-only) and the URP 10.5 package sources. Imported by
scripts/audit_gles3.py. Writes nothing.
"""
import os
import re
from pathlib import Path

SHADER_GUID = re.compile(r'm_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})')
BOUND_TEXTURE = re.compile(r'm_Texture:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})')
META_GUID = re.compile(r'(?m)^guid:\s*([0-9a-fA-F]{32})\s*$')
ZERO_GUID = '0' * 32
FLOAT_PROPERTY = re.compile(r'(?m)^\s*(?:- )?(_\w+): ([-+\d.eE]+)\s*$')
SHADER_KEYWORDS = re.compile(r'(?m)^  m_ShaderKeywords: (.*)$')
LAYER_FLAG = re.compile(r'^_ENAB\w*LYR0\d$')  # the layer enables IamFishLayered declares (floats)
URP_INCLUDE = re.compile(r'#include\s+"Packages/com\.unity\.render-pipelines\.universal/([^"]+)"')
URP_BUILTIN_SHADERS = {'UrpLit': 'Shaders/Lit.shader', 'UrpTerrainLit': 'Shaders/Terrain/TerrainLit.shader'}
# (rule, pattern, severity, guard that clears the finding, file filter, detail)
CSHARP_RULES = (
    ('sky_fog_pass_vulkan_only', re.compile(r'GraphicsDeviceType\.Vulkan'), 'hard', re.compile(r'GraphicsDeviceType\.OpenGLES3'),
     re.compile(r'HeightFog'), 'the sky and height-fog pass runs only on Vulkan; the feature is absent on GLES3'),
    ('compute_api', re.compile(r'\bComputeShader\b|\bComputeBuffer\b|\bGraphicsBuffer\b|enableRandomWrite'), 'hard',
     re.compile(r'supportsComputeShaders'), None,
     'compute is not in ES 3.0; no supportsComputeShaders check in the file'),
    ('float_render_target', re.compile(r'RenderTextureFormat\.(?:ARGBHalf|RGBAHalf|ARGBFloat|RGBAFloat|RFloat|RHalf|RGHalf|RGFloat|DefaultHDR)\b'),
     'warning', re.compile(r'SupportsRenderTextureFormat|IsFormatSupported'), None,
     'needs EXT_color_buffer_float on GLES3; no support check in the file'),
    ('texture_readback', re.compile(r'\bReadPixels\s*\(|\bGetPixels\s*\('), 'warning', None, None,
     'synchronous GPU to CPU readback; works on GLES3 but stalls the frame'),
    ('async_readback', re.compile(r'AsyncGPUReadback'), 'warning', None, None,
     'AsyncGPUReadback support on GLES3 is unverified'),
)


def shader_families(urp_guids):
    """Map a shader GUID to a family name: the generated families, then URP's built-in shaders."""
    return {guid: name for name, guid in urp_guids.items()}


def project_shader_names(assets):
    """GUID to shader file name for the project's own shaders (placeholders included)."""
    names = {}
    for meta in _walk(assets, '.shader.meta'):
        match = META_GUID.search(meta.read_text(encoding='utf-8', errors='ignore'))
        if match:
            names[match[1].lower()] = meta.name[:-len('.shader.meta')]
    return names


def material_counts(assets, families, project_names):
    """Materials and their bound texture slots, per family key."""
    counts = {}
    for path in _walk(assets, '.mat'):
        text = path.read_text(encoding='utf-8', errors='ignore')
        shader = SHADER_GUID.search(text)
        guid = shader[1].lower() if shader else ZERO_GUID
        key = families.get(guid) or (f'project:{project_names[guid]}' if guid in project_names else f'unknown:{guid}')
        entry = counts.setdefault(key, {'materials': 0, 'max_bound_textures': 0, 'example': path.relative_to(assets).as_posix(),
                                        'layer_sets': {}, 'keywords': {}})
        bound = sum(1 for match in BOUND_TEXTURE.findall(text) if match != ZERO_GUID)
        entry['materials'] += 1
        entry['max_bound_textures'] = max(entry['max_bound_textures'], bound)
        enabled = sorted(name[-2:] for name, value in FLOAT_PROPERTY.findall(text)
                         if LAYER_FLAG.search(name) and float(value) != 0)
        if enabled:
            label = '+'.join(enabled)
            entry['layer_sets'][label] = entry['layer_sets'].get(label, 0) + 1
        for line in SHADER_KEYWORDS.findall(text):
            for keyword in line.split():
                entry['keywords'][keyword] = entry['keywords'].get(keyword, 0) + 1
    return counts


def expand_includes(package, text, depth=0):
    """Inline the URP package's own includes, so a built-in shader's passes are all visible."""
    if depth > 5:
        return text

    def inline(match):
        path = package / match[1]
        if not path.is_file():
            return ''
        return expand_includes(package, path.read_text(encoding='utf-8', errors='ignore'), depth + 1)

    return URP_INCLUDE.sub(inline, text)


def csharp_findings(roots):
    """One finding per rule and severity, listing the files that match it."""
    hits = {}
    for root in map(Path, roots):
        for path in _walk(root, '.cs'):
            text = path.read_text(encoding='utf-8', errors='ignore')
            label = f'{root.name}/{path.relative_to(root).as_posix()}'
            for rule, pattern, severity, guard, scope, detail in CSHARP_RULES:
                if scope and not scope.search(label):
                    continue
                lines = [number for number, line in enumerate(text.splitlines(), 1) if pattern.search(line)]
                if not lines or (guard and guard.search(text)):
                    continue
                entry = hits.setdefault(rule, {'rule': rule, 'severity': severity, 'files': [], 'detail': detail})
                entry['files'].append(f'{label}:{lines[0]}')
    return [dict(entry, count=len(entry['files'])) for entry in hits.values()]


def _walk(root, suffix):
    """Files under root with the suffix, found with one directory walk; a missing root is empty."""
    root = Path(root)
    if not root.is_dir():
        return []
    found = []
    for directory, _, files in os.walk(root):
        found.extend(Path(directory, name) for name in files if name.endswith(suffix))
    return sorted(found)
