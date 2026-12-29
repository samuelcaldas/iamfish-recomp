# HDRP → URP Mapping & Porting Status

This document describes automated conversion and remaining visual work; it is **not** evidence of visual completion. `scripts/migrate_hdrp_to_urp.py` converts compatible material fields and common post-processing Volume overrides from the checksum-validated clean reference, and removes selected HDRP component markers. `scripts/prepare_unity_project.py` keeps the project URP-only by removing the unreferenced embedded HDRP package and stale HDRP lock entries, then generates `IamFishUrpSetup` to initialize URP material-upgrade state and fill renderer resources during Editor builds. Scene-specific lights, sky/fog, cameras, custom passes, and specialized shader families still require separate porting and visual validation. The latest December 14 Development Build has zero build errors and Vulkan smoke covers 21/21 scenes; the optimized strict audit completed in 4m51s and reports 588 open records. An explicit camera-color copy repairs the Main Menu wash enough to restore visible fish colors, but cyan foliage and bright/white assets remain. Puffer 1 is still pale in normal direct-load capture, and Gold 1 remains nearly white after the cutscene even with the environment pass disabled. The keyboard UI flow opens Saves and reaches gameplay; graphics navigation completes without index exceptions. See the [visual artifact diagnosis and remediation spec](../specs/hdrp-urp-visual-remediation/spec.md) for current status and the [all-scene visual matrix](../specs/hdrp-urp-visual-remediation/scene-matrix.md).

## 1. Package & Pipeline Asset

| HDRP Source | URP Target | Current status |
|---|---|---|
| `com.unity.render-pipelines.high-definition` | `com.unity.render-pipelines.universal@10.5.0` | The manifest conversion removes HDRP. Preparation removes the stale embedded HDRP directory and unreferenced HDRP/HDRP Config lock entries; two licensed preparation/Editor passes found zero file differences across 46,884 project files. |
| `HDRenderPipelineAsset` | `Assets/Settings/URP_PipelineAsset.asset` + `URP_ForwardRenderer.asset` | The generated Editor helper assigns the pipeline to `GraphicsSettings` and every Quality level, reloads package renderer resources, enables depth/opaque textures and HDR, and persists URP's material-upgrade version. The default-environment player build had zero errors; Vulkan smoke loaded 21/21 scenes. The player audit confirms the active `UniversalRenderPipelineAsset` and no HDRP managed assemblies. |

## 2. Shaders & Materials (`.mat`)

