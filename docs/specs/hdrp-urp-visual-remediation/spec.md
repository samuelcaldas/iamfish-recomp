# Spec: HDRP-to-URP Visual Artifact Diagnosis & Remediation

- **Status**: `in progress`. The graphics-option null/empty-list failure is fixed: the current Development Build's smoke exercises all six supported dropdowns and reports `navigation=OK`, with no `IndexOutOfRangeException`. The build passed Unity's `BuildSummary` with zero errors, and Vulkan smoke loaded 21/21 scenes with zero exceptions, null references, or missing DLLs. The keyboard UI flow opens Saves, loads `MapScene` and `Gold_1_Master`, and skips the start cutscene. The camera-color transfer repair restores visible fish color in the Main Menu, though cyan foliage and overbright/white assets remain. Puffer 1 still lacks a controlled visual pass; Gold 1 remains nearly white even with the environment pass disabled. The optimized strict audit completed in 4m51s against the color-copy-fix player and reports 588 open records. Captures and hashes are in [visual evidence](visual-evidence.md). No visual record is considered fixed from compilation or scene loading alone; visual approval of all 21 scenes remains open.
- **Implementation Plan**: [Visual Remediation Plan](plan.md)
- **Blocker Priorities**: [Execution order for the 588 current audit blockers](blocker-prioritization.md)
- **Scene Matrix**: [All-scene structural inventory and visual status](scene-matrix.md)
- **Visual Evidence**: [Original-game reference and current comparison notes](visual-evidence.md)
- **Related Mapping**: [HDRP → URP Mapping & Porting Status](../../sot/hdrp-to-urp-mapping.md)
- **Related Strategy**: [ADR 0003: URP/EGL Migration](../../adr/0003-cross-platform-bridge-and-urp-egl-strategy.md)

## Amendment 2026-12-28 (approved by the user on 2026-12-28)

The unit of work becomes the root cause, not the audit ID. Evidence and reach: [root causes](root-causes.md). Exposure rule: [ADR 0004](../../adr/0004-reference-exposure.md). On conflict, this section replaces sections 3 to 6.

**Requirements**
1. Lights, baked GI, reflection probes, sky, fog and emission share the reference exposure of ADR 0004, including values written by scripts and animation clips.
2. Every material is assigned to a shader family with a known original program. No material falls back to URP/Lit without a recorded reason.
3. Every opaque or cutout family supports lightmaps, light probes, shadow casting and depth.
4. Transparents are tested against scene depth after every custom pass.
5. No visual game script is compiled out while a scene still uses it.
6. Each VFX Graph effect has a GPU version and a Particle System fallback, used wherever the GPU version is missing or cannot run ([spec](../effects-fallback/spec.md)).
7. Custom shaders and passes have a GLES3 path or a recorded fallback for Android and Switch.

**Acceptance**
- `census_conversion_loss.py` reports `off_target: 0` in every scene, and a new check does the same for script and clip values.
- A new check reads the built player and finds probes and lightmaps equal to the clean source times `E`, within the encoding error. No existing check covers this.
- Zero textured materials that sample nothing, zero placeholder shaders with consumers, zero compiled-out scripts with consumers, apart from a listed and justified exception.
- Paired captures of all 21 scenes from a completed build, at the same camera as the original for at least one view per scene, reviewed by the user.
- The 588 records are closed as a consequence and remain a secondary ledger.

**Edge cases**: volumes with compensation 0 (`Exposure_32`, `_58`) or not overridden (`_48`, `_49`); `Exposure_18`, which uses the physical camera; unlit materials, which HDRP does not expose; scenes without baked GI; assets shared by several scenes; repeated conversion must not scale twice.

**Out of scope**: `HumanPathGraph` errors, new art, and performance tuning beyond choosing formats that fit the targets.

**Replaced rules**: "exposure assets stay neutral" and "do not apply a global light-intensity multiplier".

## 2026-12-14 Repair Pass

