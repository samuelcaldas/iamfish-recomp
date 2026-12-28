"""Shader families used by a handful of materials each: props, sprays, lasers and windows.

Inputs: scripts/urp_shaders/*.hlsl. Imported by urp_conversion.py; writes nothing.
"""
from urp_opaque import DEPTH_INCLUDE, PREMULTIPLY, WHITE, ZERO, opaque_shader, read

SOFT = DEPTH_INCLUDE + read('soft')
IDENTITY = '(1,1,0,0)'
FLICKER = '_Texture2DAsset_f7cdcb8327f548e3b1736bd42d16a682_Out_0'
STREAK, RIPPLES = 'Texture2D_24aed196dfb64db3bda0fe4ad68ac507', 'Texture2D_87d5fb8496e54c62aed9f848dcfdacae'
FLOW = 'Vector4_ca4eefe52a884d2bae0f6ae5c00412d9'
WINDOW_FLOATS = {'_cubemapSaturation': 1, '_cubemapIntensity': 0.8, '_parallaxReferenceHeight': 1, '_parallaxScale': -0.5,
                 '_parallaxScaleRatioNetCurtain': 0.5}
SPUN = """float2 Spun(float2 uv, float angle) {
    float s = sin(angle), c = cos(angle);
    return mul(float2x2(c, s, -s, c), uv - 0.5) + 0.5;
}
"""


def filled(name, **values):
    """Read one surface and fill in the serialized property names."""
    text = read(name)
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def spray_shader():
    a, b, shape = 'Texture2D_ED8D7AB9', 'Texture2D_F5854A51', 'Texture2D_59549E4'
    return opaque_shader(
        'JetSpray', [a, b], {a: 'white', 'Texture2D_B7A0CFA9': 'bump', b: 'white', 'Texture2D_99E8168B': 'bump', shape: 'white'},
        {'Color_60FBEAC6': '(0.3909431,0.8313726,0.2627451,0)', 'Color_E58BA67F': '(0.482,0.766,0.957,0)',
         'Vector4_B71C7C02': IDENTITY, 'Vector4_B1E2A70E': IDENTITY, 'Vector2_9BC96617': '(0,0.5,0,0)'},
        {'Vector1_EF08A506': 1, 'Vector1_8DFB204A': 1, 'Vector1_CF2FA016': 0.5, 'Vector1_B515562C': 1, 'Vector1_3FBB244B': 0,
         'Vector1_641356DE': 0, 'Vector1_85C69895': 1, 'Vector1_A0E81A49': 0.25, 'Vector1_994CB2F3': 0.25, 'Vector1_EC5515A5': 3,
         'Vector1_35777E53': 1, 'Vector1_58360FE2': 1, 'Vector1_64F302DF': 1, 'Vector1_C652B8': 1},
        read('spray'), defines=PREMULTIPLY)


def mist_shader():
    textures = {'Texture2D_4A96AFDE': 'white', 'Texture2D_BC02E89F': 'white', 'Texture2D_E5410D36': 'black'}
    return opaque_shader(
        'Mist', list(textures), textures,
        {'Vector4_F06376AE': IDENTITY, 'Vector4_67BA8E58': IDENTITY, 'Color_13587CAC': '(236.9255,610.3843,1024,1)'},
        {'Vector1_4DE5785C': 0, 'Vector1_F94B66B0': 1, 'Vector1_8C1AC9E': 1, 'Vector1_2BAFF3DA': 1, 'Vector1_FF361AD6': 1,
         'Vector1_8C230980': 1, 'Vector1_BE26FFA9': 1, 'Sparkle_Amount': 0.8, 'Vector1_BEE0BD9': 2, 'Vector1_1C821E1D': 1},
        read('mist'), functions=SOFT, defines=PREMULTIPLY)


def stomach_shader():
    return opaque_shader('Stomach', ['_BaseMap'], {'_BaseMap': 'white', '_BumpMap': 'bump'},
                         {'_BaseColor': WHITE, '_AcidColor': '(0,0.9716981,0.04100852,0.8980392)'},
                         {'_Smoothness': 0, '_NormalStrength': 1, '_AcidHeight': 0, '_IsBack': 0}, read('stomach'), defines=PREMULTIPLY)


