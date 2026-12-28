"""Versioned conversion rules for Unity 2020.3 / URP 10.5."""
import json
import re
from pathlib import Path
from urp_reference import GUID, MASK, OWNER, SCRIPT
from urp_camera_masks import URP_CAMERA_DATA_GUID

# Version 2 added source-graph-scoped texture semantics for collectible and
# premultiplied-particle graphs. Version 3 binds the Tree graph's Color input
# only when its source texture is the migrated URP/Lit base map.
RULE_VERSION = 3
HD_CAMERA = '23c1ce4fb46143f46bc5cb5224c934f6'
LIT = '933532a4fcc9baf4fa0491de14d08ed7'


LIGHTING = json.loads(Path(__file__).with_name('urp_lighting.json').read_text())


def light_target(source, settings):
    # Reproduces the existing Linux staging values; scene approval is separate.
    value = float(source)
    if value < settings['keep_below']:
        return source
    mapped = max(settings['minimum'], min(settings['maximum'], value * settings['scale']))
    return format(round(mapped, 2), 'g')


def convert_cameras(text, expected, lights=None, settings=None):
    """Patch only the script and owned fields of linked camera data documents."""
    issues = []
    found = set()
    chunks = text.split('\n--- !u!')
    owners = {}
    for doc in chunks:
        if doc.startswith('1 &'):
            key = doc[3:].partition('\n')[0]
            owners[key] = set(re.findall(r'(?m)^  - component: \{fileID: (-?\d+)\}$', doc))
    seen_lights = set()
    for index, doc in enumerate(chunks):
        if lights and settings and doc.startswith('108 &'):
            owner = OWNER.search(doc)
            if owner and owner[1] in lights:
                key = owner[1]
                target = light_target(lights[key], settings)
                updated, count = re.subn(r"(?m)^  m_Intensity: .*?$", "  m_Intensity: " + target, doc)
                if count != 1 or key in seen_lights:
                    issues.append(f"ambiguous Light {key}")
                else:
                    chunks[index] = updated
                    seen_lights.add(key)
        if not doc.startswith('114 &') or (HD_CAMERA not in doc and URP_CAMERA_DATA_GUID not in doc):
            continue
        script, owner, mask = SCRIPT.search(doc), OWNER.search(doc), MASK.search(doc)
        if not script or script[1] not in (HD_CAMERA, URP_CAMERA_DATA_GUID):
            continue
        component = doc[5:].partition('\n')[0]
        if not owner or component not in owners.get(owner[1], ()) or not mask:
            issues.append(f'unlinked camera data or missing mask {component}')
            continue
        key = owner[1]
        if key in found:
            issues.append(f'duplicate camera data {key}')
            continue
        found.add(key)
        bits = expected.get(key)
        if bits is None:
            bits = mask[1]
        doc = doc[:mask.start()] + f'  m_VolumeLayerMask:\n    serializedVersion: 2\n    m_Bits: {bits}' + doc[mask.end():]
        if script[1] == HD_CAMERA:
            doc = SCRIPT.sub(lambda m: m[0].replace(HD_CAMERA, URP_CAMERA_DATA_GUID), doc, count=1)
            doc = doc.replace('\n  volumeAnchorOverride:', '\n  m_VolumeTrigger:')
        if '\n  m_RenderPostProcessing:' in doc:
            doc = re.sub(r'(?m)^  m_RenderPostProcessing: .*$', '  m_RenderPostProcessing: 1', doc)
        else:
            doc = doc.rstrip('\n') + '\n  m_RenderPostProcessing: 1' + ('\n' if doc.endswith('\n') else '')
        chunks[index] = doc
    if settings and len(seen_lights) != settings['light_count']:
        issues.append('light identity mismatch')
    issues.extend(f'missing camera data {k}' for k, value in expected.items() if value is not None and k not in found)
    return '\n--- !u!'.join(chunks), issues, len(found)


def resolve_texture(source, reference, assets):
    """AssetRipper regenerates GUIDs on independent exports."""
    match = re.search(r'guid: ([a-f0-9]{32})', source)
    if not match:
        return source
    relative = reference['guid_paths'].get(match[1])
    if not relative:
        return None
    meta = assets / relative
    if not meta.is_file():
        # Preparation renames the second path of case-colliding assets.
        asset = meta.with_suffix('')
        renamed = list(asset.parent.glob(f'{asset.stem}_case[0-9]*{asset.suffix}.meta'))
        if len(renamed) == 1:
            meta = renamed[0]
    if not meta.is_file() or not meta.with_suffix('').is_file():
        return None
    target = GUID.search(meta.read_text())
    return source.replace(match[1], target[1]) if target else None


