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

CUBE = ('Cubemap_', '_cubemap')
HDR_COLOURS = ('_emissiveColour', '_EmissionColor', EDGE_COLOUR, '_emissive_col', 'Color_13587CAC', 'Color_B055460E', 'Color_44ba0ca6e12b49049fd9545282c431d8',
               'Color_9d07a1f7ee1848e9abee686af108fcee', 'Color_aa3d1a374cb24345b334985c1e57f0e3')

PIVOTS = tuple(f'_LodShrinkPivotOffset{index}' for index in range(3))
RAW_VECTORS = (*PIVOTS, '_FluidExtents', '_FluidBoundsOffset', '_Transmittance', '_uvTilingOffset', 'Distortion_UVXY', '_boundsCenter', '_localBounds', '_EdgeTiling', '_ClipNoisePanning', '_FixedPosition', '_uvs', '_LightDirection', '_trimAGloss', '_trimBGloss', '_trimDGloss',
               '_trimEGloss', '_trimGGloss')


def property_kind(name):
    """Original property type. Unity converts Color to linear on upload, but never Vector.

    AssetRipper writes both as Vector; the types were read from the original shader objects.
    """
    if name in HDR_COLOURS:
        return '[HDR] ', 'Color'
    return '', 'Vector' if name.endswith('UVs') or name.startswith(('Vector2_', 'Vector3_', 'Vector4_', '_sine')) or name in RAW_VECTORS else 'Color'


def read(name):
    return (SOURCE / f'{name}.hlsl').read_text()


def opaque_shader(family, samplers, textures, vectors, floats, surface, functions='', vertex='', clip='',
                  transmission=False, defines='', template='Opaque', soft='', compose=''):
    """Expand the template. Every scalar property lands in the shared material buffer."""
    properties = [f'{key} ("{key}", {"Cube" if key.startswith(CUBE) else "2D"}) = "{value}" {{}}' for key, value in textures.items()]
    for key, value in vectors.items():
        attribute, kind = property_kind(key)
        properties.append(f'{attribute}{key} ("{key}", {kind}) = {value}')
    properties += [f'{key} ("{key}", Float) = {value}' for key, value in floats.items()]
    sections = {
        'DEFINES': defines, 'SOFT': soft, 'PROPERTIES': '\n'.join(properties),
        'TEXTURES': '\n'.join([f'TEXTURE{"CUBE" if key.startswith(CUBE) else "2D"}({key});' for key in textures] + [f'SAMPLER(sampler{key});' for key in samplers]),
        'PARAMETERS': '\n'.join([f'float4 {key};' for key in vectors] + [f'float {key};' for key in floats]),
        'FUNCTIONS': functions + (read('transmission') if transmission else ''),
        'TRANSMISSION': TRANSMITTED if transmission else compose, 'VERTEX': vertex, 'CLIP': clip, 'SURFACE': surface}
    shader = (SOURCE / f'{template}.shader.in').read_text().replace('FAMILY', family, 1)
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
    textures, body, weights = {'_globalBaseColourNoiseMap': 'white'}, [], []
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
        weights.append(weight)
        body.append(read('layer').replace('AUTO', auto).replace('LAYER', prefix))
    layers = [text.replace('WEIGHT', weight) for text, weight in zip(body, weights)]

    def family(surface, **options):
        return opaque_shader('Layered', ['_lyr00BaseColour', '_lyr02BaseColour'], textures, vectors, floats,
                             surface + read('layer_noise'), functions=read('layer_weight'),
                             defines='#pragma shader_feature_local _UPPER_LAYERS_ON', **options)

    desktop = family(layers[0] + upper(''.join(layers[1:])))
    return with_gles_layers(desktop, family(layers[0] + upper(layers[1])), family(
        top_layers(body, weights), compose='lit.a = surface.transmittance.x;'))


def upper(text):
    return f'#if defined(_UPPER_LAYERS_ON)\n{text}#endif\n'


