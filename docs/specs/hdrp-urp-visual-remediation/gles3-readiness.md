# GLES3 readiness for the Android build

Status: draft. Scope: OpenGL ES 3.0 limits for shaders, the sky and fog pass, texture formats and GPU memory. The Android build itself is not run here: this document is the evidence and the designs. Parent: [plan](plan.md). Related: [root causes](root-causes.md), [ADR 0006](../../adr/0006-cpu-sky-and-ambient.md).

## How the numbers were produced

| Question | Tool | Output |
|---|---|---|
| Texture units, vertex fetches, compute, API use per shader family | `scripts/audit_gles3.py --assets <Assets>` | `generated/gles3-audit.json` (exit 1 on an open hard issue) |
| Texture plan, format per role, memory per scene class | `scripts/prepare_android_textures.py --assets <Assets> --check` | `generated/android-texture-plan.json` (exit 2 while metas need the Android block) |
| Scene membership of each texture | `scripts/urp_reachability.py`, called by the plan script | `generated/android-texture-reachability.json` |

Both scripts read the migrated project only. Neither writes to it unless `--apply` is passed. `scripts/build_unity_android.py` passes it on every build since 2026-12-29.

The audit counts textures ungated: it counts every texture a shader's code can sample, so it is a worst case. It does not evaluate `#if` branches. The per-material numbers in the Layered section come from the material files.

## Ranked blockers

Limits are the OpenGL ES 3.0 minimums: 16 fragment texture units, 16 vertex texture units, 224 fragment uniform vectors, no compute, no storage buffers, no geometry or tessellation.

| # | Blocker | Count | Severity | Status |
|---|---|---|---|---|
| 1 | Layered family had 25 textures in one program | 136 materials, 128 use the upper layers | resolved | one pass on Switch; two passes on phones, at most 16 each |
| 2 | Sky and height-fog full-screen pass ran only on Vulkan | 1 pass | resolved | runs on GLES3, not yet seen on a device |
| 3 | C# compute use with no `supportsComputeShaders` check | 23 files | hard | allow-listed; fix below |
| 4 | Terrain/Lit forward pass: 18 certain (13 splat and control, 5 URP); audit upper bound 22 | 3 materials | hard | allow-listed; fix below |
| 5 | Vertex texture fetch (legal on 16 units, cost unmeasured) | 9 families | warning | measure on device |
| 6 | Float render targets (ARGBHalf) with no capability check | 5 files | warning | fix below |
| 7 | Synchronous GPU to CPU readback (`ReadPixels` in the sky) | 8 files | warning | fix below |
| 8 | Uniform vector upper bound above 224 (UrpLit, Layered, Terrain; Unity may pack scalars) | 3 families | warning | measure on device |
| 9 | `#pragma target 4.5` in UrpLit (compiles for GLES3 unless ES 3.1 features are used) | 790 materials | warning | check the compile report |
| 10 | Lightmap encoding left at default on Android (decodes HDR lightmaps about 2x too bright, assumed) | project setting | high | player-settings change below |
| 11 | Native `.texture2D` lightmaps in BC6H, BC7 and RGBA formats, which Android GPUs do not sample | 223 files | high | conversion plan below |

Items 3 and 4 block the Android target until a design is built. The allow-list is [`scripts/gles3_allowlist.json`](../../../scripts/gles3_allowlist.json), and the audit fails if an entry stops matching an issue.

## Layered

Four layers (`_lyr00` to `_lyr03`). Layer 0 samples BaseColour, TintMask, MGOE and NormalMap. Layers 1 to 3 sample the same four plus VBMM. The family also samples one global noise map. Together with the five URP inputs (`unity_SpecCube0`, `_MainLightShadowmapTexture`, `unity_Lightmap`, `unity_LightmapInd`, `unity_ShadowMask`, all used by this project), that is 25.

The shader gates each layer with a float, not a keyword. `IamFishLayered.shader` multiplies the layer's `lerp` weight by `(_ENABLELYR01 != 0)`, `(_ENABLLYR02 != 0)` or `(_ENABLELYR03 != 0)`. A weight of 0 returns the surface unchanged, so the output does not depend on the samples. The shader has no `#if` on these names, so its samples are unconditional.

Measured in the 136 materials: 81 use layers 1 to 3, 22 use only layer 1, 11 use 1 and 2, 7 use 1 and 3, 4 use 2 and 3, 3 use a single other layer, and 8 use none. An earlier version of this page said that only 4 materials used them. That count missed the properties stored without a leading dash.

Built, with every map kept:

