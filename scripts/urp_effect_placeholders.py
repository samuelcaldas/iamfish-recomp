"""Make the exported VFX Graph shaders draw nothing until their fallback exists (ADR 0005).

AssetRipper exports each effect's output shader as a stub that paints white. The effect draws without a
vertex buffer, so Vulkan collapses it to nothing, but OpenGL ES reads undefined positions and fills the
screen with white triangles. Imported by migrate_hdrp_to_urp.py, which writes the shaders in --project.
"""
import re

EFFECT_SHADERS = 'Shader/Hidden_VFX*.shader'
STUB = 'DummyShaderTextExporter'
NAME = re.compile(r'Shader\s+"([^"]+)"')
INVISIBLE = '''Shader "{name}" {{
    // IamFishInvisibleEffect
    SubShader {{
        Tags {{ "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" }}
        Pass {{
            ZWrite Off
            ColorMask 0
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            // Every vertex shares one point outside the view, so no triangle has an area.
            float4 vert() : SV_POSITION {{ return float4(2, 2, 2, 1); }}
            half4 frag() : SV_Target {{ return 0; }}
            ENDHLSL
        }}
    }}
}}
'''


def invisible_effect(source):
    """Return the shader that draws nothing, or the source itself when it is not an exporter stub."""
    if STUB not in source:
        return source
    return INVISIBLE.format(name=NAME.search(source)[1])


def hide_effect_stubs(assets, changes):
    for path in sorted(assets.glob(EFFECT_SHADERS)):
        source = path.read_text()
        replaced = invisible_effect(source)
        if replaced != source:
            changes.write(path, replaced)
