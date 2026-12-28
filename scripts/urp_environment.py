"""Install Volume equivalents without changing profile references, weights or trigger masks."""
import re
from pathlib import Path

from install_urp_height_fog import GUIDS, SOURCE, FOG_GUID, HDRP_GUID, SCRIPT
from urp_reference import GUID

SKY_INTENSITY = {
    'skyIntensityMode': 'NoInterpIntParameter(0)', 'exposure': 'FloatParameter(0f)',
    'multiplier': 'FloatParameter(1f)', 'desiredLuxValue': 'FloatParameter(20000f)',
    'upperHemisphereLuxValue': 'MinFloatParameter(1f, 0f)',
}

HDRP_TONE = '157a5d9b89ed9df807ed57b64daee335'
URP_TONE = '97c23e3b12dc18c42a140437e53d3951'  # what earlier migrations wrote; it cannot hold the custom curve

# Source and target script IDs are separate from the GUIDs of Volume sub-assets.
VOLUMES = {
    '884e70f1e5f1dbac114c963a05079a70': ('IamFishEnvironment', 'ac15f3179b7c4b208c2eea9cd1b90134',
        {'skyType': 'NoInterpIntParameter(0)'}),
    'aea17bbf022e5e00c577afeb4adeeea4': ('IamFishHdri', 'ac15f3179b7c4b208c2eea9cd1b90135',
        {'hdriSky': 'CubemapParameter(null)', 'rotation': 'FloatParameter(0f)',
         **SKY_INTENSITY}),
    'cc4926af1d1b3e66549417efdd75b7a0': ('IamFishGradient', 'ac15f3179b7c4b208c2eea9cd1b90136',
        {'top': 'ColorParameter(Color.blue)', 'middle': 'ColorParameter(Color.grey)',
         'bottom': 'ColorParameter(Color.black)', 'gradientDiffusion': 'FloatParameter(1f)',
         **SKY_INTENSITY}),
    '08b3500920a9f2856cbafcba2eefb9df': ('IamFishAtmosphere', 'ac15f3179b7c4b208c2eea9cd1b90137',
        {'groundTint': 'ColorParameter(new Color(0.4f, 0.25f, 0.15f))',
         'aerosolTint': 'ColorParameter(new Color(0.9f, 0.9f, 0.9f))', 'aerosolAnisotropy': 'FloatParameter(0f)',
         'alphaSaturation': 'FloatParameter(1f)', 'alphaMultiplier': 'FloatParameter(1f)',
         'horizonTint': 'ColorParameter(Color.white)', 'zenithTint': 'ColorParameter(Color.white)',
         **SKY_INTENSITY}),
    '05e9345f4553f314dc456f890d7ebc1f': ('IamFishIndirect', 'ac15f3179b7c4b208c2eea9cd1b90138',
        {'indirectDiffuseLightingMultiplier': 'FloatParameter(1f)',
         'reflectionLightingMultiplier': 'FloatParameter(1f)', 'reflectionProbeIntensityMultiplier': 'FloatParameter(1f)'}),
    'f3c83466a538e87de392c6930cca971c': ('IamFishShadow', 'ac15f3179b7c4b208c2eea9cd1b90139',
        {'maxShadowDistance': 'FloatParameter(0f)'}),
    'deffcd3e11e00883e3c64bf19b194a54': ('IamFishReflection', 'ac15f3179b7c4b208c2eea9cd1b9013a',
        {'enabled': 'BoolParameter(false)', 'screenFadeDistance': 'FloatParameter(0.1f)',
         'depthBufferThickness': 'FloatParameter(0.1f)'}),
    '1e7be9fb04e6729cf11e9b0d9565b4ca': ('IamFishRefraction', 'ac15f3179b7c4b208c2eea9cd1b9013b',
        {'screenFadeDistance': 'FloatParameter(0.1f)'}),
}
VOLUMES[HDRP_TONE] = ('IamFishTone', 'ac15f3179b7c4b208c2eea9cd1b9013c',
    {'mode': 'NoInterpIntParameter(0)', 'toeStrength': 'FloatParameter(0f)', 'toeLength': 'FloatParameter(0.5f)',
     'shoulderStrength': 'FloatParameter(0f)', 'shoulderLength': 'FloatParameter(0.5f)',
     'shoulderAngle': 'FloatParameter(0f)', 'gamma': 'FloatParameter(1f)'})
MAPPING = {src: value[1] for src, value in VOLUMES.items()}
MAPPING[HDRP_GUID] = FOG_GUID