- `GameSettingsOptions` now accepts null and empty option arrays, clamps the selected index, hides unsupported rows, and guards button and label references. Preparation repairs older already-marked generated files instead of skipping them. The runtime smoke checks all six supported dropdown lists and exercises null, empty, singleton, and multi-value navigation.
- Linux graphics settings now use a persisted URP-backed fallback; unsupported controls are not advertised. Runtime verification reports `GRAPHICS_OPTIONS supportedDropdowns=6 navigation=OK` and `FallbackGraphicsSettings=OK`.
- The custom shader set now includes source-property-aware dissolve, bowl-water, foliage, and particle-clip implementations. Both Gold 1 fish-food dissolve materials preserve their `_baseColour`, `_mgoeMap`, and `_normalMap` textures and expose `_disolveValue`; the tested player no longer logs the prior missing-property warning. This is not visual acceptance: the gameplay capture is still pale.
- The optimized strict audit against the current Development Build confirms URP and no HDRP assemblies, and reports 588 open records. It exits nonzero under `--strict` as expected while those findings remain. No ledger record is closed without source mapping and reviewable evidence. Main Menu, Puffer 1, and Gold 1 remain open for controlled visual comparison.

## 1. Goal

Document the observed visual damage after the HDRP-to-URP conversion and establish a repeatable remediation pass for every extracted scene. The intended pipeline is **URP (Universal Render Pipeline)**; “UDP” in the original request is treated as a typo.

The current evidence points to an incomplete conversion: HDRP settings and serialized components are removed or left without equivalents, while shader families, light units, sky/fog, and custom rendering passes still lack complete URP replacements. The migration now translates compatible material properties and common post-processing Volume overrides; scene-specific calibration and rendering comparisons remain necessary.

## 2. Visual Evidence

The screenshots are retained here as the before-state for the remediation work.

| Capture | Scene identification | Visible artifacts |
|---|---|---|
| [Main menu, 2026-12-10 18:00:43](evidence/main-menu-2026-12-10-18-00-43.png) | Main menu environment; likely `Assets/Scenes/Game/Menus/MainMenuEnvironment.unity` | Large white areas that erase the underwater background and foreground detail; vegetation is intensely cyan, jagged, and partly transparent; rocks and fish have inconsistent exposure and contrast. |
| [Pet Shop, 2026-12-10 18:47:30](evidence/pet-shop-2026-12-10-18-47-30.png) | `Assets/Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity`; the scene contains “Box Volume puffer level 1 cutscene petshop”. | Most of the world is white; props render as dark silhouettes or isolated fragments; foliage is cyan and appears cut out. |
| [Pet Shop, 2026-12-10 18:47:39](evidence/pet-shop-2026-12-10-18-47-39.png) | Same Puffer 1 Pet Shop environment from a second view. | White background and missing scene detail persist as the camera view changes; vegetation and props remain visibly broken. |
| [Linux runtime menu](evidence/runtime-linux-main-menu-2026-12-11.png) | Linux player, `MainMenuEnvironment`, Vulkan / AMD Radeon RX 570, 1280×720, 2026-12-11 | Menu text is readable. Foliage and surfaces still contain large white patches, with intensely cyan vegetation and white fish eyes. |
| [Original main-menu reference via Wine](evidence/reference-wine-main-menu-2026-12-12.png) | Original local game, isolated Wine profile, 1280×720, menu version v1.1.1 | Reference for the dark green underwater palette, detailed vegetation, shaded fish eyes, and readable menu. It is not a capture of the current URP build. |
| [Linux runtime save slots](evidence/runtime-linux-save-slots-2026-12-11.png) | Linux player, save-slot UI, same build and resolution | Save-slot text is readable. The test's timed captures did not record this later UI state or reach the map/gameplay screen. |

The images show the symptoms, not the originating object IDs. Scene and active Volume references have since been traced; the exact whiteout- and foliage-producing renderers, materials, and light/camera interactions still need a render comparison. The Wine reference and its comparison limits are documented in [visual evidence notes](visual-evidence.md).

## 3. Confirmed Conversion Gaps

