# Visual Evidence and Comparison Status

## Original-game reference

![Original I Am Fish main menu at 1280×720](evidence/reference-wine-main-menu-2026-12-12.png)

- Source: local original game executable launched through Wine with an isolated profile.
- Capture: 2026-12-12, 1280×720; title screen displays v1.1.1.
- SHA-256: `410e6d17ed278f9bbd9a3c210ba68777f0b4eef97b5f24f23e6955f26cc1189c`.
- This image is a visual reference for the original menu scene. It is not proof of URP output.

The reference shows a dark green underwater background, detailed plants, shaded fish with visible eyes, and readable menu text.

## 2026-12-14 graphics and visual repair run

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-graphics-repair-2026-12-14-runtime-check`. Unity's `BuildSummary` reports `Succeeded`, zero build/C# errors, and 5,051 warnings. The Development Build log is `generated/logs/unity_linux_build.log`. Its targeted Vulkan smoke passed **3/3** scenes on AMD Radeon RX 570 (RADV POLARIS10), with `GRAPHICS_OPTIONS supportedDropdowns=6 navigation=OK`, `FallbackGraphicsSettings=OK`, TMP fonts passing, and zero exceptions, `NullReferenceException`, or `DllNotFoundException`. Smoke report: `generated/linux-build-report.json` (`SMOKE_PASSED`; build stage was run separately).

The keyboard UI flow also passed: Saves is visibly open, `MapScene` and `Gold_1_Master` load, and the start cutscene is skipped with the selected button. The report is `generated/linux-ui-flow-repair-2026-12-14.json`; log: `generated/logs/linux_ui_flow_repair_2026-12-14.log`. It records zero crashes, `NullReferenceException`, and `DllNotFoundException`. The graphics-options log has no `IndexOutOfRangeException`. The former `_disolveValue` warning is absent, but that alone does not prove the dissolve appearance is correct.

The optimized strict scan against the color-copy-fix player completed in **4m51s** and wrote `generated/urp-audit-report-2026-12-14-color-copy-fix-current-player.json`. It confirms URP with no HDRP assemblies and reports 588 open records (133 Volume components, 129 unbound-material findings, 109 additional texture consumers, 12 placeholder-material references, 9 custom-pass candidates, and 196 records awaiting player evidence). `--strict` exited 1 because those records remain open. The audit now parses the reachable serialized dependency graph once and propagates scene membership across it. The 588 stable IDs and all scene-reachability fields match the preceding prioritized report; the reviewable queue was regenerated from the current report.

The all-scene repair smoke subsequently passed **21/21** scenes on the AMD Radeon RX 570 (RADV POLARIS10), with TMP fonts and all four shims passing, zero exceptions/NRE/DLL errors, and process exit 0. Report: `generated/linux-smoke-repair-2026-12-14-all-scenes.json`; player log: `generated/logs/linux_player_smoke.log`; runner log: `generated/logs/linux_smoke_runner.log`. The smoke report contains two frames, not a reviewed visual set for each scene. The derived prioritized report was used to regenerate the final impact-ranked queue.

### Development Build with runtime Volume trace — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-fog-stack-trace-2026-12-14`. Build report `generated/linux-build-fog-stack-trace-2026-12-14.json` records `BuildSummary: Succeeded`, 0 C# errors, and 0 build errors (782.47 seconds). The targeted Vulkan smoke passed **3/3** scenes (Main Menu, Puffer 1, Gold 1) on AMD Radeon RX 570, with zero exceptions/NRE/DLL errors. Report: `generated/linux-smoke-fog-stack-trace-2026-12-14.json`; player log: `generated/logs/linux_player_smoke.log`; selected runtime stack traces: [runtime-volume-stack-trace-2026-12-14.log](evidence/runtime-volume-stack-trace-2026-12-14.log).

The Main Menu sample has default Fog active even though the scene profile does not contain a Fog component. Puffer 1 logs its authored global Fog with mean free path 4 at camera position `(7.8, 70.1, -20.5)`; the camera is well above the Fog base, so mean free path alone is not evidence for the pale image. The direct Gold 1 smoke sample uses the persistent Main Menu camera position and keeps menu UI onscreen. It does not establish gameplay appearance. The captures remain pending visual review and are not promoted to the evidence table below because they repeat the same uncontrolled framing.

The keyboard-only and automatic X11 UI-flow attempts on this traced build did not open Saves; Rewired never switched to `MouseKeyboard`. No controlled Gold 1 gameplay capture was produced by this build. The previous successful UI-flow screenshots remain historical evidence for the earlier player, while this traced build's gameplay camera and Volume transition still require a reproducible route.

### Controlled Main Menu environment-pass comparison — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-fog-pass-probe-2026-12-14`. Development Build `BuildSummary` succeeded with 0 C# errors and 0 build errors in 1,417.82 seconds; 5,051 Unity warnings remain. Both 1280×720 Vulkan smoke runs loaded `MainMenuEnvironment` and passed on AMD Radeon RX 570 (RADV POLARIS10), with TMP and platform-shim checks passing and zero exceptions, NREs or missing DLLs. The machine-readable report is `generated/linux-fog-pass-probe-2026-12-14.json`; player logs are `generated/logs/linux-player-pass-on-fog-pass-probe-2026-12-14.log` and `generated/logs/linux-player-pass-off-fog-pass-probe-2026-12-14.log`.

The paired frames use the same player, camera, Volume stack, lighting and UI. The second run adds `-iamfish-disable-environment-pass`, which skips the custom sky/height-fog pass while leaving the lighting pass active.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Environment pass active](evidence/runtime-linux-main-menu-pass-on-fog-probe-2026-12-14.png) | The Main Menu camera is covered by a nearly uniform blue-gray wash; scene geometry and fish bodies are barely visible. Not approved. | `e148470600053928adc41bacf3f642a725fb65de5c68b49f71c36446ac225f05` |
| [Environment pass disabled for diagnosis](evidence/runtime-linux-main-menu-pass-off-fog-probe-2026-12-14.png) | Scene geometry, floor and colored fish bodies are visible again. Foliage remains cyan and the palette is overbright; this diagnostic frame is not approved. | `470c1e35e386be450d574b0412638fef6cebeb83b1d5bb3f35f4bc07c24d858e` |

