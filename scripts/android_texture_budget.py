"""GPU memory estimates for the Android texture plan, per texture, per scene and per scene class.

Two numbers per texture: the baseline (what Android gets with no override, ETC2 for color and
ETC2 RGBA8 for alpha) and the planned format from android_texture_policy. Native .texture2D files
are estimated in total only: their scene reachability is not computed.
Imported by scripts/prepare_android_textures.py. Writes nothing.
"""
from android_texture_inventory import BYTES_PER_TEXEL, NATIVE_FORMATS, bytes_for
from android_texture_policy import POLICY

BASELINE_RGB_BPT = BYTES_PER_TEXEL['ETC2_RGB']
BASELINE_RGBA_BPT = BYTES_PER_TEXEL['ETC2_RGBA8']
HDR_CUBE_BPT = BYTES_PER_TEXEL['RGBAHalf']
PLANNED_BPT = {'color': POLICY['color']['bytes_per_texel'], 'normal': POLICY['normal']['bytes_per_texel'],
               'data': POLICY['data']['bytes_per_texel']}


def baseline_bytes(item):
    """Bytes the texture takes with no Android override (EXR cubes stay float)."""
    if item['role'] == 'hdr_cube':
        return bytes_for(item['width'], item['height'], item['mipmaps'], HDR_CUBE_BPT)
    bpt = BASELINE_RGBA_BPT if item['alpha'] else BASELINE_RGB_BPT
    return bytes_for(item['width'], item['height'], item['mipmaps'], bpt)


def planned_bytes(item):
    """Bytes under the planned format and largest-side cap; EXR cubes keep the baseline until probed."""
    if item['role'] == 'hdr_cube':
        return baseline_bytes(item)
    policy = POLICY[item['role']]
    return bytes_for(item['width'], item['height'], item['mipmaps'], PLANNED_BPT[item['role']], policy['max_size'])


def native_bytes(item):
    """Baseline bytes of a native texture from its m_TextureFormat (expanded where Android cannot sample it)."""
    width, height, format_value, mips = item['width'], item['height'], item['format'], item['mips']
    if width is None or height is None:
        return 0
    _, bpt = NATIVE_FORMATS.get(format_value, ('unknown', 4.0))
    if format_value in (24, 25):  # BC6H and BC7 decode to RGBA half and RGBA8 when the device lacks them
        bpt = 8.0 if format_value == 24 else 4.0
    return bytes_for(width, height, bool(mips and mips > 1), bpt)


def scene_class(scene_path):
    """Scene class = the folder two levels under Scenes/ (e.g. Scenes/Game/Levels), or the folder itself."""
    parts = scene_path.split('/')
    return '/'.join(parts[:3]) if len(parts) > 3 else '/'.join(parts[:-1]) or 'root'


# Lightmaps by kind: HDR light maps to RGB9E5; directional and shadowmask data to ASTC 4x4 (quality); other to ASTC 6x6.
NATIVE_PLANNED_BPT = {'light': BYTES_PER_TEXEL['RGB9e5'], 'dir': BYTES_PER_TEXEL['ASTC_4x4'],
                      'shadowmask': BYTES_PER_TEXEL['ASTC_4x4'], 'other': BYTES_PER_TEXEL['ASTC_6x6']}


def native_planned_bytes(item):
    """Planned bytes of a native texture by its lightmap kind."""
    if item['width'] is None or item['height'] is None:
        return 0
    return bytes_for(item['width'], item['height'], bool(item['mips'] and item['mips'] > 1),
                     NATIVE_PLANNED_BPT[item['kind']])


def native_budget(natives):
    """Native .texture2D totals per scene class (by path under Scenes/), baseline and planned.

    Natives are not traced through scene references, so a class total is the sum of the files stored
    under that folder: an upper bound for the scene, not a measured peak.
    """
    classes = {}
    for item in natives:
        key = scene_class(item['asset']) if item['asset'].startswith('Scenes/') else 'outside Scenes'
        entry = classes.setdefault(key, {'files': 0, 'baseline': 0, 'planned': 0})
        entry['files'] += 1
        entry['baseline'] += native_bytes(item)
        entry['planned'] += native_planned_bytes(item)
    return classes


def budget(items, reachability):
    """Per-scene and per-class totals of reachable importer textures, baseline and planned.

    Class peak = the largest single scene in the class (one scene is resident at a time); class union
    counts each texture once across its scenes. Textures no scene reaches are reported as unscoped.
    """
    by_asset = {item['asset']: item for item in items}
    per_scene = {}
    class_members = {}
    unscoped = []
    for asset, info in reachability.items():
        item = by_asset.get(asset)
        if item is None:
            continue
        scenes = info.get('affected_scenes', [])
        if not scenes:
            unscoped.append(item)
            continue
        for scene in scenes:
            entry = per_scene.setdefault(scene, {'textures': 0, 'baseline': 0, 'planned': 0})
            entry['textures'] += 1
            entry['baseline'] += baseline_bytes(item)
            entry['planned'] += planned_bytes(item)
            class_members.setdefault(scene_class(scene), {}).setdefault(asset, item)
    classes = {}
    for cls, members in class_members.items():
        scenes = [scene for scene in per_scene if scene_class(scene) == cls]
        peak = max(scenes, key=lambda scene: per_scene[scene]['planned'])
        classes[cls] = {'scenes': len(scenes), 'union_textures': len(members),
                        'union_baseline': sum(baseline_bytes(item) for item in members.values()),
                        'union_planned': sum(planned_bytes(item) for item in members.values()),
                        'peak_scene': peak, 'peak_planned': per_scene[peak]['planned'],
                        'peak_baseline': per_scene[peak]['baseline']}
    return {'per_scene': per_scene, 'classes': classes,
            'unscoped': {'textures': len(unscoped), 'baseline': sum(baseline_bytes(item) for item in unscoped),
                         'planned': sum(planned_bytes(item) for item in unscoped),
                         'note': 'no serialized scene reaches these; Resources or code loads are unverified'}}


def scene_peaks(result, natives):
    """Per scene: importer textures plus the native lightmaps stored in the scene's folder.

    Natives are joined by folder (the scene file name without its extension), so this is a
    per-scene estimate, not a traced reference count.
    """
    native_by_folder = {}
    for item in natives:
        folder = '/'.join(item['asset'].split('/')[:5])
        totals = native_by_folder.setdefault(folder, {'baseline': 0, 'planned': 0})
        totals['baseline'] += native_bytes(item)
        totals['planned'] += native_planned_bytes(item)
    peaks = []
    for scene, totals in result['per_scene'].items():
        folder = '/'.join(scene.rsplit('.', 1)[0].split('/')[:5])
        natives_here = native_by_folder.get(folder, {'baseline': 0, 'planned': 0})
        peaks.append({'scene': scene, 'textures': totals['textures'],
                      'importer_planned': totals['planned'], 'importer_baseline': totals['baseline'],
                      'natives_planned': natives_here['planned'], 'natives_baseline': natives_here['baseline'],
                      'planned': totals['planned'] + natives_here['planned'],
                      'baseline': totals['baseline'] + natives_here['baseline']})
    return sorted(peaks, key=lambda row: -row['planned'])