1. Desktop and Switch draw all layers in one pass, compiled only when the keyword `_UPPER_LAYERS_ON` is set. This SubShader has level 2000.
2. Phones use the second SubShader: `LayeredPasses.cs` limits the level of shaders to 1000 there at the start, and the log line `[iamfish-layers]` tells the choice. The first pass draws layers 0 and 1 (15 textures). The second pass, `IamFishUpperLayers`, draws layers 2 and 3 (16 textures) over the same depth and blends by their coverage. The mix happens after lighting instead of before, so highlights can differ slightly. One step of the renderer (`InstallUpperLayers` in the editor setup) draws the second passes of all objects together. Until 2026-12-30 each object drew both passes in turn, which cost 360 of 433 program changes in the first room of Gold_1.
3. The migration switches the second pass off for the 30 materials that use neither layer 2 nor layer 3.

The Switch reports 32 texture units for fragments (`gl fragment texture units` in its log), so it needs no second pass. `-iamfish-cycle=twopass` with `-iamfish-speed-probe` shows both forms at the same place in one run.

## Terrain Lit

Certain textures in the forward pass: `_Control`, `_Splat0` to `_Splat3`, `_Normal0` to `_Normal3` and `_Mask0` to `_Mask3`, 13 in total, plus the 5 URP inputs, for 18 of 16. The audit's upper bound is 22. It also counts `_MainTex`, `_MetallicTex`, `_TerrainNormalmapTexture` and `_TerrainHolesTexture`, whose reachability is not confirmed.

Design (recommended): an Android terrain shader that keeps the splat albedo and normals in two Texture2DArrays, and replaces the per-layer mask maps with constants from the TerrainLayer smoothness and metallic values. That is 3 array and control units plus 5 URP inputs, 8 of 16.

Cheaper alternative: drop the four mask maps and keep the four splat and four normal textures. That is 9 plus 5, 14 of 16.

The package source is read-only for this work and must not be copied into the repository. The terrain variant has to be a project-owned shader written against the URP functions it uses.

## Sky and fog pass

The pass now runs on GLES3 as well as Vulkan. This is checked by tests and by reading the source, not yet on a device.

- The temporary target copies the camera format, so it uses only what URP already chose for the device.
- World positions are rebuilt with OpenGL's clip depth of -1 to 1. The background test still uses the raw depth.
- Shadow steps inside the fog drop from 8 to 4 on GLES3.
- The tone curve is skipped when the device cannot render to ARGBHalf, and the image then keeps URP's plain grading.
- The sky model runs on the CPU. Only authored sky panoramas read a small target back, once per sky change.

Still open, for speed only: blending the fog straight into the camera target would save one full-screen copy.

## LensFlare

`scripts/urp_shaders/LensFlare.shader` samples `_CameraDepthTexture` 32 times per vertex. This is legal on 16 vertex units but risky on some drivers (audit warning, 5 materials). Proposed: one scene-depth sample at the flare centre in the fragment stage. The coordinator is working in `urp_shaders`, so this is not edited here.

## Depth far from the origin

On Android and Switch the goldfish's eyeball showed through its closed eyelid in the opening scene of Gold_1. The mesh, bones and animation are right: computed from the original data, the eyelid stays 0.66 mm outside the eye at all times. Bending on the processor or on the graphics card gave the same defect.

The cause is rounding. The level lies 330 m from the origin, and the camera's near plane is at 0.01. Shaders multiply the world position by one matrix, and the 32-bit error of that product, about 0.04 mm, grows by distance / (2 x near) in OpenGL ES depth. At half a metre that is up to 0.6 mm for each surface. HDRP does not have it, because its positions are relative to the camera. Vulkan does not have it, because its depth is reversed.

`scripts/install_precise_depth.py` embeds Unity's render pipeline core package in the project with one change: for a perspective camera without reversed depth, `TransformObjectToHClip` and `TransformWorldToHClip` take depth from the distance that the product already gives. The error becomes 0.02 mm. Checked on the Android emulator on 2026-12-29: the eyelids close without patches through the whole opening (build `a80b1699974d4304b78371af78195ba5`). The Android build and the shader gate both run it. The test `tests/test_install_precise_depth.py` computes both errors in 32 bits. Shaders that use `UnityObjectToClipPos` (TextMesh Pro and tools) are not changed.

## Grouped drawing

Unity's SRP batcher draws many objects without setting every value again, but on Android and Switch it refused every shader. Beside each compiled shader Unity stores a record of what its uniform blocks hold. The Linux editor writes each 4x4 matrix of an OpenGL ES shader into that record as one vector, so `UnityPerDraw` has 304 bytes in place of 400 and later members overlap. The picture is right all the same, because the player asks the driver for the places. The batcher believes the record. The Vulkan record is right, and the Linux player does group its drawing.