The findings below come from the [`migrate_hdrp_to_urp.py`](../../../scripts/migrate_hdrp_to_urp.py) converter, the [`audit_urp_migration.py`](../../../scripts/audit_urp_migration.py) audit, and inspection of the generated Unity workspace on 2026-12-10 and 2026-12-11. The current all-scene counts are tracked in the [scene matrix](scene-matrix.md).

1. **The original migration pass left material properties untranslated.** The remediation now maps compatible serialized values for base color, normals, metallic/smoothness, emission, surface type, alpha clipping, and culling across the `.mat` files. The current scan covers 2,998 materials with no remaining listed legacy fields. The exact foliage texture property `Texture2D_8ED1370B` is copied to `_BaseMap` for URP/Lit; hundreds of uncertain VFX, refraction, blend-layer, and specialized textures remain reported for shader-family-specific replacement.
2. **Active scene Volumes reference HDRP profiles, while sky/fog are not ported.** `Puffer_1_Master.unity`'s global URP Volume uses `sharedProfile` GUID `933dfdd8173966a44b67ec4abd9e2fa8` (`Assets/MonoBehaviour/Sky and Fog Puffer 1.asset`). The source profile contains HDRP Visual Environment, Fog, Physically Based Sky, and Indirect Lighting Controller overrides. Tonemapping, Bloom, Lift Gamma Gain, Split Toning, and Shadows Midtones Highlights components have URP script replacements; custom tonemapping is approximated with URP ACES. In `MainMenuEnvironment.unity`, the active URP Volume's `sharedProfile` points to `Assets/MonoBehaviour/Sky and Fog Settings Profile_main_menu_ui.asset` (GUID `a2621879d12c47a429830ee3900b678a`). Its source profile had HDRP Visual Environment, exposure, tonemapping, and Lift Gamma Gain; Visual Environment remains unresolved. A separate HDRP Volume in that scene has `m_Profile: 0`, so it is not the active URP Volume. Both scenes serialize `RenderSettings.m_SkyboxMaterial: {fileID: 0}` and built-in `m_Fog: 0`; their active cameras use Skybox clear mode with black/transparent clear colors rather than a white solid-color clear. This rules out a serialized white camera background or built-in fog as the direct source of the white pixels; unresolved Volume sky/fog and rendered materials/effects remain candidates. The previous camera helper enabled post-processing on 19 main cameras; the current helper handles all 67 serialized camera components. The first post-processing runtime showed a near-black blue background and no visible menu world because the active exposure had been converted from HDRP `fixedExposure=12.43 EV100`, `compensation=1` to URP `postExposure=-11.43 EV`. URP 10.5 has no direct numeric equivalent for HDRP exposure, so the converter now sets migrated `postExposure` to neutral `0` and reports original values for scene-level calibration.
3. **The URP renderer does not reproduce all HDRP rendering features.** `IamFishUrpSetup` assigns package renderer resources and enables depth and opaque textures; one `IamFishHeightFogFeature` now reconstructs an approximate sky/height-fog path on perspective base cameras using Vulkan. It does not reproduce full HDRP volumetric lighting, transparent-object scattering, shadows, or non-Vulkan paths. Nine game-side water/translucent-rendering candidates still lack complete activation, resource, ordering, and consumer evidence. The serialized `TranslucentShadowRenderer` component resolves under URP, but its HDRP shadow manager/pass has no URP implementation.
4. **HDRP per-camera data had no URP replacement, and the first idempotence fix overwrote Volume masks.** A direct source scan found 67 `HDAdditionalCameraData` components across 20 scenes (the earlier 179 count was an overcount). Conversion keys by serialized GameObject file ID, enables post-processing, and removes the old components. The build helper initially read only the HDRP script GUID; on a later run the scenes already held `UniversalAdditionalCameraData`, so its lookup returned no mask and wrote the `Default` mask (`1`) to all 19 tagged main cameras. The previous Linux player's serialized scene data recovers the baseline: `Bootstrap` and `MapScene` use `1`, `Piranha_3_Master` uses `21`, and the other 16 tagged main cameras use `17`. The helper now reads both HDRP and URP camera components and preserves existing URP masks; preparation restores the recovered per-scene baseline, and the URP audit checks it. The package-clean Linux build and Vulkan smoke pass, although the captured menu remains visibly incorrect.
5. **Light units and HDRP exposure are not directly convertible.** The previous exposure formula converted the main-menu source values to `-11.43 EV`; the converter now leaves all 63 migrated exposure assets at neutral `postExposure=0` pending scene calibration. `SetLightIntensityDistance` was previously compiled out because it referenced `HDAdditionalLightData`; the preparation pass now keeps its MonoScript identity and applies the distance curve to URP `Light`. Numeric light intensity equivalence and scene-level calibration still need visual comparison.
6. **The audit is structural, not visual.** It searches for selected HDRP C# symbols, serialized script GUIDs, profile references, and material markers or shader GUIDs. It does not prove that a surviving shader is URP-compatible, that a Volume has working URP overrides, or that a scene renders correctly. A passing audit must not be treated as visual acceptance.
7. **The first headless import lacked URP material-upgrader state.** The Unity log showed `MaterialPostprocessor.OnPostprocessAllAssets` indexing its upgrader table with `URPProjectSettings.materialVersionForUpgrade == -1`. The Linux wrapper now seeds `ProjectSettings/URPProjectSettings.asset` to URP 10.5.0's material-upgrader version before Unity starts, and the generated Editor setup also initializes URP state. The subsequent Linux player build passed with zero C# errors.
8. **The first import also hit root-owned compiler cache outputs.** Unity could not atomically replace a `Library/ScriptAssemblies` file and raised a duplicate-key compilation exception. The build wrapper now removes only non-writable `.dll`/`.pdb` compiler outputs and changes a generated refresh comment in the Editor entrypoint when Unity's content-hash cache has left the build class unavailable. The later build passed, validating this recovery path.
9. **Generated URP renderer assets were also root-owned.** Unity could not replace `Assets/Settings/URP_PipelineAsset.asset` or `URP_ForwardRenderer.asset`. The wrapper now repairs ownership only for the generated `Assets/Settings` directory before launching Unity. The build persisted the renderer setup, and the current audit passes its pipeline/renderer resource checks.
10. **BuildReport diagnostics are distinct from Unity's final build result.** The 2026-12-14 Development Build reports `BuildSummary result=Succeeded`, `totalErrors=0`, and `totalWarnings=5051`; warnings include mesh/LOD and missing serialized scripts. Its three-scene Vulkan smoke passed on AMD Radeon RX 570 (RADV POLARIS10), but the captures still show visual defects.
11. **The Linux UI flow is now verified through gameplay entry.** The 2026-12-14 keyboard-only report has `save_panel_visible=true`, `map_loaded=true`, `gameplay_loaded=true`, and `gameplay_cutscene_skipped=true`, with zero crashes, `NullReferenceException`, or `DllNotFoundException`. The post-cutscene frame remains pale and does not pass visual review.
12. **The TMP smoke must handle dynamically populated fallback fonts.** Both LiberationSans primary assets reference a fallback; calling it unused was incorrect. TMP 3.0.6 `TMP_PreBuildProcessor` clears dynamic font atlases to 0×0 before a build, so a zero-sized texture alone does not prove failure. The smoke follows configured and active fonts and their fallback chains, checks the source font, and attempts to populate a supported character at runtime. The current default-environment build passes the TMP-font smoke on all traversed scenes. Menu text is readable; map/gameplay and fallback glyphs still need visual verification.
13. **The Aquarium smoke exception came from a null serialized spline, not the render pipeline.** `Aquarium_Master.unity` has `_autoSetTriggerPositions=1` while `_pipeSpline` is `{fileID: 0}`. `PipeCamFollowSpline.SetTriggerPositions()` dereferenced it during `Awake`; the preparation pass now checks the spline, endpoints, and trigger references and emits a warning instead of throwing. This guard does not restore the missing spline behavior.
14. **A repeated Linux build changed the 19 main-camera Volume masks.** The pre-fix helper searched only for serialized HDRP camera data. After the scenes had been migrated, the HDRP components were gone and the URP components already existed, but the helper did not consult them; it then replaced every main-camera mask with `1`. The previous player’s built scene files confirm the exact baseline for all 19 tagged main cameras. `scripts/urp_camera_masks.py` restores that baseline during preparation and provides the regression check used by `audit_urp_migration.py`. The 17 changed scene values are restored, the static audit confirms `19/19`, and the corrected Linux build and 21-scene Vulkan smoke now complete; visual acceptance remains pending.
15. **AssetRipper exported placeholder shader programs.** The current strict audit finds 225 placeholder shader assets and 12 directly referencing materials. The white surfaces in the user captures must still be mapped to their exact material and renderer; do not infer that every placeholder is used by the main menu or Pet Shop. Shader-family and scene-usage inventories are required for shared PBR, foliage, water, and VFX replacements.
16. **The all-scene Linux smoke exposed a teardown null reference in Puffer 1.** When the smoke test leaves `Puffer_1_Master`, `NigelController.OnDestroy()` asks `LevelService.CheckpointSystem` to remove an event handler before the Fish manager is registered. The null checkpoint system caused `NullReferenceException`. Preparation now guards manager availability and optional references before unsubscription; the corrected Vulkan smoke loaded 21/21 scenes with zero `NullReferenceException`, zero `DllNotFoundException`, and zero other exceptions.
17. **The HDD-backed cache and 3,600-second timeout delayed the rebuild.** The first run read the 15 GB `Library` cache from `/dev/sdb1`, reached 97% disk utilization, and timed out without a `BuildSummary`. The wrapper now uses a resumable per-project cache under XDG `~/.cache` and an NVMe project overlay. The full cache was copied to `/home/samuelcaldas/.cache/iamfish/unity/2020.3.9f1/cfa2132da120/Library`; the corrected Linux player build completed successfully.
18. **A nested NVMe mount for `Library` broke Unity's compiler assembly move.** Unity could not move an editor assembly from `Temp` into `Library` across mount devices (`EXDEV`). The overlay now keeps `Temp` and `Library` on the same filesystem and binds source project assets separately. This layout was used by the successful package-clean Linux build.

