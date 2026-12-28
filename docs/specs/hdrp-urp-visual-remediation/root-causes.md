# Root Causes of the Visual Defects

- **Date**: 2026-12-28. Parent: [spec](spec.md). Work order: [plan](plan.md). Decision: [ADR 0004](../../adr/0004-reference-exposure.md).
- The 588-record audit counts broken references. It has no record for the largest cause below, so closing all 588 would not have fixed the image.

## Causes and reach

| # | Cause | Reach | Confidence |
|---|---|---|---|
| R1 | Baked GI still in nits, used by URP as if near 1 | 13 of 21 scenes, 11 probe sets, 109 lightmaps | Confirmed by experiment |
| R2 | Light intensity rescaled by an arbitrary clamp; scripts and clips write raw physical values | 1,555 lights: 370 over 2x too bright, 582 under half; 15 `SetLightIntensityDistance`, 4 clips | Confirmed by experiment (Gold 1) |
| R3 | Fog pass left only the color target bound, so transparents ignored depth ("glass spheres" over the eyes, water, particles) | Every scene where the pass runs | Confirmed by A/B capture; fixed in `ddfbdee`, player validation tracked in the plan |
| R4 | Custom shaders have no `LIGHTMAP_ON` path | about 9,477 of 13,748 lightmapped material slots | Confirmed in source |
| R5 | Handwritten shaders differ from the originals: tint alpha ignored, linear emission instead of `exp2(x - 3)`, unlit cutout, no foliage shadows | 827 `pbr_standard` materials (176 lose a visible tint, 49 emissive), plus cutout, foliage and dissolve | Confirmed against original bytecode |
| R6 | Shader families never ported and sent to URP/Lit | 789 billboard-light materials; 135 textured materials without `_BaseMap` | Confirmed by census |
| R7 | VFX Graph shaders are placeholders | 41 shaders, 985 `VisualEffect` components, 17 scenes | Confirmed by census |
| R8 | Game scripts compiled out by `#if UNITY_PIPELINE_HDRP` | 23 `CutsceneCameraFX` (7 scenes: focus, exposure, vignette), 59 `VehicularWaterArbitrary`, 17 `WaterMaps`; liquid and water custom passes | Confirmed by player log and census |
| R9 | Reflection probes exported as 8-bit PNG | 63 of 111 are the same pure white image | Confirmed by hash |
| R10 | Sky gain, fog color, missing sky ambient, ACES in place of the authored curve | All scenes; 8 have no baked GI to hide it | Partly confirmed |
| R11 | URP limits: 4 lights per object, 1 shadow cascade, 50 m shadows; the feature exits early when the API is not Vulkan | Scenes with up to 389 lights; Switch and Android | Confirmed in source |

The original D3D11 programs are recoverable for 266 of 269 shaders, covering 2,951 of 2,996 materials. Ports can follow them instead of guessing.

## Experiment

The same player was captured twice on 20 scenes. Only GI and light values changed (R1 and R2, EV 12 for all scenes).

![All scenes, before and after](evidence/exposure-experiment-all-scenes-2026-12-28.png)

| Result | Scenes |
|---|---|
| Clearly better: textures and color return | MainMenuEnvironment, Cut_scene_reunion, Gold_1, Puffer_1, GameIntro, SpaceShuttle, Aquarium |
| Partly better, sky or exterior still white | Gold_2 |
| Darker, not conclusive | Flying_1, Flying_3, Piranha_2, Piranha_3, Puffer_3 |
| Practically unchanged, other causes dominate | Flying_2, Gold_3, Piranha_1, Puffer_2 |

![Baked GI alone](evidence/exposure-experiment-baked-gi-only-2026-12-28.png)

Limits: 70 BC6H lightmaps were set to zero instead of scaled, which explains at least part of the darkening. The player was assembled from an interrupted build. Some captures use the menu camera. This is diagnosis, not visual acceptance.

## Player log

- 23 `The referenced script (CutsceneCameraFX) on this Behaviour is missing!` lead to R8.
- Most other "missing script" lines name lights, density volumes, sky and custom passes: HDRP components with no URP counterpart.
- 1,660 `Cannot find node in the high level reference` come from `HumanPathGraph.cs:196`. This is pathfinding, not rendering, and needs its own investigation.
- `Missing SDF data on aquarium_large (MeshVolumeArbitrary)`: open. A water volume has no SDF data.

## Reproduce

| Script | Output |
|---|---|
| `scripts/urp_diagnostics/census_conversion_loss.py` | `generated/conversion-loss.json` |
| `scripts/urp_diagnostics/census_compiled_out_scripts.py` | `generated/compiled-out-scripts.json` |
| `scripts/urp_diagnostics/extract_original_shaders.py` | `generated/original_shaders/` |
| `scripts/urp_diagnostics/exposure_experiment.py` | patched player in `--output` |
