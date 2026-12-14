"""Keep TMP dynamic glyph storage writable and bound to its embedded material."""
import re

DYNAMIC = re.compile(r'(?m)^  m_AtlasPopulationMode: 1$')
SOURCE = re.compile(r'(?m)^  m_SourceFontFile: \{fileID: 12800000, guid: [0-9a-f]{32}, type: 3\}$')
ATLAS = re.compile(r'(?m)(^  m_AtlasTextures:\n  - )\{fileID: [^}]+\}(?=\n  m_AtlasTextureIndex: 0$)')
MAIN = re.compile(r'(?m)(^    - _MainTex:\n        m_Texture: )\{fileID: [^}]+\}')


def dynamic_binding(text):
    if not DYNAMIC.search(text) or not SOURCE.search(text):
        return None
    textures = re.findall(r'(?ms)^--- !u!28 &(-?\d+)\nTexture2D:\n(.*?)(?=^--- !u!|\Z)', text)
    if len(textures) != 1 or '  m_IsReadable: 1\n' not in textures[0][1]:
        return None
    material = re.search(r'(?m)^  material: \{fileID: (-?\d+)\}$', text)
    if not material or not ATLAS.search(text):
        return None
    block = re.search(rf'(?ms)^--- !u!21 &{material[1]}\nMaterial:\n(.*?)(?=^--- !u!|\Z)', text)
    if not block or not MAIN.search(block[1]):
        return None
    ref = '{fileID: ' + textures[0][0] + '}'
    body = MAIN.sub(lambda m: m[1] + ref, block[1], count=1)
    return ATLAS.sub(lambda m: m[1] + ref, text[:block.start(1)] + body + text[block.end(1):], count=1)


def migrate_dynamic_fonts(assets, changes):
    for root in ('TextMesh Pro/Resources/Fonts & Materials', 'Resources/fonts & materials'):
        for path in (assets / root).glob('*.asset'):
            text = path.read_text()
            if DYNAMIC.search(text):
                fixed = dynamic_binding(text)
                if fixed is None and external_binding(path, text):
                    continue
                if fixed is None:
                    changes.pending.append(f'{path.name}: dynamic atlas requires validation')
                else:
                    changes.write(path, fixed)


def external_binding(path, text):
    """Verify the separate AssetRipper PNG and material used by a dynamic font."""
    material = re.search(r'(?m)^  material: \{fileID: 2100000, guid: ([0-9a-f]{32}), type: 2\}$', text)
    atlas = ATLAS.search(text)
    if not material or not atlas or not SOURCE.search(text):
        return False
    texture = re.search(r'guid: ([0-9a-f]{32})', atlas[0])
    if not texture:
        return False
    metas = {match[1]: meta for meta in path.parent.glob('*.meta')
             if (match := re.search(r'(?m)^guid: ([0-9a-f]{32})$', meta.read_text()))}
    if texture[1] not in metas or material[1] not in metas:
        return False
    meta = metas[texture[1]]
    png = meta.with_suffix('')
    mat = metas[material[1]].with_suffix('')
    if not png.is_file() or not mat.is_file() or '  isReadable: 1\n' not in meta.read_text():
        return False
    binding = re.search(r'_MainTex:\n +m_Texture: \{fileID: 2800000, guid: ([0-9a-f]{32})', mat.read_text())
    if not binding or binding[1] != texture[1]:
        return False
    with png.open('rb') as stream:
        header = stream.read(24)
    dimensions = re.search(r'  m_AtlasWidth: (\d+)\n  m_AtlasHeight: (\d+)', text)
    return bool(dimensions and header.startswith(b'\x89PNG\r\n\x1a\n') and
                int.from_bytes(header[16:20], 'big') == int(dimensions[1]) > 0 and
                int.from_bytes(header[20:24], 'big') == int(dimensions[2]) > 0)
