"""Static reading of one Unity shader text: passes, texture units per stage and global uniform slots.

Regular expressions, not an HLSL parser. Each pass is read as its HLSLINCLUDE text plus its
HLSLPROGRAM text; a stage is the closure of the functions its pragma entry point calls.
Imported by scripts/audit_gles3.py. Writes nothing.
"""
import re
from dataclasses import dataclass, field

# URP textures bound by the library code itself, not declared in the shader file.
URP_TEXTURES = {
    '_CameraDepthTexture', '_CameraOpaqueTexture', '_MainLightShadowmapTexture',
    '_AdditionalLightsShadowmapTexture', '_ScreenSpaceShadowmapTexture', 'unity_SpecCube0',
    'unity_Lightmap', 'unity_LightmapInd', 'unity_ShadowMask',
}
# Bound only with keywords this project's URP asset does not enable (no SSAO, no additional-light shadows).
UNREACHABLE_TEXTURES = {'_ScreenSpaceOcclusionTexture', '_ScreenSpaceShadowmapTexture', '_AdditionalLightsShadowmapTexture'}
PASS = re.compile(r'\bPass\s*\{')
HLSL_INCLUDE = re.compile(r'HLSLINCLUDE(.*?)ENDHLSL', re.S)
HLSL_PROGRAM = re.compile(r'(?:HLSLPROGRAM|CGPROGRAM)(.*?)(?:ENDHLSL|ENDCG)', re.S)
PASS_NAME = re.compile(r'\bName\s+"([^"]+)"')
LIGHT_MODE = re.compile(r'"LightMode"\s*=\s*"(\w+)"')
VERTEX_PRAGMA = re.compile(r'#pragma\s+vertex\s+(\w+)')
FRAGMENT_PRAGMA = re.compile(r'#pragma\s+fragment\s+(\w+)')
TEXTURE_DECLARATION = re.compile(r'^(?!\s*#).*?\bTEXTURE\w*\(\s*(\w+)\s*\)', re.M)
SAMPLER2D_DECLARATION = re.compile(r'\b(?:sampler2D|samplerCUBE|sampler3D|sampler2DArray)\s+(\w+)\s*;')
PROPERTY_TEXTURE = re.compile(r'(\w+)\s*\(\s*"[^"]*"\s*,\s*(2D|Cube|3D|CubeArray|2DArray)\s*\)')
SAMPLE_CALL = re.compile(r'\b(?:SAMPLE_TEXTURE\w*|LOAD_TEXTURE\w*|SAMPLE_TEXTURECUBE\w*|tex2D\w*|texCUBE\w*|tex3D\w*)\(\s*(\w+)')
FUNCTION_HEADER = re.compile(r'^[ \t]*(?:[\w<>]+[ \t]+)+?(\w+)[ \t]*\(([^;{}]*)\)(?:\s*:\s*\w+)?(?:\s|#[^\n]*)*\{', re.M)
CALL = re.compile(r'\b(\w+)\s*\(')
NOT_FUNCTIONS = {'if', 'for', 'while', 'switch', 'else', 'return', 'CBUFFER_START', 'CBUFFER_END'}
GLOBAL_DECLARATION = re.compile(
    r'^\s*(float|half|int|uint|bool)([234]?)(x[234])?\s+([^;(]+);', re.M)
# Lighting code the URP library pulls in. Mapped to the URP texture each one binds.
IMPLICIT_URP = (
    ('unity_SpecCube0', re.compile(r'\b(?:UniversalFragmentPBR|GlossyEnvironmentReflection|GlobalIllumination)\s*\(')),
    ('_MainLightShadowmapTexture', re.compile(r'\b(?:UniversalFragmentPBR|MainLightRealtimeShadow|TransformWorldToShadowCoord|GetMainLight\s*\(\s*\w+\s*\))')),
    ('unity_Lightmap', re.compile(r'\b(?:SAMPLE_GI|SampleLightmap|LIGHTMAP_ON|OUTPUT_LIGHTMAP_UV|DECLARE_LIGHTMAP_OR_SH)\b')),
    ('unity_LightmapInd', re.compile(r'\b(?:SAMPLE_GI|SampleLightmap|DIRLIGHTMAP_COMBINED|SampleDirectionalLightmap)\b')),
    ('unity_ShadowMask', re.compile(r'\b(?:SAMPLE_SHADOWMASK|SHADOWS_SHADOWMASK)\b')),
    ('_CameraDepthTexture', re.compile(r'\bSampleSceneDepth\s*\(')),
    ('_CameraOpaqueTexture', re.compile(r'\bSampleSceneColor\s*\(')),
)


# Passes that the forward renderer never draws on GLES3, or that only the editor or deferred rendering use.
NOT_DRAWN_MODES = {'UniversalGBuffer', 'Universal2D', 'Meta', 'SceneSelectionPass', 'ScenePickingPass',
                   'MotionVectors', 'XRMotionVectors'}