DEFAULT_PROFILE = 'MonoBehaviour/DefaultSettingsVolumeProfile.asset'
DEFAULT_COMPONENTS = {
    'IamFishEnvironment': 'VisualEnvironment',
    'IamFishAtmosphere': 'PhysicallyBasedSky',
    'IamFishHeightFog': 'Fog',
    'IamFishTone': 'Tonemapping',
    'IamFishShadow': 'HDShadowSettings',
    'IamFishReflection': 'ScreenSpaceReflection',
    'IamFishRefraction': 'ScreenSpaceRefraction',
}
COMPONENT_DECLARATION = re.compile(
    r'(?m)^(\s*public\s+\w+\s+(\w+)\s*=\s*new\s+)([^;]+)(;)$'
)
PARAMETER_BLOCK = re.compile(
    r'(?m)^  ([A-Za-z_][A-Za-z_0-9]*):\n(?P<body>(?:    .*\n)+)'
)
PARAMETER_ON = re.compile(r'(?m)^    m_OverrideState: 1$')
PARAMETER_VALUE = re.compile(r'(?m)^    m_Value: (.+)$')


def _float_literal(value):
    number = float(value)
    if not (-3.4028235e38 <= number <= 3.4028235e38):
        raise ValueError(f'Volume default is outside C# float range: {value}')
    return f'{number:g}f'


def _replace_first_argument(constructor, value):
    name, _, arguments = constructor.partition('(')
    if not arguments.endswith(')'):
        raise ValueError(f'invalid Volume parameter constructor: {constructor}')
    arguments = arguments[:-1]
    depth = 0
    for index, char in enumerate(arguments):
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
        elif char == ',' and depth == 0:
            return f'{name}({value}, {arguments[index + 1:].lstrip()})'
    return f'{name}({value})'


def _source_constructor(field, current, source):
    blocks = {match[1]: match['body'] for match in PARAMETER_BLOCK.finditer(source)}
    body = blocks.get(field)
    value = PARAMETER_VALUE.search(body) if body else None
    if not value:
        raise ValueError(f'clean HDRP default is missing Volume parameter {field}')
    if not PARAMETER_ON.search(body):
        return current  # a switched-off value never reached HDRP's stack; the class default did
    raw = value[1].strip()
    parameter_type = current.partition('(')[0]
    if parameter_type == 'ColorParameter':
        color = dict(re.findall(r'([rgba]):\s*([-+0-9.eE]+)', raw))
        if not color:
            color = dict(zip(('r', 'g', 'b'), re.findall(r'[xyz]:\s*([-+0-9.eE]+)', raw)))
        if not all(channel in color for channel in ('r', 'g', 'b')):
            raise ValueError(f'unsupported clean HDRP color default for {field}: {raw}')
        rgba = [color['r'], color['g'], color['b'], color.get('a', '1')]
        literal = 'new Color(' + ', '.join(_float_literal(channel) for channel in rgba) + ')'
    elif parameter_type == 'IamFishFogColorParameter':
        mode = {'0': 'ConstantColor', '1': 'SkyColor'}.get(raw)
        if not mode:
            raise ValueError(f'unsupported clean HDRP fog color mode: {raw}')
        literal = f'IamFishFogColorMode.{mode}'
    elif parameter_type == 'BoolParameter':
        literal = 'true' if raw in ('1', 'true') else 'false' if raw in ('0', 'false') else None
        if literal is None:
            raise ValueError(f'unsupported clean HDRP bool default for {field}: {raw}')
    elif parameter_type == 'NoInterpIntParameter':
        literal = str(int(raw))
    elif parameter_type.endswith('FloatParameter') or parameter_type == 'FloatParameter':
        literal = _float_literal(raw)
    else:
        raise ValueError(f'unsupported Volume parameter type {parameter_type} for {field}')
    return _replace_first_argument(current, literal)


def _with_source_defaults(content, source):
    def replace(match):
        constructor = _source_constructor(match[2], match[3], source)
        return match[1] + constructor + match[4]
    return COMPONENT_DECLARATION.sub(replace, content)


def _default_profile_sources(assets, reference, changes):
    profile = assets / DEFAULT_PROFILE
    sources = (reference or {}).get('volumes', {})
    if not profile.is_file() or not sources:
        changes.pending.append('clean HDRP default Volume profile unavailable for URP environment defaults')
        return {}
    guid_to_path = {}
    for meta in (assets / 'MonoBehaviour').glob('*.asset.meta'):
        match = GUID.search(meta.read_text(errors='replace'))
        if match:
            guid_to_path[match[1]] = f'MonoBehaviour/{meta.name[:-5]}'
    found = {}
    for guid in re.findall(r'guid: ([0-9a-f]{32})', profile.read_text(errors='replace')):
        relative = guid_to_path.get(guid)
        source = sources.get(relative) if relative else None
        if source and source.get('type') in DEFAULT_COMPONENTS.values():
            found[source['type']] = {**source, 'asset': relative}
    missing = set(DEFAULT_COMPONENTS.values()) - found.keys()
    if missing:
        changes.pending.append('clean HDRP default Volume profile is missing: ' + ', '.join(sorted(missing)))
    return found