TRANSITIONS = {'Dissolve': 't', 'WipeLeft': 'step(1.0 - uv.x, t)',
               'WipeRight': 'step(uv.x, t)', 'WipeUp': 'step(uv.y, t)',
               'WipeDown': 'step(1.0 - uv.y, t)'}


def transitions(assets, changes):
    for name, weight in TRANSITIONS.items():
        path = assets / 'Resources/transitions' / f'wellfired{name.lower()}.shader'
        if not path.exists():
            continue
        original = path.read_text()
        if 'DummyShaderTextExporter' not in original and '// iamfish transition v1' not in original:
            continue
        header = original.partition('//')[0]
        if f'Shader "WellFired/{name}"' not in header:
            changes.pending.append(str(path))
            continue
        changes.write(path, header + """// iamfish transition v1
    SubShader {
        Tags { "RenderPipeline"="UniversalPipeline" }
        Pass {
            Cull Off ZWrite Off ZTest Always
            HLSLPROGRAM
            #pragma vertex vert_img
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex, _SecondTex;
            float _Alpha;
            half4 frag(v2f_img input) : SV_Target {
                float2 uv = input.uv;
                float t = saturate(_Alpha);
                half4 a = tex2D(_MainTex, uv);
                half4 b = tex2D(_SecondTex, uv);
                return lerp(a, b, t <= 0 ? 0 : t >= 1 ? 1 : WEIGHT);
            }
            ENDHLSL
        }
    }
}
""".replace('WEIGHT', weight))


SHADERS = {'Standard': '9849da350bd44eb39477174c5328dca4',
           'Water': '9849da350bd44eb39477174c5328dca1',
           'Lens': '9849da350bd44eb39477174c5328dca2',
           'Layered': '9849da350bd44eb39477174c5328dca3',
           'Dissolve': '9849da350bd44eb39477174c5328dca5',
           'BowlWater': '9849da350bd44eb39477174c5328dca6',
           'Foliage': '9849da350bd44eb39477174c5328dca7',
           'ParticleClip': '9849da350bd44eb39477174c5328dca8',
           'TextureLerp': '9849da350bd44eb39477174c5328dca9',
           'Cutout': '9849da350bd44eb39477174c5328dcaa'}
SOURCE = Path(__file__).parent / 'urp_shaders'


def layered_shader():
    """Expand the four serialized layer schemas into explicit HLSL bindings."""
    sections = {key: [] for key in ('PROPERTIES', 'TEXTURES', 'PARAMETERS', 'LAYERS')}
    layer = (SOURCE / 'layer.hlsl').read_text()

    def declare(key, kind='Float', default='0'):
        sections['PROPERTIES'].append(f'{key} ("{key}", {kind}) = {default}')
        if kind == '2D':
            sections['TEXTURES'].append(f'TEXTURE2D({key});')
        else:
            sections['PARAMETERS'].append(('float4 ' if kind == 'Vector' else 'float ') + key + ';')

    declare('_globalBaseColourNoiseMap', '2D', '"white" {}')
    for channel in 'RGB':
        declare(f'_GBCNM{channel}UVs', 'Vector', '(1,1,0,0)')
    for key in ('Intensity', 'AutoUVOffsetSpeed', 'EnableAutoUVOffsetU', 'AutoUVOffsetV'):
        declare('_GBCNM' + key)
    for number, weight in enumerate(('1', 'i.weights.r', 'i.weights.g', 'i.weights.b')):
        prefix = f'_lyr0{number}'
        for key, default in [('BaseColour', 'white'), ('MGOE', 'white'),
                             ('NormalMap', 'bump'), ('TintMask', 'black')]:
            prop = prefix + key
            sections['PROPERTIES'].append(f'{prop} ("{prop}", 2D) = "{default}" {{}}')
            sections['TEXTURES'].append(f'TEXTURE2D({prop});')
        for key in ('UVs', 'TintR', 'TintG', 'TintB', 'EmissionColour', 'NormalStrength',
                    'MetallicStrength', 'GlossMin', 'GlossMax', 'UseAlbedoTintMask',
                    'EnableEmission', 'EmissiveColourIntensity'):
            prop = prefix + key
            vector = key.startswith('Tint') or key in ('EmissionColour', 'UVs')
            default = '(1,1,0,0)' if key == 'UVs' else '(1,1,1,1)' if vector else '0'
            kind = 'Vector' if vector else 'Float'
            sections['PROPERTIES'].append(f'{prop} ("{prop}", {kind}) = {default}')
            sections['PARAMETERS'].append(('float4 ' if vector else 'float ') + prop + ';')
        code = layer
        if number:
            contrast = ('', '_lyr01VertexColourRContrast', '_Lyr02VertexColourGContrast', '_Lyr03VertexColourBContrast')[number]
            declare(contrast, 'Float', '1')
            declare(prefix + 'VBMM', '2D', '"white" {}')
            declare(prefix + 'VBMMUVs', 'Vector', '(1,1,0,0)')
            for key in ('ChannelROrG', 'ChannelRGOrB', 'ChannelRGBOrA', 'Invert',
                        'EnableAutoUVOffsetU', 'EnableAutoUVOffsetV', 'AutoOffsetSpeed'):
                declare(prefix + 'VBMM' + key)
            modulation = (SOURCE / 'modulation.hlsl').read_text().replace('CONTRAST', contrast)
            code = code.replace('half weight = saturate(WEIGHT);', modulation)
        sections['LAYERS'].append(code.replace('LAYER', prefix).replace('WEIGHT', weight))
    sections['LAYERS'].append((SOURCE / 'noise.hlsl').read_text())
    template = (SOURCE / 'Layered.shader.in').read_text()
    for key, lines in sections.items():
        template = template.replace('// ' + key, '\n'.join(lines))
    return template