EXCLUDES_GLES = re.compile(r'#pragma\s+exclude_renderers[^\n]*\bgles(?:3)?\b')


@dataclass
class Program:
    pass_name: str
    light_mode: str
    text: str
    excluded: bool = False
    vertex_entries: list = field(default_factory=list)
    fragment_entries: list = field(default_factory=list)
    functions: dict = field(default_factory=dict)


@dataclass
class ShaderText:
    name: str
    declared: set
    properties: dict
    programs: list


def brace_end(text, open_index):
    """Index just past the brace that closes the one at open_index."""
    depth = 0
    for index in range(open_index, len(text)):
        if text[index] == '{':
            depth += 1
        elif text[index] == '}':
            depth -= 1
            if depth == 0:
                return index + 1
    raise ValueError('unbalanced braces')


def functions_of(text):
    """Map function name to body text. A name defined twice (under different #if branches) keeps both bodies."""
    found = {}
    for match in FUNCTION_HEADER.finditer(text):
        name = match[1]
        if name in NOT_FUNCTIONS:
            continue
        open_index = match.end() - 1
        found[name] = found.get(name, '') + '\n' + text[open_index:brace_end(text, open_index)]
    return found


def closure(entries, functions):
    """Text of the entry functions and every function they call, transitively."""
    seen, pending, bodies = set(), list(entries), []
    while pending:
        name = pending.pop()
        if name in seen or name not in functions:
            continue
        seen.add(name)
        bodies.append(functions[name])
        pending.extend(CALL.findall(functions[name]))
    return '\n'.join(bodies)


def passes_of(text):
    """Yield (pass name, light mode, body) for each Pass block of the shader."""
    for match in PASS.finditer(text):
        body = text[match.end() - 1:brace_end(text, match.end() - 1)]
        name = PASS_NAME.search(body)
        mode = LIGHT_MODE.search(body)
        yield (name[1] if name else '', mode[1] if mode else '', body)


def parse(name, text):
    """Read one shader text into its declared textures and per-pass programs."""
    include = '\n'.join(HLSL_INCLUDE.findall(text))
    declared = set(TEXTURE_DECLARATION.findall(text)) | set(SAMPLER2D_DECLARATION.findall(text))
    properties = {key: kind for key, kind in PROPERTY_TEXTURE.findall(text)}
    programs = []
    for pass_name, mode, body in passes_of(text):
        for source in HLSL_PROGRAM.findall(body):
            whole = include + '\n' + source
            excluded = bool(EXCLUDES_GLES.search(source)) or mode in NOT_DRAWN_MODES
            programs.append(Program(
                pass_name, mode, whole, excluded,
                VERTEX_PRAGMA.findall(source), FRAGMENT_PRAGMA.findall(source), functions_of(whole)))
    return ShaderText(name, declared, properties, programs)


def sampled(stage_text):
    """Names of textures that the stage text samples, in first-use order."""
    names = []
    for name in SAMPLE_CALL.findall(stage_text):
        if name not in names:
            names.append(name)
    return names


def urp_inputs(stage_text, stage):
    """URP library textures a stage binds because of the lighting, depth or lightmap code it calls."""
    found = [name for name, pattern in IMPLICIT_URP if pattern.search(stage_text)]
    if stage == 'vertex':
        found = [name for name in found if name.startswith('_CameraDepth')]
    return found


def stage_textures(program, stage, declared):
    """Texture units of one stage: declared shader textures the code samples plus URP library textures.

    Names that the file never declares are macro parameters or missing includes; they are reported apart.
    """
    entries = program.vertex_entries if stage == 'vertex' else program.fragment_entries
    text = closure(entries, program.functions)
    names = [name for name in sampled(text) if name not in UNREACHABLE_TEXTURES]
    user = [name for name in names if name not in URP_TEXTURES and name in declared]
    undeclared = [name for name in names if name not in URP_TEXTURES and name not in declared]
    urp = list(dict.fromkeys([name for name in names if name in URP_TEXTURES] + urp_inputs(text, stage)))
    return {'user': user, 'urp': urp, 'undeclared': undeclared, 'total': len(set(user) | set(urp)), 'text': text}


def global_slots(text):
    """Upper bound on the uniform vectors of the globals: one per name, arrays and matrices expanded."""
    depth, slots, cursor = 0, 0, 0
    flat = []
    for index, char in enumerate(text):
        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
        elif char == ';' and depth == 0:
            flat.append(text[cursor:index])
            cursor = index + 1
    for statement in flat:
        match = re.search(r'\b(float|half|int|uint|bool)([234]?)(x[234])?\s+([\w\[\]\s,]+)$', statement.strip() + '')
        if not match or '(' in statement:
            continue
        columns = int(match[3][1]) if match[3] else 1
        for declarator in match[4].split(','):
            size = re.search(r'\[(\d+)\]', declarator)
            slots += int(size[1]) * columns if size else columns
    return slots