| HDRP Property / Shader | URP Target | Current status |
|---|---|---|
| HDRP Lit-compatible materials | `Universal Render Pipeline/Lit` | Supported properties are now translated by `migrate_hdrp_to_urp.py`; shader families with custom graph properties remain unresolved and are listed in the migration report. |
| AssetRipper Shader Graph exports | URP ShaderLab implementations | The current audit finds 225 placeholder shader assets, with 12 materials directly referencing those shaders. URP implementations now include dissolve, bowl water, foliage, and particle clipping alongside existing shader families. Usage mapping and current-player visual comparisons remain pending. |
| `_BaseColorMap` | `_BaseMap` | Texture binding is translated; `Texture2D_8ED1370B` and clearly named base-colour aliases are copied to `_BaseMap`. Unknown VFX/refraction/blend fields are not guessed. |
| `_MainTex` on URP/Lit-compatible materials | `_BaseMap` | Generic materials retain the existing alias. TMP SDF materials are explicitly exempt because `TextMeshPro/Distance Field` samples `_MainTex`; the converter restores prior `_BaseMap` conversions. |
| TMP SDF atlas references | TMP material `_MainTex` + valid `TMP_FontAsset.m_AtlasTextures` | The white text blocks traced to `_MainTex` being renamed to `_BaseMap`; one fallback font also pointed to an empty 0×0 embedded texture. Both are repaired to the correct imported atlas, and the static TMP audit and current runtime TMP checks pass. The keyboard UI flow now visibly opens Saves and reaches Map/gameplay; visual text styling still needs review. |
| `_NormalMap`, `_normalMap`, `_Normal` | `_BumpMap` | Normal textures are mapped and `_NORMALMAP` is synchronized. |
| `_MaskMap` | `_MetallicGlossMap` | HDRP R metallic/A smoothness channels map to URP Lit's corresponding channels. |
| `_EmissiveColorMap`, `_EmissiveColor` | `_EmissionMap`, `_EmissionColor` | Compatible emission fields are translated; emission strength still needs visual calibration. |
| `_SurfaceType`, `_AlphaCutoffEnable`, `_AlphaCutoff`, `_CullMode`, `_DoubleSidedEnable` | `_Surface`, `_AlphaClip`, `_Cutoff`, `_Cull` | Surface, clipping threshold, and double-sided/culling fields are converted; alpha behavior still needs foliage validation. |
| Vertex-blend and multi-layer materials (136) | `IAmFish/Layered` | Ported from the original program: per-layer tint weights, second UV set for tint masks, height blend with contrast, feather and flood, grime noise. Awaiting visual review. |
| `pbr_standard`, `_opacity`, `_alpha`, `Disolve` (865) | `IAmFish/Standard`, `Cutout`, `Dissolve` | Ported from the original programs. The "auto offset" UV shift is per object position, not animated. Awaiting visual review. |
| `Foliage_wind` (2), `LitDiffuseTextureLerp` (25), `SSS_simple` (28) | `IAmFish/Foliage`, `TextureLerp`, `Skin` | Ported from the original programs, without screen-space subsurface diffusion, which URP lacks. Foliage keeps thin-object transmission. |
| `Instanced Indirect/Lit Translucent*` (24) | `IAmFish/Vegetation` | Ported with cutoff, LOD shrink pivots and transmission. The Vegetation Studio packages use `Instanced`, not `InstancedIndirect`. |
| `unlit-billboard` (789) | `IAmFish/Billboard` | Ported with depth, distance and scale fades. The four materials with noise use the plain falloff. |
| `Tree` (31) | `IAmFish/Tree` | Leaf cards are expanded towards the camera and moved by wind in the vertex stage, with cutout and transmission. |
| `pbr_standard_transparent`, masked translucent, conveyor, cushion, gradient, painted lerp and UV mask graphs | `IAmFish/Glass`, `MaskedTranslucent`, `Conveyor`, `Cushion`, `Gradient`, `Painted`, `UvMask` | Ported from the original programs on the shared opaque template. |
| `ParticleLit`, `ParticleLitSoft`, `ParticleLitTranslucent` | `IAmFish/ParticleSoft`, `ParticleFoam` | Vertex colour and soft fade against scene depth. Foam has no transmission. |
| `vfx_premultiplied_particle` (8), `vfx_premultiplied_bubble` (3) | `IAmFish/ParticleSpark`, `ParticleBubble` | Distortion, sparkle and age streams are ported. The bubble's cut at the water surface is not. |
| `vfx_water_droplet` (26), `vfx_simple_water_*` and the two deprecated wobble graphs (about 20) | `IAmFish/WaterDroplet`, `WaterOverflow`, `WaterWobble`, `WaterWobbleOld`, `WaterSpray`, `WaterWave`, `WaterSplash` | Built by [`scripts/urp_vfx_water.py`](../../scripts/urp_vfx_water.py) on one core with HDRP's plane, sphere and thin refraction over the opaque texture. Rough refraction is not blurred. The cut at the water surface is not ported. `WaterWobbleOld` reuses the newer graph's formulas. |
| `vfx_pressurised_spray` (5), `vfx_waterspray_particles` (3), `vfx_suction_shader` (2), `spider_webs` (1) | `IAmFish/JetSpray`, `Mist`, `Suction`, `Web` | Built by [`scripts/urp_props.py`](../../scripts/urp_props.py). Scrolling layers, soft depth fade, premultiplied specular |
| `stomach stencil` (4), `atlas` and `atlas_02` (4), `bar_bottles_WSP_dynamic_atlas_01` (2), `mat_fx_neon_flickering` (2), `foliage_hedge` (2), `fake_window_curtains`, `fake_window_blinds` | `IAmFish/Stomach`, `Atlas`, `Bottles`, `Neon`, `Hedge`, `Curtains`, `Blinds` | Same module. Atlas props pick a cell from their position; windows use parallax layers plus a cubemap. The damage layers of `atlas` are off in every material and are not ported |
| `trim_house_01`, `BreadCollectible` (1 each) | `IAmFish/Trim`, `Bread` | Same module. Trim reads its palette cell from the third UV set |
| Baked reflection probes (108) | `ReflectionProbe` in Custom mode with an HDR cubemap | [`scripts/urp_reflection_probes.py`](../../scripts/urp_reflection_probes.py) reads the half-float originals, multiplies by `E` and lets Unity filter for roughness. Small boxes get the higher importance. URP 10.5 has no box projection or probe blending |
| `HDRenderPipeline/LensFlare` (5) | `IAmFish/LensFlare` | [Handwritten port](../../scripts/urp_shaders/LensFlare.shader); 32 depth samples per vertex decide visibility. Needs the depth texture |
| `DjLaser` (2), `DjLaser_glare`, `vfx_ocean_sparkle`, `StinkLines`, `AtmosphereHDRP` (1 each) | `IAmFish/Laser`, `LaserGlow`, `Sparkle`, `Stink`, `Atmosphere` | Same module, on the unlit template |
| Transparent `HDRP/Lit`, `WaterDepthTestLit` and `ZeroGeeWater` | `IAmFish/ClearLit` | Reflections are added in full over the authored opacity. The cut at the level water surface is not ported. |
| Water inside vehicles (`Arbitrary Water Graph`) | `IAmFish/BowlWater` | Follows the simulated height, normals and tint. The simulation upload runs on the CPU ([`scripts/urp_vehicle_water.py`](../../scripts/urp_vehicle_water.py)), so no compute shader is needed. |
| `arbitrary_water_graph_unlit-stencilonly` | `IAmFish/StencilOnly` | Draws no color. Marks the stencil that cuts the water surface to the shape of the vehicle. |
| `Simple-Lit-TransparentFX` (8) | `IAmFish/Plastic` | Specular is kept at full strength over the authored opacity. |
| `ParticleUnlitSoft` (9), `HDRP/Unlit` (5), `fx_twinkle_lights` (4) | `IAmFish/ParticleUnlit`, `Unlit`, `Twinkle` | Built from `Unlit.shader.in`. Colour cancels the camera's post exposure; emission follows it by its exposure weight. |
| `HDRP/TerrainLit` (3 materials, 19 terrains) | `Universal Render Pipeline/Terrain/Lit` | Rebound. They had been given plain `URP/Lit`, which ignores terrain layers. |

