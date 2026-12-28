"""Versioned conversion rules for Unity 2020.3 / URP 10.5."""
import json
import re
from pathlib import Path
from urp_exposure import light_intensity
from urp_opaque import OPAQUE_FAMILIES, UNLIT_FAMILIES
from urp_props import GLOW_FAMILIES, PROP_FAMILIES
from urp_vfx_water import WATER_FAMILIES
from urp_reference import GUID, MASK, OWNER, SCRIPT
from urp_camera_masks import URP_CAMERA_DATA_GUID

# Version 2 added source-graph-scoped texture semantics for collectible and
# premultiplied-particle graphs. Version 3 binds the Tree graph's Color input
# only when its source texture is the migrated URP/Lit base map.
# Version 4 converts lights, light scripts and exposure volumes per ADR 0004.
RULE_VERSION = 4
HD_CAMERA = '23c1ce4fb46143f46bc5cb5224c934f6'
LIT = '933532a4fcc9baf4fa0491de14d08ed7'
TERRAIN_LIT = '69c1f799e772cb6438f56c23efccb782'


LIGHTING = json.loads(Path(__file__).with_name('urp_lighting.json').read_text())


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
                target = light_intensity(lights[key])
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
           'Cutout': '9849da350bd44eb39477174c5328dcaa',
           'Skin': '9849da350bd44eb39477174c5328dcab',
           'Billboard': '9849da350bd44eb39477174c5328dcac',
           'Vegetation': '9849da350bd44eb39477174c5328dcad',
           'Glass': '9849da350bd44eb39477174c5328dcae',
           'MaskedTranslucent': '9849da350bd44eb39477174c5328dcaf',
           'Conveyor': '9849da350bd44eb39477174c5328dcb0',
           'Cushion': '9849da350bd44eb39477174c5328dcb1',
           'Gradient': '9849da350bd44eb39477174c5328dcb2',
           'Painted': '9849da350bd44eb39477174c5328dcb3',
           'UvMask': '9849da350bd44eb39477174c5328dcb4',
           'Tree': '9849da350bd44eb39477174c5328dcb5',
           'ParticleSoft': '9849da350bd44eb39477174c5328dcb6',
           'ParticleFoam': '9849da350bd44eb39477174c5328dcb7',
           'ParticleSpark': '9849da350bd44eb39477174c5328dcb8',
           'ParticleBubble': '9849da350bd44eb39477174c5328dcb9',
           'Plastic': '9849da350bd44eb39477174c5328dcba',
           'ParticleUnlit': '9849da350bd44eb39477174c5328dcbb',
           'Unlit': '9849da350bd44eb39477174c5328dcbc',
           'Twinkle': '9849da350bd44eb39477174c5328dcbd',
           'WaterDroplet': '9849da350bd44eb39477174c5328dcbe',
           'WaterOverflow': '9849da350bd44eb39477174c5328dcbf',
           'WaterWobble': '9849da350bd44eb39477174c5328dcc0',
           'WaterWobbleOld': '9849da350bd44eb39477174c5328dcc1',
           'WaterSpray': '9849da350bd44eb39477174c5328dcc2',
           'WaterWave': '9849da350bd44eb39477174c5328dcc3',
           'WaterSplash': '9849da350bd44eb39477174c5328dcc4',
           'JetSpray': '9849da350bd44eb39477174c5328dcc5',
           'Mist': '9849da350bd44eb39477174c5328dcc6',
           'Stomach': '9849da350bd44eb39477174c5328dcc7',
           'Atlas': '9849da350bd44eb39477174c5328dcc8',
           'Bottles': '9849da350bd44eb39477174c5328dcc9',
           'Neon': '9849da350bd44eb39477174c5328dcca',
           'Hedge': '9849da350bd44eb39477174c5328dccb',
           'Web': '9849da350bd44eb39477174c5328dccc',
           'Suction': '9849da350bd44eb39477174c5328dccd',
           'Curtains': '9849da350bd44eb39477174c5328dcce',
           'Blinds': '9849da350bd44eb39477174c5328dccf',
           'Laser': '9849da350bd44eb39477174c5328dcd0',
           'LaserGlow': '9849da350bd44eb39477174c5328dcd1',
           'Sparkle': '9849da350bd44eb39477174c5328dcd2', 'Trim': '9849da350bd44eb39477174c5328dcd3',
           'Bread': '9849da350bd44eb39477174c5328dcd4', 'Stink': '9849da350bd44eb39477174c5328dcd5',
           'Atmosphere': '9849da350bd44eb39477174c5328dcd6', 'LensFlare': '9849da350bd44eb39477174c5328dcd7',
           'ClearLit': '9849da350bd44eb39477174c5328dcda', 'StencilOnly': '9849da350bd44eb39477174c5328dcdb'}