This comparison isolates `IamFishHeightFogFeature`'s sky/height-fog pass as the direct cause of the blue-gray wash. The pass-off image also does not meet the original-game reference. The next comparison disables only analytical height fog to distinguish fog opacity from sky/depth handling.

Player fingerprints: `Assembly-CSharp.dll` SHA-256 `310b97e4d2f6a1df3c9bb2b5b6aa3375e9febd0a6beeaf70964cfdd5a150de83`; `globalgamemanagers` SHA-256 `ec7f35e0e9360b19f604c1606752942ce4142d1cbfe32d33bce423f1f85deb6c`.

### Height-fog-only comparison — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-heightfog-only-probe-2026-12-14`. The Development Build succeeded with zero C# and BuildSummary errors in 887.35 seconds. The Main Menu Vulkan smoke passed on AMD Radeon RX 570 with all platform shims and TMP checks passing and zero exceptions, NREs, or missing DLLs. Report: `generated/linux-heightfog-only-probe-2026-12-14.json`; build report: `generated/linux-build-heightfog-only-probe-2026-12-14.json`; log: `generated/logs/linux-player-height-fog-off-fog-pass-probe-2026-12-14.log`.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Sky pass active, analytical height fog disabled](evidence/runtime-linux-main-menu-sky-pass-height-fog-off-2026-12-14.png) | The image remains almost the same blue-gray wash as with fog enabled. Runtime trace confirms `fogEnabled=False`; analytical fog opacity is therefore not the direct cause. Not approved. | `92ba0d3fed51d80c76670ea50ea6b7c4d3498e65fc1439b259928502f8326b11` |

Next, visualize sampled device depth and the current background mask in Development Builds. This will determine whether the sky replacement is classifying geometry as background or sampling depth with incorrect screen coordinates before any scene values are changed.

### Depth and background classification probe — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-depth-debug-probe-2026-12-14`. The Development Build succeeded with zero C# and BuildSummary errors in 923.52 seconds. Three 1280×720 Vulkan runs of `MainMenuEnvironment` passed on AMD Radeon RX 570 (RADV POLARIS10); all platform-shim and TMP checks passed, with zero exceptions, NREs, and missing DLLs. Machine-readable results: `generated/linux-environment-depth-debug-probe-2026-12-14.json`; build report: `generated/linux-build-depth-debug-probe-2026-12-14.json`. Per-run logs are in `generated/logs/linux-player-environment-depth-debug-{depth,background,normal}-2026-12-14.log`.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Sampled device depth](evidence/runtime-linux-main-menu-depth-debug-2026-12-14.png) | Grayscale values vary with visible scene content, so the depth input is not blank. The background/geometry polarity still needs an unprocessed comparison. | `e68907944296f710bb2556d5bd55272471bfb2032810ad95b319c81639154151` |
| [Current background mask](evidence/runtime-linux-main-menu-background-mask-debug-2026-12-14.png) | The rendered scene remains dark across nearly the whole view; only later UI elements are bright. Since scene post-processing runs after this diagnostic output, the image does not prove the mask values. Not approved. | `3c8c76238e43e5e0b9e579e24f86ef3d9fb4a6ba439ab57107c09dce4a7f000d` |
| [Normal pass with URP normalized screen UV](evidence/runtime-linux-main-menu-uv-normalized-2026-12-14.png) | Scene structure is visible, but the sky/fog pass still washes out the menu. Not approved. | `ef65a8c8a57cceae5cadbe739f71a4f7c9a86c0f319a1ce649da2fa595ff82a0` |

The implementation now uses URP's `GetNormalizedScreenSpaceUV` and traces the runtime depth convention. Player fingerprints: `Assembly-CSharp.dll` SHA-256 `f6608e502e33b4293435153f6e0cc37d76788c1f97a00d1977c96d3a057686c1`; `globalgamemanagers` SHA-256 `70bc772b2fc9a55662f0ea4361839fc3e53413868428e7af9e80bc44725d8692`.

### Runtime depth convention confirmation — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-depth-convention-fix-2026-12-14`. Development Build succeeded with zero C# and BuildSummary errors in 901.8 seconds. Background-mask and normal Vulkan runs both passed on AMD Radeon RX 570 with zero exceptions, NREs, or missing DLLs. The trace reports `depthReversedZ=True`, so the runtime-selected low-depth threshold is the same threshold used by the earlier shader. Reports: `generated/linux-build-depth-convention-fix-2026-12-14.json`, `generated/linux-depth-convention-fix-2026-12-14.json`; logs: `generated/logs/linux-player-depth-convention-fix-background-2026-12-14.log` and `generated/logs/linux-player-depth-convention-fix-normal-2026-12-14.log`.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Background mask with runtime depth convention](evidence/runtime-linux-main-menu-background-mask-depth-convention-2026-12-14.png) | Still dark after capture. The pass is followed by exposure/tone mapping, so this image remains ambiguous about the binary mask. | `5c2988a4321569cdd573ef6b03cf873b6b1c737f2cabb8d4dd30cb73e3083f3a` |
| [Normal rendering with runtime depth convention](evidence/runtime-linux-main-menu-depth-convention-normal-2026-12-14.png) | Still washed out; mean pixel difference from the prior normal capture is 0.81/255, consistent with animation and capture timing. The runtime threshold change does not visibly fix the menu. Not approved. | `0c872c06e00b3e2387056a634e184700d4c9b93709d2f352e6c3e3d468a389a7` |

The reversed-Z assumption is confirmed on the tested GPU and is not the source of the wash. The remaining output-target problem was identified from URP 10.5's renderer source: post-processing resolves to `CameraTarget`, while the feature still referenced its intermediate target.

