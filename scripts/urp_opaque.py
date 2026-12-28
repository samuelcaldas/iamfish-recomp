"""Generate the opaque URP shader families from one lighting template.

Formulas come from the original programs recovered by
scripts/urp_diagnostics/extract_original_shaders.py. Import only: used by
scripts/urp_conversion.py, which writes the shaders into the Unity project.
"""
from pathlib import Path

from urp_exposure import EXPOSURE

SOURCE = Path(__file__).parent / 'urp_shaders'
NEUTRAL_UV = '(1,1,0,0)'
TRANSMITTED = 'lit.rgb += TransmittedLight(data, SAMPLE_VERTEX_SH, surface.transmittance, surface.albedo);'
WHITE = '(1,1,1,1)'
ZERO = '(0,0,0,0)'

STANDARD_TEXTURES = {'_baseColour': 'white', '_normalMap': 'bump', '_mgoeMap': 'white', '_tintMask': 'white'}
STANDARD_VECTORS = {'_UVs': NEUTRAL_UV, '_tintR': ZERO, '_tintG': ZERO, '_tintB': ZERO, '_emissiveColour': ZERO}
STANDARD_FLOATS = {
    '_enableAutoUVOffsetU': 0, '_enableAutoUVOffsetV': 0, '_autoUVOffsetSpeed': 0.01,
    '_UseBaseColourTintMask': 0, '_metallicStrength': 0, '_glossMin': 0, '_glossMax': 1,
    '_enableIfMODGIsUsed': 0, '_occlusionIntensity': 1, '_normalMapStrength': 1, '_enableEmission': 0,
    '_emissiveColourIntensity': 0, '_enableAlbedoEmission': 0, '_albedoEmissionIntensity': 1}
STANDALONE = 'Texture2D_de65cdccc62040f28bf1363eefaf12cd'
OPACITY, ALPHA = 'Texture2D_EE867E53', 'Texture2D_B5D032B4'
EDGE_WIDTH, EDGE_COLOUR = 'Vector1_5539ca0c36964186bbff7332efd87b79', 'Color_a7ac5dc1aa5a4414bce65266f7897e7d'

HDR_COLOURS = ('_emissiveColour', EDGE_COLOUR)

PIVOTS = tuple(f'_LodShrinkPivotOffset{index}' for index in range(3))
RAW_VECTORS = (*PIVOTS, '_Transmittance')


def property_kind(name):
    """Original property type. Unity converts Color to linear on upload, but never Vector.

    AssetRipper writes both as Vector; the types were read from the original shader objects.
    """
    if name in HDR_COLOURS:
        return '[HDR] ', 'Color'
    return '', 'Vector' if name.endswith('UVs') or name in RAW_VECTORS else 'Color'


def read(name):
    return (SOURCE / f'{name}.hlsl').read_text()


def opaque_shader(family, samplers, textures, vectors, floats, surface, functions='', vertex='', clip='', transmission=False):
    """Expand the template. Every scalar property lands in the shared material buffer."""
    properties = [f'{key} ("{key}", 2D) = "{value}" {{}}' for key, value in textures.items()]
    for key, value in vectors.items():
        attribute, kind = property_kind(key)
        properties.append(f'{attribute}{key} ("{key}", {kind}) = {value}')
    properties += [f'{key} ("{key}", Float) = {value}' for key, value in floats.items()]
    sections = {
        'PROPERTIES': '\n'.join(properties),
        'TEXTURES': '\n'.join([f'TEXTURE2D({key});' for key in textures] + [f'SAMPLER(sampler{key});' for key in samplers]),
        'PARAMETERS': '\n'.join([f'float4 {key};' for key in vectors] + [f'float {key};' for key in floats]),
        'FUNCTIONS': functions + (read('transmission') if transmission else ''),
        'TRANSMISSION': TRANSMITTED if transmission else '', 'VERTEX': vertex, 'CLIP': clip, 'SURFACE': surface}
    shader = (SOURCE / 'Opaque.shader.in').read_text().replace('FAMILY', family, 1)
    for key, text in sections.items():
        shader = shader.replace(f'// {key}\n', text.rstrip('\n') + '\n', 1)
    return shader.replace('REFERENCE_EXPOSURE', format(EXPOSURE, '.8g'))


def standard_shader():
    energy = f'_enableIfStandAloneIsUsed != 0 ? SAMPLE_TEXTURE2D({STANDALONE}, sampler_baseColour, uv).r : packed.a'
    return opaque_shader(
        'Standard', ['_baseColour'], {**STANDARD_TEXTURES, STANDALONE: 'white'}, STANDARD_VECTORS,
        {**STANDARD_FLOATS, '_enableIfStandAloneIsUsed': 0},
        read('standard') + read('standard_emission').replace('ENERGY', energy))


