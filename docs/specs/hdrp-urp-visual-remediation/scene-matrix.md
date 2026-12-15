# All-Scene HDRP-to-URP Visual Matrix

- **Updated:** 2026-12-14
- **Scope:** all 21 extracted Unity scenes, including menus and cutscenes.
- **Evidence:** user captures and the original Wine main-menu reference for `MainMenuEnvironment` and Pet Shop captures for `Puffer_1_Master` are linked from the [diagnosis spec](spec.md) and [visual evidence notes](visual-evidence.md).
- **Structural source:** optimized strict scan `generated/urp-audit-report-2026-12-14-color-copy-fix-current-player.json`, run against `generated/unity_project` and the December 14 color-copy-fix Development Build in 4m51s. Counts describe serialized scene data and do not establish visual acceptance.

## Current Gate Snapshot

- Scene coverage: **21/21** scenes found.
- Unique referenced profiles: **80**; unsupported HDRP environment overrides: **133**.
- HDRP camera data: the clean export contains **67** serialized camera components across **20/21** scenes. The converter's read-only check reports seven ambiguous duplicate camera identities; no camera component remains in the target scene scan.
- Main-camera Volume masks: **19/19** match the recorded baseline (`Bootstrap` and `MapScene`: `1`; `Piranha_3_Master`: `21`; other tagged main cameras: `17`). The refreshed audit reports zero mismatches.
- Exposure: **63** source HDRP exposure profiles are preserved for calibration and neutralized to URP `postExposure=0`; scene-level calibration remains open.
- Materials and shaders: **129** materials have unbound non-standard texture properties; **12** materials reference placeholder shaders among **225** placeholder shader assets. There are **109** additional unverified texture consumers. Another **196** baseline material/shader records need player evidence because their structural findings disappeared. Core legacy material fields and TMP binding/atlas structural audits report zero issues.
- Renderer readiness: pipeline and renderer structure pass; one URP renderer feature is present. Nine game-side water/translucent candidates still lack complete activation, resource, order, and consumer evidence.
- The current strict audit reports **588 blockers** = 133 unsupported Volume overrides + 129 unbound-texture materials + 109 additional unverified texture consumers + 12 placeholder-shader materials + 9 unverified custom-pass candidates + 196 baseline records awaiting player evidence. It confirms no embedded HDRP package or player assemblies and an observed `UniversalRenderPipelineAsset`; the player/pipeline checks pass. The prior 590 count included the two now-resolved package/player dependency blockers. The optimized scene graph traversal completed this current-player scan in 4m51s. None of these structural counts is visual acceptance.
- Color-copy-fix Development Build: **passed**, zero C# or BuildSummary errors. The Main Menu normal and copy-only frames now retain colored fish; cyan foliage, overbright areas, a development console, and white foreground assets remain. Puffer 1 normal direct-load smoke is still pale; the pass-disabled frame reveals a textured puffer but keeps menu UI and uncontrolled framing. See [visual evidence notes](visual-evidence.md).
- Static checks: `tools/check_all.py` passes **61 tests**. The converter `--check` reports zero changed files and seven ambiguous camera identities. The licensed two-pass repeatability check after source-derived environment defaults reports zero differences across 46,884 project files; it predates this repair pass.
- The latest keyboard UI flow opens Saves, loads the existing save through `MapScene` into `Gold_1_Master`, and ends the start cutscene through the selected Skip button. It records zero crash/NRE/DLL errors. A pass-disabled Gold 1 capture stays nearly white, so scene transition and menu restoration do not prove Gold 1 visual acceptance.
- The latest Development Build smoke-loaded all **21/21** scenes under Vulkan and passed graphics-option navigation, TMP-font, and shim checks with zero exceptions. Its smoke frames are load evidence, not controlled visual passes. The current strict audit remains at 588 open records; see its report and [dated captures](visual-evidence.md).

Unresolved HDRP profile override types currently reported:

`HDRP Fog` (42), `VisualEnvironment` (31), `HDShadowSettings` (21), `IndirectLightingController` (19), `PhysicallyBasedSky` (13), `HDRP Screen Space Refraction` (3), `HDRP Screen Space Reflection` (2), `HDRI Sky` (1), `Gradient Sky` (1)

## Scene Inventory and Status

