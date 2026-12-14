# Plan: HDRP-to-URP Visual Remediation Across All Scenes

- **Spec**: [HDRP-to-URP Visual Artifact Diagnosis & Remediation](spec.md) (`Status: in progress`)
- **Mapping**: [HDRP → URP Mapping & Porting Status](../../sot/hdrp-to-urp-mapping.md)
- **Blocker priorities**: [Execution order for the 588 current audit blockers](blocker-prioritization.md)

## 1. Work Plan

| Step | Work | Deliverable / exit condition |
|---|---|---|
| **M0: Linux build and URP import repair** | **Complete.** The default-environment player build passed with zero C# or BuildSummary errors. Vulkan smoke passed 21/21 scenes on the AMD Radeon RX 570; exception, TMP-font, and platform-shim checks passed. The player contains URP assemblies and no HDRP assemblies. The cached `Library` remains on NVMe and `Temp`/`Library` share the overlay filesystem. | Keep the package/player checks in the strict audit and Linux build gate. |
| **M1: Reproducible baseline** | **In progress.** The supplied Pet Shop captures map to `Puffer_1_Master.unity`; the menu capture maps to `MainMenuEnvironment.unity`. The keyboard UI flow now loads the existing slot, reaches `MapScene` and `Gold_1_Master`, and skips the start cutscene. Unity-internal captures prove Saves and the selected Skip button. The post-cutscene frame still shows a pale fish silhouette under the development console; gameplay visual quality is not approved. The menu remains blue-gray/washed out, and Puffer 1 smoke captures still have the menu overlay. | Keep Unity-rendered UI evidence; calibrate the gameplay, menu, and Pet Shop scenes against references. |
| **M2: Scene and asset inventory** | **In progress.** All 21 scenes are inventoried structurally. The default-environment strict audit reports 588 blockers: 133 unsupported Volume overrides, 308 unbound material textures, 12 materials using placeholder shaders, 9 unverified rendering-pass candidates, 115 additional unverified texture consumers, and 11 baseline items awaiting resolution evidence. The prior embedded HDRP and player-pipeline blockers are resolved. | Resolve or justify each remaining blocker with evidence. The structural audit does not establish visual acceptance. |
| **M3: Shared pipeline and environment repair** | **In progress.** The clean-export reference is now the converter default. Its HDRP Volume and material data are checksum-validated; environment, exposure, camera, and light fields are restored from that reference where mapped. Sky and height-fog runtime defaults now come from `DefaultSettingsVolumeProfile`. URP renderer wiring passes structural checks; camera masks audit 19/19 with zero mismatches. | Seven duplicate camera identities remain pending. The 133 HDRP environment overrides still block visual acceptance; calibration and complete sky/fog behavior remain open. |
| **M4: Material and specialized shader repair** | **In progress.** Compatible material fields are converted, TMP SDF materials retain `_MainTex`, and the audit detects referenced AssetRipper stubs. The TMP-font runtime check now passes on the default-environment player; menu text is readable. | Replace shader families (shared PBR, layered blend, foliage, water, VFX), map actual scene renderers to materials, and restore water/translucent passes. Map/gameplay text verification remains pending. |
| **M5: Roll through all scenes** | **In progress.** Vulkan smoke loads all 21 scenes. The keyboard UI run reaches `Gold_1_Master`; its post-cutscene screenshot is recorded but shows a pale fish silhouette and development-console overlay. The main menu and Puffer 1 also remain visually defective. | Obtain missing `Bootstrap` and `UIPanels` captures, controlled original views, and a pass/fail visual record for all scenes. |
| **M6: Regression gate** | **In progress.** Gate 0 passes 48 focused tests; Gate A compiled 18 assemblies with zero errors; licensed Gate B passed with zero C# errors. The development Linux build passed with zero C# or BuildSummary errors; Vulkan smoke passed 21/21 on AMD Radeon RX 570 with zero exceptions, DLL errors, or NREs. The keyboard UI flow now opens Saves, loads `MapScene` and `Gold_1_Master`, and skips `StartOfLevel`; its report records zero crashes/NRE/DLL errors. The strict audit remains at 588 open blockers; migration `--check` still has seven ambiguous camera identities. | Resolve or justify strict-audit blockers and visually review all 21 scenes at 1280×720. |

## Current execution — 2026-12-13

