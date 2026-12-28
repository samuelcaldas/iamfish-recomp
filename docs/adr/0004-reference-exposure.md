# ADR 0004: One Reference Exposure for HDRP Physical Units

- **Status**: Accepted (approved by the user on 2026-12-28)
- **Date**: 2026-12-28
- **Related**: [ADR 0003](0003-cross-platform-bridge-and-urp-egl-strategy.md), [root causes](../specs/hdrp-urp-visual-remediation/root-causes.md), [visual remediation spec](../specs/hdrp-urp-visual-remediation/spec.md)

## Context
The original stores light in physical units: lux, candela and lumen for lights, nits for baked GI, sky and reflection probes, EV for emission. HDRP multiplies all of it by the camera exposure while shading. URP 10.5 has no such step and expects values near 1. The conversion rescaled only the lights, with an arbitrary `clamp(x * 1e-4, 0.5, 3)`, and left exposure neutral. Baked GI therefore reaches the shader hundreds of times too bright.

The multiplier was read from the original `KFixedExposure` bytecode: `E = 1 / (1.2 * 2^(fixedExposure - compensation))`.

## Decision
1. Use one constant `EVref = 11` (EV100 12 with the usual compensation of 1), so `E = 4.07e-4`.
2. Multiply baked light probes, lightmaps, reflection probes, sky and fog radiance, and emission by `E`.
3. Set each URP light to `intensity(cd or lux) * E / pi`, since URP omits the `1/pi` of the diffuse term. Values written by scripts and animation clips follow the same rule.
4. Keep the authored variation between volumes as `postExposure = EVref - (fixedExposure - compensation)`. Example: the menu (12.43, 1) becomes -0.43.
5. Apply the formula in point 4 only to mode `Fixed`. `Exposure_18` uses mode `UsePhysicalCamera`, where EV comes from the camera aperture, shutter and ISO, and its `fixedExposure` is ignored.
6. Convert exposure written at runtime in the same way. `CutsceneCameraFX` writes `fixedExposure` directly.
7. Do not multiply unlit color by `E`. The original `unlit-billboard` program (789 materials) never reads the exposure texture. Since URP `postExposure` affects the whole image, unlit shaders divide by `2^postExposure` through one global shader value. Check each other unlit family in its original program.
8. Always compute from `generated/hdrp-clean`, never from an already converted value.

This supersedes two earlier rules: "exposure stays neutral" and "no global light multiplier". They were written when the scale was unknown. The factor here is derived from the original program and is not tuned by eye.

## Alternatives
- **Per-scene calibration by eye**: 21 scenes and 1,555 lights, not repeatable, and it hides shader defects.
- **Keep physical values and apply exposure in every shader**: needs an edited URP package and loses precision in half floats on Switch and Android.
- **Bake `E` per scene**: breaks scenes with local exposure volumes and assets shared between scenes.

## Consequences
- The 8 scenes without baked GI need an ambient term derived from their sky; this ADR does not provide it.
- 70 lightmaps use BC6H. They must be decoded, scaled and re-encoded. Android and Switch encodings are decided with their memory budgets.
- Authored tonemapping is a custom curve (mode 3), and ACES is an approximation. Final brightness must be judged after that curve is ported.
