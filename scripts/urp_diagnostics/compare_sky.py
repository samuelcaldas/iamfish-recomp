"""Compare a compact model of HDRP's physically based sky with the sky baked into the original probes.

The probes were rendered by the original pipeline, so their upward texels are ground truth in nits.
The model is the one that scripts/urp_fog/IamFishSky.cs runs in the game: single scattering in a
spherical atmosphere plus an isotropic multiple scattering term. Read-only.

Args:    --scene NAME (repeatable; default: every scene with probes) --anisotropy G --clean DIR --original DIR --output FILE
Env:     none
Output:  generated/sky-comparison.json; one line per probe with model/probe ratios per channel
Needs:   UnityPy and numpy (in .venv)
Example: .venv/bin/python scripts/urp_diagnostics/compare_sky.py --scene Gold_2_Master
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from urp_reflection_probes import DOCUMENT, original_probes  # noqa: E402

RADIUS, TOP = 6378100.0, 8000 / 0.144765
AIR, AIR_ALBEDO, AIR_SCALE = np.array([5.8e-6, 1.35e-5, 3.31e-5]), np.array([0.9, 0.9, 1.0]), 8000.0
AEROSOL, AEROSOL_ALBEDO, AEROSOL_SCALE = 1e-5, 0.9, 1200.0
STEPS, SUN_STEPS = 24, 12
MULTIPLIER = 2.5
DEFAULT_LOOK = {'ground': (0.0929, 0.0809, 0.1038), 'horizon': (0.9061, 0.7972, 1), 'zenith': (1, 1, 1)}
# Overrides of the global profile of each scene; everything else comes from the project default profile.
LOOKS = {
    'Gold_1_Master': {'horizon': (0.8176, 1, 0.9595), 'zenith': (0.8836, 1, 0.9418)},
    'GameIntro': {'horizon': (0.8176, 1, 0.9595), 'zenith': (0.8836, 1, 0.9418)},
    'Piranha_1_Master': {'horizon': (0.8176, 1, 0.9595), 'zenith': (0.8836, 1, 0.9418)},
    'Gold_2_Master': {'horizon': (0.8079, 0.8573, 0.8679)},
    'Gold_3_Master': {'horizon': (0.478, 0.8096, 1)},
    'Flying_1_Master': {'horizon': (0.498, 0.741, 1), 'zenith': (0.327, 0.842, 1)},
    'Puffer_1_Master': {'horizon': (0.7164, 0.9458, 0.9906), 'anisotropy': -0.652},
    'Piranha_2_Master': {'horizon': (0.1154, 0.1028, 0.1321), 'anisotropy': -0.729, 'ground': (0.0275, 0.0255, 0.0235)},
}


def _exit_distance(height, cosine, radius=RADIUS + TOP):
    b = (RADIUS + height) * cosine
    return -b + np.sqrt(np.maximum(0, b * b + radius ** 2 - (RADIUS + height) ** 2))


def _hits_ground(height, cosine):
    b = (RADIUS + height) * cosine
    return (cosine < 0) & (b * b + RADIUS ** 2 - (RADIUS + height) ** 2 > 0)


def _along(height, cosine, distance):
    return np.sqrt((RADIUS + height) ** 2 + distance ** 2 + 2 * (RADIUS + height) * cosine * distance) - RADIUS


def _depth(height, cosine, length, steps):
    """Optical depth per channel, with samples packed towards the start."""
    edges = np.linspace(0, 1, steps + 1) ** 2
    total = np.zeros(np.broadcast(height, cosine).shape + (3,))
    for near, far in zip(edges[:-1], edges[1:]):
        level = np.maximum(0, _along(height, cosine, length * (near + far) / 2))
        total += (length * (far - near))[..., None] * extinction(level)
    return total


def extinction(level):
    return np.exp(-level / AIR_SCALE)[..., None] * AIR + (np.exp(-level / AEROSOL_SCALE) * AEROSOL)[..., None]


def sunlight(height, cosine):
    """Transmittance from the sun to a point, zero in the planet's shadow."""
    light = np.exp(-_depth(height, cosine, _exit_distance(height, cosine), SUN_STEPS))
    return np.where(_hits_ground(height, cosine)[..., None], 0, light)


