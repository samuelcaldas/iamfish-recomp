"""Shader families of the VFX water graphs, expanded from the shared water core.

Inputs: scripts/urp_shaders/water_*.hlsl. Imported by urp_conversion.py; writes nothing.
"""
from urp_opaque import DEPTH_INCLUDE, PREMULTIPLY, WHITE, ZERO, opaque_shader, read

COLOUR_INCLUDE = '#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareOpaqueTexture.hlsl"\n'
NORMAL = 'Texture2D_C456E22D'
NOISE, FOAM_NORMAL = 'Texture2D_3a420f49f3404b9287018d0f4e31baa7', 'Texture2D_f069475ec3be466caa57e620b07c88f9'
RIPPLE = 'Vector1_39896c868b454c69a55211905410b5aa'
CONTACT_RANGE, CONTACT_STRENGTH = 'Vector2_709e6b450d4349c6877f4d66e1d863c0', 'Vector1_673efecaedc24fc6a5c0e36bc0f1339e'
SHEET_COLOURS = {'_waterCol': '(0.7137255,0.9058824,1,0)', '_fresnelColor': '(0.227451,0.7647059,0.6627451,0.4196078)',
                 'Vector4_A2A414ED': '(1,1,0,0)'}
SHEET_FLOATS = {
    '_RefractionModel': 0, '_thicknessColFill': 0.7, 'Vector1_C1EEEEC': 1.5, 'Vector1_51479248': 1.3, 'Vector1_1D65FC5C': 0.001,
    'Boolean_5BF02199': 1, 'Vector1_F53B050A': 1.03, 'Vector1_7FF798C8': 0.82, 'Vector1_AADBA9A': 0.5, RIPPLE: 0.2,
    'Vector1_8d404c7fdab14f92b547896509d2a7d8': 0.001, '_alpha': 1, 'Boolean_51361FCC': 1, 'Vector1_496E7721': 2, 'Vector1_B6FF2A2A': 2}
SINE_VECTORS = {'_sineStr': '(0.1,0.1,0.1,0)', '_sineSpeed': '(1,1,1,0)', '_sineFreq': '(1,1,1,0)', '_sineNormalInfluence': ZERO}
SINE_FLOATS = {'_sineDirToggle': 1, '_sineNoiseStr': 0}
FOAM_COLOURS = {'Color_7f62634501ed4efdaf9ed5f907cdf64d': '(0.8397117,0.9316883,0.9622642,0.835294)',
                'Color_971a674ab0074ca0829e518cfcad4dd9': WHITE, 'Vector4_a7b46b9bdc1c49b39ae5926231989190': '(1,1,1,0)'}
FOAM_FLOATS = {
    'Vector1_e685a3d2bbb04f1cafe28e49bc5cc43c': 2, 'Vector1_1062acd89d5b4aff99c25ebf882fc651': 0.49,
    'Vector1_a902e592844f49608edc2ceeccbd44ed': 0.4, 'Vector1_d6a1c61e8a1941bfbe8c68983a75bb2c': 4,
    'Vector1_cee55a95f4214b039c10a1685c30826f': 5, 'Vector1_83e54512916e415bade834ea69a42158': 0,
    'Vector1_eec1a5b7f7bd42d59bbff122147a95c4': 1}
FOAM_SCALE = 'Vector1_0b9cbcb5e22d4c39a397de6c6740d32a'
WOBBLE = 'a.position += Wobbled(a.uv.xy, TransformObjectToWorldNormal(a.normal));\n'
WOBBLE_FUNCTIONS = read('noise') + read('water_wobble')
SPRAY_COVER = """half mask = min(1, bubbles + Threshold(FoamLight(shore, grain * Vector1_d6a1c61e8a1941bfbe8c68983a75bb2c))) * fade;
cover = mask * i.color.a * _alpha;
smoothness *= 1 - foam;"""
WAVE_CONTACT = (f'(1 - saturate((DepthBehind(i.pos, i.world) - {CONTACT_RANGE}.x) / max(0.0001, {CONTACT_RANGE}.y - {CONTACT_RANGE}.x)))'
                f' * {CONTACT_STRENGTH}')
# The two deprecated wobble graphs hold the same inputs under other names.
OLD_NAMES = {
    '_waterCol': 'Color_84C94EA5', '_fresnelColor': 'Color_7C8B3829', '_thicknessColFill': 'Vector1_2E70596E',
    '_sineStr': 'Vector3_9CEF00AD', '_sineSpeed': 'Vector3_296D6D30', '_sineFreq': 'Vector3_460E4D9',
    '_sineNormalInfluence': 'Vector3_C92447F9', '_sineDirToggle': 'Boolean_756E8923', '_sineNoiseStr': 'Vector1_DC2A862C',
    '_alpha': 'alpha_override'}


def water_shader(family, samplers, textures, vectors, floats, surface, functions='', vertex=''):
    """Every water family shares refraction, depth access and the final composite."""
    includes = DEPTH_INCLUDE + COLOUR_INCLUDE + read('soft') + read('water_core')
    return opaque_shader(family, samplers, textures, vectors, floats, surface, functions=includes + functions,
                         vertex=vertex, defines=PREMULTIPLY, compose=read('water_compose'))