def cutout_shader():
    """pbr_standard_opacity and pbr_standard_alpha: same surface, each with its own mask slot.

    Their emission has no intensity control: a plain colour is emitted at EV 0.
    """
    emission = read('standard_emission').replace('ENERGY', 'packed.a').replace('_emissiveColourIntensity', '0')
    floats = {key: value for key, value in STANDARD_FLOATS.items() if key != '_emissiveColourIntensity'}
    uv = 'ObjectUV(uv0, _UVs, float2(_enableAutoUVOffsetU, _enableAutoUVOffsetV), _autoUVOffsetSpeed, objectOffset)'
    clip = (f'if (_AlphaClip != 0) {{\n    float2 uv = {uv};\n'
            f'    half opacity = SAMPLE_TEXTURE2D({OPACITY}, sampler{OPACITY}, uv).r;\n'
            f'    half alpha = SAMPLE_TEXTURE2D({ALPHA}, sampler{OPACITY}, uv).r;\n'
            '    clip(min(opacity, alpha) - _alphaClip);\n}')
    return opaque_shader(
        'Cutout', ['_baseColour', OPACITY], {**STANDARD_TEXTURES, OPACITY: 'white', ALPHA: 'white'}, STANDARD_VECTORS,
        {**floats, '_alphaClip': 0.5}, read('standard') + emission, clip=clip)


def dissolve_shader():
    edge = f'step(DissolveNoise(i.uv.xy), _disolveValue + {EDGE_WIDTH})'
    return opaque_shader(
        'Dissolve', ['_baseColour'], STANDARD_TEXTURES, {**STANDARD_VECTORS, EDGE_COLOUR: '(0.4531862,1.236573,1.433962,0)'},
        {**STANDARD_FLOATS, '_disolveValue': 0, EDGE_WIDTH: 0.015},
        read('standard') + f'surface.emission = {edge} * {EDGE_COLOUR}.rgb * REFERENCE_EXPOSURE;\n',
        functions=read('dissolve'), clip='clip(DissolveNoise(uv0) - _disolveValue);')


def foliage_shader():
    floats = {'_glossMin': 0, '_glossMax': 0.5, '_windShimmerGlossIntensity': 0.25, '_windNoiseIntensity': 1,
              '_windNoiseScale': 0.1, '_windNoiseFrequency': 0.1, '_windIntensity': 0.25, '_windScale': 0.08,
              '_windSpeedX': 0.1, '_windSpeedZ': 0.25, '_windDirection': 0, '_windGustMin': 0.8,
              '_windGustMax': 1.5, '_windGustFrequency': 0.15, 'ENABLE_WIND': 0}
    return opaque_shader(
        'Foliage', ['_baseColourMaskAlpha', '_windMap'],
        {'_agt': 'white', '_windMap': 'bump', '_baseColourMaskAlpha': 'white', '_normalMap': 'bump'},
        {'_tintR': '(1,0,0,1)', '_tintG': '(0,1,0,0)', '_tintB': '(0,0,1,0)'}, floats,
        read('foliage_surface'), functions=read('foliage'), vertex=read('foliage_vertex'),
        clip='clip(SAMPLE_TEXTURE2D(_baseColourMaskAlpha, sampler_baseColourMaskAlpha, uv0).a - 0.5);', transmission=True)


def skin_shader():
    """SSS_simple without the screen-space diffusion, which URP does not have."""
    floats = {'_useBaseColourTintMask': 0, '_normalStrength': 1, '_glossMin': 0, '_glossMax': 1,
              '_occlusionIntensity': 1, '_occlusionOpacity': 1, '_peachFuzzNormalStrength': 1,
              '_peachFuzzIntensity': 1.8, '_peachFuzzOpacity': 0.5}
    return opaque_shader(
        'Skin', ['_baseColourMap'],
        {'_baseColourMap': 'white', '_baseColourTintMask': 'white', '_normalMap': 'bump', '_utilityMask': 'white'},
        {'_tintR': '(1,0,0,0)', '_tintG': '(0,1,0,0)', '_tintB': '(0,0,1,0)', '_peachFuzzColour': '(1,1,1,0)'},
        floats, read('skin'))


def texture_lerp_shader():
    """LitDiffuseTextureLerp, reading the URP slot names the migration gives its materials."""
    return opaque_shader(
        'TextureLerp', ['_BaseMap'],
        {'_BaseMap': 'white', '_BaseColorMapB': 'white', '_BumpMap': 'bump', '_MetallicGlossMap': 'white',
         '_OcclusionMap': 'white'},
        {'_BaseColor': WHITE}, {'_Smoothness': 0, '_BaseTextureLerp': 0}, read('texture_lerp'))


def vegetation_shader():
    """The four "Instanced Indirect/Lit Translucent" graphs, reading URP slot names."""
    return opaque_shader(
        'Vegetation', ['_BaseMap'], {'_BaseMap': 'white', '_BumpMap': 'bump'},
        {'_BaseColor': WHITE, '_Transmittance': ZERO, **{pivot: ZERO for pivot in PIVOTS}},
        {'_Smoothness': 0, '_Cutoff': 0.5, '_MultiPivot': 0}, read('vegetation'), vertex=read('vegetation_vertex'),
        clip='if (_AlphaClip != 0) clip(SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, uv0).a - _Cutoff);',
        transmission=True)