def top_layers(body, weights):
    """Layers 2 and 3 alone. Their joint coverage goes to alpha, so blending equals the desktop mix."""
    text = (f'half second = {weights[2]};\nhalf third = {weights[3]};\n'
            'half cover = 1 - (1 - second) * (1 - third);\nsurface.transmittance = cover;\n'
            + body[2].replace('WEIGHT', '1') + body[3].replace('WEIGHT', 'third / max(cover, 0.001)'))
    return text


UPPER_LAYERS_PASS = 'IamFishUpperLayers'
# Higher than every other shader of the game (at most 400), so that a limit between them changes only this family.
ALL_LAYERS_LEVEL = 2000


def with_gles_layers(desktop, bottom, top):
    """GLES3 promises 16 textures, so it draws layers 2 and 3 in a second pass over the same depth.

    The first SubShader draws all layers at once and needs 25 textures. The computer and the Switch, whose chip offers 32,
    use it. Phones ask for less: LayeredPasses.cs limits the level of shaders there, and Unity takes the next SubShader.

    The pass has a name of its own. With a name that the pipeline draws by itself, every object would change between the
    two programs, and nothing would be drawn in groups. IamFishUrpSetup adds one step that draws all second passes.
    """
    head, _, rest = desktop.partition('    SubShader {')
    small = bottom.partition('    SubShader {')[2]
    # Unity prepends an HLSLINCLUDE block to every later program of the file, so it appears once.
    small = small[:small.index('        HLSLINCLUDE')] + small.partition('ENDHLSL\n')[2]
    start = top.index('        Pass {')
    second = top[start:top.index('        Pass {', start + 1)]
    # A sampler works only in a program that also reads the texture it is named after.
    second = second.replace('sampler_lyr00BaseColour', 'sampler_lyr02BaseColour')
    second = second.replace('"ForwardLit"', '"UpperLayers"', 1).replace('"UniversalForward"', f'"{UPPER_LAYERS_PASS}"', 1)
    second = second.replace('Blend [_SrcBlend] [_DstBlend] ZWrite [_ZWrite]',
                            'Blend SrcAlpha OneMinusSrcAlpha, Zero One ZWrite Off ZTest Equal', 1)
    cut = small.index('        Pass {', small.index('        Pass {') + 1)
    desktop_body = rest[:rest.rindex('}')]
    return head + f'    SubShader {{\n        LOD {ALL_LAYERS_LEVEL}' + desktop_body + '    SubShader {' + small[:cut] + second + small[cut:]


OBJECT_UV = 'ObjectUV(uv0, _UVs, float2(_enableAutoUVOffsetU, _enableAutoUVOffsetV), _autoUVOffsetSpeed, objectOffset)'
TINTED_BASE = 'half3 base = SAMPLE_TEXTURE2D(_baseColour, sampler_baseColour, uv).rgb;\n'
FIXED_EV_FLOATS = {key: value for key, value in STANDARD_FLOATS.items() if key != '_emissiveColourIntensity'}


def related_surface(base=TINTED_BASE, sampler='_baseColour', emission_ev='_emissiveColourIntensity'):
    """The pbr_standard surface with another base colour, sampler or emission control."""
    text = read('standard').replace(TINTED_BASE, base) + read('standard_emission').replace('ENERGY', 'packed.a')
    return text.replace('sampler_baseColour,', f'sampler{sampler},').replace('_emissiveColourIntensity', emission_ev)


def glass_shader():
    return opaque_shader(
        'Glass', ['_baseColour', 'Cubemap_4E94A0C2'], {**STANDARD_TEXTURES, 'Cubemap_4E94A0C2': 'black'},
        STANDARD_VECTORS, {**STANDARD_FLOATS, 'Vector1_722C94D3': 1, 'Vector1_837A553C': 1},
        related_surface() + read('glass'), defines='#define _ALPHAPREMULTIPLY_ON 1')


