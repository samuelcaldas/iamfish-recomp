# Plan: HDRP-to-URP Visual Remediation Across All Scenes

- **Spec**: [HDRP-to-URP Visual Artifact Diagnosis & Remediation](spec.md) (`Status: in progress`)
- **Mapping**: [HDRP → URP Mapping & Porting Status](../../sot/hdrp-to-urp-mapping.md)
- **Blocker priorities**: [Execution order for the 588 current audit blockers](blocker-prioritization.md)
- **GLES3 readiness (Android)**: [Shader texture limits, sky and fog pass design, texture plan and memory per scene class](gles3-readiness.md)

## Amendment 2026-12-28: order by root cause (approved by the user on 2026-12-28)

Replaces the execution order below. Causes R1 to R11 are in [root causes](root-causes.md). Each phase starts with a failing test or gate, changes the versioned generators only, and ends with a capture of all 21 scenes.

| Phase | Work | Main files | Gate |
|---|---|---|---|
| **P0 Trustworthy build** | Publish one complete player and confirm the depth fix (R3) in the menu, Puffer 1 and Gold 1. | `scripts/build_unity_linux.py`, `scripts/urp_fog/IamFishHeightFogFeature.cs` | Smoke of 21 scenes; eye lenses hidden behind opaque geometry |
| **P1 Units** | Apply ADR 0004 to lights, probes, lightmaps, emission, scripts and clips; write `postExposure` per volume (R1, R2). Add GI to the sealed reference. | `scripts/urp_conversion.py`, `scripts/urp_lighting.json`, `scripts/migrate_hdrp_to_urp.py`, `scripts/prepare_unity_project.py`, new `scripts/urp_baked_lighting.py` | Census `off_target: 0`; new check of GI in the built player; second run changes nothing |
| **P2 Shared opaque shaders** | Common lighting include with lightmap, probe, shadow and depth support; port `pbr_standard`, layered, cutout, foliage and dissolve from the original programs (R4, R5). Diagnose terrain, Vegetation Studio and `Shader.Find` names. | `scripts/urp_shaders/` | `LIGHTMAP_ON` and required passes in each family; formula tests |
| **P3 Missing families** | Billboard light first (789 materials), then water, spray, droplets and particles (R6). | `scripts/urp_shaders/`, `scripts/urp_conversion.py` | Zero textured materials sampling nothing |
| **P4 Environment** | Reflection probes in HDR, sky ambient, fog color, authored tonemapping curve (R9, R10). | `scripts/urp_environment.py`, `scripts/urp_fog/` | No duplicate white probes; ambient present in the 8 scenes without GI |
| **P5 Scripts, water and effects** | Restore `CutsceneCameraFX`, `TranslucentShadowManager` and liquid passes; diagnose vehicle water and water maps; rebuild the 22 effects as VFX Graph plus Particle System fallback, by visual priority (R7, R8). | `scripts/prepare_unity_project.py`, new sources beside `urp_fog/` | Zero compiled-out scripts or placeholder shaders with consumers; captures in GPU mode and in forced fallback mode |
| **P6 Targets and review** | GLES3 paths, light and shadow limits, texture formats (R11); user review of each scene. | URP asset setup, `scripts/urp_fog/` | 21 of 21 scenes approved |

P1 comes before shaders because wrong units hide shader defects. P2 comes before P3 because the new families reuse its include. Within P5, order effects by how often the player sees them.

**Risks**: BC6H re-encoding quality and memory on Switch; each VFX effect is built twice; the project on the HDD makes each import slow, so batch asset changes per phase.

**Decided for P5**: VFX Graph on the GPU with a Particle System fallback for each of the 22 effects, fallback first. See [ADR 0005](../../adr/0005-gpu-effects-with-particle-fallback.md).

**Status, 2026-12-28**: P0 done. P1 converted and built; the check that reads GI back from the built player is still missing. P2 built with one shader error, since fixed. P3 built, but broken reflection probes covered its captures; fixed, and rebuilt together with P4. P4 sky, ambient, fog ([ADR 0006](../../adr/0006-cpu-sky-and-ambient.md)) and the original tone curve are written and compile as C#; shaders and player are not yet checked. Results: [root causes](root-causes.md#result-of-p1-in-a-real-build-2026-12-28).

