# GLES3 readiness for the Android build

Status: draft. Scope: OpenGL ES 3.0 limits for shaders, the sky and fog pass, texture formats and GPU memory. The Android build itself is not run here: this document is the evidence and the designs. Parent: [plan](plan.md). Related: [root causes](root-causes.md), [ADR 0006](../../adr/0006-cpu-sky-and-ambient.md).

## How the numbers were produced

| Question | Tool | Output |
|---|---|---|
| Texture units, vertex fetches, compute, API use per shader family | `scripts/audit_gles3.py --assets <Assets>` | `generated/gles3-audit.json` (exit 1 on an open hard issue) |
| Texture plan, format per role, memory per scene class | `scripts/prepare_android_textures.py --assets <Assets> --check` | `generated/android-texture-plan.json` (exit 2 while metas need the Android block) |
| Scene membership of each texture | `scripts/urp_reachability.py`, called by the plan script | `generated/android-texture-reachability.json` |

Both scripts read the migrated project only. Neither writes to it unless `--apply` is passed, which was not used.

The audit counts textures ungated: it counts every texture a shader's code can sample, so it is a worst case. It does not evaluate `#if` branches. The per-material numbers in the Layered section come from the material files.

## Ranked blockers

Limits are the OpenGL ES 3.0 minimums: 16 fragment texture units, 16 vertex texture units, 224 fragment uniform vectors, no compute, no storage buffers, no geometry or tessellation.

| # | Blocker | Count | Severity | Status |
|---|---|---|---|---|
| 1 | Layered family: 25 textures in the worst forward program (ungated) | 136 materials, 4 use all three layers | hard | allow-listed; fix below |
| 2 | Sky and height-fog full-screen pass runs only on Vulkan | `IamFishHeightFogFeature.cs:126` | hard | allow-listed; fix below |
| 3 | C# compute use with no `supportsComputeShaders` check | 23 files | hard | allow-listed; fix below |
| 4 | Terrain/Lit forward pass: 18 certain (13 splat and control, 5 URP); audit upper bound 22 | 3 materials | hard | allow-listed; fix below |
| 5 | Vertex texture fetch (legal on 16 units, cost unmeasured) | 9 families | warning | measure on device |
| 6 | Float render targets (ARGBHalf) with no capability check | 5 files | warning | fix below |
| 7 | Synchronous GPU to CPU readback (`ReadPixels` in the sky) | 8 files | warning | fix below |
| 8 | Uniform vector upper bound above 224 (UrpLit, Layered, Terrain; Unity may pack scalars) | 3 families | warning | measure on device |
| 9 | `#pragma target 4.5` in UrpLit (compiles for GLES3 unless ES 3.1 features are used) | 790 materials | warning | check the compile report |
| 10 | Lightmap encoding left at default on Android (decodes HDR lightmaps about 2x too bright, assumed) | project setting | high | player-settings change below |
| 11 | Native `.texture2D` lightmaps in BC6H, BC7 and RGBA formats, which Android GPUs do not sample | 223 files | high | conversion plan below |

Items 1 to 4 block the Android target until a design is built. The allow-list is [`scripts/gles3_allowlist.json`](../../../scripts/gles3_allowlist.json), and the audit fails if an entry stops matching an issue.

## Layered

Four layers (`_lyr00` to `_lyr03`). Layer 0 samples BaseColour, TintMask, MGOE and NormalMap. Layers 1 to 3 sample the same four plus VBMM. The family also samples one global noise map. Together with the five URP inputs (`unity_SpecCube0`, `_MainLightShadowmapTexture`, `unity_Lightmap`, `unity_LightmapInd`, `unity_ShadowMask`, all used by this project), that is 25.

The shader gates each layer with a float, not a keyword. `IamFishLayered.shader` multiplies the layer's `lerp` weight by `(_ENABLELYR01 != 0)`, `(_ENABLLYR02 != 0)` or `(_ENABLELYR03 != 0)`. A weight of 0 returns the surface unchanged, so the output does not depend on the samples. The shader has no `#if` on these names, so its samples are unconditional.

Measured in the material files (136 materials, shader GUID match):

- 4 materials have all three layer floats set.
- 132 materials have none set. For these, only layer 0, the noise map and the URP inputs contribute: 4 + 1 + 5 = 10 textures, under 16.

Design (recommended):

1. Replace the three float gates with `shader_feature_local` keywords (`_LAYER01_ON` and so on) and wrap each layer's sampling in `#if`. A migration sets the keywords from the float values in each material. The output is the same, since a zero weight never changed it.
2. The 4 materials with all three layers stay at 25. Options: a Texture2DArray per channel (BaseColour 4, NormalMap 4, MGOE 4, TintMask 4, VBMM 3 = 5 array units; 5 + 1 noise + 5 URP = 11 of 16), or a two-layer variant (4 + 4 + 1 VBMM + 1 noise + 5 URP = 15 of 16). The array option keeps the look but needs the layers to share size and format.

The audit still reports 25 because it is ungated. Extending it to evaluate the keyword variants is not built yet.

## Terrain Lit