### Final-target depth mask — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-depth-mask-final-target-probe-2026-12-14`. Development Build succeeded with zero C# or BuildSummary errors in 936.24 seconds. Depth, background-mask, and normal Vulkan runs passed on AMD Radeon RX 570; each reports zero exceptions, NREs, and missing DLLs. Runtime trace: `depthReversedZ=True`. Reports: `generated/linux-build-depth-mask-final-target-probe-2026-12-14.json`, `generated/linux-depth-mask-final-target-probe-2026-12-14.json`; logs: `generated/logs/linux-player-depth-mask-final-target-{depth,background,normal}-2026-12-14.log`.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Depth visualization on the final camera target](evidence/runtime-linux-main-menu-depth-final-target-2026-12-14.png) | Grayscale now covers the rendered scene; the later UI remains in color. The depth samples show distinct geometry and distance. | `4b880bf9d9ded370368cdc51d161b2c70dcfda856192033889875b05673cef27` |
| [Background mask on the final camera target](evidence/runtime-linux-main-menu-background-mask-final-target-2026-12-14.png) | White marks only the small visible background openings; fish, rocks, and plants stay black. This confirms the pass is not classifying the whole scene as sky. | `7bbde2f5a4174d7618305454b60b320ac5eb9c5c974545ddb49ff73026dee1d4` |
| [Normal render after target correction](evidence/runtime-linux-main-menu-final-target-normal-2026-12-14.png) | The normal image remains blue-gray/washed. The sky replacement covers only the mask's small background region, so the remaining wash is in the fog contribution or its world/depth math. Not approved. | `bbd4d45b91167d0c0fb72cd2617ceeee070c871faac25cc36fd4165cff1f8467` |

The zero-extinction early return and finite interior sky ray are now implemented, but fog-off still looks like normal. The follow-up same-event probe below isolates the remaining color loss to the pass's color transfer.

### Production-event color and depth probe — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-pass-stage-diagnostics-2026-12-14`. Development Build `BuildSummary` succeeded with zero C# and build errors in 909.37 seconds. Four same-player Main Menu Vulkan runs passed on AMD Radeon RX 570 (RADV POLARIS10), with zero exceptions, NREs, or missing DLLs. Report: `generated/linux-build-urp-pass-stage-diagnostics-2026-12-14.json`; run report: `generated/linux-urp-pass-stage-diagnostics-2026-12-14.json`.

The `copy` diagnostic runs at the production event and returns the sampled camera color before sky replacement or fog. It is still washed (MAE 61.9/255 from the pass-off frame, 3.46/255 from normal). The `background-pre` mask runs at the same event and classifies visible geometry as foreground, matching the final-target mask's small background regions. This rules out fog opacity and depth classification as the current copy-only failure. The controlled same-player pass-off capture restores fish colors and scene materials.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Copy-only output at the production pass event](evidence/runtime-linux-main-menu-production-pass-copy-2026-12-14.png) | Washed output even though the shader returns only sampled camera color; no sky or fog contribution is applied. Not approved. | `4bb9a3d981853238cd0a5ace9c6df95c6b69a4dee18abde37a9aa642b3a6be43` |
| [Background mask at the production pass event](evidence/runtime-linux-main-menu-production-pass-background-mask-2026-12-14.png) | Foreground stays black and only open background is white (tinted by later color grading); classification agrees with the final-target mask. | `db13170232c7e0084cbd21b9d83c082e8ca293493cf892492d1eb0d6c78ee880` |

The pass now explicitly binds the camera-color texture, draws with a full-screen triangle, and copies the matching-format intermediate back without shader conversion. The resulting Development Build and scene probes are recorded below.