def without_shadow(shader):
    """Glass and water must not throw a solid shadow over the fish inside."""
    return shader.replace('ShadowVertex(Attributes a) { return DepthOf(a, true); }',
                          'ShadowVertex(Attributes a) { return (DepthVaryings)0; }', 1)


def bowl_water_shader():
    """Water inside vehicles, lit and tinted like the original, with the simulated surface."""
    wave = ('float2 WaveUV(float3 world) {\n    float3 middle = TransformObjectToWorld(_FluidBoundsOffset.xyz);\n'
            '    return (world.xz - middle.xz + _FluidExtents.xz) / max(2 * _FluidExtents.xz, 0.0001);\n}\n')
    shader = opaque_shader(
        'BowlWater', ['_WaterHeight', '_WaterNormals'], {'_WaterHeight': 'white', '_WaterNormals': 'white'},
        {'_Color': '(1,0.9685534,0.9685534,0)', '_FluidExtents': ZERO, '_FluidBoundsOffset': ZERO},
        {'_Smoothness': 1, '_VehicleTop': 0, '_SurfaceStencilRef': 0, '_SurfaceStencilComp': 8, '_SurfaceStencilPass': 0,
         '_SurfaceZFail': 0}, read('bowl_water'), functions=wave,
        vertex=read('bowl_water_vertex'), defines=PREMULTIPLY, compose='lit.a = surface.alpha;')
    stencil = ('\n            Stencil { Ref [_SurfaceStencilRef] Comp [_SurfaceStencilComp] Pass [_SurfaceStencilPass]'
               ' ZFail [_SurfaceZFail] }')
    shader = shader.replace('Blend [_SrcBlend] [_DstBlend] ZWrite [_ZWrite]',
                            'Blend One OneMinusSrcAlpha ZWrite Off' + stencil, 1)
    return without_shadow(shader)


def clear_lit_shader():
    """Transparent HDRP/Lit: glass whose reflections are added on top of the scene."""
    shader = opaque_shader(
        'ClearLit', ['_BaseMap'], {'_BaseMap': 'white', '_BumpMap': 'bump', '_MetallicGlossMap': 'white'},
        {'_BaseColor': WHITE},
        {'_Metallic': 0, '_Smoothness': 0.5, '_SmoothnessRemapMin': 0, '_SmoothnessRemapMax': 1, '_AORemapMin': 0,
         '_AORemapMax': 1, '_BumpScale': 1, '_CoatMask': 0, '_EnableBlendModePreserveSpecularLighting': 1},
        read('clear_lit'), defines=PREMULTIPLY + '\n#pragma shader_feature_local _METALLICSPECGLOSSMAP',
        compose=read('clear_lit_compose'))
    shader = shader.replace('float4 _BaseColor;', 'float4 _BaseColor, _BaseMap_ST;', 1)
    return without_shadow(shader)


def masked_translucent_shader():
    return opaque_shader(
        'MaskedTranslucent', ['_baseColour'], STANDARD_TEXTURES, STANDARD_VECTORS,
        {**STANDARD_FLOATS, '_ThicknessBoost': 0}, related_surface() + read('masked_translucent'), transmission=True)


def conveyor_shader():
    """The one relative whose texture does move: _UVs.w is its speed, not an offset."""
    surface = related_surface(emission_ev='0').replace('ObjectUV(i.uv.xy, _UVs,', 'ObjectUV(i.uv.xy, _UVs * float4(1,1,1,_Time.y),')
    return opaque_shader('Conveyor', ['_baseColour'], STANDARD_TEXTURES, STANDARD_VECTORS, FIXED_EV_FLOATS, surface)


def cushion_shader():
    return opaque_shader(
        'Cushion', ['_baseColour'], STANDARD_TEXTURES, STANDARD_VECTORS, {**FIXED_EV_FLOATS, '_MaskHardness': 0.1},
        related_surface(emission_ev='0'), functions='float3 _MaskObjectPosition;\nfloat _MaskRadius;\n',
        vertex=read('cushion_vertex'))