# Source shader files that map to one family whatever the material says.
FAMILY_SOURCES = {
    'Shader Graphs_pbr_standard_transparent': 'Glass',
    'IamFish_Masked_pbr_standard_masked_translucents': 'MaskedTranslucent',
    'Shader Graphs_pbr_standard_conveyor_belt_preview': 'Conveyor',
    'Shader Graphs_pbr_standard_cushion': 'Cushion',
    'Shader Graphs_pbr_gradient_remap': 'Gradient',
    'Shader Graphs_bridge_pbr_standard_lerp_bc': 'Painted',
    'Shader Graphs_bridge_pbr_standard_lerp_bc_opacity': 'Painted',
    'Shader Graphs_ss2_uv_mask': 'UvMask',
    'Shader Graphs_Tree': 'Tree',
    'IamFish_Converted_pbr_standard with stencil': 'Standard',
    'Shader Graphs_ParticleLit': 'ParticleSoft',
    'Shader Graphs_ParticleLitSoft': 'ParticleSoft',
    'IamFish_vfx_ParticleLitTranslucent': 'ParticleFoam',
    'IamFish_VFX_vfx_premultiplied_particle': 'ParticleSpark',
    'IamFish_VFX_vfx_premultiplied_bubble': 'ParticleBubble',
    'IamFish_Transparent_Simple-Lit-TransparentFX': 'Plastic',
    'Shader Graphs_ParticleUnlitSoft': 'ParticleUnlit',
    'HDRP_Unlit': 'Unlit',
    'Shader Graphs_fx_twinkle_lights_01': 'Twinkle',
    'Shader Graphs_vfx_water_droplet-shadergraph': 'WaterDroplet',
    'IamFish_VFX_vfx_simple_water_overflow_Improved': 'WaterOverflow',
    'IamFish_VFX_vfx_simple_water_wobbling': 'WaterWobble',
    'IamFish_VFX_vfx_simple_wobbly_water_jw_mod': 'WaterWobbleOld',
    'IamFish_VFX_Depricated_vfx_simple_wobbly_water': 'WaterWobbleOld',
    'IamFish_VFX_vfx_simple_water_spraying': 'WaterSpray',
    'IamFish_VFX_vfx_simple_water_spraying_wave': 'WaterWave',
    'IamFish_VFX_vfx_simple_water_position_baked': 'WaterSplash',
    'IamFish_VFX_vfx_pressurised_spray': 'JetSpray',
    'Shader Graphs_vfx_waterspray_particles': 'Mist',
    'IamFish_Convereted_stomach stencil': 'Stomach',
    'Shader Graphs_atlas_02': 'Atlas',
    'Shader Graphs_atlas': 'Atlas',
    'Shader Graphs_bar_bottles_WSP_dynamic_atlas_01': 'Bottles',
    'Shader Graphs_mat_fx_neon_flickering': 'Neon',
    'Shader Graphs_foliage_hedge': 'Hedge',
    'Shader Graphs_spider_webs': 'Web',
    'Shader Graphs_vfx_suction_shader': 'Suction',
    'Shader Graphs_fake_window_curtains': 'Curtains',
    'Shader Graphs_fake_window_blinds': 'Blinds',
    'Shader Graphs_DjLaser_Shadergraph': 'Laser',
    'Shader Graphs_DjLaser_glare_ShaderGraph': 'LaserGlow',
    'Shader Graphs_vfx_ocean_sparkle': 'Sparkle',
    'Shader Graphs_trim_house_01': 'Trim', 'Shader Graphs_BreadCollectible_Shader Graph': 'Bread',
    'Shader Graphs_StinkLines_ShaderGraph': 'Stink', 'Shader Graphs_AtmosphereHDRPShader': 'Atmosphere',
    'HDRenderPipeline_LensFlare (HDRP Premultiplied)': 'LensFlare',
    'arbitrary_water_graph_unlit-stencilonly': 'StencilOnly'}
# Lit sources whose transparent materials are glass or clear plastic.
CLEAR_SOURCES = ('HDRP_Lit', 'Shader Graphs_WaterDepthTestLit', 'Shader Graphs_WaterDepthTestLit_MaskMap',
                 'IamFish_Water_ZeroGeeWater', 'IamFish_Water_ZeroGeeWater_Plane', 'IamFish_Water_ZeroGeeWater_Tube')
SOURCE = Path(__file__).parent / 'urp_shaders'


def shader_source(name):
    """Return the text of one installed family, generated or handwritten."""
    generators = {**OPAQUE_FAMILIES, **UNLIT_FAMILIES, **WATER_FAMILIES, **PROP_FAMILIES, **GLOW_FAMILIES}
    if name in generators:
        return generators[name]()
    return (SOURCE / f'{name}.shader').read_text()


def install_shaders(assets, changes):
    for name, guid in SHADERS.items():
        path = assets / 'Shader' / f'IamFish{name}.shader'
        meta = path.with_suffix('.shader.meta')
        if meta.exists() or path.exists():
            if not meta.exists() or f'guid: {guid}\n' not in meta.read_text():
                raise ValueError(f'Foreign shader at {path}')
        else:
            changes.write(meta, f'fileFormatVersion: 2\nguid: {guid}\nShaderImporter:\n  externalObjects: {{}}\n')
        changes.write(path, shader_source(name))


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
    source_path = reference.get('guid_paths', {}).get(match[1], '') if match else ''
    if source_path and 'LitDiffuseTextureLerp' in source_path:
        return SHADERS['TextureLerp']
    if source_path and ('pbr_standard_opacity' in source_path or 'pbr_standard_alpha' in source_path) and '_SurfaceType: 1' not in source:
        return SHADERS['Cutout']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_pbr_standard.shader.meta':
        return SHADERS['Standard']
    if match and reference['guid_paths'].get(match[1]) == 'Shader/Shader Graphs_WaterGraph.shader.meta':
        return SHADERS['Water']
    family = FAMILY_SOURCES.get(source_path.split('/')[-1].replace('.shader.meta', ''))
    if family:
        return SHADERS[family]
    if source_path.split('/')[-1].replace('.shader.meta', '') in CLEAR_SOURCES and '_SurfaceType: 1' in source:
        return SHADERS['ClearLit']
    if source_path.endswith('unlit-billboard.shader.meta'):
        return SHADERS['Billboard']
    if 'Instanced Indirect_Lit Translucent' in source_path:
        return SHADERS['Vegetation']
    if 'SSS_simple' in source_path:
        return SHADERS['Skin']
    if source_path == 'Shader/HDRP_TerrainLit.shader.meta':
        return TERRAIN_LIT
    return LIT