### Explicit camera-color copy and priority-scene follow-up — 2026-12-14

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-color-copy-fix-2026-12-14`. The Development Build succeeded in 917.81 seconds with zero C# and BuildSummary errors (5,050 Unity warnings). The four-mode Main Menu Vulkan probe passed on AMD Radeon RX 570; report: `generated/linux-urp-color-copy-fix-2026-12-14-smoke.json`. The all-scene smoke then passed **21/21** scenes with zero exceptions, NREs, or missing DLLs; report: `generated/linux-smoke-urp-color-copy-fix-2026-12-14-all.json`.

The copy-only Main Menu frame now preserves the colorful scene instead of the prior blue-gray wash. RGB MAE against the same-player environment-pass-disabled frame fell from 61.9/255 to about 8.3/255; the normal pass frame is about 14.7/255 from that reference because animation and capture timing differ. Fish textures and colors are visible with the environment pass active. The cyan foliage, bright palette, development console, and white foreground assets remain, so this is a partial visual repair rather than full parity.

| Capture | Observation | SHA-256 |
|---|---|---|
| [Main Menu, normal environment pass](evidence/runtime-linux-main-menu-color-copy-fix-normal-2026-12-14.png) | Fish bodies and scene color are visible with sky/fog enabled. Cyan foliage, overbright areas, console, and the white foreground asset remain; not fully approved. | `c0285ccabcf7d2d23c044757b078aa90c872295d57f569c5e2c5a1a4d86031f7` |
| [Main Menu, copy-only production pass](evidence/runtime-linux-main-menu-color-copy-fix-copy-only-2026-12-14.png) | Sampled scene color is returned before sky/fog; fish color and opaque geometry are retained. | `f53097bb361ddb568e6b9742b74f94220ec9acd877f46b413f477a54282ba7e7` |
| [Puffer 1, normal pass after copy repair](evidence/runtime-linux-puffer-1-normal-after-copy-fix-2026-12-14.png) | Direct scene-load smoke remains pale and retains menu UI. Not a controlled Pet Shop view. | `50577ccdda46300534316181444162c17cab5887599e277ee06fb683af056a4d` |
| [Puffer 1, environment pass disabled](evidence/runtime-linux-puffer-1-environment-pass-disabled-2026-12-14.png) | Same Development Build with `-iamfish-disable-environment-pass`; a textured puffer appears, but the menu overlay and uncontrolled framing remain. Diagnostic only. | `f998cc1d39b923d04a5eecc980e452159f94a1a2846c8123f9545391439b9940` |
| [Puffer 1, production-event copy-only](evidence/runtime-linux-puffer-1-production-copy-only-2026-12-14.png) | The copy probe does not show the puffer in this direct-load frame. This occurs before transparent rendering and is not visual acceptance. | `81ff3c0bc613d9649f6826fe0541207e95ca1395e77dce48ad42f51248976009` |
| [Gold 1 after cutscene, environment pass disabled](evidence/runtime-linux-gold-1-environment-pass-disabled-after-skip-2026-12-14.png) | Keyboard flow still completes, but the gameplay frame stays nearly white with a close camera view after the environment pass is skipped. The environment pass alone does not explain this Gold 1 artifact. | `3c33b695efcf5012c3b01185105f078c2b19612a348851065d00dc69538c14a3` |

The final keyboard UI flow report is `generated/linux-ui-flow-urp-color-copy-fix-2026-12-14.json`: Saves opens, the existing slot reaches `MapScene` and `Gold_1_Master`, and the selected cutscene Skip action completes. It records zero crashes, NREs, or missing DLLs. The save-panel and cutscene-pause frames are linked above/below. The current player's smoke log also reports `GRAPHICS_OPTIONS supportedDropdowns=6 navigation=OK` and `FallbackGraphicsSettings=OK`; neither tested log contains `IndexOutOfRangeException` or the prior `_disolveValue` property warning. The pass-disabled Gold 1 frame remains unapproved. The current strict audit has 588 open records, including Puffer volume blending, priority material bindings, and visual evidence items; it completed in 4m51s and is recorded above.

| Capture | Source and result | SHA-256 |
|---|---|---|
| [Main Menu](evidence/runtime-linux-main-menu-2026-12-14-repair-smoke.png) | Vulkan smoke, `MainMenuEnvironment`, 1280×720. The blue-gray background and low-contrast fish remain; development console is visible. Not approved. | `fe8fa28ffd8eedf84bca14737ecac7cb15ebbcd914249d7d394277362fc39abf` |
| [Puffer 1](evidence/runtime-linux-puffer-1-2026-12-14-repair-smoke.png) | Vulkan smoke after direct `Puffer_1_Master` load. The persistent main-menu UI overlays the pale/white scene, so this is not a controlled Pet Shop comparison. | `f6f07effca1bd5d0b6ed3a42d006c1751923e310e0ede87bd57caf83fdf99823` |
| [Gold 1 direct load](evidence/runtime-linux-gold-1-2026-12-14-repair-smoke.png) | Vulkan smoke after direct `Gold_1_Master` load. The persistent main-menu UI and initial scene framing make this unsuitable for visual acceptance. | `362f3b4ca6e75a25fa53fdd27922dd0285a57326a1211d05fe256aac4216ea6d` |
| [Gold 1 after cutscene skip](evidence/runtime-linux-gold-1-gameplay-after-skip-2026-12-14.png) | Keyboard UI flow, gameplay camera after skipping `StartOfLevel`, 1280×720. The fish/world remain washed out with a close-up view and development-console messages. Not approved. | `97be83086de46da66b5ccbf168ecb5acd0098640cb6fad8b91e7e439bbfe4580` |
| [Save panel](evidence/runtime-linux-save-panel-2026-12-14-repair.png) | UI-flow capture; OCR and X11 window capture both confirm `SELECIONAR JOGO` and the existing slot. | `d73132a7b772c05d5d1e36618cf4d16b562a16276b185453658c1e99060d8f7f` |
| [Cutscene pause](evidence/runtime-linux-cutscene-pause-2026-12-14-repair.png) | Unity-internal capture with `PULAR CINEMÁTICA` selected before keyboard Submit. | `e0ebc4f03328a62a1530a9c8be05455b1545f6aee441917f98288f4266c74297` |

Managed player fingerprints: `Assembly-CSharp.dll` SHA-256 `4391e72f74b4f5d2a238cf75abc5eb373c5651d3c17584cbff96f081c5090350`; `globalgamemanagers` SHA-256 `fa94dfa77ef845ce20339ed090d266639a061db61d855f502b017e4348446bb4`. The screen captures do not show visual equivalence. Main Menu, Puffer 1, and Gold 1 remain open for controlled camera/material/Volume diagnosis.

## Latest P0 keyboard-flow build — 2026-12-13

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-ui-cutscene-2026-12-13`. The development build completed with zero C# or BuildSummary errors. Vulkan smoke passed **21/21** scenes on the AMD Radeon RX 570 (RADV POLARIS10), with TMP and platform shims passing and zero crash, `NullReferenceException`, or `DllNotFoundException`. The UI-flow report records keyboard-only navigation from Saves through `MapScene` and `Gold_1_Master`, then `Escape` → selected `SKIP CUTSCENE` → `Enter`; the cutscene completed and the process exited cleanly.

- Build report: `generated/linux-build-ui-cutscene-2026-12-13-report.json` (`BUILD_PASSED`, build time 822.94 seconds).
- Vulkan smoke report: `generated/linux-smoke-ui-cutscene-2026-12-13-report.json` (`SMOKE_PASSED`, 21/21 scenes, zero NRE/DLL errors).
- UI-flow report/log: `generated/linux-ui-flow-keyboard-ui-cutscene-2026-12-13.json` and `generated/logs/linux_ui_flow_vulkan_keyboard_ui_cutscene-2026-12-13.log` (`flow_completed=true`, `gameplay_cutscene_skipped=true`, no mouse fallback, zero crash/NRE/DLL errors).
- Current Gate 0: `python3 tools/check_all.py` passes 56 tests. Gate A compiled 18 assemblies with zero errors; licensed Gate B passed in the earlier December 13 verification with zero C# errors.
- Player fingerprint: `Assembly-CSharp.dll` SHA-256 `89566f04c885572a6002f8613b421c11b09ad946bf59225d0eb911a2031441fe`; `globalgamemanagers` SHA-256 `5b4cad81098b2369d949b40c0551e86e934297cca026079115df0f399d2a7e9f`.