def atlas_shader():
    mask = 'Texture2D_8b08eda2f6814aef87bee1e4f4f9fb00'
    return opaque_shader(
        'Atlas', ['_atlasMap'], {'_atlasMap': 'white', '_normalMap': 'bump', mask: 'white'}, {},
        {'_numberColumns': 4, '_numberRows': 4, '_glossMin': 0, '_glossMax': 1, '_normalStrength': 1, '_seedFrequency': 2,
         '_alphaClipThreshold': 0.5, '_metallicSrength': 0, 'Vector1_e48283908ae247d68a19f5cbaf232355': 0},
        read('atlas_plain').replace('i.seed.x', 'AtlasSeed(ObjectOrigin(), _seedFrequency)'), functions=read('atlas'))


def bottle_shader():
    """Label, glass and cap each pick their own atlas cell; vertex red and green select the part."""
    textures, floats, surface = {}, {'_scriptDrivenWSP': 0}, 'float3 origin = _scriptDrivenWSP != 0 ? _FixedPosition.xyz : ObjectOrigin();\n'
    for part in ('label', 'glass', 'cap'):
        textures.update({f'_{part}BaseColour': 'white', f'_{part}MGO': 'white', f'_{part}NormalMap': 'bump'})
        floats.update({f'_{part}{name}': value for name, value in {
            'NumberColumns': 1, 'NumberRows': 1, 'EnableDynamicAtlas': 0, 'UnnormalisedCellUVs': 0, 'SeedFrequency': 1,
            'NormalStrength': 1, 'MetallicStrength': 0, 'GlossMin': 0, 'GlossMax': 1}.items()})
        surface += read('bottle_part').replace('PART', part)
    floats['_labelAlbedoDarkening'] = 1
    surface += """surface.albedo = lerp(lerp(labelColour * _labelAlbedoDarkening, glassColour, i.color.r), capColour, i.color.g);
half2 gloss = lerp(lerp(labelGloss, glassGloss, i.color.r), capGloss, i.color.g);
surface.metallic = gloss.x;
surface.smoothness = gloss.y;
surface.occlusion = 1;
surface.normalTS = lerp(lerp(labelNormal, glassNormal, i.color.r), capNormal, i.color.g);"""
    return opaque_shader('Bottles', ['_labelBaseColour'], textures, {'_FixedPosition': ZERO}, floats, surface, functions=read('atlas'))


def neon_shader():
    return opaque_shader(
        'Neon', [FLICKER], {FLICKER: 'white'}, {'_baseColour': ZERO, '_emissiveColour': '(1,0,0.2935429,0)'},
        {'_gloss': 1, '_emissiveColourExposureWeight': 1, '_emissiveColourIntensity': 1, '_emissiveMultiplierMin': 0.75,
         '_emissiveMultiplierMax': 1, '_flickerAnimPhaseFrequency': 2}, filled('neon', FLICKER=FLICKER))


def hedge_shader():
    wind = """float2 gust = TransformObjectToWorld(a.position).xz + _Time.y * float2(_windSpeedX, _windSpeedZ) * _windSpeedGlobal;
a.position.xz += (SimpleNoise(gust * _windScale) - 0.5) * a.lightmapUV.y * 2 * _windStrength;"""
    return opaque_shader(
        'Hedge', ['_utilityMap'], {'_utilityMap': 'white'},
        {'_uvs': IDENTITY, '_baseColourA': WHITE, '_baseColourB': WHITE, '_gradientColour': ZERO},
        {'_baseColourShellDarkening': 0.8, '_gradientColourOpacity': 1, '_gradientColourInvert': 0, '_gradientOffset': 0,
         '_glossMin': 0, '_glossMax': 1, '_windScale': 1, '_windStrength': 0.05, '_windSpeedX': 1, '_windSpeedZ': 0.8,
         '_windSpeedGlobal': 1}, read('hedge'), functions=read('noise'), vertex=wind)


def web_shader():
    sway = """float2 gust = (TransformObjectToWorld(a.position).xz + _Time.y * _windSpeed) * _windScale;
a.position += (SimpleNoise(gust) - 0.5) * _windStrength * 2 * a.color.r;"""
    return opaque_shader('Web', ['_webMap'], {'_webMap': 'white'}, {'_webMapUVs': IDENTITY, '_webColour': WHITE},
                         {'_webBrightness': 0.5, '_gloss': 0.5, '_windScale': 3, '_windSpeed': 1, '_windStrength': 0.05,
                          '_alphaModFloodErode': 0}, read('web'), functions=read('noise'), vertex=sway, defines=PREMULTIPLY)