| Scene asset | Cameras | Lights | URP Volume components | `sharedProfile` refs | `m_Profile` refs | Visual status |
|---|---:|---:|---:|---:|---:|---|
| `Scenes/Game/Bootstrap.unity` | 1 | 1 | 1 | 0 | 0 | Visual baseline pending. |
| `Scenes/Game/Cutscenes/Cut_scene_reunion.unity` | 11 | 7 | 1 | 14 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Flying_Journey/Flying_1_Master.unity` | 3 | 13 | 1 | 12 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Flying_Journey/Flying_2_Master.unity` | 1 | 92 | 1 | 9 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Flying_Journey/Flying_3_Master.unity` | 1 | 152 | 1 | 7 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Goldy_Journey/Gold_1_Master.unity` | 3 | 14 | 1 | 4 | 0 | Keyboard flow reaches the scene and skips `StartOfLevel`; the post-cutscene image remains nearly white with a close camera view even when the environment pass is disabled. `_disolveValue` exists and its previous warning is absent, but gameplay material/camera comparison remains pending; not approved. |
| `Scenes/Game/Levels/Goldy_Journey/Gold_2_Master.unity` | 2 | 17 | 0 | 2 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Goldy_Journey/Gold_3_Master.unity` | 4 | 13 | 1 | 4 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_1_Master.unity` | 2 | 14 | 1 | 5 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_2_Master.unity` | 2 | 98 | 1 | 7 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_3_Master.unity` | 1 | 217 | 1 | 12 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity` | 3 | 17 | 1 | 5 | 1 | Pet Shop diagnosis recorded. Global and local HDRP fog profiles use `meanFreePath` 4 and 10 respectively. Normal direct-load frame remains pale; disabling the environment pass reveals a textured puffer, but persistent menu UI and uncontrolled framing prevent visual acceptance. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_2_Master.unity` | 2 | 1 | 1 | 4 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_3_Master.unity` | 1 | 336 | 1 | 3 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Special/Aquarium_Master.unity` | 1 | 389 | 1 | 17 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Special/GameIntro.unity` | 7 | 21 | 1 | 7 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Special/SpaceShuttle_Master.unity` | 1 | 152 | 1 | 1 | 0 | Visual baseline pending. |
| `Scenes/Game/LoadingScreens/DefaultLoadingScreen.unity` | 1 | 0 | 1 | 0 | 0 | Visual baseline pending. |
| `Scenes/Game/Menus/MainMenuEnvironment.unity` | 1 | 1 | 1 | 1 | 0 | New normal and copy-only captures show colored fish after the camera-color transfer fix. Cyan foliage, bright/white foreground assets, and development console remain; full visual acceptance is pending. Menu TMP labels are readable and the runtime TMP-font check passes; map/gameplay fonts remain unverified. |
| `Scenes/Game/Menus/MapScene.unity` | 1 | 0 | 1 | 0 | 0 | Keyboard save flow loads the map and selects Level 1; runtime capture recorded. Visual comparison pending. |
| `Scenes/Game/Menus/UIPanels.unity` | 0 | 0 | 1 | 0 | 0 | Internal captures show Saves and the cutscene pause panel with `SKIP CUTSCENE` selected; development console is overlaid. Visual styling review pending. |

## Execution Status

- **Completed structurally:** all 21 scenes are inventoried; the source reference is sealed; camera masks match; manifest and URP renderer checks pass; texture and TMP structural checks run; the converter reports zero file changes in `--check` mode; and Gate 0 passes 61 tests.
- **Pending runtime evidence:** the latest all-scene smoke passes 21/21 but only checks scene loading and contains no controlled visual set for every scene. Saves and cutscene-pause captures are Unity-rendered; Main Menu now has normal/copy-only frames. Puffer 1 still has a menu overlay in direct-load frames, and Gold 1 remains nearly white after cutscene skip even with the environment pass disabled. All three priority scene visual reviews remain open.
- **Pending across the scene matrix:** the binding map covers all 223 P3.1/P3.2 materials, but 129 material files still have unbound target texture properties, 109 additional consumer files remain unverified, and 24 mapped materials still need indirect prefab/object tracing. Prove or complete sky/fog, lighting, shadows, Volume, water, vegetation, VFX, and custom-pass behavior; capture/compare all 21 scenes against the original at 1280×720; and remediate the pale Gold 1 gameplay view.
- **Warnings to triage:** the December 14 Development Build reported 5,051 Unity warnings. The earlier builds reported missing serialized scripts, convex mesh, and LOD instancing warnings; inspect their visual/gameplay impact separately from this repair's zero runtime exceptions.

- A profile count of zero means the serialized scene has no non-null `sharedProfile`/`m_Profile` reference recognized by this scan; it does not prove the scene has no runtime-created Volume.
