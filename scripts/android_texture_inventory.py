"""Texture inventory for the Android plan: image headers, the role of each texture from its material
slots, and the GPU bytes each texture takes per format.

Reads the migrated project (read-only). Imported by scripts/prepare_android_textures.py. Writes nothing.
"""
import os
import re
import struct
from pathlib import Path

MATERIAL_SLOT = re.compile(r'- (_\w+):\n\s+m_Texture:\s*\{[^}]*guid:\s*([0-9a-fA-F]{32})')
SHAPE = re.compile(r'(?m)^  textureShape: (\d+)$')
MIPMAPS = re.compile(r'(?m)^    enableMipMap: (\d)$')
META_GUID = re.compile(r'(?m)^guid:\s*([0-9a-fA-F]{32})\s*$')
DATA_SLOT = re.compile(r'mask|mgoe|metal|occlu|tint|control|splat|smooth|gloss|rough|height|util|agt|noise|'
                       r'opacity|alpha|cutoff|dissolve|gradient|lut|lerp|drive|wind|vbmm|grime|flow|lyr\d+\w*', re.I)
NORMAL_SLOT = re.compile(r'normal|bump', re.I)
# Bytes per texel as the GPU stores them. Unity expands a format the device lacks to a decoded one, so
# BC6H becomes RGBA half and the BC7/DXT family becomes RGBA8 on Android (assumption, see the plan doc).
BYTES_PER_TEXEL = {
    'ETC2_RGB': 0.5, 'ETC2_RGBA8': 1.0, 'ASTC_4x4': 1.0, 'ASTC_6x6': 16 / 36, 'ASTC_8x8': 0.25,
    'RGBA8': 4.0, 'RGBAHalf': 8.0, 'RGB9e5': 4.0, 'BC6H_expanded': 8.0, 'BC7_expanded': 4.0,
}
NATIVE_FORMATS = {1: ('Alpha8', 1.0), 2: ('ARGB4444', 2.0), 3: ('RGB24', 3.0), 4: ('RGBA32', 4.0), 17: ('RGBAHalf', 8.0),
                  22: ('RGB9e5Float', 4.0), 24: ('BC6H', 1.0), 25: ('BC7', 1.0), 10: ('DXT1', 0.5), 12: ('DXT5', 1.0)}


def image_size(path):
    """(width, height, has_alpha) of a PNG, or (width, height, True) of an EXR from its dataWindow."""
    if path.suffix == '.png':
        with path.open('rb') as handle:
            header = handle.read(33)
        width, height = struct.unpack('>II', header[16:24])
        return width, height, header[25] in (4, 6)
    with path.open('rb') as handle:
        data = handle.read(4096)
    at = data.find(b'dataWindow\x00box2i\x00')
    if at < 0:
        raise ValueError(f'no dataWindow in {path}')
    left, top, right, bottom = struct.unpack('<iiii', data[at + 22:at + 38])
    return right - left + 1, bottom - top + 1, True


def native_size(path):
    """(width, height, format value, mip count) read from a native .texture2D text header."""
    text = path.read_text(encoding='utf-8', errors='ignore')[:4000]

    def field(name):
        match = re.search(rf'(?m)^  {name}: (\d+)$', text)
        return int(match[1]) if match else None
    return field('m_Width'), field('m_Height'), field('m_TextureFormat'), field('m_MipCount')


def list_files(root, suffix):
    found = []
    if root.is_dir():
        for directory, _, files in os.walk(root):
            found.extend(Path(directory, name) for name in files if name.endswith(suffix))
    return sorted(found)


def material_roles(assets):
    """Role per texture GUID from the material slot names that use it: normal, data or color."""
    slots = {}
    for path in list_files(assets, '.mat'):
        for name, guid in MATERIAL_SLOT.findall(path.read_text(encoding='utf-8', errors='ignore')):
            slots.setdefault(guid.lower(), set()).add(name)
    roles = {}
    for guid, names in slots.items():
        if any(NORMAL_SLOT.search(name) for name in names):
            roles[guid] = 'normal'
        elif any(DATA_SLOT.search(name) for name in names):
            roles[guid] = 'data'
        else:
            roles[guid] = 'color'
    return roles


def importer_textures(assets, roles):
    """Every PNG and EXR texture with an importer: its meta, role, size and alpha."""
    items = []
    for meta in list_files(assets, '.meta'):
        if not meta.name.endswith(('.png.meta', '.exr.meta')):
            continue
        text = meta.read_text(encoding='utf-8', errors='ignore')
        guid = META_GUID.search(text)
        if guid is None or 'TextureImporter:' not in text:
            continue
        image = meta.with_suffix('')
        width, height, alpha = image_size(image)
        shape = SHAPE.search(text)
        cube = shape is not None and shape[1] == '2'
        role = 'hdr_cube' if cube and image.suffix == '.exr' else roles.get(guid[1].lower(), 'color')
        mip = MIPMAPS.search(text)
        items.append({'asset': image.relative_to(assets).as_posix(), 'meta': meta.relative_to(assets).as_posix(),
                      'guid': guid[1].lower(), 'role': role, 'width': width, 'height': height, 'alpha': alpha,
                      'mipmaps': mip is not None and mip[1] == '1', 'referenced': guid[1].lower() in roles})
    return items


def native_textures(assets):
    """Native .texture2D files (AssetRipper output with no importer): size, format and role."""
    items = []
    for path in list_files(assets, '.texture2D'):
        width, height, format_value, mips = native_size(path)
        items.append({'asset': path.relative_to(assets).as_posix(), 'width': width, 'height': height,
                      'format': format_value, 'mips': mips,
                      'lightmap': path.name.endswith('_comp_light.texture2D')})
    return items


def bytes_for(width, height, mipmaps, bytes_per_texel, max_size=None):
    """GPU bytes after the largest side is capped at max_size, with the mip chain when present."""
    if max_size and max(width, height) > max_size:
        scale = max_size / max(width, height)
        width, height = max(1, round(width * scale)), max(1, round(height * scale))
    total = width * height * bytes_per_texel
    return int(total * (4 / 3 if mipmaps else 1))