def suction_shader():
    return opaque_shader(
        'Suction', [STREAK], {STREAK: 'white', RIPPLES: 'bump'},
        {FLOW: IDENTITY, 'Color_af6fe3747c3148f9a4577ce92ea76368': '(0.4009434,0.8798379,1,0)'},
        {'Vector1_c9cc1f6a61be45e2ac3c11e5fe4e42a3': 1, 'Vector1_07adb1a3bff64c35b8edf4694322f8ba': -0.7,
         'Vector1_0a32e398d88d4f6b8a49527fbfc3bd31': 0.77, 'Vector1_1c272a4104c24b939c91fc1544ddb06e': 18, '_alpha': 0.8,
         'Vector1_cf75035ac50d4331a25ffedf9c897db0': 0.6, 'Vector1_638923684375449798f8b6603f37b6a8': 1.3, '_DepthFade': 1,
         '_DepthOpacity': 1}, filled('suction', STREAK=STREAK, RIPPLES=RIPPLES, FLOW=FLOW), functions=SOFT, defines=PREMULTIPLY)


def laser_shader():
    beam, colour = 'Texture2D_e9e20093055c4e76a9b83d807dfbd15e', 'Color_9d07a1f7ee1848e9abee686af108fcee'
    softness = 'Vector1_49a454b670b9455bbc9da150a9047c14'
    floats = {f'Vector1_{name}': 0 for name in (
        'a2cbebe2c2724254bec335dd672aec28', 'fb0cd5dd4efa45039f415f969614821b', 'bd126aa974df4d1f929edba928d01bf3',
        'd035c716f58041f2b1911fce44137257', '340236fba99e4036805b9d7bb78d9f62', '71a6b245ce424f0da1779b5f6c8cd40e',
        'e0a0d29fa56f469e81a64ccd8e55873c')}
    return opaque_shader('Laser', [beam], {beam: 'white'}, {colour: ZERO},
                         {**floats, 'Vector1_01acbbe1e09548178fdf47b069aa1d32': 0.75, softness: 0},
                         filled('laser', BEAM=beam, COLOUR=colour, SOFTNESS=softness), template='Unlit', soft=read('soft'),
                         vertex=filled('laser_vertex', BEAM=beam))


def laser_glow_shader():
    beam, colour = 'Texture2D_96f27ba02abf4a10b700b36e997a47da', 'Color_aa3d1a374cb24345b334985c1e57f0e3'
    spin = 'Vector1_698f3550222545089af08e7b5b45f91a'
    return opaque_shader('LaserGlow', [beam], {beam: 'white'}, {colour: ZERO}, {spin: 0},
                         filled('laser_glow', BEAM=beam, COLOUR=colour, SPIN=spin), template='Unlit', soft=SPUN)


def sparkle_shader():
    return opaque_shader('Sparkle', [], {}, {'_emissive_col': WHITE}, {}, 'shown.rgb = i.color.rgb * _emissive_col.rgb;\n',
                         template='Unlit')


def window_shader(family, layer, textures, vectors, floats):
    utility = '_curtainUtilityMap'
    return opaque_shader(family, [utility, '_cubemap'], {utility: 'white', '_cubemap': 'black', **textures},
                         {'_cubemapTint': WHITE, '_netCurtainColour': WHITE, **vectors}, {**WINDOW_FLOATS, **floats},
                         read('window').replace('// WINDOW\n', read(layer)), functions=read('atlas'))


def curtains_shader():
    return window_shader(
        'Curtains', 'window_curtains', {'_curtainNormalMap': 'bump'},
        {'_curtainColour': WHITE, '_curtainColourEdge': WHITE, '_glossUVs': IDENTITY},
        {'_curtainColourEdgePower': 0.8, '_globalCurtainDarkening': 0.5, '_glossMin': 0, '_glossMax': 1,
         '_glossEnableAutoUVOffsetU': 0, '_glossEnableAutoUVOffsetV': 0, '_glossAutoUVOffsetSpeed': 0.5})


def blinds_shader():
    return window_shader(
        'Blinds', 'window_blinds', {}, {'Color_4E835C34': WHITE, 'Color_7B8146E2': WHITE},
        {'_globalDarkening': 0.5, '_glassGloss': 1, '_blindsMaxDescent': 0.8, '_blindsOffsetSpeed': 0.1, 'Vector1_435F6109': 1})