| Capture | Source and result | SHA-256 |
|---|---|---|
| [Saves panel](evidence/runtime-linux-save-panel-keyboard-2026-12-13.png) | Unity `ScreenCapture`; slot 1 preview and both new-game slots render. The X11 capture remains stale for Saves. | `6be159b61e67da42a68d5aa89805b5f9fc789c3abe71b10e5d79e4f1c890eb5d` |
| [Map level selection](evidence/runtime-linux-map-level-selection-keyboard-2026-12-13.png) | Vulkan window capture; MapScene loads and Level 1 can be selected by keyboard. | `8b0a46e618bd85f5b9626de350b13de28ffffc509fadc2f88f26b07ce43feaf4` |
| [Cutscene pause with Skip selected](evidence/runtime-linux-cutscene-pause-skip-keyboard-2026-12-13.png) | Unity `ScreenCapture`; `SKIP CUTSCENE` is highlighted and `Enter` ends the timeline. Development console warnings overlap the lower panel. | `9784e9eaebcd62f3762ce1d293e5fe343f7342a59372bb7e2a20db0f3753fda1` |
| [Gold 1 after cutscene](evidence/runtime-linux-gold-1-post-cutscene-keyboard-2026-12-13.png) | Vulkan window capture after cutscene completion; the camera renders, but the fish is an overexposed close-up silhouette and the development console is open. The player repeatedly logs that `fishfoodtub_genericFish_dissovle` and `fishfoodtub_ourFish_dissolve` lack `_disolveValue` on URP/Lit. Not visually approved. | `e78ac02114e6b2b2b21ec747f9e0d93d2bd5b6c24eb7176d0abd54a87725ac96` |

The P0 UI route is verified. Visual review remains open: Main Menu and Puffer 1 still have their recorded artifacts, and Gold 1 now has a runtime capture that needs camera/framing and material diagnosis. The 588 baseline records remain open; this player run did not resolve them.

## Environment baseline comparison

The package-clean Linux player at `/mnt/svn/svn/iamfish_builds/linux-urp-package-clean-2026-12-13` has SHA-256 `95aa60b3bead39f7f6e86d1189664d420d8323243c63a45766601cd8fadeba88`. It contains URP assemblies and no HDRP assemblies. The build passed with zero C# and build errors; Vulkan smoke loaded **21/21** scenes on the AMD Radeon RX 570 (RADV POLARIS10), with no `NullReferenceException`, `DllNotFoundException`, or other exceptions. TMP-font and all four platform-shim checks passed. Reports: `generated/linux-build-2026-12-13-package-clean-report.json` and `generated/urp-audit-2026-12-13-package-clean-report.json`.

The follow-up default-environment player was built at `/mnt/svn/svn/iamfish_builds/linux-urp-default-environment-2026-12-13`. It also passed the zero-error build and 21/21 Vulkan scene smoke on the AMD Radeon RX 570, with zero exceptions. The managed player fingerprint is `Assembly-CSharp.dll` SHA-256 `ab6c60d9b4c823f16d4f1b32a48d9a040a61a21685cbbf3ceaa162a1d12811d0`; the small `IAmFish.x86_64` launcher stub has the same hash across builds and does not identify the managed player version. Report: `generated/linux-build-2026-12-13-default-environment-report.json`.

The first captures below document the pre-cleanup player. Removing the unused local HDRP package passed two licensed preparation, migration, and Editor passes with zero repeatability differences across 46,884 project files. The cleaned build now has its own captures below. Removing HDRP corrected the package and player dependency checks, but did not correct the visible menu or Puffer 1 artifacts.

| Capture | Provenance | SHA-256 | Visual status |
|---|---|---|---|
| [Pre-cleanup main menu](evidence/runtime-linux-main-menu-2026-12-13-before-hdrp-package-cleanup.png) | `MainMenuEnvironment`, standalone Vulkan smoke, 1280×720 | `9562b9164d3f8e74c2b57c7dad99534a601cf40045fc205292fd0c226b0a4f8d` | Menu text is readable, but the background is washed cyan, vegetation is jagged, and fish are low contrast. Not approved. |
| [Package-clean main menu](evidence/runtime-linux-main-menu-2026-12-13-package-clean.png) | `MainMenuEnvironment`, standalone Vulkan smoke, package-clean player, 1280×720 | `928fbfc720cac378d3ff3f0927b1636e799ca36df773c8dcb44ca01d9f1ffebd` | The same cyan/washed background and low-contrast silhouettes remain. Not approved. |
| [Default-environment main menu](evidence/runtime-linux-main-menu-2026-12-13-default-environment.png) | `MainMenuEnvironment`, standalone Vulkan smoke, source-derived default Volume settings, 1280×720 | `b92e4440643652cef4da0596c8023a66a8651cc4f04a6ce2de2a0be142a464c5` | The lower scene is darker, but the blue-gray background and low-contrast fish remain. Not approved. |
| [Post-Play UI-flow frame](evidence/runtime-linux-menu-after-play-2026-12-13-default-environment-ocr.png) | Default-environment player, immediately after save-button construction, 1280×720 | `59542081b36e4ca88509ec87467c20a58b9d0bdd51b54a1306f9bdf4481b1a86` | OCR reads the main-menu options and does not find “SELECT SAVE DATA”; the save panel is not visibly open. |
| [Pre-cleanup Puffer 1 smoke frame](evidence/runtime-linux-puffer-1-2026-12-13-before-hdrp-package-cleanup.png) | All-scene smoke capture, 1280×720; boot menu UI remains over the scene | `b21fc4b29edbfd4f4695845373ee2bec2a64719089add6696749d0805b804e3e` | Large pale area and gray silhouettes remain. Not a controlled Pet Shop comparison. |
| [Package-clean Puffer 1 smoke frame](evidence/runtime-linux-puffer-1-2026-12-13-package-clean.png) | All-scene smoke capture, package-clean player, 1280×720; boot menu UI remains over the scene | `d35a09b06fa4d4f46fd54f9a74b843eb611256c496aac579bc791781f354033d` | Large pale area and gray silhouettes remain. The overlaid menu means this is not a controlled Pet Shop comparison. |

