# HDRP → URP De-Para Mapping & Guardrails

Exhaustive 1:1 mapping table used by `scripts/migrate_hdrp_to_urp.py` and enforced by `scripts/audit_urp_migration.py` (**Gate URP/EGL**).

## 1. Package & Pipeline Asset

| HDRP Source | URP Target | Enforcement |
|---|---|---|
| `com.unity.render-pipelines.high-definition` | `com.unity.render-pipelines.universal@10.5.0` | `Packages/manifest.json` |
| `HDRenderPipelineAsset` | `Assets/Settings/URP_PipelineAsset.asset` (`ForwardRendererData`) | `GraphicsSettings` & `QualitySettings` |

## 2. Shaders & Materials (`.mat`)

| HDRP Property / Shader | URP Target | Notes |
|---|---|---|
| Extracted `Assets/Shader/*.shader` (non-UI/TMP) | `Universal Render Pipeline/Lit` (`933532a4fcc9baf4fa0491de14d08ed7`) | Eliminates solid-white / uncompiled HDRP shaders |
| `- _BaseColorMap:` | `- _BaseMap:` | Albedo texture binding |
| `- _NormalMap:` | `- _BumpMap:` | Normal map binding |
| `- _SurfaceType:` | `- _Surface:` | `0` = Opaque, `1` = Transparent (glass/water) |
| `- _AlphaCutoffEnable:` | `- _AlphaClip:` | `0` = Off, `1` = Alpha-clipped foliage/algae |

## 3. Scene & Prefab Components (`.unity`, `.prefab`, `.asset`)

| HDRP Component / Setting | URP Target | Notes |
|---|---|---|
| `m_Intensity: > 10.0` (Lux) | Clamped `0.50`–`3.00` (`val / 10000.0`) | Prevents whiteout overexposure |
| `HDAdditionalCameraData`, `HDAdditionalLightData` | Stripped from YAML | URP auto-attaches `UniversalAdditional*` |
| `HDRISky`, `VisualEnvironment`, `HDShadowSettings` | Stripped from YAML | HDRP-only Volume overrides |

## 4. C# Scripts (`.cs`)

| HDRP Symbol | URP Target | Notes |
|---|---|---|
| `UnityEngine.Rendering.HighDefinition` | `#if UNITY_PIPELINE_HDRP` | Guarded in `GraphicsService`, `WaterMaps`, `WaterForcesService`, `VehicularWaterArbitrary`, `PCGraphicsSettings`, etc. |
| `HDAdditionalCameraData`, `WaterGlobals`, `TranslucentShadowManager`, `FrameSettings*`, `HDCamera`, `DensityVolume` | `Assets/Scripts/Assembly-CSharp/UrpHdrpCompatStubs.cs` (`#if !UNITY_PIPELINE_HDRP`) | Preserves signatures with `0` Roslyn errors |