LAYER_VECTORS = {'UVs': NEUTRAL_UV, 'TintR': '(1,0,0,0)', 'TintG': '(0,1,0,0)', 'TintB': '(0,0,1,0)',
                 'TintA': '(1,1,1,0)', 'EmissionColour': ZERO, 'TintMaskCustomUVs': NEUTRAL_UV}
LAYER_FLOATS = {
    'NormalStrength': 1, 'MetallicStrength': 0, 'GlossMin': 0, 'GlossMax': 1, 'UseAlbedoTintMask': 0,
    'TintMaskEnableChanA': 0, 'EnableEmission': 0, 'EnableAlbedoEmission': 0, 'AlbedoEmissionIntensity': 0,
    'EmissiveColourIntensity': 0, 'EnableAutoUVOffsetU': 0, 'EnableAutoUVOffsetV': 0, 'AutoUVOffsetSpeed': 0.5,
    'TintMaskUseUV2': 0, 'TintMaskEnableCustomUVControls': 0}
LAYER_TEXTURES = {'BaseColour': 'white', 'MGOE': 'white', 'NormalMap': 'bump', 'TintMask': 'white'}
BLEND_FLOATS = ('Invert', 'ChannelROrG', 'ChannelRGOrB', 'ChannelRGBOrA', 'EnableAutoUVOffsetU',
                'EnableAutoUVOffsetV', 'AutoOffsetSpeed')
# Switch, vertex channel and the graph's inconsistent names for the three blend controls.
BLENDS = {1: ('_ENABLELYR01', 'r', '_lyr01VertexColourRContrast', '_Lyr01VertexColourR'),
          2: ('_ENABLLYR02', 'g', '_Lyr02VertexColourGContrast', '_Lyr02VertexColourG'),
          3: ('_ENABLELYR03', 'b', '_Lyr03VertexColourBContrast', '_Lyr03VertexColourB')}


def blend_weight(prefix, number):
    enabled, channel, contrast, name = BLENDS[number]
    vbmm = prefix + 'VBMM'
    uv = (f'ObjectUV(i.uv.xy, {vbmm}UVs, float2({vbmm}EnableAutoUVOffsetU, {vbmm}EnableAutoUVOffsetV), '
          f'{vbmm}AutoOffsetSpeed, i.objectOffset)')
    return (f'(_ENABLE != 0) * LayerWeight(SAMPLE_TEXTURE2D({vbmm}, sampler_lyr00BaseColour, {uv}), '
            f'float3({vbmm}ChannelROrG, {vbmm}ChannelRGOrB, {vbmm}ChannelRGBOrA), {vbmm}Invert, '
            f'i.color.{channel}, {contrast}, {name}Feather, {name}FloodErode)').replace('_ENABLE ', enabled + ' ')


def layered_shader():
    """Expand the four serialized layer schemas of vertex_colour_blend_4lyrs."""
    textures, body = {'_globalBaseColourNoiseMap': 'white'}, []
    vectors = {f'_GBCNM{channel}UVs': NEUTRAL_UV for channel in 'RGB'}
    floats = {'_GBCNMIntensity': 0, '_GBCNMAutoUVOffsetSpeed': 0, '_GBCNMEnableAutoUVOffsetU': 0, '_GBCNMAutoUVOffsetV': 0}
    for number in range(4):
        prefix = f'_lyr0{number}'
        auto = 'AutoCustomUVOffset' if number == 1 else 'AutoUVOffset'
        textures.update({prefix + key: value for key, value in LAYER_TEXTURES.items()})
        vectors.update({prefix + key: value for key, value in LAYER_VECTORS.items()})
        floats.update({prefix + key: value for key, value in LAYER_FLOATS.items()})
        floats.update({f'{prefix}TintMaskEnable{auto}U': 0, f'{prefix}TintMaskEnable{auto}V': 0,
                       f'{prefix}TintMask{auto}Speed': 0.5})
        if number:
            enabled, _, contrast, name = BLENDS[number]
            textures[prefix + 'VBMM'] = 'white'
            vectors[prefix + 'VBMMUVs'] = NEUTRAL_UV
            floats.update({f'{prefix}VBMM{key}': 0 for key in BLEND_FLOATS})
            floats.update({enabled: 0, contrast: 1, name + 'Feather': 0, name + 'FloodErode': 0})
        weight = blend_weight(prefix, number) if number else '1'
        body.append(read('layer').replace('AUTO', auto).replace('LAYER', prefix).replace('WEIGHT', weight))
    return opaque_shader('Layered', ['_lyr00BaseColour'], textures, vectors, floats,
                         ''.join(body) + read('layer_noise'), functions=read('layer_weight'))


OPAQUE_FAMILIES = {'Standard': standard_shader, 'Cutout': cutout_shader, 'Dissolve': dissolve_shader,
                   'Layered': layered_shader, 'Foliage': foliage_shader, 'Skin': skin_shader,
                   'TextureLerp': texture_lerp_shader, 'Vegetation': vegetation_shader}
