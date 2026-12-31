# Root Causes of the Visual Defects

- **Date**: 2026-12-28. Parent: [spec](spec.md). Work order: [plan](plan.md). Decision: [ADR 0004](../../adr/0004-reference-exposure.md).
- The 588-record audit counts broken references. It has no record for the largest cause below, so closing all 588 would not have fixed the image.

## Causes and reach

| # | Cause | Reach | Confidence |
|---|---|---|---|
| R1 | Baked GI still in nits, used by URP as if near 1 | 13 of 21 scenes, 11 probe sets, 109 lightmaps | Confirmed by experiment |
| R2 | Light intensity rescaled by an arbitrary clamp; scripts and clips write raw physical values | 1,555 lights: 370 over 2x too bright, 582 under half. 677 of them are baked-only and do not light the scene at runtime, so 878 matter on screen. 15 `SetLightIntensityDistance`, 1 `FlashingLight`, 1 `Piranha3MotorwayCrash`, and 4 clips that target the removed HDRP component and no longer play | Confirmed by experiment (Gold 1) |
| R3 | Fog pass left only the color target bound, so transparents ignored depth ("glass spheres" over the eyes, water, particles) | Every scene where the pass runs | Confirmed by A/B capture; fixed in `ddfbdee` and confirmed in the 2026-12-28 build |
| R4 | Custom shaders have no `LIGHTMAP_ON` path | about 9,477 of 13,748 lightmapped material slots | Confirmed in source |
| R5 | Handwritten shaders differ from the originals: tint alpha ignored, linear emission instead of `exp2(x - 3)`, unlit cutout, no foliage shadows | 827 `pbr_standard` materials (176 lose a visible tint, 49 emissive), plus cutout, foliage and dissolve | Confirmed against original bytecode |
| R6 | Shader families never ported and sent to URP/Lit | 789 billboard-light materials; 135 textured materials without `_BaseMap` | Confirmed by census |
| R7 | VFX Graph shaders are placeholders | 41 shaders, 985 `VisualEffect` components, 17 scenes | Confirmed by census; on Android they painted white triangles, see [Android-only defects](#android-only-defects-2026-12-29) |
| R8 | Game scripts compiled out by `#if UNITY_PIPELINE_HDRP` | 23 `CutsceneCameraFX` (7 scenes: focus, exposure, vignette), 17 `TranslucentShadowManager`; liquid and water custom passes | Confirmed by player log and census |
| R9 | Reflection probes exported as 8-bit PNG | 63 of 111 are the same pure white image | Confirmed by hash |
| R10 | Sky gain, fog color, missing sky ambient, ACES in place of the authored curve | All scenes; 8 have no baked GI to hide it | Partly confirmed |
| R11 | URP limits: 4 lights per object, 1 shadow cascade, 50 m shadows; the feature exits early when the API is not Vulkan | Scenes with up to 389 lights; Switch and Android | Confirmed in source |

The original D3D11 programs are recoverable for 266 of 269 shaders, covering 2,951 of 2,996 materials. Ports can follow them instead of guessing.

## Coverage by asset class

| Asset class | Count | Cause | Phase | Closed when |
|---|---:|---|---|---|
| Lights | 1,555 | R2 | P1 | none off target in the census |
| Light writers (scripts, clips) | 21 | R2 | P1 | each one listed and converted |
| Probe sets, lightmaps | 11, 109 | R1 | P1 | built player equals source times `E` |
| Exposure profiles | 63 | R1 | P1 | `postExposure` matches ADR 0004 |
| Materials on ported families | 827 standard, 136 layered, 25 texture lerp, 34 cutout, 4 dissolve, 55 water | R4, R5 | P2, P3 | formula tests against the original program |
| `HDRP/Lit` materials | 763 | R4 | P2 | textures bound, 21 now white reviewed |
| Billboard lights | 789 | R6 | P3 | on `IAmFish/Billboard`, original fades and falloff |
| Small unported families | about 320 | R6 | P3 | none samples nothing |
| Particle renderers | 2,178 | R3, R6 | P3 | materials ported, depth respected |
| VFX Graph components | 985 | R7 | P5 | no placeholder consumers |
| Reflection probes | 112 | R9 | P4 | HDR, no duplicate white image |
| Static sky, density volumes | 20, 115 | R10 | P4 | ambient and fog per scene |
| Custom pass volumes | 54 | R8 | P5 | each pass ported or justified |
| Translucent shadow managers | 17 | R8 | P5 | no compiled-out consumers |
| Vehicle water, water maps | 59, 17 | not diagnosed | P5 | scripts run (only an unused import is guarded); compute use and visual result unchecked |
| Cutscene cameras | 23 | R8 | P5 | focus, exposure and vignette active |
| Terrains, terrain layers | 19, 18 | not diagnosed | P2 | `HDRP/TerrainLit` replacement checked in 13 files |
| Vegetation Studio | 6 scenes, 39 plants | R11 | P2 | packages use `Instanced`, 24 materials on `IAmFish/Vegetation` |
| `StaticWater`, `FishWaterShadowController` | 256, 136 | not diagnosed | P5 | scripts compile; visual result unchecked |
| Runtime `Shader.Find` | 3 rendering shaders | R8 | P5 | every name resolves in a built player |

"Not diagnosed" means counted but not traced to a visible defect. The first task of its phase is that diagnosis.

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

## Result of P1 in a real build, 2026-12-28

Lights, exposure volumes, baked GI, emission and light clips converted per ADR 0004. The build passed with zero errors and the smoke loaded 20 of 20 requested scenes (Bootstrap not requested) with zero exceptions. Left: start of the day. Right: new build, which also includes the depth fix.

![Reference exposure build](evidence/reference-exposure-build-2026-12-28.png)

| Result | Scenes |
|---|---|
| Whiteout gone, textures visible | Aquarium, Cut_scene_reunion, MainMenuEnvironment, Flying_1, Gold_1, Puffer_1, SpaceShuttle |
| Better, exterior still white | GameIntro, Gold_2 |
| White patches gone, now too dark to judge | Flying_3, Piranha_3 |
| Neon colors restored, room still dark | Puffer_3 |
| Practically unchanged | Flying_2, Gold_3, Piranha_1, Puffer_2 |
| Worse: too bright | Piranha_2 (night scene; its volume has fixed EV 9.7 and raises an unconverted sky and fog) |

Not visual approval. The dark and unchanged scenes point to R4 (no lightmap in custom shaders) and R10 (sky, fog and ambient), which are not fixed yet.

## P2 findings, 2026-12-28

- The "auto UV offset" of `pbr_standard` and the layered graph adds `(x + y + z)` of the object position times the speed. The earlier port used the clock, so those textures scrolled. Fixed.
- All 19 terrains used `URP/Lit`, which ignores terrain layers. They now use `Terrain/Lit`.
- `_tintMask` defaults to white in the originals; the port defaulted to black.
- The layered shader samples 20 textures plus lighting inputs. That is above the 16 units GLES3 guarantees; check it on Android in P6.
- Tint colours were declared `Vector` in every ported family. AssetRipper writes `Color` and `Vector` alike, but Unity converts only `Color` to linear, so tints were washed out. Types now come from the original shader objects (`colors` in `generated/original_shaders/coverage.json`).
- Cutout emission has no intensity control in the original; the port multiplied it by an absent property. `LitDiffuseTextureLerp` reads its normal map without unpacking.
- **R11, plants not drawn as authored.** All 39 Vegetation Studio entries ask for `InstancedIndirect`, which needs compute culling and a shader that reads the plugin's instance buffer. `URP/Lit` does not read it. Turning the mode off with the plugin's own switches leaves a cell list that grows forever, so `scripts/urp_vegetation.py` changes the mode in the five packages to `Instanced`.
- Leaves use HDRP thin-object transmission. The Vegetation and Foliage shaders reproduce it with the original diffusion profile values. Five materials name a profile that the game never registered; HDRP then falls back to its green profile, and so does the port.
- `unlit-billboard` writes display-referred colour. Its shader cancels the camera's post exposure through `_IamFishUnlitScale`, set on every graphics API.
- Distant tree billboards of Vegetation Studio (`GroupBillboards`) only have built-in pipeline passes, which HDRP does not draw. They were already invisible in the original game, so they are not ported.
- `Shader.Find` in game code: only `LiquidCompositing`, `BlurPasses` and `SeeThroughStencil` matter for rendering; they belong to the custom passes of P5. `WaterForcesService` builds an unused `HDRP/Lit` material.

## P3 findings, 2026-12-28

- **Tree canopies were flat and still.** The `Tree` graph turns each leaf card towards the camera and applies wind in the vertex stage. `URP/Lit` does neither. 31 materials use it.
- **Unity dropped colours that `URP/Lit` does not declare.** `_UnlitColor` was missing from the five `HDRP/Unlit` materials in the migrated project. The migration now restores, from the source material, every colour that the target shader declares.
- VFX water draws the refracted scene itself and outputs opaque colour: `lerp(diffuse, scene * tint * (1 - F), 1 - opacity) + specular`. Under `URP/Lit` it was plain alpha blending, so drops looked like milky glass.
- HDRP keeps specular at full strength on transparent surfaces and fades only the diffuse part. The transparent families set `_ALPHAPREMULTIPLY_ON` in the shader, so no material keyword is needed.
- `ParticleLitSoft` reads its normal map without unpacking it, as `LitDiffuseTextureLerp` does.
- The shader gate failed with `CS2011` whenever a player build was running. Both sandboxes shared `/tmp`, so the gate reached the build's C# compiler server, which sees another project. Each editor sandbox now has its own `/tmp`.
- Lens flares were loose quads. `HDRPLensFlare.cs` stores the light position in the mesh UVs and leaves placement to the vertex stage, which `URP/Lit` does not have. `extract_original_shaders.py --passes ForwardUnlit` recovers the program. Flares marked `MultiplyByLightColor` also read `Light.intensity`, which ADR 0004 scales down, so the migration multiplies the authored value back in that script.
- Hedge cutout does not use texture alpha: the original depth program mixes utility red and blue by vertex colour and cuts at 0.5.

## Result of P2 in a real build, 2026-12-28

The player passes the smoke test: 20 of 20 scenes, 0 exceptions. The build itself is marked `FAILED` because the billboard shader did not compile, so that player has no light cards.

| Change against P1 | Scenes |
|---|---|
| Surfaces and baked light now visible | Puffer_3, Flying_1, Flying_3 (black pixels 85% to 21%), SpaceShuttle |
| Textures back, clipped white gone or reduced | Puffer_2, Piranha_2, GameIntro (39% to 11%), Aquarium |
| Sky or exterior still white (R10) | Gold_1, Gold_2, Piranha_1, Puffer_1 |
| Still dark | Flying_2, Piranha_3 |

- The shader gate had passed that billboard error: the editor's message API returned nothing after a bundle build. It now also reads the editor log and compiles every `shader_feature` variant.
- The 11 probe sets that `urp_baked_lighting.py --check` kept listing only differed in number format. The check now compares values.
- **R9 fixed.** The original probes are half-float and hold up to 63,488 nits; the export clipped them to 8 bits. All 108 were matched to their originals by content.

## Result of P3 in a real build, 2026-12-28

The build and the smoke test passed (0 errors, 20 of 20 scenes, 0 exceptions), but 14 scenes were one flat color. The captures say nothing about the P3 shaders and must be repeated.

- **Cause**: the converted probes asked Unity for roughness filtering without mips. Unity then stored 65,504, the largest half float, in every texel. The EXR files were correct. In a scratch project, turning mips on is enough: the imported mean is within 5% of the source.
- **New gates**: `scripts/check_probe_import.py` reads probes back after a real import, and `scripts/check_captures.py` rejects flat captures. Piranha_3 also fails the second one in P1 and P2, because its start camera faces a dark wall; judge that scene from another view.

## P4 findings, 2026-12-28

| Defect | Cause | State |
|---|---|---|
| Green sky and fog in the menu, the reunion scene and Gold_3 | The installer copied default-profile values that are stored but switched off, such as fog albedo `(0.64, 1.00, 0.80)` | Fixed in code; the link to those captures is still to confirm |
| Blue-white fog | HDRP sent fog and sky colors as typed. The port converted them from gamma, so a tint of 2.43 became about 7 | Fixed in code |
| White sky and fog with a constant color | HDRI, gradient and constant fog color were never multiplied by `E` | Fixed in code |
| Sunlight too blue | HDRP filtered the sun through the atmosphere on every lit surface. At noon it keeps 94/88/74% of red/green/blue; in Piranha_3, 75/55/25% | Fixed in code |
| Wrong contrast in every scene | 26 of 27 profiles use HDRP's custom tone curve. The port replaced it with ACES, and URP graded in low range, which clips before grading | Fixed in code: `IamFishTone` applies the original curve to URP's grading table, now in high range |
| Default profile mostly ignored | Only 3 of its 11 components were used. Judging by global volumes, 6 of the 17 level, menu and cutscene scenes had no tone curve and 12 had no vignette | Tone, shadow distance, reflection, refraction, bloom and vignette added. Ambient occlusion and the default exposure are still missing |
| No ambient light or fallback reflection from the sky | URP does not derive them from a Volume | [ADR 0006](../../adr/0006-cpu-sky-and-ambient.md) |

### Families left for P5

These need the realtime water maps, which are not produced yet: `SnapToWaterSurface` (2), `WaterDepthTestLit` (2) and its `MaskMap` variant (1), `ParticleLitWaterClip` (1), `ZeroGeeWater` (3), `unlit-stencilonly` (2), `StencilWriteShader` (1), `SSWaterLightAbsorption` (1) and `aquatic-plant-simple` (2, sway only). Until then they keep the `URP/Lit` conversion.

Not ported, one material each: `pbr_trickling_water` (wet and liquid layers), `PlanetHDRP` (clouds and city lights).

## Invisible glass and water, 2026-12-28

| Cause | Reach | State |
|---|---|---|
| HDRP cameras skip the layer `TransparentFX`, because two custom passes drew it around the water. URP has neither pass, so nothing draws it | 2,232 renderers in 18 of 21 scenes: bowls, bowl water, tank glass, jars, bubbles, foam, splashes | Fixed in code: `scripts/urp_camera_masks.py` adds the layer to every main camera |
| Clear glass has opacity 0 and shows only through reflections added on top. `URP/Lit` hides them or turns milky | HDRP/Lit and `WaterDepthTestLit` transparents | Fixed in code: family `ClearLit` |
| `WaterSurfaceCompute.compute` was extracted as empty functions, so the height and normal textures of the water inside vehicles stayed at zero | Every vehicle with water | Fixed in code: `scripts/urp_vehicle_water.py` fills both on the CPU from the C# simulation |
| The bowl-water shader redrew the scene behind it and ignored the height, normals, extents and tint the script sends | Every vehicle with water | Fixed in code: `BowlWater` follows the original program |
| The water surface is a quad larger than the bowl. The original cuts it with a stencil written by the water walls, and `StencilOnly` and `BowlWater` ignored it | Every bowl seen from outside: a flat square crossed the glass (Puffer_1) | Fixed in code: stencil states of the original shader, and queues 2989 (back wall), 2990 (front wall), 2991 (surface) |

The layer `Human` (544 eye gloss renderers) is also skipped by the cameras, but the original had no pass for it, so it stays hidden.

Two faults of the P4 player, both fixed: the tone pass read a texture Unity never bound, which turned 17 scenes flat grey, and the sky read `RenderSettings` while the editor was exiting, which made a finished build report failure.

## Android-only defects, 2026-12-29

| Cause | Reach | State |
|---|---|---|
| The exported VFX Graph shaders are stubs that paint white. Vulkan collapses their empty vertices, but OpenGL ES reads undefined positions. Hiding `vfx_BreadSparkle` alone removes the white triangles of the intro | 41 shaders, 985 components, 17 scenes | Fixed and seen on the emulator: `scripts/urp_effect_placeholders.py` makes them draw nothing until each fallback exists (ADR 0005) |
| URP's `NormalizeNormalPerPixel` skips the normalization on mobile targets unless the shader declares `_NORMALMAP`, and the ported shaders do not. Light then scales with the length of the normal, up to 5 times on the bubbles, which turned white | Every ported shader with a normal map, on Android and Switch | Fixed and seen on the emulator: the shaders call `SafeNormalize` |

Ruled out by test: 16-bit lighting math, the aquarium glass, the water surface, the fog, lighting and sky passes, the reflection decode factor (it is 1), and missing particle tangents.

## Colours lost under zero alpha
Found on 2026-12-31, on the roofs of level 1: about three of four tiles were white.

- **Cause:** the extracted project imports pictures with `alphaIsTransparency: 1`. Unity then paints new colours wherever alpha is zero. The game packs data into all four channels, so masks and `MGO` maps (metal, gloss, occlusion) lose it.
- **Proof:** the quadrants of `tint_mask_default` are red, green, blue and black in the extracted picture. In the package of 2026-12-31 00:51 all four are black (`scripts/read_built_texture.py`). A tile under a black mask gets no tint and stays white.
- **Reach:** 617 pictures have pixels with zero alpha, and 448 of them store a colour there in more than 1 % of the picture. All editions, since the setting is not per platform.
- **Fix:** `scripts/keep_hidden_colours.py` turns the setting off for those 617. The Linux and Android builds run it. Seen on 2026-12-31 in the Switch emulator, level 1: the roof tiles have their colour again, and black patches on the desk are gone. Other levels are not checked. Surfaces that looked too bright or too flat must be judged again after it.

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
| `scripts/urp_diagnostics/census_hidden_transparents.py` | `generated/hidden-transparents.json` |
| `scripts/urp_diagnostics/hide_android_renderers.py` (hides objects in the OBB already on the emulator, no build) | `outputs/hide_android_renderers/<timestamp>.json` |
| `scripts/keep_hidden_colours.py` (needs Pillow) | `generated/hidden-colours-report.json` |
| `scripts/read_built_texture.py` (one texture of a finished package, needs UnityPy) | `outputs/read_built_texture/<timestamp>/` |
| `scripts/urp_diagnostics/extract_original_shaders.py` | `generated/original_shaders/` |
| `scripts/urp_diagnostics/exposure_experiment.py` | patched player in `--output` |