def install_shaders(assets, changes):
    for name, guid in SHADERS.items():
        path = assets / 'Shader' / f'IamFish{name}.shader'
        meta = path.with_suffix('.shader.meta')
        if meta.exists() or path.exists():
            if not meta.exists() or f'guid: {guid}\n' not in meta.read_text():
                raise ValueError(f'Foreign shader at {path}')
        else:
            changes.write(meta, f'fileFormatVersion: 2\nguid: {guid}\nShaderImporter:\n  externalObjects: {{}}\n')
        generators = {
            'Layered': layered_shader,
            'Standard': standard_shader,
            'Dissolve': dissolve_shader,
        }
        content = generators[name]() if name in generators else (SOURCE / f'{name}.shader').read_text()
        changes.write(path, content)


def shader_for(relative, source, reference):
    if relative in ('Material/eye_gloss.mat', 'Material/ege_gloss.mat'):
        return SHADERS['Lens']
    if '_lyr00BaseColour:' in source and '_lyr03BaseColour:' in source and '_SurfaceType: 1' not in source:
        return SHADERS['Layered']
    match = re.search(r'm_Shader: .*guid: ([a-f0-9]{32})', source)
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_pbr_standard Disolve.shader.meta':
        return SHADERS['Dissolve']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/IamFish_water_converted_Arbitrary Water Graph Custom Forward Stencil.shader.meta':
        return SHADERS['BowlWater']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_Foliage_wind.shader.meta':
        return SHADERS['Foliage']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_ParticleLitWaterClip.shader.meta':
        return SHADERS['ParticleClip']
    source_path = reference.get('guid_paths', {}).get(match[1]) if match else ''
    if source_path and 'LitDiffuseTextureLerp' in source_path:
        return SHADERS['TextureLerp']
    if source_path and ('pbr_standard_opacity' in source_path or 'pbr_standard_alpha' in source_path) and '_SurfaceType: 1' not in source:
        return SHADERS['Cutout']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_pbr_standard.shader.meta':
        return SHADERS['Standard']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_WaterGraph.shader.meta':
        return SHADERS['Water']
    return LIT


def standard_shader():
    textures = {'_baseColour': 'white', '_normalMap': 'bump', '_mgoeMap': 'white',
                '_tintMask': 'black', 'Texture2D_de65cdccc62040f28bf1363eefaf12cd': 'white'}
    vectors = ('_UVs', '_tintR', '_tintG', '_tintB', '_emissiveColour')
    floats = ('_enableAutoUVOffsetU', '_enableAutoUVOffsetV', '_autoUVOffsetSpeed',
              '_UseBaseColourTintMask', '_metallicStrength', '_glossMin', '_glossMax',
              '_enableIfMODGIsUsed', '_occlusionIntensity', '_normalMapStrength',
              '_enableIfStandAloneIsUsed', '_enableEmission', '_emissiveColourIntensity',
              '_enableAlbedoEmission', '_albedoEmissionIntensity')
    properties = [f'{key} ("{key}", 2D) = "{value}" {{}}' for key, value in textures.items()]
    properties.extend(f'{v} ("{v}", Vector) = (1,1,0,0)' for v in vectors)
    properties.extend(f'{v} ("{v}", Float) = 0' for v in floats)
    parameters = ['float4 ' + ', '.join(vectors) + ';', 'float ' + ', '.join(floats) + ';']
    template = (SOURCE / 'Layered.shader.in').read_text()
    template = template.replace('IAmFish/Layered', 'IAmFish/Standard').replace('sampler_lyr00BaseColour', 'sampler_baseColour')
    template = template.replace('// PROPERTIES', '\n'.join(properties))
    template = template.replace('// PARAMETERS', '\n'.join(parameters))
    template = template.replace('// TEXTURES', '\n'.join(f'TEXTURE2D({key});' for key in textures))
    return template.replace('// LAYERS', (SOURCE / 'standard.hlsl').read_text())