def sheet_shader(family, sheet='', textures=None, vectors=None, floats=None, functions='', vertex=''):
    extra = textures or {}
    samplers = [NORMAL, *[name for name in extra if name != FOAM_NORMAL]]
    return water_shader(family, samplers, {NORMAL: 'bump', **extra}, {**SHEET_COLOURS, **(vectors or {})},
                        {**SHEET_FLOATS, **(floats or {})}, read('water_sheet').replace('// SHEET\n', sheet),
                        functions, vertex + read('water_ripple_vertex'))


def foam(axis, scale, contact, cover, ripple):
    """Fill in where the foam band runs and what it does to the sheet."""
    text = read('water_foam')
    for key, value in {'FOAM_AXIS': axis, 'FOAM_SCALE': scale, 'FOAM_COVER': cover, 'FOAM_RIPPLE': ripple}.items():
        text = text.replace(key, value)
    return text.replace('= CONTACT;', f'= {contact};')


def droplet_shader():
    packed, normal, warp, decay = 'Texture2D_247E11C1', 'Texture2D_45CCEE33', 'Texture2D_5361EC86', 'Decay_Noise'
    return water_shader(
        'WaterDroplet', [packed, warp, decay], {packed: 'white', normal: 'bump', warp: 'white', decay: 'white'},
        {'_waterCol': '(0.7137255,0.9058824,1,0)', '_fresnelColor': '(0.1490196,0.4941176,0.4470588,0.4823529)',
         'Vector4_45AA8385': '(0.3,0.3,0,0)', 'Vector4_12F648F7': '(0.3,0.3,0,0)'},
        {'_RefractionModel': 0, '_thicknessColFill': 0.7, 'Vector1_7CAB7912': 1.2, 'Vector1_4EF8CA7D': 1.2,
         'Vector1_625DAAB4': 0.001, 'Boolean_FF37AD12': 1, 'Vector1_CF78E6F5': 1, 'Vector1_19053AE7': 0.85,
         'Vector1_23F07435': 0.45, '_alpha': 1, 'Boolean_F492564E': 1, 'Vector1_DF39DBF6': 2, 'Vector1_2A27A40D': 2,
         'Vector1_FFA0730D': 1.5, '_distortionStr': 0.185}, read('water_droplet'))


def overflow_shader():
    edge = '_EdgeDistortTex'
    return sheet_shader(
        'WaterOverflow', 'cover *= SheetPresence(i.uv.xy);\n', {edge: 'white'},
        {'_EdgeTiling': ZERO, 'Vector2_41e3c221d28f49f8b578b8bb55883738': ZERO, '_ClipNoisePanning': ZERO},
        {'_EdgeOffset': 0, '_EdgeDistort': 0, '_ClipNoiseMin': 0, '_ClipNoiseMax': 1, '_MeshDisplacement': 0},
        read('water_edge'), 'a.position += a.normal * (SheetPresence(a.uv.xy) * _MeshDisplacement * 0.1);\n')


def wobble_shader(family='WaterWobble'):
    return sheet_shader(family, vectors=SINE_VECTORS, floats=SINE_FLOATS, functions=WOBBLE_FUNCTIONS, vertex=WOBBLE)


def old_wobble_shader():
    shader = wobble_shader('WaterWobbleOld')
    for name, old in OLD_NAMES.items():
        shader = shader.replace(name, old)
    return shader


def spray_shader():
    return sheet_shader(
        'WaterSpray', foam('x', FOAM_SCALE, '0', SPRAY_COVER, 'mask'), {NOISE: 'white', FOAM_NORMAL: 'white'},
        {**SINE_VECTORS, **FOAM_COLOURS}, {**SINE_FLOATS, **FOAM_FLOATS, FOAM_SCALE: 1}, WOBBLE_FUNCTIONS, WOBBLE)


def wave_shader():
    return sheet_shader(
        'WaterWave', foam('y', '1', WAVE_CONTACT, 'smoothness = lerp(smoothness, 0.3, bubbles);', 'fade'),
        {NOISE: 'white', FOAM_NORMAL: 'white'}, {**SINE_VECTORS, **FOAM_COLOURS, CONTACT_RANGE: '(0,1,0,0)'},
        {**SINE_FLOATS, **FOAM_FLOATS, CONTACT_STRENGTH: 0}, WOBBLE_FUNCTIONS, WOBBLE)


def splash_shader():
    return sheet_shader('WaterSplash', vectors={'_boundsCenter': ZERO, '_localBounds': ZERO},
                        floats={'_elementScale': 1, '_elementTranslation': 0}, vertex=read('water_baked_vertex'))


WATER_FAMILIES = {'WaterDroplet': droplet_shader, 'WaterOverflow': overflow_shader, 'WaterWobble': wobble_shader,
                  'WaterWobbleOld': old_wobble_shader, 'WaterSpray': spray_shader, 'WaterWave': wave_shader,
                  'WaterSplash': splash_shader}