def sky(directions, sun, ground, anisotropy=0.0, multiple=None, isotropic=False, height=10.0):
    """Radiance for one lux of sun, for unit directions of shape (n, 3)."""
    height = np.full(len(directions), float(height)) if np.isscalar(height) else height
    cosine = directions[:, 1]
    below = _hits_ground(height, cosine)
    b = (RADIUS + height) * cosine
    to_ground = -b - np.sqrt(np.maximum(0, b * b + RADIUS ** 2 - (RADIUS + height) ** 2))
    length = np.where(below, to_ground, _exit_distance(height, cosine))
    facing = directions @ sun
    rayleigh = np.full_like(facing, 1 / (4 * math.pi)) if isotropic else 3 / (16 * math.pi) * (1 + facing ** 2)
    g = anisotropy
    mie = np.full_like(facing, 1 / (4 * math.pi)) if isotropic else (
        3 / (8 * math.pi) * (1 - g * g) / (2 + g * g) * (1 + facing ** 2) / (1 + g * g - 2 * g * facing) ** 1.5)
    through, radiance, scattered = np.ones((len(directions), 3)), np.zeros((len(directions), 3)), np.zeros((len(directions), 3))
    edges = np.linspace(0, 1, STEPS + 1) ** 2
    for near, far in zip(edges[:-1], edges[1:]):
        distance, width = length * (near + far) / 2, length * (far - near)
        level = np.maximum(0, _along(height, cosine, distance))
        sun_cosine = np.clip(((RADIUS + height) * sun[1] + distance * facing) / (RADIUS + level), -1, 1)
        air = np.exp(-level / AIR_SCALE)[:, None] * AIR * AIR_ALBEDO
        dust = (np.exp(-level / AEROSOL_SCALE) * AEROSOL * AEROSOL_ALBEDO)[:, None]
        source = sunlight(level, sun_cosine) * (air * rayleigh[:, None] + dust * mie[:, None])
        if multiple is not None:
            source = source + (air + dust) * np.stack([np.interp(level, multiple[0], multiple[1][:, c]) for c in range(3)], -1)
        total = extinction(level)
        step = np.exp(-total * width[:, None])
        weight = through * (1 - step) / total
        radiance += weight * source
        scattered += weight * (air + dust)
        through = through * step
    if ground is not None:
        spot = np.clip(((RADIUS + height) * sun[1] + length * facing) / RADIUS, 0, 1)
        radiance += np.where(below[:, None], through * ground / math.pi * spot[:, None] * sunlight(np.zeros_like(spot), spot), 0)
    return radiance, scattered


def sphere(count=64):
    index = np.arange(count) + 0.5
    y, angle = 1 - 2 * index / count, math.pi * (1 + 5 ** 0.5) * index
    side = np.sqrt(1 - y * y)
    return np.stack([side * np.cos(angle), y, side * np.sin(angle)], -1)


def multiple_scattering(sun, ground):
    """Hillaire 2020: second order light divided by one minus the energy kept per bounce, by altitude."""
    levels, values = np.linspace(0, 1, 12) ** 2 * TOP, []
    for level in levels:
        radiance, kept = sky(sphere(), sun, ground, isotropic=True, height=level + 1)
        values.append(radiance.mean(0) / (1 - np.minimum(kept.mean(0), 0.99)))
    return levels, np.array(values)


def face_directions(size):
    """Unity cubemap face order +X -X +Y -Y +Z -Z, rows from the top."""
    v, u = np.meshgrid(1 - (np.arange(size) + 0.5) * 2 / size, (np.arange(size) + 0.5) * 2 / size - 1, indexing='ij')
    one = np.ones_like(u)
    faces = [(one, v, -u), (-one, v, u), (u, one, -v), (u, -one, v), (u, v, one), (-u, v, -one)]
    flat = np.stack([np.stack(face, -1) for face in faces]).reshape(-1, 3)
    return flat / np.linalg.norm(flat, axis=1, keepdims=True)


def temperature(kelvin):
    """Linear Rec.709 colour of a black body, brightest channel at one (Krystek 1985)."""
    u = (0.860117757 + 1.54118254e-4 * kelvin + 1.28641212e-7 * kelvin ** 2) / (1 + 8.42420235e-4 * kelvin + 7.08145163e-7 * kelvin ** 2)
    v = (0.317398726 + 4.22806245e-5 * kelvin + 4.20481691e-8 * kelvin ** 2) / (1 - 2.89741816e-5 * kelvin + 1.61456053e-7 * kelvin ** 2)
    x, y = 3 * u / (2 * u - 8 * v + 4), 2 * v / (2 * u - 8 * v + 4)
    xyz = np.array([x / y, 1, (1 - x - y) / y])
    rgb = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.969266, 1.8760108, 0.041556], [0.0556434, -0.2040259, 1.0572252]]) @ xyz
    return np.maximum(rgb, 0) / rgb.max()


def tint(directions, horizon, zenith):
    """HDRP blends the two tints by elevation and passes the authored numbers without gamma conversion."""
    height = np.clip(np.arcsin(np.clip(directions[:, 1], 0, 1)) / (math.pi / 2), 0, 1)[:, None]
    return np.asarray(horizon) * (1 - height) + np.asarray(zenith) * height