### Earlier UI-flow diagnosis (superseded)

Earlier runs established that `import -window` is stale for the Saves panel and that Rewired selection handling could block keyboard navigation. The current development build and end-to-end keyboard result are recorded above; the earlier mouse-fallback and “MapScene unverified” reports no longer describe the current player. Retain those generated reports as history, but use the latest report and captures for status.

### Main Menu and Puffer 1 render-path diagnosis

The current Unity YAML identifies these active paths. This is structural evidence for the next environment pass; it does not establish the runtime camera choice in Puffer 1 or visual acceptance.

| Scene | Camera and Volume path | Findings to carry into the next pass |
|---|---|---|
| `MainMenuEnvironment` | Enabled `Main Camera`; URP Volume mask 17; post-processing on; Solid Color clear with transparent black; no scene skybox and built-in fog disabled. One enabled global Volume has weight 1 and references `Sky and Fog Settings Profile_main_menu_ui`. | The profile still contains an unsupported HDRP `VisualEnvironment`; URP Tonemapping, Exposure, and LiftGammaGain are present. The camera has no assigned skybox, consistent with the blue-gray background; diagnose the custom environment renderer before changing defaults. |
| `Puffer_1_Master` | Three serialized cameras; `Main Camera` and `IAF_Cutscene_05_MAIN_CAM` are enabled with Volume mask 17, while `TouchReactCamera` is disabled with mask 1. Five Volume components reference global, forest, cabin, and cutscene profiles; there is one legacy profile reference. | The profiles still contain unsupported VisualEnvironment, HDRP Fog, PhysicallyBasedSky, indirect-lighting, and cutscene overrides. The active runtime camera and local Volume selection need a controlled Pet Shop run before tuning. |

The `MainMenuEnvironment` and `Puffer_1_Master` screenshots remain unapproved. The missing sky/fog semantics, material consumers, and renderer path still need measured fixes; this diagnosis does not close those audit records.

| Scene | Original reference | Current-source URP capture | Status |
|---|---|---|---|
| `MainMenuEnvironment` | [Original Wine menu](evidence/reference-wine-main-menu-2026-12-12.png) | [Pre-cleanup](evidence/runtime-linux-main-menu-2026-12-13-before-hdrp-package-cleanup.png), [package-clean](evidence/runtime-linux-main-menu-2026-12-13-package-clean.png), [default environment](evidence/runtime-linux-main-menu-2026-12-13-default-environment.png) | Blue-gray/washed background and low-contrast fish remain; not approved |
| `Puffer_1_Master` Pet Shop | [Supplied Pet Shop view 1](evidence/pet-shop-2026-12-10-18-47-30.png), [view 2](evidence/pet-shop-2026-12-10-18-47-39.png) | [Pre-cleanup](evidence/runtime-linux-puffer-1-2026-12-13-before-hdrp-package-cleanup.png), [package-clean](evidence/runtime-linux-puffer-1-2026-12-13-package-clean.png) | Not a controlled comparison; pale scene and menu overlay persist |
| Other 19 scenes | Original capture pending | Current-source capture pending | Unverified |

Capture and compare all scenes at 1280×720 with reproducible camera framing. Record the player build ID, Vulkan device, camera/viewpoint, and evidence path in the [scene matrix](scene-matrix.md). Visual approval remains separate from structural audit results.

### Priority-scene and save-panel recheck — 2026-12-15

The Development Build at `/mnt/svn/svn/iamfish_builds/fix-urp-588-2026-12-15` compiled with zero C# errors and zero BuildSummary errors in 859 seconds. The build report is `generated/linux-build-smoke-fix-urp-588-clean-capture-2026-12-15.json`; its first combined invocation did not run smoke because that invocation omitted the host `XAUTHORITY`. The smoke was rerun with the active display authorization and Vulkan ICD and passed in 62.83 seconds on AMD Radeon RX 570 (RADV POLARIS10). Report: `generated/linux-smoke-fix-urp-588-clean-capture-2026-12-15.json`; player log: `generated/logs/linux_player_smoke.log`.

The targeted smoke loaded `MainMenuEnvironment`, `Puffer_1_Master`, and `Gold_1_Master`; graphics options reported six supported dropdowns and successful navigation, TMP/fonts and all four shims passed, and there were zero exceptions, NREs, or missing DLLs. `SceneProbe` now closes persistent UI panels before capturing non-menu scenes. The capture manifest is `.playwright-mcp/smoke/1797364708082192720/manifest.json`; each PNG is 1280×720 and its camera belongs to the requested scene. The menu frame intentionally has `menuVisible=true`; Puffer and Gold report `menuVisible=false`. All frames remain `pending_review` pending visual acceptance.

| Capture | Runtime context and observation | SHA-256 |
|---|---|---|
| [Main Menu, 15 Dec](../../../.playwright-mcp/smoke/1797364708082192720/MainMenuEnvironment.png) | `MainMenuEnvironment/Main Camera`, mask 17, stable frame. Cyan foliage, white foreground regions, and the Development Console remain visible. Not approved. | `931a5316d80adade46d89a8abf3b40b47c484a85037c2325965a9e4fae6b4572` |
| [Puffer 1 direct-load diagnostic](../../../.playwright-mcp/smoke/1797364708082192720/Puffer_1_Master.png) | `Puffer_1_Master/Main Camera`, mask 17, global Puffer 1 profile active, stable frame, no menu overlay. The scene is almost entirely white; a direct scene load is not the controlled Pet Shop camera route. Not approved. | `ca0059ddea3dad9870897d895e629e262008642cbcbeefae6e0d0f222c856097` |
| [Gold 1 direct-load diagnostic](../../../.playwright-mcp/smoke/1797364708082192720/Gold_1_Master.png) | `Gold_1_Master/Main Camera`, mask 17, hero profile active, stable frame, no menu overlay. The view is overexposed and does not represent the verified post-cutscene gameplay route. Not approved. | `452be4c9799329dfb5aff7b11313778c5db8a60787682a11fd2b20fe59a7300b` |

