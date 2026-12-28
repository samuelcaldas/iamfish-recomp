"""ShaderLab texture consumers shared by migration and structural verification."""
import re
from pathlib import Path

from urp_conversion import LIT, SHADERS

CUSTOM_TEXTURE_TARGETS = {
    'Texture2D_8ED1370B': '_BaseMap', '_baseColour': '_BaseMap',
    '_normalMap': '_BumpMap', '_Normal': '_BumpMap', '_occlusionMap': '_OcclusionMap',
}
SOURCE_TEXTURE_TARGETS = {
    # AssetRipper preserves Shader Graph property labels even when its dummy
    # shader body contains no graph code. These two inputs are unambiguous:
    # the graph labels them Base Color and Normal, and its normal input assets
    # are imported as Unity normal maps. Keep the rule scoped to this graph.
    'Shader/IamFish_VFX_vfx_premultiplied_bubble.shader.meta': {
        'Texture2D_CDA70B61': '_BaseMap',
        'Texture2D_D362E804': '_BumpMap',
    },
    # The collectible graph explicitly labels these independent inputs as
    # Diffuse and Normal. Keep both source values while binding them to the
    # URP/Lit slots that actually sample them.
    'Shader/Shader Graphs_BreadCollectible_Shader Graph.shader.meta': {
        'Texture2D_7f49436ac46542be995c35a789bd803f': '_BaseMap',
        'Texture2D_ce499e3d047c4fc38bc6dcf1beecdd6e': '_BumpMap',
    },
    # This graph's serialized materials use HDRP BlendMode=4, SrcBlend=One,
    # DstBlend=OneMinusSrcAlpha. Only its explicitly named Base Color and
    # Normal inputs are supported by URP/Lit; distortion and sparkle remain
    # visible to the audit as unported inputs.
    'Shader/IamFish_VFX_vfx_premultiplied_particle.shader.meta': {
        'Texture2D_CDA70B61': '_BaseMap',
        'Texture2D_D362E804': '_BumpMap',
    },
}
PREMULTIPLIED_SOURCE_SHADERS = frozenset({
    'Shader/IamFish_VFX_vfx_premultiplied_bubble.shader.meta',
    'Shader/IamFish_VFX_vfx_premultiplied_particle.shader.meta',
})
SERIALIZED_ALIASES = {
    LIT: {**CUSTOM_TEXTURE_TARGETS, '_baseColourMap': '_BaseMap',
          '_UnlitColorMap': '_BaseMap', '_baseColourMaskAlpha': '_BaseMap'},
    SHADERS['Layered']: {'_BaseMap': '_lyr00BaseColour'},
    SHADERS['Foliage']: {'_BaseMap': '_baseColourMaskAlpha'},
}
LIT_VARIANTS = {
    '_BaseMap': '', '_BumpMap': '_NORMALMAP', '_OcclusionMap': '_OCCLUSIONMAP',
    '_EmissionMap': '_EMISSION', '_MetallicGlossMap': '_METALLICSPECGLOSSMAP',
}
PROPERTY = re.compile(r'(?m)^\s*(?:\[[^\]]+\]\s*)*(\w+)\s*\([^\n]*,\s*2D\s*\)\s*=')
SAMPLE = re.compile(r'\b(?:tex2D|SAMPLE_TEXTURE2D|SAMPLE_TEXTURE2D_LOD)\s*\(\s*(\w+)')


def sampled_properties(source: str) -> set[str]:
    """Return declared, sampled 2D slots, not proof of runtime use."""
    if 'DummyShaderTextExporter' in source:
        return set()
    code = re.sub(r'(?s)/\*.*?\*/|//[^\n]*', '', source)
    properties, _, program = code.partition('SubShader')
    declared = set(PROPERTY.findall(properties.partition('Properties')[2]))
    return declared.intersection(SAMPLE.findall(program))


def _lit_slots(text: str) -> set[str]:
    words = re.search(r'(?ms)^  m_ShaderKeywords:(.*?)(?=^  \w|\Z)', text)
    active = set(words[1].split()) if words else set()
    eligible = {key for key, keyword in LIT_VARIANTS.items() if not keyword or keyword in active}
    if '_SPECULAR_SETUP' in active:
        eligible.discard('_MetallicGlossMap')
    return eligible


def supported_slots(root: Path, shader_index: dict, guid: str, text: str) -> set[str]:
    """Check the active Lit variant or the actual non-placeholder target program."""
    if guid not in shader_index or shader_index[guid].get('is_placeholder'):
        return set()
    if guid == LIT:
        return _lit_slots(text)
    path = root / shader_index[guid]['file']
    if not path.is_file():
        return set()
    return sampled_properties(path.read_text(errors='replace'))


def source_shader_asset(relative: str, reference: dict | None) -> str | None:
    """Recover the source graph path for a migrated material, when available."""
    if not reference:
        return None
    material = reference.get('materials', {}).get(relative)
    shader = re.search(r'm_Shader:.*?guid: ([a-f0-9]{32})', material or '')
    return reference.get('guid_paths', {}).get(shader[1]) if shader else None


def _texture_block(lines, bounds) -> list[str]:
    start, end, _ = bounds
    return [line.strip() for line in lines[start + 1:end] if line.strip()]


def missing_slots(guid, lines, populated, supported, source_shader_path=None) -> list[str]:
    """Two slots sharing a texture are aliases only for an explicit matching Lit copy."""
    missing = populated.keys() - supported
    aliases = dict(SERIALIZED_ALIASES.get(guid, {}))
    aliases.update(SOURCE_TEXTURE_TARGETS.get(source_shader_path, {}))
    for source, target in aliases.items():
        if source not in missing or target not in supported or target not in populated:
            continue
        if _texture_block(lines, populated[source]) == _texture_block(lines, populated[target]):
            missing.remove(source)
    return sorted(missing)
