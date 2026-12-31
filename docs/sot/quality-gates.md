# Quality Gates — I Am Fish Port & Recompilation

Automated quality gates enforce repository integrity, C# 8.0 compatibility, Unity compilation, and runtime validation before advancing between targets (**Linux → Android → Nintendo Switch**).

## Active Gates

| Gate | Command / Hook | Scope & Pass Criteria |
|---|---|---|
| **Gate 0: Static & Repo Hygiene** | `python3 tools/check_all.py` | Platform header parity (`tools/check_platform_header.py`), no tracked binaries/generated assets. Exit `0`. |
| **Gate A: Offline Roslyn C# 8.0** | `python3 scripts/verify_unity_compile.py --gate-a-only` | Compiles `UnityEngine.UI`, `UnityEditor.UI`, all active `.asmdef`, and `Assembly-CSharp` with `-langversion:8.0` in `iamfish-unity:2020.3.9f1`. `0` errors. |
| **Gate B: Unity Editor Batchmode** | `python3 scripts/verify_unity_compile.py --license-file ~/.local/share/unity3d/Unity/Unity_lic.ulf` | Full Unity `2020.3.9f1` Editor import and script compilation in `docker-dev`. `0` C# errors. |
| **Gate Linux: Build & Vulkan UI Smoke** | `python3 scripts/build_unity_linux.py` + `python3 scripts/test_linux_ui_flow.py` (`tests/test_build_unity_linux.py`; Tesseract required for save-panel visibility) | Builds `StandaloneLinux64` (`IAmFish.x86_64`) as a Development Build by default; pass `--release` for a non-development artifact. Launches on host Vulkan/X11, verifies bootstrap services and no crash, `DllNotFoundException`, or `NullReferenceException`, uses OCR to confirm the `SELECT SAVE DATA` panel is visible, then requires the map and gameplay scenes to load. |
| **Gate GLES3: Static Shader Limits** | `python3 scripts/audit_gles3.py --assets <Assets>` (`tests/test_gles3_audit.py`) | OpenGL ES 3.0 minimums on every URP shader family and C# API use. Exit `0`: no open hard issue; every allow-list entry matches an issue (`scripts/gles3_allowlist.json`). Writes `generated/gles3-audit.json`. |

## Planned Gates (Android & Switch)

| Gate | Enforcement Point | Pass Criteria |
|---|---|---|
| **Gate URP/EGL** | `python3 scripts/audit_urp_migration.py --strict` + Unity `IPreprocessBuildWithReport` + [all-scene visual matrix](../specs/hdrp-urp-visual-remediation/scene-matrix.md) | Checks manifest/pipeline/renderer resources, absence of the unused embedded HDRP package and HDRP player assemblies, all 21 scene assets/cameras and main-camera Volume masks, missing or unsupported Volume references, non-neutral migrated HDRP exposure values, legacy material properties, unbound custom textures, TMP SDF `_MainTex`/atlas bindings, fish eye gloss blend state, menu vegetation atlas/tint/alpha test, materials referencing AssetRipper's white dummy shaders, and unported rendering passes. Final pass also requires `OpenGLES3` and runtime visual evidence for every scene. The static audit alone does not establish visual compatibility. |
| **Gate Shaders** | `python3 scripts/check_urp_shaders.py` + `tests/test_urp_opaque_shaders.py` | Every URP shader compiles for Vulkan and GLES3 with zero errors. Each opaque family has lightmap, shadow-mask and additional-light variants, and forward, shadow, depth and depth-normal passes. |
| **Gate Probes and Captures** | `scripts/check_probe_import.py` + `scripts/check_captures.py` | Imported reflection probes keep the brightness of their source and have mips. No scene capture is one flat color. |
| **Gate Android Runtime** | `python3 scripts/audit_android_runtime.py` + `python3 scripts/install_android_runtime.py --check` (`tests/test_android_runtime_*.py`) | No `blocker` finding in the audit that the [readiness doc](../specs/unity-extraction-android/android-runtime-readiness.md) does not accept, and installer exit `0` after `--apply` on each build. |
| **Gate Android** | `python3 scripts/build_unity_android.py --check-only`, then `python3 scripts/build_unity_android.py --scenes test --max-obb-gib 12`, + `docker/Dockerfile.android` | **Prepared, not built.** Prerequisites are checked (bundled NDK r19c, JDK 8, SDK 30, Gradle, IL2CPP runtime). Pass = clean `arm64-v8a` IL2CPP development `.apk` with a single main OBB, native libraries verified and no other ABI, then headless Android Emulator boot to main menu. See [plan section 5](../specs/unity-extraction-android/plan.md). |
| **Gate Switch** | `tools/build_switch.py` + `scripts/switch/run_emulator.py` | Clean `.nro` build (`devkitA64`/`libnx` + `switch-mesa` EGL) + boot in the Ryujinx emulator (`--no-gui`) to the main menu: 0 crashes and a capture that is not one flat colour (about 240 s, software rendering). |

## Unity storage gate

Gate 0 includes `tests.test_unity_storage`. On hosts with a local Unity Hub installation and bubblewrap, use `python3 scripts/verify_unity_compile.py --local-editor` and `python3 scripts/build_unity_linux.py --local-editor`. Use [managed diagnostics](../specs/unity-build-storage/plan.md) on the published build for subsequent probes.
