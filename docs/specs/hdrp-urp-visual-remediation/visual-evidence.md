# Visual Evidence and Comparison Status

## Original-game reference

![Original I Am Fish main menu at 1280×720](evidence/reference-wine-main-menu-2026-12-12.png)

- Source: local original game executable launched through Wine with an isolated profile.
- Capture: 2026-12-12, 1280×720; title screen displays v1.1.1.
- SHA-256: `410e6d17ed278f9bbd9a3c210ba68777f0b4eef97b5f24f23e6955f26cc1189c`.
- This image is a visual reference for the original menu scene. It is not proof of URP output.

The reference shows a dark green underwater background, detailed plants, shaded fish with visible eyes, and readable menu text.

## Latest P0 keyboard-flow build — 2026-12-13

Player: `/mnt/svn/svn/iamfish_builds/linux-urp-ui-cutscene-2026-12-13`. The development build completed with zero C# or BuildSummary errors. Vulkan smoke passed **21/21** scenes on the AMD Radeon RX 570 (RADV POLARIS10), with TMP and platform shims passing and zero crash, `NullReferenceException`, or `DllNotFoundException`. The UI-flow report records keyboard-only navigation from Saves through `MapScene` and `Gold_1_Master`, then `Escape` → selected `SKIP CUTSCENE` → `Enter`; the cutscene completed and the process exited cleanly.

- Build report: `generated/linux-build-ui-cutscene-2026-12-13-report.json` (`BUILD_PASSED`, build time 822.94 seconds).
- Vulkan smoke report: `generated/linux-smoke-ui-cutscene-2026-12-13-report.json` (`SMOKE_PASSED`, 21/21 scenes, zero NRE/DLL errors).
- UI-flow report/log: `generated/linux-ui-flow-keyboard-ui-cutscene-2026-12-13.json` and `generated/logs/linux_ui_flow_vulkan_keyboard_ui_cutscene-2026-12-13.log` (`flow_completed=true`, `gameplay_cutscene_skipped=true`, no mouse fallback, zero crash/NRE/DLL errors).
- Gate 0: `python3 tools/check_all.py` passes 48 tests. Gate A compiled 18 assemblies with zero errors; licensed Gate B passed in 29.12 seconds with zero C# errors.
- Player fingerprint: `Assembly-CSharp.dll` SHA-256 `89566f04c885572a6002f8613b421c11b09ad946bf59225d0eb911a2031441fe`; `globalgamemanagers` SHA-256 `5b4cad81098b2369d949b40c0551e86e934297cca026079115df0f399d2a7e9f`.

| Capture | Source and result | SHA-256 |
|---|---|---|
| [Saves panel](evidence/runtime-linux-save-panel-keyboard-2026-12-13.png) | Unity `ScreenCapture`; slot 1 preview and both new-game slots render. The X11 capture remains stale for Saves. | `6be159b61e67da42a68d5aa89805b5f9fc789c3abe71b10e5d79e4f1c890eb5d` |
| [Map level selection](evidence/runtime-linux-map-level-selection-keyboard-2026-12-13.png) | Vulkan window capture; MapScene loads and Level 1 can be selected by keyboard. | `8b0a46e618bd85f5b9626de350b13de28ffffc509fadc2f88f26b07ce43feaf4` |
| [Cutscene pause with Skip selected](evidence/runtime-linux-cutscene-pause-skip-keyboard-2026-12-13.png) | Unity `ScreenCapture`; `SKIP CUTSCENE` is highlighted and `Enter` ends the timeline. Development console warnings overlap the lower panel. | `9784e9eaebcd62f3762ce1d293e5fe343f7342a59372bb7e2a20db0f3753fda1` |
| [Gold 1 after cutscene](evidence/runtime-linux-gold-1-post-cutscene-keyboard-2026-12-13.png) | Vulkan window capture after cutscene completion; the camera renders, but the fish is an overexposed close-up silhouette and the development console is open. The player repeatedly logs that `fishfoodtub_genericFish_dissovle` and `fishfoodtub_ourFish_dissolve` lack `_disolveValue` on URP/Lit. Not visually approved. | `e78ac02114e6b2b2b21ec747f9e0d93d2bd5b6c24eb7176d0abd54a87725ac96` |

The P0 UI route is verified. Visual review remains open: Main Menu and Puffer 1 still have their recorded artifacts, and Gold 1 now has a runtime capture that needs camera/framing and material diagnosis. The 588 strict-audit records remain open; this player run did not resolve them.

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