`scripts/fix_shader_records.py` computes the true std140 places from the GLSL text beside each record and writes them into the package. It also replaces the entry of `unity_LightmapIndex`, which no shader uses and the batcher does not know. It stops at any record that it does not recognise. The Android build runs it on the APK and the OBB (`scripts/android_shader_records.py`) and signs the APK again with the same key; a build whose records cannot be corrected fails. The Switch edition gets the corrected package.

Measured in the Switch emulator on 2026-12-29, about 2960 draws in the first room of Gold_1: a frame went from about 440 to 360 ms and the shadows from 120 to 57 ms. The camera did not stand in exactly the same place, and the emulator is far slower than a console, so read this as "about a fifth less", not as console speed. The menu, with 200 draws, did not change.

## Compute use in C#

23 files reference `ComputeShader`, `ComputeBuffer` or `GraphicsBuffer` with no `supportsComputeShaders` check. Examples from the audit: `Scripts/Assembly-CSharp/ComputeShaderExtensions.cs`, `FloatBlur.cs`, `Liquid.cs`, `WaterMaps.cs`, `VehicularWater*.cs`, `TranslucentShadowManager.cs`, Vegetation Studio `CameraComputeBuffers.cs` and `VegetationSystemPro.cs`, `IAF/VoxelSystem` and `SDFr`.

Each call site needs a `SystemInfo.supportsComputeShaders` guard with a CPU fallback or the feature disabled. Unity compiles the code for Android regardless, so the failure happens at runtime.

## Lightmap encoding

`generated/unity_project/ProjectSettings/ProjectSettings.asset` has `m_BuildTargetGroupLightmapEncodingQuality: []` (line 282), so Android uses the default. The default is RGBM, which decodes HDR lightmaps about 2 times too bright (assumed, from the URP `Lighting.hlsl` path: `UNITY_LIGHTMAP_FULL_HDR` is not defined unless the encoding is full HDR). `IamFishAndroidBuild.cs` sets the `High` quality by name during the build and logs the value read back.

## Textures

Plan from `scripts/prepare_android_textures.py`, one entry per role. The formats are Unity `TextureFormat` values. Unity 2020.3 deprecates the `ASTC_RGB_NxN` and `ASTC_RGBA_NxN` names as aliases of `ASTC_NxN`, so alpha does not change the value. The number 50 for ASTC 6x6 is the value UnityPy and Unity 2019 use for `ASTC_RGB_6x6`, and the numbers match the first Android build, where every texture came out as 48.

| Role | Format (Android) | Largest side | Bytes per texel |
|---|---|---|---|
| color | ASTC 6x6 (50) | 1024 | 0.444 |
| normal (importer `textureType` 1, or a normal slot) | ASTC 5x5 (49) | 1024 | 0.64 |
| data (mask, control, splat mask slots) | ASTC 6x6 (50) | 1024 | 0.444 |
| interface (sprite, or no mips and not a normal map) | ASTC 4x4 (48) | 2048 | 1.0 |
| exact (uncompressed importer setting, or raw data read by scripts) | unchanged | unchanged | - |
| EXR cubemap | RGBA half (17), uncompressed | 8192 (no cap below face size) | 8.0 |

Counts (migrated project): 3,262 importer textures (2,150 color, 754 normal, 250 data, 108 EXR cubemaps). 2,401 of them are not referenced by any material slot. Their role comes from the importer type alone, so they default to color unless the importer marks a normal map. Their scene use is unknown: they are counted in memory only when a scene reaches them (325 are reached by no scene). All 3,262 `.meta` files need the Android block.

Native `.texture2D` files (no importer, 223), all under `Scenes/Game/Levels`:

- light (`_comp_light`, 109): 39 RGBAHalf and 70 BC6H. Planned as RGB9E5 (4 bytes per texel). RGB9E5 is sampleable and filterable in ES 3.0 core; this is not verified on the target.
- dir (`_comp_dir`, 109): 70 BC7 and 39 RGBA32. Planned as ASTC 4x4 (1 byte per texel), since directional data is sensitive to banding.
- shadowmask (`_comp_shadowmask`, 5, ARGB4444). Planned as ASTC 4x4.

Directional lightmaps are in use, so `unity_LightmapInd` stays in the URP input count. Shadowmasks are in use too, so `unity_ShadowMask` stays. `scripts/convert_android_lightmaps.py` writes the converted copies, and the Android build shows them to Unity in place of the originals. The shared project keeps the desktop formats. No player has been built with them yet.