def trim_shader():
    """Seven trims by row; the program adds trim E twice and trims C and F have a single gloss."""
    colours = {f'_trim{trim}Colour0{n}': WHITE for trim in 'ABCDEG' for n in range(1, 5)}
    glosses = {f'_trim{trim}Gloss': '(1,1,1,1)' for trim in 'ABDEG'}
    floats = {'_globalMetallicStrength': 0, '_trimCGloss': 1, '_trimFGloss': 1}
    floats.update({f'_trim{trim}{name}': 1 for trim in 'ABCDEFG' for name in ('NormalStrength', 'AOIntensity')})
    chain = ''
    for trim, limit in reversed((('A', 0.0625), ('B', 0.125), ('C', 0.25), ('D', 0.375), ('E', 0.5625), ('F', 0.75))):
        paint = ' + '.join(f'_trim{trim}Colour0{n}.rgb * cell.{axis}' for n, axis in enumerate('xyzw', 1))
        gloss = f'dot(_trim{trim}Gloss, cell)'
        if trim == 'C':
            paint = 'lerp(lerp(lerp(_trimCColour01.rgb, _trimCColour02.rgb, i.color.r), _trimCColour03.rgb, i.color.g), _trimCColour04.rgb, i.color.b)'
        if trim == 'F':
            paint = '_trimFColour.rgb'
        if trim in 'CF':
            gloss = f'_trim{trim}Gloss'
        if trim == 'E':
            paint, gloss = f'2 * ({paint})', f'2 * {gloss}'
        chain += (f'if (row <= {limit}) {{ paint = {paint}; gloss = {gloss}; bump = _trim{trim}NormalStrength; '
                  f'shade = _trim{trim}AOIntensity; }}\n')
    return opaque_shader('Trim', ['_baseColourMap'], {'_baseColourMap': 'white', '_mgoMap': 'white', '_normalMap': 'bump'},
                         {**colours, '_trimFColour': WHITE, **glosses}, floats, read('trim').replace('// TRIMS\n', chain))


def bread_shader():
    crust, bumps = 'Texture2D_7f49436ac46542be995c35a789bd803f', 'Texture2D_ce499e3d047c4fc38bc6dcf1beecdd6e'
    colour = 'Color_3bb7fadb9a6640729ef9d38cc1f57b3f'
    floats = {f'Vector1_{name}': 0 for name in ('8ba9a60d6e7f4b28889fb05869a1bbaf', '4252f6a524af4109a3f1250ed4591861',
                                              '792ba9e405a14937a32d5c379d47c0ec')}
    return opaque_shader('Bread', [crust], {crust: 'white', bumps: 'bump'}, {colour: WHITE}, floats,
                         filled('bread', CRUST=crust, BUMPS=bumps, COLOUR=colour), vertex=read('bread_vertex'))


def stink_shader():
    names = {'WARPTILING': 'Vector2_f2994cc84dfd40aaa6a49065267007c1', 'WARPPANNING': 'Vector2_d0918da20e184b10a558e03df88bce7a',
             'TILING': 'Vector2_fd72a95580574cdd9a3dee948e223353', 'PANNING': 'Vector2_530e50cf005e4808a8b136e96178ceec',
             'REMAP': 'Vector2_e3614decfaf04808a3d62a66853ae263'}
    smoke, colour = 'Texture2D_fc8252af3d79458cbdafdc0f40de5cf8', 'Color_44ba0ca6e12b49049fd9545282c431d8'
    warping, softness = 'Vector1_25857ca78a9f48d5908b48079068fe64', 'Vector1_20320469b72e4ef48c433e29ca903a4d'
    return opaque_shader('Stink', [smoke], {smoke: 'white'}, {colour: ZERO, **{name: IDENTITY for name in names.values()}},
                         {warping: 0, softness: 0},
                         filled('stink', **names, SMOKE=smoke, COLOUR=colour, WARPING=warping, SOFTNESS=softness),
                         template='Unlit', soft=read('soft') + read('atlas'))


def atmosphere_shader():
    return opaque_shader('Atmosphere', [], {}, {'_LightDirection': '(-0.47,0.57,0.6,0)', 'Color_B055460E': '(0,35.63922,47.93726,1)'},
                         {'Vector1_A857B7B9': 1, 'Vector1_C8E704C5': 18, 'Boolean_ACB3B4BD': 1, 'Vector1_95F3B240': 5,
                          'Vector1_AF3075F1': 2}, read('atmosphere'), template='Unlit')


PROP_FAMILIES = {'JetSpray': spray_shader, 'Mist': mist_shader, 'Stomach': stomach_shader, 'Atlas': atlas_shader,
                 'Bottles': bottle_shader, 'Neon': neon_shader, 'Hedge': hedge_shader, 'Web': web_shader,
                 'Suction': suction_shader, 'Curtains': curtains_shader, 'Blinds': blinds_shader, 'Trim': trim_shader,
                 'Bread': bread_shader}
GLOW_FAMILIES = {'Laser': laser_shader, 'LaserGlow': laser_glow_shader, 'Sparkle': sparkle_shader, 'Stink': stink_shader,
                 'Atmosphere': atmosphere_shader}