## 4. Symptom-to-Cause Assessment

| Symptom | Most likely conversion gap | Confidence and next check |
|---|---|---|
| White or empty sky/background; loss of underwater depth | Both scenes have no assigned skybox and retain HDRP sky/fog overrides without URP replacements. Their cameras clear to skybox, not to a white solid color; built-in scene fog is disabled. | **High that environment conversion is incomplete; unresolved exact source of the white pixels.** Trace rendered white materials/effects and compare after a URP sky/fog implementation. |
| White, dark, flat, or fragmented props | 203 AssetRipper-exported shader files are white dummy programs. For assets using those shader GUIDs, the fragment shader ignores all material textures and returns solid white. Materials that were reassigned to URP/Lit can also lose their custom packed maps and tint masks. | **Confirmed for materials using the stubs; exact pictured renderer mapping pending.** Audit scene material usage, then port the shared PBR and layered-blend shader families. |
| Cyan, jagged, or cut-out vegetation | The exported `Foliage_wind` shader is among the dummy programs; alpha, tint, wind, and vertex-color inputs are not evaluated. | **High for assets using this shader; exact screenshot material mapping pending.** Port foliage alpha and wind inputs, then inspect texture import settings and renderer assignments. |
| Excessive or insufficient brightness | The active menu profile contained HDRP `fixedExposure=12.43 EV100` and compensation `1`; the first conversion wrote URP `postExposure=-11.43 EV`. The camera then began applying this migrated Volume. | **Confirmed conversion defect in the first remediation pass.** The converter now resets all 63 migrated exposure overrides to neutral and records them for manual scene calibration. Rebuild and capture before accepting the fix. |
| Blank white UI text blocks | An older runtime capture showed blank blocks; current menu and save-slot captures render readable text. The smoke flags `LiberationSans SDF - Fallback`, which is referenced by the primary font; TMP clears dynamic atlases at build time and fallback glyph rendering needs a runtime check. | **Not reproduced in the current menu/save UI.** Validate map/gameplay text after repairing the UI flow; keep the active-font check separate from scene whiteouts. |
| Missing water, transparency, or screen-space effects | HDRP custom passes and shader features have no URP renderer-feature equivalent in the current renderer. | **High as a conversion gap; capture-specific impact to verify.** Inventory `Liquid`, `VehicleWaterSurface`, water depth/intersection, and translucent-shadow paths and their materials. |

