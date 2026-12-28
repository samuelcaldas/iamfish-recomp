"""HDRP physical units to URP values, following docs/adr/0004-reference-exposure.md."""
import math
import re

REFERENCE_EV = 11.0  # EV100 12 with the usual compensation of 1
LENS_SCALE = 1.2     # ColorUtils.lensImperfectionExposureScale in HDRP 10
EXPOSURE = 1 / (LENS_SCALE * 2 ** REFERENCE_EV)
FIXED_MODE = 0
NEUTRAL = '  postExposure:\n    m_OverrideState: 0\n    m_Value: 0\n'

# Scripts that write light intensity at runtime. 'authored' values use the unit of the HDRP
# light component; 'candela' values go straight to Light.intensity.
LIGHT_SCRIPTS = {
    'e30e9ebe3dbc7d5ab11e41528c57b605': {'unit': 'authored', 'fields': ('_minIntensity', '_maxIntensity')},
    '9d98539833dab5b7c960e70e42f279d5': {'unit': 'candela', 'fields': ('_fullIntensity',)},
    'f67cd2165878724372f6673833bd7bc8': {'unit': 'candela', 'fields': ('_minIntensity', '_maxIntensity')},
}

HDRP_LIGHT_DATA = '5559261a985257fbb7714583ed016d8c'
# Animation clips that drive the HDRP light component: candela or lux per authored unit, measured on
# the light each timeline track binds (Light.m_Intensity / HDAdditionalLightData.m_Intensity).
LIGHT_CLIPS = {
    'AnimationClip/Recorded (10)_2.anim': 17993812 / 6000000,       # Gold_1 light_cutscene_blinds
    'AnimationClip/Recorded (1)_0.anim': 1.0,                       # GameIntro Directional Light (1)
    'AnimationClip/Recorded (1)_13.anim': 731.7871 / 600,           # Gold_3 Point Light
    'AnimationClip/Recorded (3)_8.anim': 197.50026 / 2481.8616,     # Gold_3 Point Light
}


def _number(value):
    return format(value, '.6g')


def light_intensity(source):
    """Return the URP intensity for an HDRP value in candela or lux."""
    return _number(float(source) * EXPOSURE / math.pi)


def convert_flare_script(text):
    """Give lens flares, which are not exposed, the authored light intensity back."""
    restored = f'm_Light.intensity * {_number(math.pi / EXPOSURE)}f'
    if restored in text:
        return text
    if text.count('m_Light.intensity') != 1:
        raise ValueError('HDRPLensFlare.cs no longer reads the light intensity once')
    return text.replace('m_Light.intensity', restored)


def emission_scale(exposure_weight):
    """Return the factor for an HDRP emissive color; weight 0 means HDRP ignores exposure."""
    return 1 + (EXPOSURE - 1) * exposure_weight


def post_exposure(fixed_exposure, compensation):
    """Return the EV offset of a volume from the reference exposure."""
    return REFERENCE_EV - (fixed_exposure - compensation)


def _parameter(text, name):
    match = re.search(rf'(?m)^  {name}:\n    m_OverrideState: (\d)\n    m_Value: (\S+)', text)
    return (match[1] == '1', float(match[2])) if match else (False, 0.0)


def _with_post_exposure(text, block):
    if re.search(r'(?m)^  postExposure:$', text):
        return re.sub(r'(?ms)^  postExposure:\n.*?(?=^  [A-Za-z_]\w*:|\Z)', block, text, count=1)
    return re.sub(r'(?m)^(  m_AdvancedMode:.*\n)', lambda match: match[1] + block, text, count=1)