def gradient_shader():
    textures = {key: value for key, value in STANDARD_TEXTURES.items() if key != '_baseColour'}
    intensity = '_emissiveColourIntensity_1'
    return opaque_shader(
        'Gradient', ['_gradientDriveMap', '_gradientMap'],
        {'_gradientMap': 'white', '_gradientDriveMap': 'white', **textures}, STANDARD_VECTORS,
        {**FIXED_EV_FLOATS, intensity: 1}, related_surface(read('gradient_base'), '_gradientDriveMap', intensity))


DUST_COLOUR = '_SampleTexture2D_b598b4f192874f83ad997c8ccc70a363_Texture_1'
DUST_MASK = '_SampleTexture2D_9d55f6094a760a8992799ea369f42019_Texture_1'
FENCE_MASK = 'Texture2D_BB9DA802'


def painted_shader():
    """bridge_pbr_standard_lerp_bc and its opacity copy. Their tints were never exposed and stay zero."""
    vectors = {'_UVs': NEUTRAL_UV, '_emissiveColour': ZERO, '_baseColourA': '(1,0,0,0)', '_baseColourB': '(0,0,1,0)',
               'Vector4_21837265': NEUTRAL_UV, 'Vector4_19E12CA5': NEUTRAL_UV, 'Color_DFA3E27': '(0.9056604,0.868969,0.764685,0)'}
    base = read('painted_base').replace('DUST_MASK', DUST_MASK).replace('DUST_COLOUR', DUST_COLOUR)
    surface = related_surface(base, emission_ev='0').replace('_tintR, _tintG, _tintB, 0)', '0, 0, 0, 0)')
    return opaque_shader(
        'Painted', ['_baseColour', FENCE_MASK], {**STANDARD_TEXTURES, DUST_COLOUR: 'white', DUST_MASK: 'white', FENCE_MASK: 'white'},
        vectors, {**FIXED_EV_FLOATS, 'Boolean_D132D61F': 1}, surface,
        clip=f'if (_AlphaClip != 0) clip(SAMPLE_TEXTURE2D({FENCE_MASK}, sampler{FENCE_MASK}, {OBJECT_UV}).r - 0.5);')


def uv_mask_shader():
    """ss2_uv_mask: the U coordinate selects one of ten colour bands, each 0.1 wide."""
    vectors, floats, bands = {'_uvTilingOffset': NEUTRAL_UV}, {}, []
    for number in range(1, 11):
        key = f'{number:02d}'
        vectors.update({f'_uvMaskBaseColour{key}': '(1,0,0,1)', f'_uvMaskEmission{key}': '(1,0,0,0)'})
        floats.update({f'_uvMaskMetallic{key}': 0, f'_uvMaskGloss{key}': 0.5, f'_emissionIntensity{key}': 0})
        bands.append(f'if (band > {(number - 1) / 10} && band <= {number / 10}) {{ bandColour = _uvMaskBaseColour{key}.rgb; '
                     f'bandMetal = _uvMaskMetallic{key}; bandGloss = _uvMaskGloss{key}; '
                     f'bandEmission = _uvMaskEmission{key}.rgb; bandEV = _emissionIntensity{key}; }}')
    bands[0] = bands[0].replace('band > 0.0 && ', '')
    return opaque_shader(
        'UvMask', ['_normalMap'], {'_normalMap': 'bump', '_occlusionMap': 'white'}, vectors,
        {**floats, '_useUV1Masking': 0, '_useUV01Textures': 0, '_normalMapStrength': 1, '_occlusionMapIntensity': 1},
        read('uv_mask').replace('BANDS', '\n'.join(bands)))


LEAF = 'Texture2D_8ED1370B'