## Memory per scene class

Method. Bytes per texture are width times height times bytes per texel, times 4/3 when a mip chain exists. The baseline is what Android does with no override: ETC2 at 0.5 bytes per texel for colour, 1.0 with alpha, and RGBAHalf for EXR cubemaps. Planned uses the table above and the size caps. Importer textures are counted per scene from the serialized references (cached reachability). Native files are added to the scene whose folder holds them. Meshes, render targets, probes and runtime buffers are excluded.

| Scene class | Scenes | Textures (union) | Union, baseline | Union, planned | Largest scene, planned (importer only) |
|---|---|---|---|---|---|
| Levels | 15 | 2,794 | 5.28 GB | 1.60 GB | 0.60 GB (Piranha_3_Master) |
| Cutscenes | 1 | 267 | 0.67 GB | 0.14 GB | 0.14 GB |
| Menus | 3 | 240 | 0.39 GB | 0.22 GB | 0.18 GB |
| Game root and loading | 2 | 16 | 0.02 GB | 0.01 GB | 0.01 GB |

Natives total 3.71 GB baseline and 1.55 GB planned. The largest level folders are Flying_3 (natives 1.28 GB baseline, 0.53 GB planned) and Piranha_3 (0.81 and 0.34).

Peak scene including its natives: Flying_3_Master at 0.98 GB planned and 3.24 GB baseline. Piranha_3_Master is close (0.94 and 3.09 GB). The planned figures include converted lightmaps, which builds apply from 2026-12-29 on. Builds before that had the importer part alone, with peaks of about 1.73 GB (Flying_3) and 1.41 GB (Piranha_3).

Against the Switch budget of about 3.2 GB for the whole game: the baseline peak for one scene is the whole budget, so the plan is needed. Today's peak leaves about 1.5 GB, and the planned one 2.2 GB, for meshes, buffers and everything else on that scene. Scene totals are not summed across the game, because scenes stream; whole-game totals are not computed. Switch samples ASTC on Tegra X1, but its formats and budget are measured separately, so these numbers are an estimate for Android only.

## Unaudited material shaders

Not covered by the audit's family table: `TMP_SDF-Mobile` (17 materials), `tmp_sprite` (1), 8 materials with a zero shader GUID (`WaterBlood.mat`), 6 with an unknown GUID (`MissingVegetationItemMaterial`), and project placeholder shaders (`meshterraindebug`, `rendertouchbuffer`, `minpostfilter`, `copyrgb`, `vsbillboards`, `wellfired*` and others). These are listed in the audit JSON under `unmapped_material_shaders`.

UrpLit's count of 10 omits textures bound through hidden macro parameters (`_BaseMap`, `_BumpMap`, `_EmissionMap`). The real figure is about 13, still under 16.

## Assumptions and what was verified

Verified:

- Audit texture counts come from parsing the shader sources, including the URP library source at version 10.5.0.
- Layer enable flags and their use in the shader.
- ASTC names: the Unity 2020.3 Editor marks the RGB and RGBA ASTC names as deprecated aliases of `ASTC_NxN`.
- Texture dimensions come from the PNG headers and the EXR data windows.
- Scene membership comes from serialized GUID references.
- Importer `textureType` 1 marks normal maps (713 importers).
- Native lightmap kinds come from the file name suffixes.

Assumed, not verified:

- The `TextureFormat` numbers: ASTC 6x6 (50), ASTC 4x4 (48), RGBA half (17), and that Unity accepts them in the importer.
- The GPU samples RGB9E5 and ASTC on the target device.
- Device limits are the ES 3.0 minimums. Modern Android GPUs usually exceed them, but this is not measured.
- The lightmap encoding default decodes about 2 times too bright.
- Vertex fetch cost and uniform packing are unmeasured.
- Memory ignores meshes, render targets and runtime buffers.

Not run: Unity Editor, any player build, `check_urp_shaders.py`, `check_probe_import.py`.

## Changes wanted in files this work does not own

- Player settings: done by `scripts/unity_android/IamFishAndroidBuild.cs` at build time (full HDR lightmaps, OpenGL ES 3 only). Not seen on a device yet.
- LensFlare (`urp_shaders`): one depth sample in the fragment stage.
- Terrain (project shader): a Texture2DArray variant with constant masks.
- Compute C# (23 files): a `supportsComputeShaders` guard with a fallback.
- Textures: the baseline above assumed ETC2. The first builds had ASTC 4x4, because the importers ask for high quality: `Gold_1_Master` then held 1.8 GB of textures and did not load on the Switch.