Certain textures in the forward pass: `_Control`, `_Splat0` to `_Splat3`, `_Normal0` to `_Normal3` and `_Mask0` to `_Mask3`, 13 in total, plus the 5 URP inputs, for 18 of 16. The audit's upper bound is 22. It also counts `_MainTex`, `_MetallicTex`, `_TerrainNormalmapTexture` and `_TerrainHolesTexture`, whose reachability is not confirmed.

Design (recommended): an Android terrain shader that keeps the splat albedo and normals in two Texture2DArrays, and replaces the per-layer mask maps with constants from the TerrainLayer smoothness and metallic values. That is 3 array and control units plus 5 URP inputs, 8 of 16.

Cheaper alternative: drop the four mask maps and keep the four splat and four normal textures. That is 9 plus 5, 14 of 16.

The package source is read-only for this work and must not be copied into the repository. The terrain variant has to be a project-owned shader written against the URP functions it uses.

## Sky and fog pass

Current GLES3 behaviour, from the source:

- `scripts/urp_fog/IamFishHeightFogFeature.cs:126` returns early unless the API is Vulkan (and for stereo). On GLES3 there is no sky and no height fog.
- `:264` creates the tone-curve lookup table as an ARGBHalf target of size `lutSize * lutSize` by `lutSize`. This is a LUT, not a scene copy, so it needs its own GLES3 path.
- `:317` creates a temporary target from the camera descriptor, not an explicit format. `:344` copies a texture, guarded at `:138` by `copyTextureSupport`.
- `scripts/urp_fog/IamFishSky.cs:120` creates an ARGBHalf target with no `SupportsRenderTextureFormat` check. Lines `:121` to `:125` read it back with `Texture2D.ReadPixels`, one face at a time (`FillFace`, line 99), and the sky is rebuilt over frames when the look changes.
- `scripts/urp_fog/IamFishHeightFog.shader` samples the scene depth, `_SkyCube`, `_SpaceCube` and `unity_SpecCube0`, runs 8 shadow steps in `SunInFog`, and has a tone-curve pass.

Proposed changes (described only; the coordinator owns these files):

1. Remove the Vulkan-only gate. Enable the pass when `SystemInfo.SupportsRenderTextureFormat(ARGBHalf)` is true. If it is false, use a fallback. ARGBHalf is not guaranteed on GLES3 without `EXT_color_buffer_float`. R11G11B10F is not a safe fallback for the same reason. RGB10A2 is color-renderable in ES 3.0 core and keeps an alpha channel. Its precision is unmeasured.
2. Blend the fog into the camera target in one pass with `Blend One SrcAlpha`, writing transmittance to alpha. This removes the temporary target at `:317` and the copy at `:344`. The tone-curve LUT at `:264` stays, with its own GLES3 format check.
3. Remove the synchronous readback from the sky. Either generate the cube on the CPU from the sky model in [ADR 0006](../../adr/0006-cpu-sky-and-ambient.md), or use `AsyncGPUReadback` if it is verified on the target. Keep `ReadPixels` for desktop only.
4. Reduce the shadow steps on GLES3, for example from 8 to 4 behind a keyword.
5. Keep the raw-depth background test for the reversed-Z case. Use the `lerp(UNITY_NEAR_CLIP_VALUE, 1, raw)` remap only when reconstructing position on GL, not for the background test.

Expected effect: one fewer render target and no scene copy. The tone-curve LUT and the sky readback still need their own GLES3 changes.

The ADR 0005 Particle System fallback is chosen at startup from compute capability. Whether the GLES3 path reaches it has not been checked in code.

## LensFlare

`scripts/urp_shaders/LensFlare.shader` samples `_CameraDepthTexture` 32 times per vertex. This is legal on 16 vertex units but risky on some drivers (audit warning, 5 materials). Proposed: one scene-depth sample at the flare centre in the fragment stage. The coordinator is working in `urp_shaders`, so this is not edited here.

## Compute use in C#

23 files reference `ComputeShader`, `ComputeBuffer` or `GraphicsBuffer` with no `supportsComputeShaders` check. Examples from the audit: `Scripts/Assembly-CSharp/ComputeShaderExtensions.cs`, `FloatBlur.cs`, `Liquid.cs`, `WaterMaps.cs`, `VehicularWater*.cs`, `TranslucentShadowManager.cs`, Vegetation Studio `CameraComputeBuffers.cs` and `VegetationSystemPro.cs`, `IAF/VoxelSystem` and `SDFr`.

Each call site needs a `SystemInfo.supportsComputeShaders` guard with a CPU fallback or the feature disabled. Unity compiles the code for Android regardless, so the failure happens at runtime.

## Lightmap encoding

`generated/unity_project/ProjectSettings/ProjectSettings.asset` has `m_BuildTargetGroupLightmapEncodingQuality: []` (line 282), so Android uses the default. The default is RGBM, which decodes HDR lightmaps about 2 times too bright (assumed, from the URP `Lighting.hlsl` path: `UNITY_LIGHTMAP_FULL_HDR` is not defined unless the encoding is full HDR). Set the Android entry to the full-HDR quality. The enum value could not be confirmed from the Editor files available locally, so confirm it in the Editor.