def dissolve_shader():
    """Port the serialized fish dissolve controls onto the source-aware standard shader."""
    shader = standard_shader().replace('Shader "IAmFish/Standard"', 'Shader "IAmFish/Dissolve"', 1)
    shader = shader.replace(
        '_Cull ("Cull", Float) = 2',
        '_Cull ("Cull", Float) = 2\n'
        '        _disolveValue ("DisolveValue", Range(0,1)) = 0\n'
        '        Vector1_5539ca0c36964186bbff7332efd87b79 ("EdgeThickness", Float) = 0.015\n'
        '        Color_a7ac5dc1aa5a4414bce65266f7897e7d ("EdgeColor", Color) = (0.4531862,1.236573,1.433962,0)',
        1,
    )
    shader = shader.replace(
        'float4 _IamFishIndirect;',
        'float4 _IamFishIndirect;\n'
        '            float _disolveValue, Vector1_5539ca0c36964186bbff7332efd87b79;\n'
        '            half4 Color_a7ac5dc1aa5a4414bce65266f7897e7d;\n'
        '            float hash21(float2 p) {\n'
        '                p = frac(p * float2(123.34, 456.21));\n'
        '                p += dot(p, p + 45.32);\n'
        '                return frac(p.x * p.y);\n'
        '            }\n'
        '            float valueNoise(float2 p) {\n'
        '                float2 cell = floor(p);\n'
        '                float2 blend = frac(p);\n'
        '                blend = blend * blend * (3.0 - 2.0 * blend);\n'
        '                float lower = lerp(hash21(cell), hash21(cell + float2(1,0)), blend.x);\n'
        '                float upper = lerp(hash21(cell + float2(0,1)), hash21(cell + 1.0), blend.x);\n'
        '                return lerp(lower, upper, blend.y);\n'
        '            }',
        1,
    )
    shader = shader.replace(
        'albedo = base * lerp(half3(1,1,1), tint, _UseBaseColourTintMask);',
        'albedo = base * lerp(half3(1,1,1), tint, _UseBaseColourTintMask);\n'
        'float2 dissolveUV = i.uv * _UVs.xy + _UVs.zw;\n'
        'dissolveUV += _Time.y * _autoUVOffsetSpeed * float2(_enableAutoUVOffsetU, _enableAutoUVOffsetV);\n'
        'float dissolveNoise = valueNoise(dissolveUV * 48.0);\n'
        'float dissolveAmount = saturate(_disolveValue);\n'
        'clip(dissolveNoise - dissolveAmount + 0.00001);\n'
        'half dissolveEdge = 1.0 - smoothstep(0.0, max(0.0001, Vector1_5539ca0c36964186bbff7332efd87b79), dissolveNoise - dissolveAmount);\n'
        'dissolveEdge *= step(0.0001, dissolveAmount);\n'
        'albedo = lerp(albedo, Color_a7ac5dc1aa5a4414bce65266f7897e7d.rgb, dissolveEdge);\n'
        'emission += Color_a7ac5dc1aa5a4414bce65266f7897e7d.rgb * dissolveEdge;',
        1,
    )
    if '_disolveValue' not in shader or 'clip(dissolveNoise - dissolveAmount' not in shader:
        raise ValueError('Could not inject fish dissolve behavior into the URP standard shader')
    # The stock depth and shadow passes would keep drawing the whole fish while
    # the forward pass dissolves. Leave those passes off until matching clipped
    # URP passes can be supplied; the forward pass still writes its own depth.
    shader = shader.replace('        UsePass "Universal Render Pipeline/Lit/ShadowCaster"\n', '')
    shader = shader.replace('        UsePass "Universal Render Pipeline/Lit/DepthOnly"\n', '')
    return shader
