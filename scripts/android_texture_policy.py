"""Android texture policy and the byte-exact edit of one importer .meta's Android platform block.

Format numbers are the TextureFormat values UnityPy also uses (ASTC 4x4 = 48 ... 12x12 = 53).
They equal Unity 2020.3's TextureImporterFormat values.
Imported by scripts/prepare_android_textures.py. Writes nothing.
"""
import re

ASTC_4X4, ASTC_5X5, ASTC_6X6 = 48, 49, 50  # ASTC_NxN; Unity 2020.3 deprecates the RGB_/RGBA_ aliases of these values
RGBA_HALF = 17  # uncompressed HDR, sampleable and filterable in OpenGL ES 3.0 core
ASTC_BLOCK_BYTES = {4: 16 / 16, 5: 16 / 25, 6: 16 / 36}  # bytes per texel for the LDR ASTC block sizes used here
# role -> importer format (None: undecided, leave the value alone), largest side, Android block sizes.
POLICY = {
    # Scenery at 2048 filled the 3.2 GB of the Switch with one level (docs/specs/switch-port/memory-budget.md).
    'color': {'format': ASTC_6X6, 'max_size': 1024, 'bytes_per_texel': ASTC_BLOCK_BYTES[6]},
    'normal': {'format': ASTC_5X5, 'max_size': 1024, 'bytes_per_texel': ASTC_BLOCK_BYTES[5]},
    'data': {'format': ASTC_6X6, 'max_size': 1024, 'bytes_per_texel': ASTC_BLOCK_BYTES[6]},
    # Seen at its own size on screen, or a small effect or palette texture without mips.
    'interface': {'format': ASTC_4X4, 'max_size': 2048, 'bytes_per_texel': ASTC_BLOCK_BYTES[4]},
    # Values the game or a font shader reads exactly: the importer settings stay as they are.
    'exact': {'format': None, 'max_size': 8192, 'bytes_per_texel': 4.0},
    'hdr_cube': {'format': RGBA_HALF, 'max_size': 8192, 'bytes_per_texel': 8.0},
}
SECTION_END = re.compile(r'(?m)^  [^\s-]')


def format_for(role, alpha):
    """Importer format for a role. ASTC_NxN covers alpha too, so alpha does not change the value."""
    del alpha  # kept in the signature: callers pass it, and the value does not depend on it
    return POLICY[role]['format']


def android_block(max_size, format_value):
    """The complete Android entry as Unity 2020.3 writes it, overridden on."""
    return (
        '  - serializedVersion: 3\n'
        '    buildTarget: Android\n'
        f'    maxTextureSize: {max_size}\n'
        '    resizeAlgorithm: 0\n'
        f'    textureFormat: {format_value}\n'
        '    textureCompression: 1\n'
        '    compressionQuality: 50\n'
        '    crunchedCompression: 0\n'
        '    allowsAlphaSplitting: 0\n'
        '    overridden: 1\n'
        '    androidETC2FallbackOverride: 0\n'
        '    forceMaximumCompressionQuality_BC6H_BC7: 0\n'
    )


def _entries(text, start, end):
    """(begin, stop) offsets of each platform entry between start and end."""
    starts = [match.start() for match in re.finditer(r'(?m)^  - serializedVersion: \d+\n', text[start:end])]
    starts = [start + offset for offset in starts]
    return [(begin, starts[index + 1] if index + 1 < len(starts) else end) for index, begin in enumerate(starts)]


def patch_android(text, max_size, format_value):
    """Return the meta text with only its Android entry set to the policy, and whether it changed.

    The DefaultTexturePlatform entry (Linux) is left byte for byte. Raises ValueError if the meta
    has no platform list, since the edit then has nowhere to go.
    """
    if format_value is None:
        raise ValueError('no Android format decided for this role')
    header = re.search(r'(?m)^  platformSettings:\n', text)
    if header is None:
        raise ValueError('no platformSettings list')
    section_start = header.end()
    end_match = SECTION_END.search(text, section_start)
    section_end = end_match.start() if end_match else len(text)
    wanted = android_block(max_size, format_value)
    for begin, stop in _entries(text, section_start, section_end):
        if 'buildTarget: Android' not in text[begin:stop]:
            continue
        if text[begin:stop] == wanted:
            return text, False
        return text[:begin] + wanted + text[stop:], True
    return text[:section_end] + wanted + text[section_end:], True


def linux_entry(text):
    """The DefaultTexturePlatform entry text, used to prove the Linux settings did not move."""
    header = re.search(r'(?m)^  platformSettings:\n', text)
    if header is None:
        return ''
    end_match = SECTION_END.search(text, header.end())
    section_end = end_match.start() if end_match else len(text)
    for begin, stop in _entries(text, header.end(), section_end):
        if 'buildTarget: DefaultTexturePlatform' in text[begin:stop]:
            return text[begin:stop]
    return ''
