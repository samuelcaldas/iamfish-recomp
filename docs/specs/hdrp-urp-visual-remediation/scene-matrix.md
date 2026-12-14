# All-Scene HDRP-to-URP Visual Matrix

- **Updated:** 2026-12-13
- **Scope:** all 21 extracted Unity scenes, including menus and cutscenes.
- **Evidence:** user captures and the original Wine main-menu reference for `MainMenuEnvironment` and Pet Shop captures for `Puffer_1_Master` are linked from the [diagnosis spec](spec.md) and [visual evidence notes](visual-evidence.md).
- **Structural source:** `python3 scripts/audit_urp_migration.py --strict` → `generated/urp-audit-2026-12-13-default-environment-report.json`. Counts describe serialized scene data and do not establish visual acceptance.

## Current Gate Snapshot

- Scene coverage: **21/21** scenes found.
- Unique referenced profiles: **80**; unsupported HDRP environment overrides: **133**.
- HDRP camera data: the clean export contains **67** serialized camera components across **20/21** scenes. The converter's read-only check reports seven ambiguous duplicate camera identities; no camera component remains in the target scene scan.
- Main-camera Volume masks: **19/19** match the recorded baseline (`Bootstrap` and `MapScene`: `1`; `Piranha_3_Master`: `21`; other tagged main cameras: `17`). The refreshed audit reports zero mismatches.
- Exposure: **63** source HDRP exposure profiles are preserved for calibration and neutralized to URP `postExposure=0`; scene-level calibration remains open.
- Materials and shaders: **308** materials have unbound non-standard texture properties; **12** materials reference placeholder shaders among **225** placeholder shader assets. There are **115** additional unverified texture consumers. Core legacy material fields and TMP binding/atlas structural audits report zero issues.
- Renderer readiness: pipeline and renderer structure pass; one URP renderer feature is present. Nine game-side water/translucent candidates still lack complete activation, resource, order, and consumer evidence.
- The default-environment strict audit reports **588 blockers** = 133 unsupported Volume overrides + 308 unbound-texture materials + 12 placeholder-shader materials + 9 unverified custom-pass candidates + 115 additional unverified texture consumers + 11 baseline records without resolution evidence. It confirms no embedded HDRP package, no HDRP player assemblies, and an observed `UniversalRenderPipelineAsset`; the player/pipeline gate passes. The prior 590 count included the two now-resolved package/player dependency blockers. None of these structural counts is visual acceptance.
- Default-environment Linux build: **passed**, zero C# or BuildSummary errors. Vulkan smoke passed **21/21** scenes on AMD Radeon RX 570 (RADV POLARIS10), with zero exceptions, `NullReferenceException`, or `DllNotFoundException`; TMP-font and platform-shim checks passed. The menu remains blue-gray/washed out, and Puffer 1 remains pale with the menu UI overlay; see [visual evidence notes](visual-evidence.md).
- Static checks pass: `tools/check_all.py` runs 39 focused tests; the full suite runs 63 tests with one existing skip. The converter `--check` reports zero changed files and seven ambiguous camera identities. The licensed two-pass repeatability check after source-derived environment defaults reports zero differences across 46,884 project files.
- The keyboard UI flow now loads the existing save, reaches `MapScene` and `Gold_1_Master`, and ends the start cutscene through the selected Skip button. Unity-internal captures show Saves and the pause panel; the post-cutscene X11 frame shows the fish model as a pale close-up silhouette. This proves the UI path and scene transition, not visual acceptance.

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
| `Scenes/Game/Levels/Goldy_Journey/Gold_1_Master.unity` | 3 | 14 | 1 | 4 | 0 | Keyboard flow reaches the scene and skips `StartOfLevel`; post-cutscene capture shows a pale close-up fish silhouette. Runtime logs report `_disolveValue` missing on both fishfood-tub dissolve materials. Gameplay visual comparison pending; not approved. |
| `Scenes/Game/Levels/Goldy_Journey/Gold_2_Master.unity` | 2 | 17 | 0 | 2 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Goldy_Journey/Gold_3_Master.unity` | 4 | 13 | 1 | 4 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_1_Master.unity` | 2 | 14 | 1 | 5 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_2_Master.unity` | 2 | 98 | 1 | 7 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_3_Master.unity` | 1 | 217 | 1 | 12 | 1 | Visual baseline pending. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity` | 3 | 17 | 1 | 5 | 1 | Pet Shop diagnosis recorded; render comparison pending. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_2_Master.unity` | 2 | 1 | 1 | 4 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_3_Master.unity` | 1 | 336 | 1 | 3 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Special/Aquarium_Master.unity` | 1 | 389 | 1 | 17 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Special/GameIntro.unity` | 7 | 21 | 1 | 7 | 0 | Visual baseline pending. |
| `Scenes/Game/Levels/Special/SpaceShuttle_Master.unity` | 1 | 152 | 1 | 1 | 0 | Visual baseline pending. |
| `Scenes/Game/LoadingScreens/DefaultLoadingScreen.unity` | 1 | 0 | 1 | 0 | 0 | Visual baseline pending. |
| `Scenes/Game/Menus/MainMenuEnvironment.unity` | 1 | 1 | 1 | 1 | 0 | Default-environment runtime capture still shows a blue-gray/washed background and low-contrast fish. Menu TMP labels are readable and the runtime TMP-font check passes; map/gameplay fonts remain unverified. |
| `Scenes/Game/Menus/MapScene.unity` | 1 | 0 | 1 | 0 | 0 | Keyboard save flow loads the map and selects Level 1; runtime capture recorded. Visual comparison pending. |
| `Scenes/Game/Menus/UIPanels.unity` | 0 | 0 | 1 | 0 | 0 | Internal captures show Saves and the cutscene pause panel with `SKIP CUTSCENE` selected; development console is overlaid. Visual styling review pending. |

## Execution Status

- **Completed structurally:** all 21 scenes are inventoried; the source reference is sealed; camera masks match; manifest and URP renderer checks pass; texture and TMP structural checks run; the converter reports zero file changes in `--check` mode; and both test suites pass.
- **Pending runtime evidence:** smoke loads all 21 scenes under Vulkan. Captures are still missing for `Bootstrap`; the player flow now has Unity-internal Saves and cutscene-pause captures plus Map and `Gold_1_Master` frames. The Gold 1 frame is visually poor and has not been reviewed against the original. Visible artifacts remain in `MainMenuEnvironment`, `Puffer_1_Master`, and `Gold_1_Master`.
- **Pending across the scene matrix:** identify affected renderers and materials; prove or complete sky/fog, lighting, shadows, Volume, water, vegetation, VFX, and custom-pass behavior; capture/compare all 21 scenes against the original at 1280×720; and remediate the pale Gold 1 gameplay view.
- **Warnings to triage:** the successful Linux builds reported 3,181 warnings, including convex mesh / LOD instancing warnings and missing serialized scripts. Runtime logs specifically showed missing light scripts in `Flying_3_Master` and cutscene/camera/progression scripts in `GameIntro`; inspect their visual/gameplay impact.

- A profile count of zero means the serialized scene has no non-null `sharedProfile`/`m_Profile` reference recognized by this scan; it does not prove the scene has no runtime-created Volume.