def convert_exposure_volume(text):
    """Return (text, postExposure or None, issue or None) for a serialized HDRP Exposure override."""
    mode = int(_parameter(text, 'mode')[1])
    has_fixed, fixed = _parameter(text, 'fixedExposure')
    has_compensation, compensation = _parameter(text, 'compensation')
    if mode != FIXED_MODE or not has_fixed:
        return _with_post_exposure(text, NEUTRAL), None, f'exposure mode {mode} has no fixed EV'
    value = post_exposure(fixed, compensation if has_compensation else 0.0)
    block = f'  postExposure:\n    m_OverrideState: 1\n    m_Value: {_number(value)}\n'
    issue = None if has_compensation else 'compensation is not overridden; HDRP default 0 assumed'
    return _with_post_exposure(text, block), value, issue


def _documents(text):
    return [doc.partition('\n')[::2] for doc in text.split('\n--- !u!')[1:]]


def _field(body, name):
    match = re.search(rf'(?m)^  {name}: (\S+)$', body)
    return float(match[1]) if match else None


def _script(body):
    match = re.search(r'm_Script: \{fileID: 11500000, guid: (\w+)', body)
    return LIGHT_SCRIPTS.get(match[1]) if match else None


def _unit_ratios(documents):
    """Return {GameObject: candela per authored unit} for lights with HDRP data."""
    candela, authored = {}, {}
    for header, body in documents:
        owner = re.search(r'(?m)^  m_GameObject: \{fileID: (-?\d+)\}', body)
        if owner and header.startswith('108 &'):
            candela[owner[1]] = _field(body, 'm_Intensity')
        if owner and header.startswith('114 &') and '\n  m_LightUnit:' in body:
            authored[owner[1]] = _field(body, 'm_Intensity')
    return {key: value / authored[key] for key, value in candela.items() if authored.get(key)}


def light_scripts(text):
    """Return {component: {field: candela}} from a clean HDRP scene."""
    documents = _documents(text)
    ratios, result = _unit_ratios(documents), {}
    for header, body in documents:
        rule = _script(body)
        if not rule:
            continue
        owner = re.search(r'(?m)^  m_GameObject: \{fileID: (-?\d+)\}', body)[1]
        ratio = 1.0 if rule['unit'] == 'candela' else ratios.get(owner)
        values = {name: _field(body, name) for name in rule['fields']}
        result[header.split('&')[1].split()[0]] = {
            name: value * ratio if ratio else None for name, value in values.items() if value is not None}
    return result


def convert_light_scripts(text, source):
    """Write URP intensities into the light scripts listed in the reference."""
    chunks, pending = text.split('\n--- !u!'), dict(source)
    for index, doc in enumerate(chunks[1:], 1):
        header, _, body = doc.partition('\n')
        values = pending.get(header.split('&')[-1].split()[0]) if _script(body) else None
        if values is None or None in values.values():
            continue
        for name, value in values.items():
            doc = re.sub(rf'(?m)^  {name}: \S+$', f'  {name}: {light_intensity(value)}', doc, count=1)
        chunks[index] = doc
        del pending[header.split('&')[-1].split()[0]]
    return '\n--- !u!'.join(chunks), [f'light script {key} not converted' for key in pending]


def convert_light_clip(text, ratio):
    """Bind HDRP light intensity curves to the URP Light and scale them; converted clips are unchanged."""
    script = rf'\{{fileID: 11500000, guid: {HDRP_LIGHT_DATA}, type: 3\}}'

    def scale(match):
        return match[1] + light_intensity(float(match[2]) * ratio)

    def curve(match):
        if not re.search(script, match[0]) or '\n    attribute: m_Intensity\n' not in match[0]:
            return match[0]
        block = re.sub(r'(?m)^( +(?:value|inSlope|outSlope): )(-?[\d.]+(?:e[-+]?\d+)?)$', scale, match[0])
        return re.sub(rf'classID: 114\n    script: {script}', 'classID: 108\n    script: {fileID: 0}', block)

    text = re.sub(r'(?ms)^  - curve:\n.*?^    script: [^\n]*\n', curve, text)
    return re.sub(rf'script: {script}\n(\s+)typeID: 114', r'script: {fileID: 0}\n\1typeID: 108', text)
