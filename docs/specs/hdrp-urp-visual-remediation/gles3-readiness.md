# GLES3 readiness for the Android build

Status: draft. Scope: OpenGL ES 3.0 limits for shaders, the sky and fog pass, texture formats and GPU memory. The Android build itself is not run here: this document is the evidence and the designs. Parent: [plan](plan.md). Related: [root causes](root-causes.md), [ADR 0006](../../adr/0006-cpu-sky-and-ambient.md).

## How the numbers were produced

| Question | Tool | Output |
|---|---|---|
| Texture units, vertex fetches, compute, API use per shader family | `scripts/audit_gles3.py --assets <Assets>` | `generated/gles3-audit.json` (exit 1 on an open hard issue) |
| Texture plan, format per role, memory per scene class | `scripts/prepare_android_textures.py --assets <Assets> --check` | `generated/android-texture-plan.json` (exit 2 while metas need the Android block) |
| Scene membership of each texture | `scripts/urp_reachability.py` through the plan script | `generated/android-texture-reachability.json` |

The plan script and the audit read the migrated project only. Neither writes to the project unless `--apply` is passed, which was not used.

## Ranked blockers

Limits are the OpenGL ES 3.0 minimums: 16 fragment texture units, 16 vertex texture units, 224 fragment uniform vectors, no compute, no storage buffers, no geometry or tessellation.

| # | Blocker | Count | Severity | Status |
|---|---|---|---|---|
| 1 | Layered family: 25 textures in one fragment program (20 layer and global, 5 URP inputs) | 136 materials | hard | allow-listed, design below |
| 2 | Sky and height-fog full-screen pass runs only on Vulkan | `IamFishHeightFogFeature.cs:126` | hard | allow-listed, design below |
| 3 | C# compute use with no `supportsComputeShaders` check | 23 files | hard | allow-listed, design below |
| 4 | Terrain/Lit forward pass: at least 18 textures (13 splat and control, 5 URP); audit upper bound 22 | 3 materials | hard | allow-listed, design below |
| 5 | Vertex texture fetch (legal on 16 units, cost unmeasured) | 9 families | warning | measure on device |
| 6 | Float render targets (ARGBHalf) with no capability check | 5 files | warning | design below |
| 7 | Synchronous GPU to CPU readback (sky `ReadPixels`) | 8 files | warning | design below |
| 8 | Uniform vector upper bound above 224 for UrpLit, Layered, Terrain (Unity may pack scalars) | 3 families | warning | measure on device |
| 9 | `#pragma target 4.5` in UrpLit (compiles for GLES3 unless ES 3.1 features are used) | 790 materials | warning | check compile report |
| 10 | Lightmap encoding left at default on Android (decodes HDR lightmaps about 2x too bright, assumed) | project setting | high | player-settings change, below |
| 11 | Native `.texture2D` textures in BC6H, BC7 and RGBA formats, which Android GPUs do not sample directly | 223 files | high | conversion design, below |

Items 1 to 4 block the Android target until a design is built. Items 5 to 9 are warnings with a stated next step. Item 10 is a project setting. Item 11 is a texture pipeline step.

Shader and C# findings come from `generated/gles3-audit.json`. The four hard items are listed in [`scripts/gles3_allowlist.json`](../../../scripts/gles3_allowlist.json), and the audit fails if an entry stops matching an issue.

## Layered

Four layers (`_lyr00` to `_lyr03`). Each layer samples BaseColour, TintMask, MGOE and NormalMap; layers 1 to 3 also sample VBMM. The shader adds one global noise map. In the forward pass the largest set is 20 user textures plus 5 URP inputs (`unity_SpecCube0`, `_MainLightShadowmapTexture`, `unity_Lightmap`, `unity_LightmapInd`, `unity_ShadowMask`), for 25 in total.

Keyword use (113 of 136 materials matched by shader GUID): `_ENABLELYR01_ON` 100, `_ENABLELYR03_ON` 80, `_ENABLLYR02_ON` 80. 70 materials enable all three layer keywords. Keyword variants therefore cut the count only for the other 43 materials, and the 70 still need 25 textures.

Design (recommended): Texture2DArray per channel.

- BaseColour (4 slices), NormalMap (4), MGOE (4), TintMask (4), VBMM (3): 5 array units. The global noise map is 1 unit.
- User units 6, plus 5 URP inputs, gives 11 of 16.
- Requirement: the layers in each array have the same size and format. This must be checked on the 136 materials before conversion.
- Texture2DArray is in OpenGL ES 3.0 core. The cost is an asset conversion and a rewrite of the Layered shader.

Interim (only if the conversion is late): drop VBMM on Android (22 textures). This is still over the limit, so it does not clear the blocker by itself.

Also measure whether `unity_ShadowMask` and `unity_LightmapInd` are reachable in this project. Dropping both leaves 3 URP inputs and 23 in total, which still exceeds the limit, so the array design is needed either way.

## Terrain Lit