The bright white pixels should not be attributed to a single light: missing HDRP sky/fog, exposure, and white dummy shaders can all affect the captures, and their contributions must be separated by renderer. The first post-processing activation showed that an approximate fixed-EV transfer can make the world nearly black; exposure now stays neutral until scene-by-scene calibration. Cyan foliage should not be “fixed” with a global color tint before its shader and alpha inputs are traced.

## 5. Scope

The remediation pass covers all 21 extracted scenes, including non-level scenes that contribute to the game flow:

- **Menus and flow**: `Bootstrap`, `MainMenuEnvironment`, `MapScene`, `UIPanels`, `DefaultLoadingScreen`.
- **Cutscenes**: `Cut_scene_reunion`, `GameIntro`.
- **Goldfish journey**: `Gold_1_Master`, `Gold_2_Master`, `Gold_3_Master`.
- **Flying fish journey**: `Flying_1_Master`, `Flying_2_Master`, `Flying_3_Master`.
- **Piranha journey**: `Piranha_1_Master`, `Piranha_2_Master`, `Piranha_3_Master`.
- **Pufferfish journey**: `Puffer_1_Master`, `Puffer_2_Master`, `Puffer_3_Master`.
- **Special levels**: `Aquarium_Master`, `SpaceShuttle_Master`.