def tree_shader():
    """Leaf cards that open towards the camera. Effect blend, size, inflate, wind, smoothness."""
    floats = {'Vector1_102A1ADD': 0, 'Vector1_218FDD52': 1, 'Vector1_8501F0B2': 0, 'Vector1_2989D983': 0.5,
              'Vector1_F388E3F5': 2, 'Vector1_2CC84FF4': 1, 'Vector1_9A366E79': 0.2, 'Vector1_C26EBDFE': 0,
              'Vector1_9AA82EBD': 0}
    return opaque_shader(
        'Tree', [LEAF], {LEAF: 'white'},
        {'Color_12311D30': WHITE, 'Color_D2DF4BAA': WHITE, '_Transmittance': ZERO}, floats, read('tree_surface'),
        functions=read('tree'), vertex=read('tree_vertex'),
        clip=f'if (_AlphaClip != 0) clip(SAMPLE_TEXTURE2D({LEAF}, sampler{LEAF}, uv0).a - 0.5);', transmission=True)


PREMULTIPLY = '#define _ALPHAPREMULTIPLY_ON 1'
DEPTH_INCLUDE = '#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"\n'
PARTICLE = 'Texture2D_23DD87FD'
SOFT_NORMAL, THICK_NORMAL = 'Texture2D_8c89fa07fcc44fdaa6658986762b4935', 'Texture2D_d18467aa3d874d62a00993745488d6b0'
GLINT = '_sgvfxsparkle_1f6bdae3d7ed808db5a811fd0fb4c346_Texture2D7EEC065E_2039622641'


def lit_particle(family, normal_map, normal, smoothness, fade, power, floats):
    surface = read('particle_lit')
    for key, value in {'SMOOTHNESS': smoothness, 'NORMAL': normal, 'ALPHA_POWER': power, 'FADE': fade}.items():
        surface = surface.replace(key, value)
    return opaque_shader(family, [PARTICLE], {PARTICLE: 'white', normal_map: 'bump'}, {fade: '(0,1,0,0)'}, floats, surface,
                         functions=DEPTH_INCLUDE + read('soft'), defines=PREMULTIPLY)


def soft_particle_shader():
    """ParticleLit and ParticleLitSoft. The graph reads its normal map without unpacking it."""
    smoothness = 'Vector1_316be17271c946c38ac9ef6491602bec'
    return lit_particle('ParticleSoft', SOFT_NORMAL, f'SAMPLE_TEXTURE2D({SOFT_NORMAL}, sampler{PARTICLE}, i.uv.xy).rgb',
                        smoothness, 'Vector2_3782A8B8', '1', {smoothness: 0.5})


def foam_particle_shader():
    """ParticleLitTranslucent, used by foam. Its transmission profile is white and thick, so it is left out."""
    smoothness, strength = 'Vector1_d5e607dfcac14c13a2c3c7f7ca64c1b3', 'Vector1_22672bf5c43c44da93a5206e9be4af7f'
    power = 'Vector1_f4d154e511204bdd9601f0ab9d2f319b'
    normal = f'UnpackGraphNormal(SAMPLE_TEXTURE2D({THICK_NORMAL}, sampler{PARTICLE}, i.uv.xy), {strength})'
    return lit_particle('ParticleFoam', THICK_NORMAL, normal, smoothness, 'Vector2_1e746094eacf42ac927b27badbc09a77',
                        power, {smoothness: 0, strength: 0, power: 1})


def spark_particle_shader():
    base, normal, warp = 'Texture2D_CDA70B61', 'Texture2D_D362E804', 'Texture2D_4F237303'
    return opaque_shader(
        'ParticleSpark', [base, warp, GLINT], {base: 'white', normal: 'bump', warp: 'bump', GLINT: 'black'},
        {'Distortion_UVXY': ZERO},
        {'normal_str': 1, 'Alpha_Pow': 1, 'SoftP_Dep': 2, 'SoftP_Pow': 2, 'Vector1_A983A1AE': 0.5, 'Distortion_Max': 0.2,
         'Vector1_DE20050A': 2, 'Distortion': 0, 'Vector1_EDC68AA3': 0, 'Vector1_9B42F022': 1.6},
        read('spark_particle').replace('GLINT', GLINT), functions=DEPTH_INCLUDE + read('soft'))