Certain textures in the forward pass: `_Control`, `_Splat0` to `_Splat3`, `_Normal0` to `_Normal3`, `_Mask0` to `_Mask3` (13), plus the 5 URP inputs, for 18 of 16. The audit upper bound is 22; it also counts `_MainTex`, `_MetallicTex`, `_TerrainNormalmapTexture` and `_TerrainHolesTexture`, whose reachability is not yet confirmed.

Design (recommended): an Android terrain shader with splat albedo and normal in two Texture2DArrays, and per-layer mask maps replaced by constants taken from the TerrainLayer smoothness and metallic values. That is 3 array and control units plus 5 URP inputs, 9 of 16.

Cheaper alternative: drop the four mask maps and keep 4 splat and 4 normal textures. That is 9 user plus 5 URP, 14 of 16.

The package source is read-only for this work and must not be copied into the repository. The terrain variant has to be a project-owned shader written against the URP functions it uses.

## Sky and fog pass

Current GLES3 behaviour, from the source:

- `scripts/urp_fog/IamFishHeightFogFeature.cs:126` returns early unless the API is Vulkan (and also for stereo). On GLES3 there is no sky and no height fog.
- `:264` and `:317` create temporary ARGBHalf targets. `:344` copies a texture, guarded at `:138` by `copyTextureSupport`.
- `scripts/urp_fog/IamFishSky.cs:120` creates an ARGBHalf target with no `SupportsRenderTextureFormat` check. `:121` to `:125` read it back with `Texture2D.ReadPixels`, one face at a time (`FillFace`, line 99).
- `scripts/urp_fog/IamFishHeightFog.shader` samples the scene depth, `_SkyCube`, `_SpaceCube` and `unity_SpecCube0`, runs 8 shadow steps in `SunInFog`, and has a tone-curve pass. The audit counts 6 fragment textures.

Proposed changes (described only; the coordinator owns these files):

1. Remove the Vulkan-only gate. Enable the pass when `SystemInfo.SupportsRenderTextureFormat(ARGBHalf)` is true. If it is false, use a fallback format. Candidates to validate on device are R11G11B10F (color-renderable in ES 3.0 core, but no alpha) and RGBA8. The choice is unmeasured.
2. Remove the temporary copy of the scene. Blend the fog into the camera target in one pass with `Blend One SrcAlpha`, writing transmittance to alpha. This removes the copy at `:264`, the temporary target at `:317` and `CopyTexture` at `:344`.
3. Remove the synchronous readback from the sky. Either generate the cube on the CPU from the sky model in [ADR 0006](../../adr/0006-cpu-sky-and-ambient.md), or use `AsyncGPUReadback` if it is verified on the target. Keep `ReadPixels` for desktop only.
4. Reduce the shadow steps on GLES3, for example from 8 to 4 behind a keyword.
5. Use one depth convention. On OpenGL ES, reconstruct depth as `lerp(UNITY_NEAR_CLIP_VALUE, 1, raw)` when `UNITY_REVERSED_Z` is not defined, and use the same value for the background test.

Expected effect: one fewer render target, no scene copy, and no per-face stall.

## LensFlare

`scripts/urp_shaders/LensFlare.shader` samples `_CameraDepthTexture` 32 times per vertex. This is legal on 16 vertex units but risky on some drivers (audit warning, 5 materials). Proposed: one scene-depth sample at the flare centre in the fragment stage. The coordinator is working in `urp_shaders`, so this is not edited here.

## Compute use in C#

23 files reference `ComputeShader`, `ComputeBuffer` or `GraphicsBuffer` with no `supportsComputeShaders` check. Examples from the audit: `Scripts/Assembly-CSharp/ComputeShaderExtensions.cs`, `FloatBlur.cs`, `Liquid.cs`, `WaterMaps.cs`, `VehicularWater*.cs`, `TranslucentShadowManager.cs`, Vegetation Studio `CameraComputeBuffers.cs` and `VegetationSystemPro.cs`, `IAF/VoxelSystem`, and `SDFr`.

Each call site needs a guard on `SystemInfo.supportsComputeShaders`, with a CPU fallback or the feature disabled. Unity compiles the code for Android regardless, so the failure happens at runtime, not at build time.

## Lightmap encoding

`generated/unity_project/ProjectSettings/ProjectSettings.asset` has `m_BuildTargetGroupLightmapEncodingQuality: []` (line 282), so Android uses the default. The default is RGBM, which decodes HDR lightmaps about 2 times too bright (assumed from `Lighting.hlsl`: `UNITY_LIGHTMAP_FULL_HDR` is not defined unless the encoding is full HDR). Set the Android entry to the full-HDR quality. The enum value must be confirmed in the Editor.

## Textures

Plan from `scripts/prepare_android_textures.py`:

