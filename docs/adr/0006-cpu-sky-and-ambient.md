# ADR 0006: Sky, Ambient Light and Fog from One CPU Sky Model

- **Status**: Accepted (inside P4 of the approved visual remediation spec), not yet verified in a player
- **Date**: 2026-12-28
- **Related**: [ADR 0004](0004-reference-exposure.md), [root causes](../specs/hdrp-urp-visual-remediation/root-causes.md), [HDRP to URP mapping](../sot/hdrp-to-urp-mapping.md)

## Context
Almost every scene uses HDRP's physically based sky in dynamic ambient mode. HDRP derived four things from it: the background, the ambient light, the fallback reflection and the fog color. It also dimmed the sun on every lit surface by the air it crosses. The first port painted the background with a fixed three-color gradient and had none of the rest.

HDRP builds this sky with compute shaders and 3D tables. The main target is Nintendo Switch through GLES3.

## Decision
1. `IamFishSkyModel` computes the sky on the CPU: single scattering in a spherical atmosphere plus Hillaire's isotropic multiple scattering. Each sky marches 1,008 rays into a table. Light, tints and gain are applied on lookup.
2. `IamFishSky` fills one 64-pixel half-float cubemap from it. That cubemap is the background, the fallback reflection and the fog color, and its spherical harmonics are the ambient light. A scene's first sky is built at once; later changes are spread over frames. Where Unity decodes reflections with a factor other than 1 (mobile targets), the reflection uses a copy divided by that factor.
3. `IamFishHeightFogFeature` updates the sky on every graphics API. One camera drives it: a game camera with post-processing and no target texture.
4. The main light is multiplied by the transmittance of the atmosphere before opaques are drawn. The original lit programs read the same constants.
5. HDRI and gradient skies and the constant fog color are multiplied by `E`. The physical sky already gets `E` from the light. HDRP sent sky and fog colors as typed, so they are not converted from gamma.
6. Only switched-on parameters of the default profile become defaults. Values that are stored but switched off never reached HDRP.
7. Fog scatters ambient light and shadowed sunlight up to `depthExtent`, and the sky multiplied by tint and albedo beyond it, as HDRP did.

## Evidence
- `compare_sky.py` compares the Python model with the original probes. Open-sky probes in Flying_1, Gold_2, Gold_3 and the reunion scene are mostly within 20% per channel.
- `check_sky_model.py` compiles the C# file and compares it with the Python model: under 0.1% apart, under 0.5% with the table. One sky takes about 10 ms on the development PC; Switch is not measured.

## Alternatives
- **Port HDRP's compute shaders**: exact, but GLES3 on Switch is not proven to run them.
- **Bake each sky offline**: cheapest at runtime, but the sun and volumes can change during play.
- **Tune a gradient by eye**: 21 scenes, not repeatable, and it gives no ambient light.

## Limits
- Only the main light feeds the sky. Gold_1 has a second, weaker directional light that HDRP also used.
- The sun disc is not drawn. Its radiance depends on bloom, which is not calibrated yet.
- Sunlight is not dimmed by height fog, as HDRP did.
- Puffer_1 and Piranha_2 probes are brighter in red than the model. Anisotropy does not explain it; fog baked into those probes is a possible cause, not confirmed.
