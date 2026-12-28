# All-Scene HDRP-to-URP Visual Matrix

- **Updated:** 2026-12-28
- **Scope:** all 21 extracted Unity scenes, including menus and cutscenes.
- **Evidence:** user captures and the original Wine main-menu reference for `MainMenuEnvironment` and Pet Shop captures for `Puffer_1_Master` are linked from the [diagnosis spec](spec.md) and [visual evidence notes](visual-evidence.md).
- **Structural source:** strict scan `generated/urp-audit-report-fix-urp-588-bubble-2026-12-16.json`, run against `generated/unity_project` and the December 16 Development Build. Its expected strict exit is 1 while open baseline records remain. Counts describe serialized scene data and do not establish visual acceptance.

## Current Gate Snapshot

- Scene coverage: **21/21** serialized scenes found. The December 16 targeted Vulkan smoke loaded **2/2** requested priority scenes; the keyboard flow separately loaded Main Menu, MapScene, and Gold 1.
- Unique referenced profiles: **80**; unsupported HDRP environment overrides: **133**.
- HDRP camera data: the clean export contains **67** serialized camera components across **20/21** scenes. The converter's read-only check still reports seven ambiguous duplicate camera identities. Main-camera Volume masks remain **19/19** with zero mismatches.
- Exposure: **63** source HDRP exposure profiles are preserved for calibration and neutralized to URP `postExposure=0`; scene-level calibration remains open.
- The sealed baseline and exported priority queue each contain **588** unique open IDs: 133 Volume, 429 material, 17 shader, and 9 pass records. The December 16 audit reports 111 unbound texture materials, 50 additional unverified texture consumers, five current placeholder-shader material references, and nine unverified pass candidates. Three bubble materials no longer appear in the texture scan, but all three baseline IDs remain open as `requires player evidence`. `baseline_resolution_issues=[]`; no resolution was added from an unapproved capture.
- URP player and renderer checks pass: no HDRP assemblies, `UniversalRenderPipelineAsset` observed, 21/21 scene inventory, one renderer feature. The strict audit exits 1 because the 588 baseline records remain open.
- The licensed two-pass repeatability run passed Gates A/B twice and found zero differences across **46,900** files in `Assets`, `Packages`, and `ProjectSettings`; report: `generated/urp-full-repeat.json`. Converter `--check` reports zero changes and seven pending camera identities.
- The December 16 Development Build at `/mnt/svn/svn/iamfish_builds/fix-urp-588-2026-12-16-bubbles` passed with zero C# and BuildSummary errors. Targeted Vulkan smoke passed Main Menu and Puffer 1 (2/2) on AMD Radeon RX 570; zero exceptions, NREs, or missing DLLs. The Main Menu remains cyan/washed, and direct-load Puffer 1 remains almost entirely white. See [dated visual evidence](visual-evidence.md).
- The keyboard UI flow completed end to end: Saves showed the existing slot, MapScene loaded, Level 1 was selected, and the Skip action reached Gold 1 gameplay without mouse fallback. The save and pause panels have Unity-internal captures. The Gold 1 gameplay frame remains nearly white and has development-console warnings; visual approval is pending.

Unresolved HDRP profile override types currently reported:

`HDRP Fog` (42), `VisualEnvironment` (31), `HDShadowSettings` (21), `IndirectLightingController` (19), `PhysicallyBasedSky` (13), `HDRP Screen Space Refraction` (3), `HDRP Screen Space Reflection` (2), `HDRI Sky` (1), `Gradient Sky` (1)

## Scene Inventory and Status

| Scene asset | Cameras | Lights | URP Volume components | `sharedProfile` refs | `m_Profile` refs | Visual status |
|---|---:|---:|---:|---:|---:|---|
| `Scenes/Game/Bootstrap.unity` | 1 | 1 | 1 | 0 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Cutscenes/Cut_scene_reunion.unity` | 11 | 7 | 1 | 14 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Flying_Journey/Flying_1_Master.unity` | 3 | 13 | 1 | 12 | 1 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Flying_Journey/Flying_2_Master.unity` | 1 | 92 | 1 | 9 | 1 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Flying_Journey/Flying_3_Master.unity` | 1 | 152 | 1 | 7 | 1 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Goldy_Journey/Gold_1_Master.unity` | 3 | 14 | 1 | 4 | 0 | December 16 keyboard flow reached Gold 1 after the cutscene Skip action. The gameplay frame is still nearly white and the Development Console shows high-level-reference warnings. Not approved. |
| `Scenes/Game/Levels/Goldy_Journey/Gold_2_Master.unity` | 2 | 17 | 0 | 2 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Goldy_Journey/Gold_3_Master.unity` | 4 | 13 | 1 | 4 | 1 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_1_Master.unity` | 2 | 14 | 1 | 5 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_2_Master.unity` | 2 | 98 | 1 | 7 | 1 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Piranha_Journey/Piranha_3_Master.unity` | 1 | 217 | 1 | 12 | 1 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_1_Master.unity` | 3 | 17 | 1 | 5 | 1 | December 16 direct-load smoke records the scene's `Main Camera`, mask 17, active Puffer 1 global profile, and no menu overlay. The frame is almost entirely white; the actual Pet Shop camera route remains uncontrolled. Not approved. |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_2_Master.unity` | 2 | 1 | 1 | 4 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Puffer_Journey/Puffer_3_Master.unity` | 1 | 336 | 1 | 3 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Special/Aquarium_Master.unity` | 1 | 389 | 1 | 17 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Special/GameIntro.unity` | 7 | 21 | 1 | 7 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Levels/Special/SpaceShuttle_Master.unity` | 1 | 152 | 1 | 1 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/LoadingScreens/DefaultLoadingScreen.unity` | 1 | 0 | 1 | 0 | 0 | Not approved; see [causes per scene](#causes-per-scene-2026-12-28). |
| `Scenes/Game/Menus/MainMenuEnvironment.unity` | 1 | 1 | 1 | 1 | 0 | New normal and copy-only captures show colored fish after the camera-color transfer fix. Cyan foliage, bright/white foreground assets, and development console remain; full visual acceptance is pending. Menu TMP labels are readable and the runtime TMP-font check passes; map/gameplay fonts remain unverified. |
| `Scenes/Game/Menus/MapScene.unity` | 1 | 0 | 1 | 0 | 0 | Keyboard save flow loads the map and selects Level 1; runtime capture recorded. Visual comparison pending. |
| `Scenes/Game/Menus/UIPanels.unity` | 0 | 0 | 1 | 0 | 0 | Internal captures show Saves and the cutscene pause panel with `SKIP CUTSCENE` selected; development console is overlaid. Visual styling review pending. |