| Role | Format (Android) | Largest side | Bytes per texel |
|---|---|---|---|
| color | ASTC 6x6 (RGB 50, RGBA 56 when alpha) | 2048 | 0.444 |
| normal | ASTC 4x4 (RGB 48, RGBA 54 when alpha) | 2048 | 1.0 |
| data (masks, control, splat masks) | ASTC 6x6 | 1024 | 0.444 |
| EXR cubemap | undecided, baseline kept | 256 | 8.0 (RGBAHalf) |

Importer format values are Unity's `TextureFormat` numbers, assumed equal to UnityPy's enum. A probe import in the Editor must confirm them before `--apply`.

Counts (migrated project): 3,262 importer textures (2,635 color, 261 normal, 258 data, 108 EXR cubemaps). 2,407 of them are not referenced by any material slot. 3,154 `.meta` files need the Android block. Cubemaps are skipped until a probe confirms a format.

Native `.texture2D` files (no importer, 223): 109 lightmaps (39 RGBAHalf, 70 BC6H), 70 BC7, 39 RGBA32, 5 ARGB4444. Conversion design: lightmaps to RGB9E5 (4 bytes per texel; ASTC HDR is an option if the target samples it, which is not verified), other natives to ASTC 6x6 with an alpha variant where needed. No converter exists yet. `scripts/urp_bc6h.py` decodes BC6H and can be reused.

## Memory per scene class

Method. Bytes per texture are width times height times bytes per texel, times 4/3 when a mip chain exists. The baseline is what Android does with no override (ETC2 at 0.5 or 1.0 bytes per texel, EXR at RGBAHalf). The planned figure uses the table above and the size caps. Textures are counted per scene from the serialized references, using the cached reachability. Native files are grouped by their level folder. Meshes, render targets, probes and runtime buffers are excluded.

| Scene class | Scenes | Textures (union) | Union, baseline | Union, planned | Largest scene, planned |
|---|---|---|---|---|---|
| Levels | 15 | 2,794 | 5.28 GB | 2.71 GB | 1.26 GB (Aquarium) |
| Cutscenes | 1 | 267 | 0.67 GB | 0.36 GB | 0.36 GB |
| Menus | 3 | 240 | 0.39 GB | 0.21 GB | 0.18 GB |
| Game root and loading | 2 | 16 | 0.02 GB | 0.01 GB | 0.01 GB |

Native `.texture2D` files are all under `Scenes/Game/Levels`: baseline 3.71 GB, planned 1.37 GB in total. The largest level folders are Flying_3 (1.28 GB baseline, 0.47 GB planned), Piranha_3 (0.81 and 0.30) and Puffer_3 (0.50 and 0.19).

Peak scene including its natives: Flying_3_Master 1.49 GB planned and 3.24 GB baseline. Piranha_3_Master is close behind (1.48 and 3.09 GB).

Against the Switch budget of about 3.2 GB for the whole game: the baseline peak is the whole budget for one scene, so the plan is necessary. The planned peak leaves about 1.7 GB for meshes, buffers and everything else on one scene. Per-scene totals are not summed across scenes because scenes stream; whole-game totals are not computed. Switch uses different block formats, so these numbers do not transfer to Switch.

## Assumptions and what was verified

Verified:

- Audit texture counts come from parsing the shader sources, including the URP library source at the version in use (10.5.0).
- Texture dimensions come from the PNG headers and the EXR data windows.
- Scene membership comes from serialized GUID references.
- Layer keyword counts come from the material files.
- Mobile light limits and URP light and shadow texture semantics come from the package source.

Assumed, not verified:

- Importer `textureFormat` numbers match UnityPy's enum (ASTC 6x6 RGB 50, RGBA 56; ASTC 4x4 RGB 48, RGBA 54).
- Android GPUs do not sample BC formats, and RGB9E5 is sampleable on the target.
- Device limits are the ES 3.0 minimums. Tegra X1 and modern Android GPUs usually exceed them, but this has not been measured.
- The lightmap encoding default decodes about 2 times too bright.
- Vertex fetch cost and uniform packing are unmeasured.

Not run: Unity Editor, any player build, `check_urp_shaders.py`, `check_probe_import.py`.

## Changes wanted in files this work does not own

- Player settings (build owner): Android lightmap encoding to full HDR in `ProjectSettings.asset`, and Android graphics APIs to OpenGL ES 3 only, with Vulkan removed from the Android list (`m_BuildTargetGraphicsAPIs`, around line 272).
- Sky and fog (coordinator): `IamFishHeightFogFeature.cs` (Vulkan gate at 126, temporary targets at 264 and 317, copy at 344), `IamFishSky.cs` (ARGBHalf at 120, readback at 121 to 125), `IamFishHeightFog.shader` (shadow steps, depth convention).
- LensFlare (`urp_shaders`): one depth sample in the fragment stage.
- Layered and terrain shaders (project shader families): texture arrays as described above.
- Compute C# (23 files): `supportsComputeShaders` guard with a fallback.
- Textures: run `prepare_android_textures.py --apply` only after a probe import confirms the format numbers, and only in the build step.
