"""Convert Vegetation Studio packages and leaf materials to paths URP can draw.

The packages ask for InstancedIndirect, which needs compute culling and a shader
that reads the plugin's instance buffer. Instanced draws the same plants with
ordinary GPU instancing on every target. Import only: used by migrate_hdrp_to_urp.py.
"""
import math
import re

RENDER_MODE = re.compile(r'(?m)^( +(?:- )?VegetationRenderMode: )2$')
MULTI_PIVOT = 'Multi-Pivot'
FOLIAGE_HASH = 3.3108578
# Tint, scattering distance, thickness range (mm), copied from the original diffusion profile assets.
FOLIAGE = ((1, 1, 1), (0.75686276, 0.7019608, 0.24313726), (0, 1.7848835))
SKIN_HASH = 2.8451877
SKIN = ((0.7568628, 0.32156864, 0.2), (0.7568628, 0.32156864, 0.2), (0, 8.152544))
# HDRP uses its built-in green profile for a hash that is not registered in the pipeline asset.
UNREGISTERED = ((0, 1, 0), (0, 1, 0), (0, 0.001))


def instanced_package(text):
    return RENDER_MODE.sub(r'\g<1>0', text)


def migrate_packages(assets, changes):
    changed = 0
    for path in sorted((assets / 'MonoBehaviour').glob('*.asset')):
        with path.open(encoding='utf-8', errors='ignore') as stream:
            if 'PackageName:' not in stream.read(4096):
                continue
        text = path.read_text()
        changed += bool(changes.write(path, instanced_package(text)))
    return changed


def transmittance(profile_hash, thickness):
    """HDRP ComputeTransmittanceDisney for a material's constant thickness."""
    if profile_hash == 0:
        return 0.0, 0.0, 0.0
    known = {FOLIAGE_HASH: FOLIAGE, SKIN_HASH: SKIN}
    tint, scatter, (low, high) = known.get(round(profile_hash, 7), UNREGISTERED)
    depth = low + (high - low) * thickness
    return tuple(t * (0.25 * math.exp(-depth / s) + 0.75 * math.exp(-depth / (3 * s))) if s else 0.0
                 for t, s in zip(tint, scatter))