## Execution Status

- **Completed structurally:** all 21 scenes are inventoried; the source reference is sealed; camera masks match; manifest and URP renderer checks pass; texture and TMP structural checks run; the converter reports zero file changes in `--check` mode; Gate 0 passes 97 checks; and licensed two-pass repeatability reports zero differences across 46,900 project files.
- **Pending runtime evidence:** the December 16 keyboard flow now verifies the Save → Map → Gold 1 → Skip path. Its gameplay screenshot remains nearly white; the Puffer direct-load screenshot is nearly white; the menu retains cyan vegetation and bright foreground regions. These frames are diagnostic and not visually approved.
- **Pending across the scene matrix:** the 588-ID queue remains open (133 Volume, 429 material, 17 shader, 9 pass records); 111 current unbound texture materials, 50 additional unverified texture consumers, five current placeholder-shader material references, and nine pass candidates still need evidence. Seven duplicate camera identities remain ambiguous. Prove sky/fog, lighting, shadows, Volume, water, vegetation, VFX, custom-pass behavior, and material semantics; compare all 21 scenes against controlled source captures at 1280×720.
- **Warnings to triage:** the December 15 Development Build still shows the missing-SDF Development Console message in the menu and repeated high-level-reference position warnings in Gold 1. These captures have zero exceptions/NRE/DLL failures but remain visually unapproved.

- A profile count of zero means the serialized scene has no non-null `sharedProfile`/`m_Profile` reference recognized by this scan; it does not prove the scene has no runtime-created Volume.

## Causes per scene, 2026-12-28

Cause numbers and experiment limits: [root causes](root-causes.md). "Off target" counts lights more than 1% away from the ADR 0004 value. None of these results is a visual approval.

| Scene | Lightmaps | Probes | Lights off target | Cutscene camera effects lost | Exposure experiment |
|---|---:|---:|---:|---|---|
| `Bootstrap` | 0 | 0 | 1 of 1 | no | Not captured |
| `Cut_scene_reunion` | 0 | 0 | 7 of 7 | yes | Clearly better |
| `Flying_1_Master` | 2 | 38 | 13 of 13 | yes | Darker, not conclusive |
| `Flying_2_Master` | 3 | 1326 | 92 of 92 | no | Practically unchanged |
| `Flying_3_Master` | 19 | 5478 | 152 of 152 | no | Darker, not conclusive |
| `Gold_1_Master` | 3 | 180 | 14 of 14 | yes | Clearly better |
| `Gold_2_Master` | 3 | 82 | 17 of 17 | no | Partly better, exterior still white |
| `Gold_3_Master` | 0 | 0 | 13 of 13 | yes | Practically unchanged |
| `Piranha_1_Master` | 0 | 0 | 14 of 14 | yes | Practically unchanged |
| `Piranha_2_Master` | 19 | 529 | 97 of 97 | no | Darker, not conclusive |
| `Piranha_3_Master` | 12 | 2560 | 217 of 217 | no | Darker, not conclusive |
| `Puffer_1_Master` | 4 | 313 | 17 of 17 | yes | Clearly better |
| `Puffer_2_Master` | 0 | 0 | 1 of 1 | no | Practically unchanged |
| `Puffer_3_Master` | 30 | 1832 | 336 of 336 | no | Darker, not conclusive |
| `Aquarium_Master` | 13 | 2320 | 389 of 389 | no | Clearly better |
| `GameIntro` | 3 | 180 | 21 of 21 | yes | Clearly better |
| `SpaceShuttle_Master` | 1 | 282 | 152 of 152 | no | Clearly better |
| `DefaultLoadingScreen` | 0 | 0 | 0 of 0 | no | Captured, not reviewed |
| `MainMenuEnvironment` | 3 | 180 | 1 of 1 | no | Clearly better |
| `MapScene` | 0 | 0 | 0 of 0 | no | Captured, not reviewed |
| `UIPanels` | 0 | 0 | 0 of 0 | no | Captured, not reviewed |