def _rotate(q, v):
    axis = np.array(q[:3])
    return v + 2 * np.cross(axis, np.cross(axis, v) + q[3] * v)


def suns(text):
    """Directional lights of an untouched scene whose whole parent chain is active, as (direction to the light, colour in lux, name)."""
    documents = {key: (kind, body) for kind, key, body in DOCUMENT.findall(text)}
    result = []
    for kind, body in documents.values():
        if kind != '108' or not re.search(r'(?m)^  m_Type: 1$', body) or 'm_Enabled: 1' not in body:
            continue
        owner = documents[re.search(r'm_GameObject: \{fileID: (-?\d+)', body)[1]][1]
        rotation, active = None, 'm_IsActive: 0' not in owner
        for part in re.findall(r'component: \{fileID: (-?\d+)', owner):
            key = part
            while key in documents and documents[key][0] == '4':
                q = [float(x) for x in re.search(r'm_LocalRotation: \{x: (\S+), y: (\S+), z: (\S+), w: (\S+)\}', documents[key][1]).groups()]
                rotation = _rotate(q, np.array([0, 0, 1.0]) if rotation is None else rotation)
                holder = documents.get(re.search(r'm_GameObject: \{fileID: (-?\d+)', documents[key][1])[1], ('', ''))[1]
                active = active and 'm_IsActive: 0' not in holder
                key = re.search(r'm_Father: \{fileID: (-?\d+)', documents[key][1])[1]
        if not active:
            continue
        colour = np.array([float(x) for x in re.search(r'm_Color: \{r: (\S+), g: (\S+), b: (\S+),', body).groups()])
        linear = np.where(colour <= 0.04045, colour / 12.92, ((colour + 0.055) / 1.055) ** 2.4)
        kelvin = re.search(r'm_ColorTemperature: (\S+)', body), re.search(r'm_UseColorTemperature: (\d)', body)
        warmth = temperature(float(kelvin[0][1])) if kelvin[1] and kelvin[1][1] == '1' else 1
        result.append((-rotation, linear * warmth * float(re.search(r'm_Intensity: (\S+)', body)[1]), re.search(r'm_Name: (.*)', owner)[1]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--scene', action='append')
    parser.add_argument('--anisotropy', type=float, help='replace the authored value, to test its effect')
    parser.add_argument('--clean', type=Path, default=ROOT / 'generated/hdrp-clean')
    parser.add_argument('--original', type=Path, default=ROOT / 'original/I Am Fish/IAmFish_Data')
    parser.add_argument('--output', type=Path, default=ROOT / 'generated/sky-comparison.json')
    args = parser.parse_args()
    scenes = re.findall(r'path: (Assets/.*\.unity)', (args.clean / 'ProjectSettings/EditorBuildSettings.asset').read_text())
    rows = []
    for index, scene in enumerate(scenes):
        name = Path(scene).stem
        if args.scene and name not in args.scene:
            continue
        probes = original_probes(args.original, index)
        if not probes:
            continue
        lights = suns((args.clean / scene).read_text(errors='replace'))
        print(name, [(light[2], np.round(light[0], 2).tolist(), np.round(light[1]).tolist()) for light in lights], flush=True)
        for probe, pixels in sorted(probes.items()):
            size = pixels.shape[1]
            coarse = pixels.reshape(6, 8, size // 8, 8, size // 8, 3).mean((2, 4)).reshape(-1, 3)
            directions = face_directions(8)
            up = directions[:, 1] > 0.15
            look = {**DEFAULT_LOOK, **LOOKS.get(name, {})}
            ground = np.array(look['ground'])
            model = sum(sky(directions[up], light[0], ground, look.get('anisotropy', 0) if args.anisotropy is None else args.anisotropy,
                            multiple_scattering(light[0], ground))[0] * light[1] for light in lights)
            model = model * MULTIPLIER * tint(directions[up], look['horizon'], look['zenith'])
            if not lights:
                continue
            seen, wanted = coarse[up], model
            ratio = wanted / np.maximum(seen, 1e-3)
            row = {'scene': name, 'probe': probe, 'median_ratio': np.round(np.median(ratio, 0), 2).tolist(),
                   'probe_nits': np.round(np.median(seen, 0), 1).tolist(), 'model_nits': np.round(np.median(wanted, 0), 1).tolist(),
                   'log_spread': round(float(np.std(np.log(np.maximum(ratio[:, 1], 1e-6)))), 2)}
            rows.append(row)
            print('  ', probe, row['probe_nits'], row['model_nits'], 'ratio', row['median_ratio'], 'spread', row['log_spread'], flush=True)
    args.output.write_text(json.dumps(rows, indent=1))
    print(args.output)


if __name__ == '__main__':
    main()