Shared prefabs and materials must be corrected once at their source where possible, then checked in every scene that uses them. Scene-specific lighting, sky/fog, and Volume settings remain independently tunable.

## 6. Acceptance Criteria for the Correction Work

- A scene-by-scene baseline records the scene, camera, active render pipeline/renderer, camera Volume mask/post-processing state, sky and fog, Volume profile, lights, custom passes, and visible shader/material failures.
- All 21 scenes receive before/after captures from a reproducible build or Editor session.
- The Linux build completes with `BuildResult.Succeeded`, valid executable/data/`UnityPlayer.so` artifacts, zero C# errors, and no URP `MaterialPostprocessor` exception. Unity’s `CurvySpline` dependency diagnostics are investigated and reported distinctly from fatal build failures. The UI flow reaches the menu and gameplay scenes without a crash, `NullReferenceException`, or `DllNotFoundException`.
- The main menu and Pet Shop captures no longer show large unintended white regions, missing environment detail, cyan/cut-out foliage, or dark/fragmented props.
- Materials retain intended base color, normal, transparency, and alpha clipping under URP; custom vegetation, water, and other specialized shaders have explicit URP implementations or documented replacements.
- URP sky, fog, exposure, color grading, shadows, and camera behavior are configured and checked per scene; intensity values are calibrated from evidence instead of a blanket scale.
- Migrated HDRP exposure assets stay neutral until a scene-level comparison sets URP `postExposure`; the original HDRP values remain available as calibration input.
- A regression gate checks URP asset/renderer configuration, unresolved or unsupported shader/material references, legacy HDRP-only components/properties, and the scene coverage list. Runtime visual review remains part of acceptance.

## 7. Out of Scope for This Document

- Android and Nintendo Switch performance tuning is downstream of restoring and validating the URP appearance on the current Linux/Editor baseline.


## Repeatability and acceptance

The [approved remediation plan](idempotence.md) governs this pass. Use a separate clean export for source values. Preserve unrelated serialized properties and identities. Treat missing reference data, unsupported effects and unverified player behavior as open evidence. Require two consecutive runs with unchanged hashes and mtimes and paired 1280×720 visual evidence for each scene before sign-off.