Asset counts and closing conditions per class: [coverage table](root-causes.md#coverage-by-asset-class).

## 1. Work Plan

| Step | Work | Deliverable / exit condition |
|---|---|---|
| **M0: Linux build and URP import repair** | **Complete.** The default-environment player build passed with zero C# or BuildSummary errors. Vulkan smoke passed 21/21 scenes on the AMD Radeon RX 570; exception, TMP-font, and platform-shim checks passed. The player contains URP assemblies and no HDRP assemblies. The cached `Library` remains on NVMe and `Temp`/`Library` share the overlay filesystem. | Keep the package/player checks in the strict audit and Linux build gate. |
| **M1: Reproducible baseline** | **In progress.** The keyboard UI flow opens Saves, reaches `MapScene` and `Gold_1_Master`, and skips the start cutscene. The explicit camera-color copy repairs the Main Menu's blue-gray wash and restores visible fish color, but cyan foliage and overbright assets remain. Puffer 1 direct-load views keep the menu overlay; the pass-disabled diagnostic shows a textured fish without proving scene parity. Gold 1 remains nearly white after the cutscene, even with the environment pass disabled. | Keep Unity-rendered UI evidence; obtain controlled gameplay, menu, and Pet Shop views and compare them against references. |
| **M2: Scene and asset inventory** | **In progress.** All 21 scenes are inventoried structurally. The strict audit against the color-copy-fix player completed in 4m51s and reports 588 blockers: 133 unsupported Volume overrides, 129 unbound material textures, 109 additional unverified texture consumers, 12 materials using placeholder shaders, 9 unverified rendering-pass candidates, and 196 baseline items awaiting player evidence. It confirms no HDRP player assemblies and the active URP pipeline. The prior embedded HDRP and player-pipeline blockers are resolved. | Resolve or justify each remaining blocker with evidence. The structural audit does not establish visual acceptance. |
| **M3: Shared pipeline and environment repair** | **In progress.** The clean-export reference, mapped Volume defaults, renderer wiring, and 19/19 camera masks are in place. The fog feature now binds camera color explicitly, draws a full-screen triangle, and uses an exact-format copy for intermediate targets. A new Development Build confirms the Main Menu copy-only and normal frames retain fish color. Puffer 1 remains pale in normal direct-load smoke; its pass-disabled frame shows a textured fish but still has the menu overlay and uncontrolled camera. | Seven duplicate camera identities and 133 environment overrides remain open. Capture the intended Pet Shop view, verify Volume blending and sky/fog against a reference, then handle the remaining scene profiles. |
| **M4: Material and specialized shader repair** | **In progress.** Compatible material fields are converted, TMP SDF materials retain `_MainTex`, and dissolve, bowl-water, foliage, and particle-clip URP shaders are present. The Gold 1 `_disolveValue` warning is gone, and TMP-font checks pass. The [priority material map](priority-material-binding-map.csv) now covers all 58 P3.1 materials and all 165 P3.2 shared materials (223 unique files), with 1,817 non-null source texture slots and 1,896 migrated slots mapped to files. Graph sampling behavior and 24 indirect object usages remain open. Main Menu fish colors are visible; Gold 1 remains nearly white even with the environment pass disabled. | Verify unresolved texture semantics and scene/prefab consumers, especially the priority menu/Puffer materials, then validate them in controlled views. Complete Gold 1 dissolve behavior and restore remaining water/translucent passes. |
| **M5: Roll through all scenes** | **In progress.** The new Vulkan smoke loaded **21/21** scenes. The keyboard UI flow opens Saves, reaches `MapScene` and `Gold_1_Master`, and skips the cutscene with zero crash/NRE/DLL errors. These runs establish scene loading and the UI route, not visual acceptance. | Review controlled captures against original views and record visual pass/fail for every scene. |
| **M6: Regression gate** | **In progress.** Gate 0 passes 61 tests. The latest Development Build succeeded with zero C# and BuildSummary errors; targeted Vulkan diagnostics and the 21-scene smoke passed with zero runtime exceptions, NREs, or missing DLLs. Runtime smoke confirms all six supported graphics dropdowns navigate without index exceptions. The keyboard UI flow also completed. Migration `--check` reports zero changes and seven ambiguous camera identities. The optimized strict audit completes in 4m51s and reports 588 open blockers. | Keep the strict audit and visual checks in the gate; do not close records from scene loading alone. |

## Current execution — 2026-12-14

- A clean AssetRipper export is sealed in the ignored `generated/hdrp-reference-v2.json`; it contains 21 scenes, 2,996 materials, and 389 HDRP Volume component assets. `scripts/urp_reference.py` validates its checksum and selects v2 by default. The legacy source GUID mappings were corrected to match this export, with regression coverage.
- The latest migration check reports **0 changed files** and **7 pending ambiguous camera identities**. `python3 tools/check_all.py` passes **61 tests**; the latest Unity Development Build compiles with zero C# or BuildSummary errors.
- The strict audit against the color-copy-fix player completed in **4m51s** after the reachability traversal was changed to parse the reachable dependency graph once and propagate scene membership through it. It reports the same **588 open blockers**: 133 unsupported Volume overrides, 129 unbound-texture materials, 109 additional unverified texture consumers, 12 placeholder-shader materials, 9 unverified render-pass candidates, and 196 baseline records awaiting player evidence. The priority queue was refreshed from this report. See `generated/urp-audit-report-2026-12-14-color-copy-fix-current-player.json` and [blocker priorities](blocker-prioritization.md). HDRI cubemap GUIDs are rebound; the remaining environment records need semantic or visual proof.
- The latest December 14 Development Build succeeded with zero build errors. Its Vulkan smoke loaded **21/21** scenes on AMD Radeon RX 570, with TMP-font and all four shim checks passing and zero exceptions/NRE/DLL errors. Source-derived sky and height-fog defaults are present in the player. Main Menu fish color is restored, but cyan foliage/overbright assets remain; Puffer 1 and Gold 1 remain visually open. See [visual evidence](visual-evidence.md).
- A follow-up Development Build adds a throttled runtime Volume-stack trace. Its 3/3-scene Vulkan smoke confirms that Main Menu receives default Fog, Puffer 1 starts at meanFreePath 4 while the camera is above the Fog base, and direct Gold 1 smoke retains the Main Menu camera. The traced player builds with zero errors; attempts to open Saves from this X11 session did not switch Rewired to MouseKeyboard, so no controlled Gold 1 gameplay capture was produced. See the [runtime trace](evidence/runtime-volume-stack-trace-2026-12-14.log) and [visual evidence](visual-evidence.md).
- Same-player probes localized the Main Menu's original wash to the intermediate color-transfer path. The pass now binds the source explicitly, draws a full-screen triangle, and copies the same-format result back. On the new player, copy-only and normal Main Menu frames show fish colors; RGB MAE versus the pass-disabled frame is about 8.3/255 and 14.7/255 respectively. Puffer 1 remains pale in normal direct-load smoke, while pass-disabled shows a textured fish under persistent menu UI. The Gold 1 post-cutscene frame remains white with the environment pass disabled, so its camera/material/Volume diagnosis continues separately. See [environment inventory](environment-inventory.md) and [visual evidence](visual-evidence.md).
- The material inventory now covers the full P3.1 and P3.2 queue: 58 priority-scene materials and 165 shared materials. Across 1,817 source texture slots, ShaderLab labels identify 77 `_BaseMap` candidates, 96 `_BumpMap` candidates, ten HDRP mask-map candidates for `_MetallicGlossMap` plus `_OcclusionMap`, and eight TMP atlas bindings; 1,626 other slots need a family shader or remain unresolved. AssetRipper's exported shader bodies are placeholders, so property labels do not prove graph sampling, UV, blend, or channel behavior. All 223 findings remain open pending runtime verification; 24 materials still need indirect consumer tracing. See [priority material binding map](priority-material-binding-map.csv).
- Preparation deletes the unused embedded HDRP package and stale HDRP/HDRP Config lock entries. The licensed two-pass run after mapping `DefaultSettingsVolumeProfile` values found zero differences across 46,884 files in `Assets`, `Packages`, and `ProjectSettings`; see `generated/urp-full-repeat.json`.
- The verified keyboard run opens Saves, activates the existing slot without a mouse fallback, reaches the map, selects Level 1, and loads `Gold_1_Master`. `Escape` opens pause; `SKIP CUTSCENE` is selected and `Enter` ends the timeline. The latest report shows zero crash/NRE/DLL errors; the pass-disabled Gold 1 frame remains nearly white and is tracked as a separate visual blocker. See [UI evidence](visual-evidence.md).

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
- Use [managed Unity storage](../unity-build-storage/plan.md) for the Library and Temp overlay. Reuse the current player for diagnostic modes.