## 3. Scene & Prefab Components (`.unity`, `.prefab`, `.asset`)

| HDRP Component / Setting | URP Target | Current status |
|---|---|---|
| `HDAdditionalCameraData` | `UniversalAdditionalCameraData` on cameras | The clean source contains 67 camera components across 20 scenes. Conversion keys by serialized GameObject file ID and enables post-processing. Camera masks audit 19/19 with zero mismatches. Seven duplicate source camera identities remain pending. The default-environment player build and runtime scene smoke pass, but mask equivalence alone does not establish visual equivalence. |
| `HDAdditionalLightData` used by `SetLightIntensityDistance` | URP `Light` | The serialized MonoScript now resolves in URP and applies the authored distance curve through `Light.intensity`. Numeric HDRP/URP equivalence and scene brightness still need calibration. |
| HDRP Bloom, LiftGammaGain, SplitToning, ShadowsMidtonesHighlights | URP post-processing Volume overrides | Script GUIDs from the clean export are converted in profile assets; Rendered profile calibration remains pending. |
| HDRP Exposure | URP `ColorAdjustments.postExposure` | `postExposure = 11 - (fixedExposure - compensation)` for mode `Fixed`. `Exposure_18` (physical camera) stays neutral and is listed for review. HDRP fields are kept for provenance. |
| HDRP `Tonemapping` (custom curve) | `IamFishTone` and a pass over URP's grading table | URP has no custom curve. Its own tonemapping stays off and color grading runs in high range |
| `HDRISky`, `VisualEnvironment`, HDRP Fog, Physically Based Sky, indirect lighting, shadow settings, SSR/refraction | Custom `IamFish` Volume components plus URP renderer feature | Component GUIDs and mapped parameter values are restored from the clean reference; HDRI texture references are rebound. The switched-on values of the clean-export `DefaultSettingsVolumeProfile` become the class defaults; its bloom and vignette come from a global volume of lowest priority. Sky, ambient and fog: [ADR 0006](../adr/0006-cpu-sky-and-ambient.md). The audit retains 133 blockers because semantic coverage and scene visuals are not yet proven. |
| HDRP light intensity | URP light intensity | `value * E / pi` from the sealed clean reference, without clamping. `urp_lighting.json` keeps the expected light count and review state per scene. |
| HDRP `CustomPass` effects (water, translucent shadows, etc.) | URP renderer features or compatible shader replacements | The serialized `TranslucentShadowRenderer` class now resolves with its original MonoScript GUID, avoiding missing-script components. Its HDRP shadow manager/pass, water depth/intersection, and remaining custom features are still unported. |

## 4. C# Scripts (`.cs`)

| HDRP Symbol | URP Target | Notes |
|---|---|---|
| `UnityEngine.Rendering.HighDefinition` | `#if UNITY_PIPELINE_HDRP` | Guarded in `GraphicsService`, `WaterMaps`, `WaterForcesService`, `VehicularWaterArbitrary`, `PCGraphicsSettings`, etc. |
| `HDAdditionalCameraData`, `WaterGlobals`, `TranslucentShadowManager`, `FrameSettings*`, `HDCamera`, `DensityVolume` | `Assets/Scripts/Assembly-CSharp/UrpHdrpCompatStubs.cs` (`#if !UNITY_PIPELINE_HDRP`) | Preserves required signatures with zero Roslyn errors; the stub manager does not implement translucent shadows. `TranslucentShadowRenderer` is separately retained as a no-op URP component until its renderer feature is ported. |

## Approved unit conversion

[ADR 0004](../adr/0004-reference-exposure.md) replaces the provisional light mapping and neutral exposure above. `scripts/urp_exposure.py` implements it for lights, exposure volumes and the three light scripts. `scripts/urp_baked_lighting.py` converts light probes and lightmaps, keeping BC6H lightmaps in BC6H (Android needs another format, still to be chosen). Emission is converted in the materials and in the standard and layered shaders. The four light animation clips are rebound from the removed HDRP component to `Light`. Reflection probes and sky are not converted yet.

## Shared opaque template

[`scripts/urp_opaque.py`](../../scripts/urp_opaque.py) expands [`Opaque.shader.in`](../../scripts/urp_shaders/Opaque.shader.in) for every opaque family above. The template owns lightmap, probe, shadow-mask and additional-light code, plus the forward, shadow, depth and depth-normal passes. A family only supplies its surface, clip and vertex code, so clipping and wind match in all passes.

`python3 scripts/check_urp_shaders.py` compiles every shader for Vulkan and GLES3 in a scratch project (about one minute) and writes `generated/shader-compile-report.json`.
