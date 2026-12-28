"""GLES 3.0 limits and the issue rules applied to each parsed shader family.

Limits are the OpenGL ES 3.0 minimums, the guarantee the URP path relies on. Devices usually
exceed them, so each issue states the minimum it breaks. Imported by scripts/audit_gles3.py.
Writes nothing.
"""
import re

HARD, WARNING = 'hard', 'warning'
SEVERITY_RANK = {HARD: 0, WARNING: 1}
LIMITS = {
    'fragment_texture_units': 16,   # MAX_TEXTURE_IMAGE_UNITS, ES 3.0 minimum
    'vertex_texture_units': 16,     # MAX_VERTEX_TEXTURE_IMAGE_UNITS, ES 3.0 minimum
    'fragment_uniform_vectors': 224,  # MAX_FRAGMENT_UNIFORM_VECTORS, ES 3.0 minimum
}
# Uniform slots that URP's light and shadow globals take on GLES3 (estimate from Input.hlsl and
# Shadows.hlsl of URP 10.5): five light arrays of MAX_VISIBLE_LIGHTS, then about 32 scalar and matrix slots.
URP_RESERVE_SLOTS = {'android_16_lights': 5 * 16 + 32, 'other_gles3_32_lights': 5 * 32 + 32}

COMPUTE = re.compile(
    r'numthreads|\bRW(?:Texture|StructuredBuffer|ByteAddressBuffer)\w*|(?<!Append)(?<!Consume)StructuredBuffer'
    r'|\bByteAddressBuffer\b|\bInterlocked\w+|GroupMemoryBarrier\w*|#pragma\s+kernel|enableRandomWrite|SetRandomWriteTarget')
GEOMETRY_TESSELLATION = re.compile(r'#pragma\s+(?:hull|domain|geometry)\b')
REQUIRE = re.compile(r'#pragma\s+require\s+([^\n]*)')
REQUIRE_EXCLUDED = re.compile(r'geometry|tessellation|compute|randomwrite|sparse|texturecube_array|msaa|multisample', re.I)
SHADER_TARGET = re.compile(r'#pragma\s+target\s+(\d+(?:\.\d+)?)')
GLES31_TEXTURE_OPS = re.compile(
    r'\bTexture2DMS\b|\btexture2DMS\b|\bsampler2DMS\b|\btextureGather\w*|\bGather(?:Red|Green|Blue|Alpha)?\s*\(')


def issue(rule, severity, family, detail, value=None, limit=None):
    return {'rule': rule, 'severity': severity, 'family': family, 'detail': detail,
            'value': value, 'limit': limit}


def texture_issues(family, worst):
    """Texture unit counts per stage against the ES 3.0 minimums."""
    found = []
    frag, vert = worst['fragment'], worst['vertex']
    if frag['total'] > LIMITS['fragment_texture_units']:
        found.append(issue('fragment_texture_units', HARD, family,
                           f"{frag['total']} textures in one fragment program: {', '.join(frag['names'])}",
                           frag['total'], LIMITS['fragment_texture_units']))
    if vert['total'] > LIMITS['vertex_texture_units']:
        found.append(issue('vertex_texture_units', HARD, family,
                           f"{vert['total']} textures in one vertex program", vert['total'],
                           LIMITS['vertex_texture_units']))
    if vert['total']:
        found.append(issue('vertex_texture_fetch', WARNING, family,
                           f"vertex stage samples: {', '.join(vert['names'])} (legal with 16 units; cost unmeasured)"))
    if any(name.startswith('_CameraDepth') for name in vert['names']):
        found.append(issue('depth_fetch_in_vertex', WARNING, family,
                           'scene depth is read in the vertex stage; some drivers do not support it'))
    if worst['undeclared']:
        found.append(issue('undeclared_texture_sample', WARNING, family,
                           f"sampled but not declared in the file: {', '.join(worst['undeclared'])}"))
    return found


def api_issues(family, text):
    """Features that do not exist in ES 3.0: compute, storage buffers, tessellation, geometry, SM 4+."""
    found = []
    for match in sorted(set(COMPUTE.findall(text))):
        found.append(issue('compute_or_storage', HARD, family, f'uses {match}; ES 3.0 has no compute or storage buffers'))
    if GEOMETRY_TESSELLATION.search(text):
        found.append(issue('geometry_or_tessellation', HARD, family, 'declares a geometry, hull or domain stage'))
    for line in REQUIRE.findall(text):
        if REQUIRE_EXCLUDED.search(line):
            found.append(issue('unsupported_require', HARD, family, f'#pragma require {line.strip()}'))
    for target in sorted({float(value) for value in SHADER_TARGET.findall(text)}):
        if target > 3.5:
            found.append(issue('shader_model_above_3_5', WARNING, family,
                               f'#pragma target {target}: Unity compiles it for GLES3 unless the code needs ES 3.1 features',
                               target, 3.5))
    for match in sorted(set(GLES31_TEXTURE_OPS.findall(text))):
        found.append(issue('gles31_texture_operation', HARD, family, f'uses {match.strip()}; needs ES 3.1'))
    return found


def uniform_issue(family, user_slots, platform='android_16_lights'):
    """Upper bound on fragment uniform vectors: the family's globals plus URP's light and shadow globals."""
    total = user_slots + URP_RESERVE_SLOTS[platform]
    if total <= LIMITS['fragment_uniform_vectors']:
        return []
    return [issue('uniform_vectors_upper_bound', WARNING, family,
                  f'{user_slots} family globals + {URP_RESERVE_SLOTS[platform]} URP slots ({platform}); '
                  'Unity may pack scalars, so this is an upper bound',
                  total, LIMITS['fragment_uniform_vectors'])]


def family_issues(family, text, worst, user_slots):
    """All issues of one family, from its shader text and its worst-case stage counts."""
    return (texture_issues(family, worst) + api_issues(family, text) + uniform_issue(family, user_slots))