def volume_source(name, fields, source=None):
    body = ''.join(
        f'        public {ctor.partition("(")[0]} {key} = new '
        f'{_source_constructor(key, ctor, source) if source else ctor};\n'
        for key, ctor in fields.items()
    )
    return f'''using UnityEngine;
using UnityEngine.Rendering;
namespace IamFish.Rendering
{{
    [System.Serializable, VolumeComponentMenu("I Am Fish/{name}")]
    public sealed class {name} : VolumeComponent
    {{
{body}    }}
}}
'''


def install(assets, changes, profiles=True, reference=None):
    target = assets / 'IamFish/ExperimentalFog'
    files = {name: (guid, (SOURCE / name).read_text()) for name, guid in GUIDS.items()}
    defaults = _default_profile_sources(assets, reference, changes) if reference else {}
    changes.details['runtime_environment_defaults'] = {
        'source_profile': DEFAULT_PROFILE,
        'status': 'mapped' if set(DEFAULT_COMPONENTS.values()) <= defaults.keys() else 'pending',
        'components': {
            class_name: {
                'source_type': component_type,
                'source_asset': defaults[component_type]['asset'],
                'managed_fields': list(
                    re.findall(r'public \w+Parameter (\w+) = ', files['IamFishHeightFog.cs'][1])
                    if class_name == 'IamFishHeightFog'
                    else VOLUMES[next(g for g, item in VOLUMES.items() if item[0] == class_name)][2]
                ),
            }
            for class_name, component_type in DEFAULT_COMPONENTS.items()
            if component_type in defaults
        },
    }
    fog_defaults = defaults.get('Fog')
    if fog_defaults:
        files['IamFishHeightFog.cs'] = (
            FOG_GUID,
            _with_source_defaults(files['IamFishHeightFog.cs'][1], fog_defaults['text']),
        )
    for name, guid, fields in VOLUMES.values():
        component_type = DEFAULT_COMPONENTS.get(name)
        source = defaults.get(component_type) if component_type else None
        files[name + '.cs'] = (guid, volume_source(name, fields, source['text'] if source else None))
    for name, (guid, content) in files.items():
        path = target / name
        meta = Path(str(path) + '.meta')
        if meta.exists() or path.exists():
            match = GUID.search(meta.read_text()) if meta.exists() else None
            if not match or match[1] != guid:
                raise ValueError(f'Unexpected GUID for {path}')
        else:
            importer = 'ShaderImporter' if name.endswith('.shader') else 'MonoImporter'
            changes.write(meta, f'fileFormatVersion: 2\nguid: {guid}\n{importer}:\n  externalObjects: {{}}\n')
        changes.write(path, content)
    if not profiles:
        return len(files)
    converted = []
    sources = (reference or {}).get('volumes', {})
    reverse = {URP_TONE: HDRP_TONE, **{value: key for key, value in MAPPING.items()}}
    fog_fields = set(re.findall(r'public \w+Parameter (\w+) = ', files['IamFishHeightFog.cs'][1]))

    for path in sorted((assets / 'MonoBehaviour').glob('*.asset')):
        raw = path.read_bytes()
        if not raw.startswith(b'%YAML'):
            continue
        text = raw.decode()
        matches = list(SCRIPT.finditer(text))
        if len(matches) != 1:
            continue
        match = matches[0]
        original = reverse.get(match[2], match[2])
        if original not in MAPPING:
            continue
        relative = str(path.relative_to(assets))
        updated = text[:match.start(2)] + MAPPING[original] + text[match.end(2):]
        source = sources.get(relative)
        if source:
            fields = fog_fields if original == HDRP_GUID else VOLUMES[original][2]
            updated = restore_parameters(updated, source['text'], fields, reference, assets, changes, relative)
        if changes.write(path, updated):
            converted.append(relative)
    return converted


ACTIVE = re.compile(r'(?m)^  active: [01]$')
PARAMETER = re.compile(r'(?m)^  (\w+):\n    m_OverrideState: ([01])\n    m_Value: ([^\n]*)$')


def restore_parameters(text, source, fields, reference, assets, changes, relative):
    from urp_conversion import resolve_texture
    wanted = {m[1]: m for m in PARAMETER.finditer(source) if m[1] in fields}
    seen = set()

    def replace(match):
        key = match[1]
        if key not in wanted:
            return match[0]
        seen.add(key)
        target = resolve_texture(wanted[key][0], reference, assets)
        if target is None:
            changes.pending.append(f'{relative}: unresolved Volume reference {key}')
            return match[0]
        return target

    result = PARAMETER.sub(replace, text)
    active = ACTIVE.search(source)
    if active and not ACTIVE.search(result):
        changes.pending.append(f'{relative}: missing Volume activation')
    if active:
        result = ACTIVE.sub(active[0], result, count=1)
    for key in sorted(wanted.keys() - seen):
        changes.pending.append(f'{relative}: missing Volume parameter {key}')
    return result