Two keyboard UI attempts used temporary copies of the local SaveData; the original save files were not used as the player HOME. The first run confirmed a fresh Unity-internal 1280×720 Saves panel frame, `1 - Save exists True`, and an active `SavesMenu` runtime trace, but the wrapper stopped because OCR could not read the title under the Development Console. The frame is `.playwright-mcp/flow/1797362592686951660/saves.png` (SHA-256 `f4120a05552abd7e6531c8d063c0c24c120b5f47b15cc98c74110df1d9987cbe`). The second run timed out before `SceneSuccessfullyLoaded`; it had no C# exceptions or crash. Reports/logs: `generated/linux-ui-flow-fix-urp-588-2026-12-15.json`, `generated/logs/linux-ui-flow-fix-urp-588-2026-12-15.log`, `generated/linux-ui-flow-fix-urp-588-rerun-2026-12-15.json`, and `generated/logs/linux-ui-flow-fix-urp-588-rerun-2026-12-15.log`.

The UI harness now accepts a fresh internal panel frame together with the `SavesMenu` and existing-slot runtime traces when OCR fails, and reports navigation success separately from capture-review status. Its focused tests pass, but the revised gate still needs a successful end-to-end rerun. The final strict audit remains at 588 open baseline IDs; `baseline_resolution_issues=[]`, and no IDs were marked resolved from these captures. Report: `generated/urp-audit-report-fix-urp-588-final-2026-12-15.json`; the exported queue contains 588 rows.

### Source-scoped bubble texture bindings and runtime recheck — 2026-12-16

The migration now handles the `IamFish_VFX_vfx_premultiplied_bubble` graph as a source-specific rule. Its serialized `Base Color` texture is copied to URP/Lit's `_BaseMap`, and its serialized `Normal` texture is copied to `_BumpMap`; the latter is imported as a Unity normal map. The migration enables `_NORMALMAP` and `_ALPHAPREMULTIPLY_ON` while retaining the original graph properties, texture GUIDs, UV data, and transparent surface settings. This rule is limited to the bubble graph so it does not infer texture roles from a property hash used by other graph families.

The conversion updated `vfx_sewer_bubble.mat`, `vfx_fish_bubble.mat`, and `vfx_cutscene_bubble.mat`. The focused texture-binding suite passes 11 tests, and a second migration run reports zero changes. The source-aware consumer scan reports no remaining unverified texture slots for those three materials. The player screenshots below show that the menu and gameplay scenes still have serious visual defects; this structural binding fix has **not** been approved as a visual correction, and no baseline IDs were closed from it.

Development Build: `/mnt/svn/svn/iamfish_builds/fix-urp-588-2026-12-16-bubbles`; `generated/linux-build-bubbles-2026-12-16.json` reports zero C# errors and zero BuildSummary errors (1,080.22 seconds). The targeted Vulkan smoke passed Main Menu and Puffer 1 (2/2) on AMD Radeon RX 570 (RADV POLARIS10), with zero crashes, `NullReferenceException`, or `DllNotFoundException`; player settings fingerprint: `09b268bd750a2bb4212417333295e3b42263ba7e0bdd9521ff9f68f6b5dc51eb`. Runtime captures are stable 1280×720 frames with the requested scene's active camera and Volume profile.

| Capture | Runtime context and observation | SHA-256 |
|---|---|---|
| [Main Menu, bubble-binding build](evidence/runtime-linux-main-menu-bubbles-2026-12-16.png) | `MainMenuEnvironment/Main Camera`, mask 17, stable frame. The cyan vegetation, bright foreground regions, low-contrast fish, and Development Console remain. Not approved. | `41893320a0dfca44743e7eb1620d2310dba7742b45258d2d2db4033b7c56c509` |
| [Puffer 1, bubble-binding build](evidence/runtime-linux-puffer-1-bubbles-2026-12-16.png) | Direct-load `Puffer_1_Master/Main Camera`, mask 17, global profile active, no menu overlay. The scene is nearly white; this does not prove the intended Pet Shop camera route. Not approved. | `557924dae16e59b7b03089a1941c79cd104fffdb85d4cc7a489c97934042a5e8` |
| [Saves panel](evidence/runtime-linux-save-panel-bubbles-2026-12-16.png) | Fresh Unity-internal capture. `SavesMenu` is active and slot 1 reports `Save exists True`; the Development Console obscures part of the panel. Navigation and capture are confirmed, visual styling is not approved. | `4019c04709d56d34b1bdf997d0a66fcd2fdbf9590bfcfc6524d320328387bba0` |
| [Gold 1 after Skip](evidence/runtime-linux-gold-1-gameplay-bubbles-2026-12-16.png) | Keyboard route reached `Gold_1_Master` through Saves → MapScene → Level 1, and the Skip selection trace was present. The gameplay frame remains almost entirely white with high-level-reference warnings in the Development Console. Not approved. | `f8e57cecfccabc32067decb16acd296c97f9e186cbe9989f1fba9f7dd4ec1199` |
| [Cutscene pause](evidence/runtime-linux-cutscene-pause-bubbles-2026-12-16.png) | Unity-internal capture with `PULAR CINEMÁTICA` selected. | `4e81b4e94ad0a56b70c20673c2b1cc3986286310edbad5cccb3f11bc24f0c88c` |