- A clean AssetRipper export is sealed in the ignored `generated/hdrp-reference-v2.json`; it contains 21 scenes, 2,996 materials, and 389 HDRP Volume component assets. `scripts/urp_reference.py` validates its checksum and selects v2 by default. The legacy source GUID mappings were corrected to match this export, with regression coverage.
- The latest migration check reports **0 changed files** and **7 pending ambiguous camera identities**. `python3 tools/check_all.py` passes 48 tests; Gate A compiles 18 assemblies with zero errors, and licensed Gate B passes with zero C# errors.
- The default-environment strict audit reports **588 blockers**: 133 unsupported Volume overrides, 308 unbound-texture materials, 12 placeholder-shader materials, 9 unverified render-pass candidates, 115 additional unverified texture consumers, and 11 baseline records without resolution evidence. The evidence-aware ledger now adds source identities, scene reachability, affected-scene lists, and fine-grained priority to every baseline row; see [blocker priorities](blocker-prioritization.md). HDRI cubemap GUIDs are rebound; the remaining environment records need semantic or visual proof.
- The default-environment Linux build succeeded with zero build errors, and Vulkan smoke loaded 21/21 scenes with no managed or native-library exceptions. TMP-font and platform-shim checks passed. Source-derived sky and height-fog defaults are present in the player. The menu and Puffer 1 captures remain visibly defective; see [visual evidence](visual-evidence.md).
- Preparation deletes the unused embedded HDRP package and stale HDRP/HDRP Config lock entries. The licensed two-pass run after mapping `DefaultSettingsVolumeProfile` values found zero differences across 46,884 files in `Assets`, `Packages`, and `ProjectSettings`; see `generated/urp-full-repeat.json`.
- The verified keyboard run opens Saves, activates the existing slot without a mouse fallback, reaches the map, selects Level 1, and loads `Gold_1_Master`. On the gameplay cutscene, `Escape` opens pause, the patch selects `SKIP CUTSCENE`, and `Enter` ends the timeline. The build and flow report show zero crash/NRE/DLL errors; post-cutscene rendering remains visibly defective and is tracked as scene-remediation work. See [UI evidence](visual-evidence.md).

## 2. Diagnosis Checklist Per Scene

For every scene, record:

1. Scene asset path and camera/viewpoint used for review.
2. URP pipeline asset, renderer data, post-processing data, renderer features, and camera additional data.
3. Camera clear mode/background, HDR setting, volume mask, and post-processing enablement.
4. Global and local Volume profiles: sky, fog, exposure, color adjustment, bloom, and any missing or unsupported overrides.
5. Light type, unit, intensity, color, shadows, and scene exposure relationship.
6. Materials on visibly affected renderers: shader, texture references, color, normal, surface mode, alpha clip, render queue, and shader errors.
7. Vegetation/terrain, transparent surfaces, water/custom passes, decals, and other renderer-specific features.
8. Before/after capture and whether the artifact is fixed, still present, or awaiting an asset/source match.

## 3. Execution Order

1. Start from the supplied menu and Pet Shop captures to pin down the broken scene objects and shared causes.
2. Fix shared rendering configuration and environment handling before per-level tuning; otherwise lighting or sky changes would be repeated inconsistently.
3. Fix shader/material families, then verify all scenes using each family, especially vegetation and water.
4. Review scenes in journey groups and special/menu scenes; save captures and status in the scene matrix as each group is completed.
5. Run the structural audit and runtime visual review after the complete pass.

## 4. Constraints and Risks

- Do not apply a global light-intensity multiplier without matching each scene’s authored units and appearance.
- Shader compatibility cannot be established by a valid GUID alone; a shader can exist and still depend on HDRP-only passes or properties.
- Correcting a shared material or renderer feature can change several levels at once, so its full scene usage must be checked.
- `Puffer_1_Master.unity` contains the specifically named “Box Volume puffer level 1 cutscene petshop” and is the scene associated with the Pet Shop captures.
- Linux build/import reproducibility is a prerequisite for automated captures; editor or build failures must be resolved or recorded before they can serve as visual regression evidence.
- The Unity `Library` cache is now on NVMe at `~/.cache/iamfish/unity/2020.3.9f1/cfa2132da120/Library`. Keep `Temp` and `Library` in the same NVMe overlay because Unity moves script assemblies between them; the successful build validates this layout. The wrapper resumes interrupted cache copies by checking file sizes and timestamps.