## Textures

Plan from `scripts/prepare_android_textures.py`, one entry per role. The formats are Unity `TextureFormat` values. Unity 2020.3 deprecates the `ASTC_RGB_NxN` and `ASTC_RGBA_NxN` names as aliases of `ASTC_NxN`, so alpha does not change the value. The number 50 for ASTC 6x6 is the value UnityPy and Unity 2019 use for `ASTC_RGB_6x6`; the number itself is not confirmed from the Editor's metadata, so a probe import must confirm it before `--apply`.

| Role | Format (Android) | Largest side | Bytes per texel |
|---|---|---|---|
| color | ASTC 6x6 (50) | 2048 | 0.444 |
| normal (importer `textureType` 1, or a normal slot) | ASTC 4x4 (48) | 2048 | 1.0 |
| data (mask, control, splat mask slots) | ASTC 6x6 (50) | 1024 | 0.444 |
| EXR cubemap | RGBA half (17), uncompressed | 8192 (no cap below face size) | 8.0 |

Counts (migrated project): 3,262 importer textures (2,150 color, 754 normal, 250 data, 108 EXR cubemaps). 2,401 of them are not referenced by any material slot. Their role comes from the importer type alone, so they default to color unless the importer marks a normal map. Their scene use is unknown: they are counted in memory only when a scene reaches them (325 are reached by no scene). All 3,262 `.meta` files need the Android block.

Native `.texture2D` files (no importer, 223), all under `Scenes/Game/Levels`:

- light (`_comp_light`, 109): 39 RGBAHalf and 70 BC6H. Planned as RGB9E5 (4 bytes per texel). RGB9E5 is sampleable and filterable in ES 3.0 core; this is not verified on the target.
- dir (`_comp_dir`, 109): 70 BC7 and 39 RGBA32. Planned as ASTC 4x4 (1 byte per texel), since directional data is sensitive to banding.
- shadowmask (`_comp_shadowmask`, 5, ARGB4444). Planned as ASTC 4x4.

Directional lightmaps are in use, so `unity_LightmapInd` stays in the URP input count. Shadowmasks are in use too, so `unity_ShadowMask` stays. No converter exists yet. `scripts/urp_bc6h.py` decodes BC6H and can be reused.

## Memory per scene class

Method. Bytes per texture are width times height times bytes per texel, times 4/3 when a mip chain exists. The baseline is what Android does with no override: ETC2 at 0.5 bytes per texel for colour, 1.0 with alpha, and RGBAHalf for EXR cubemaps. Planned uses the table above and the size caps. Importer textures are counted per scene from the serialized references (cached reachability). Native files are added to the scene whose folder holds them. Meshes, render targets, probes and runtime buffers are excluded.

| Scene class | Scenes | Textures (union) | Union, baseline | Union, planned | Largest scene, planned (importer only) |
|---|---|---|---|---|---|
| Levels | 15 | 2,794 | 5.28 GB | 3.32 GB | 1.59 GB (Aquarium_Master) |
| Cutscenes | 1 | 267 | 0.67 GB | 0.41 GB | 0.41 GB |
| Menus | 3 | 240 | 0.39 GB | 0.22 GB | 0.18 GB |
| Game root and loading | 2 | 16 | 0.02 GB | 0.01 GB | 0.01 GB |

Natives total 3.71 GB baseline and 1.55 GB planned. The largest level folders are Flying_3 (natives 1.28 GB baseline, 0.53 GB planned) and Piranha_3 (0.81 and 0.34).

Peak scene including its natives: Flying_3_Master at 1.85 GB planned and 3.24 GB baseline. Piranha_3_Master is close (1.84 and 3.09 GB).

Against the Switch budget of about 3.2 GB for the whole game: the baseline peak for one scene is the whole budget, so the plan is needed. The planned peak leaves about 1.35 GB for meshes, buffers and everything else on that scene. Scene totals are not summed across the game, because scenes stream; whole-game totals are not computed. Switch samples ASTC on Tegra X1, but its formats and budget are measured separately, so these numbers are an estimate for Android only.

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

- Player settings (build owner): Android lightmap encoding to full HDR in `ProjectSettings.asset`. Android graphics APIs to OpenGL ES 3 only, with Vulkan removed from the Android list (`m_BuildTargetGraphicsAPIs`, around line 272).
- Sky and fog (coordinator): `IamFishHeightFogFeature.cs` (Vulkan gate at 126, the LUT at 264, the temporary target at 317, the copy at 344), `IamFishSky.cs` (ARGBHalf at 120, readback at 121 to 125), `IamFishHeightFog.shader` (shadow steps and depth convention).
- LensFlare (`urp_shaders`): one depth sample in the fragment stage.
- Layered (project shader family): `shader_feature_local` gating on the three layer enables, a material migration to set the keywords, and the array or two-layer variant for the 4 full-set materials.
- Terrain (project shader): a Texture2DArray variant with constant masks.
- Compute C# (23 files): a `supportsComputeShaders` guard with a fallback.
- Textures: run `prepare_android_textures.py --apply` only after a probe import confirms the format numbers, and only in the build step.