The keyboard UI flow completed with no mouse fallback, no crash, zero NRE/DLL errors, and the existing save slot intact; details are in `generated/linux-ui-flow-bubbles-2026-12-16.json` and `generated/logs/linux-ui-flow-bubbles-2026-12-16.log`. The strict audit against this player reports **588 open IDs**, 111 unbound texture materials (down from 114), 50 additional unverified consumers, and `baseline_resolution_issues=[]`; the exported queue still has 588 rows. The three bubble material IDs remain `requires player evidence` because the scenes remain visually defective. Report: `generated/urp-audit-report-fix-urp-588-bubble-2026-12-16.json`.

### Source-scoped bread and premultiplied-particle bindings — 2026-12-16

The `BreadCollectible_Shader Graph` labels its two serialized inputs `Diffuse` and `Normal`. The migration now binds them to URP/Lit's `_BaseMap` and `_BumpMap`, enables `_NORMALMAP`, and preserves both source properties and their distinct texture references. The normal source is imported as a Unity Normal Map (`textureType: 1`).

The `IamFish_VFX_vfx_premultiplied_particle` graph labels `Texture2D_CDA70B61` as `Base Color` and `Texture2D_D362E804` as `Normal`. Its materials serialize HDRP `BlendMode=4`, `SrcBlend=One`, and `DstBlend=OneMinusSrcAlpha`; migration binds Base Color/Normal to `_BaseMap`/`_BumpMap`, enables `_NORMALMAP` and `_ALPHAPREMULTIPLY_ON`, and keeps all graph properties and UV data. It updated eight materials: `vfx_brokentap_splash`, `vfx_brokentap_spray`, `vfx_gutter_splash`, `vfx_gutter_spray`, `vfx_splash_foam`, `vfx_splash_spray`, `vfx_wave_spray`, and `vfx_wave_spray blood`. Their normal texture is imported as `textureType: 1`. The graph's `UV Distortion Map` and sparkle texture are still unsupported by URP/Lit and remain reported as unverified.

The regression tests first reproduced the missing bindings, then passed after the source-scoped rules were added. `python3 -m unittest discover -s tests -p 'test_urp_*.py'` passes 100 tests. A real-project `migrate_hdrp_to_urp.py --check` reports `changes=0`, with the existing seven camera identity ambiguities unchanged. The focused source-aware scans now report 102 unbound material files (111 in the last strict report) and 160 files with at least one unverified texture consumer (161 in the last strict report). These focused counts do not replace a strict audit against a player built from the new assets.

The new bindings are structural fixes only. The latest strict audit still has **588 open IDs**; no player capture of this batch has been reviewed, so the related baseline material IDs remain open. Rebuild and capture the affected scenes before using any new visual evidence or updating `baseline.json`.

### Tree graph and environment diagnostics — 2026-12-16

The tree graph color rule was included in Development Build `/home/samuelcaldas/iamfish-builds/fix-urp-588-2026-12-16-tree-color` (player settings SHA-256 `9106cb65a0c748a8b14c2f932b8867a2e0127575c42e5d1c48ca15e418c85e2f`). A focused Vulkan smoke passed `MainMenuEnvironment` 1/1, checked all six graphics dropdowns, and recorded zero exceptions, null references, or missing DLLs. Report: `generated/linux-smoke-menu-tree-focus-2026-12-16.json`; the source-material migration is idempotent, but visual approval is still pending.

| Capture | Runtime context and observation | SHA-256 |
|---|---|---|
| [Main Menu after tree graph mapping](../../../.playwright-mcp/smoke/1797439810091597809/MainMenuEnvironment.png) | Stable `MainMenuEnvironment/Main Camera`, mask 17, menu visible. The new player still shows cyan foliage, white foreground regions, and the Development Console. Not approved. | `d57ce7bafe28c355633d12769cbf3183258abc5f2f09293625087b9291147670` |
| [Puffer 1 with analytical height fog disabled](../../../.playwright-mcp/smoke/diagnostic-puffer-noheightfog-2026-12-16/Puffer_1_Master.png) | Stable direct-load `Puffer_1_Master/Main Camera`, position approximately `(7.36, 69.92, -20.90)`, all three Puffer profiles active. The view remains washed out. This switch leaves the custom sky pass active. Not a controlled Pet Shop view. | `adfe6f1d7906f36da3e26619091f234986b4e33db06911d24ce786fd1e9643e5` |
| [Puffer 1 with the environment feature disabled](../../../.playwright-mcp/smoke/diagnostic-puffer-noenvironment-2026-12-16/Puffer_1_Master.png) | Same direct-load camera and profiles. Fish surface color is visible while the pale background remains; this isolates an effect in the environment feature but does not identify a single Volume field or reproduce the intended gameplay camera. Not approved. | `9b508737ac726e1712f2810d7c87dca250ea9e0fa5e707e05d40b27fb0d0ada8` |
| [Puffer 1 device-depth diagnostic](../../../.playwright-mcp/smoke/diagnostic-puffer-depth-2026-12-16/Puffer_1_Master.png) | The depth output contains the fish and scene geometry. This rules out an empty depth texture for this camera. It is a diagnostic frame, not a visual acceptance capture. | `72f28b03c7dc2bb7262af5a59d93f72cd8b01043507fcafa724bd7d57e41b6d9` |

The Linux smoke runner previously lost X11 focus while the game waited for its splash animation; the focused window reverted to the desktop within several seconds. It now searches for the spawned player window and reasserts focus during smoke execution. The runner reports `player_window_focused`; the focused menu smoke above passed after this change. The Puffer runs were direct scene loads and remain inconclusive for visual equivalence. No baseline IDs are closed by these diagnostics. The latest completed strict audit is `generated/urp-audit-report-fix-urp-588-texture-families-2026-12-16.json` and has 588 blocked baseline IDs. A rerun against the `tree-color` player remained I/O-blocked for over nine minutes and was stopped without producing a report; its strict-audit result is unavailable.