def bubble_shader():
    base, normal = 'Texture2D_CDA70B61', 'Texture2D_D362E804'
    return opaque_shader(
        'ParticleBubble', [base], {base: 'white', normal: 'bump'},
        {'Color_E9C895DA': '(0.06259584,0,0.5,0)', 'Color_6425A3D4': '(0.5882353,1,0.8729049,0)'},
        {'normal_str': 5, 'Vector1_ee420c5a6d8640c99e4133575e23cdc8': 3.5, 'Vector1_4044F3A0': 0.5,
         'Vector1_8e24623c59b8402aa305956ac377c892': 0.5},
        read('bubble'), functions=DEPTH_INCLUDE + read('soft'), defines=PREMULTIPLY)


def plastic_shader():
    return opaque_shader('Plastic', ['_BumpMap'], {'_BumpMap': 'bump'}, {'_BaseColor': WHITE},
                         {'_NormalScale': 1, '_Metallic': 0, '_Smoothness': 0}, read('plastic'), defines=PREMULTIPLY)


def unlit_particle_shader():
    texture = 'Texture2D_8FEEBB68'
    return opaque_shader('ParticleUnlit', [texture], {texture: 'white'}, {'Vector2_4F8D01F9': '(0,1,0,0)'}, {},
                         read('particle_unlit'), template='Unlit', soft=read('soft'))


def unlit_shader():
    return opaque_shader('Unlit', ['_UnlitColorMap'], {'_UnlitColorMap': 'white'},
                         {'_UnlitColor': WHITE, '_EmissionColor': ZERO}, {'_EmissiveExposureWeight': 1},
                         read('unlit'), template='Unlit').replace(
        'float4 _UnlitColor;', 'float4 _UnlitColor, _UnlitColorMap_ST;', 1)


def twinkle_shader():
    noise = '_SampleTexture2D_9ebad664de92492eb44a1e61abb37c68_Texture_1'
    return opaque_shader(
        'Twinkle', [noise], {noise: 'black'}, {'_baseColour': '(0.5,0.5,0.5,0)', '_emissiveColour': ZERO},
        {'_emissionIntensity': 1, '_emissionIntensityMultiplierMin': 0.8, '_emissionIntensityMultiplierMax': 1,
         '_emissionExposureWeight': 1, '_enableTwinkle': 1, '_twinkleSpeed': 0.2, '_twinkleOffsetFrequency': 2},
        read('twinkle').replace('NOISE', noise), template='Unlit')


OPAQUE_FAMILIES = {'Standard': standard_shader, 'Cutout': cutout_shader, 'Dissolve': dissolve_shader,
                   'Layered': layered_shader, 'Foliage': foliage_shader, 'Skin': skin_shader,
                   'TextureLerp': texture_lerp_shader, 'Vegetation': vegetation_shader,
                   'Glass': glass_shader, 'ClearLit': clear_lit_shader, 'BowlWater': bowl_water_shader, 'MaskedTranslucent': masked_translucent_shader, 'Conveyor': conveyor_shader,
                   'Cushion': cushion_shader, 'Gradient': gradient_shader, 'Painted': painted_shader,
                   'UvMask': uv_mask_shader, 'Tree': tree_shader, 'ParticleSoft': soft_particle_shader,
                   'ParticleFoam': foam_particle_shader, 'ParticleSpark': spark_particle_shader,
                   'ParticleBubble': bubble_shader, 'Plastic': plastic_shader}
UNLIT_FAMILIES = {'ParticleUnlit': unlit_particle_shader, 'Unlit': unlit_shader, 'Twinkle': twinkle_shader}
