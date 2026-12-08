# Spec: Unity 2020.3.9f1 Project Extraction & Android ARM64 Build

- **Status**: `draft` (Phase 1 extraction & Gate A Roslyn pre-gate complete; Gate B Unity Editor `BLOCKED_NO_LICENSE`; Phase 2 Android `.apk` & Emulator pending)
- **Implementation Plan**: [Unity Extraction & Android Build Plan](plan.md)
- **Related ADR**: [ADR 0002: Unity Project Reconstruction & Android-First Strategy](../../adr/0002-unity-project-reconstruction-strategy.md)
- **Reference Inventory**: [Game Stack & Technical Inventory](../../sot/game-stack.md)
- **Blocker Analysis**: [Decompilation Scope & Blocker Inventory](../../sot/decompilation-blockers.md)

## 1. Goal & Why
Extract *I Am Fish* (Unity `2020.3.9f1`, Mono backend, HDRP) from `original/I Am Fish/` into a cleanly compilable Unity `2020.3.9f1` project, then adapt PC-only plugins/rendering for **Android (`arm64-v8a`, IL2CPP)** so that:
1. Phase 1 establishes a reproducible, gitignored Unity `2020.3.9f1` workspace (`generated/unity_project/`) with clean C# 8.0 compilation and cross-platform plugin shims.
2. Phase 2 validates 100% of recovered C# logic and assets on a real `arm64-v8a` IL2CPP target and serves as the foundation for downstream Nintendo Switch (`.nro`) work.

## 2. Scope & Phases

### Phase 1: Unity `2020.3.9f1` Full Project Extraction & C# Compilation (Current Baseline)
1. **Managed Decompilation & Blocker Baseline (Completed)**:
   - All **7** Tier 1 and **20** Tier 2 assemblies (`4,629` `.cs` files, `23,562,260` bytes) decompiled via `scripts/decompile_all_managed.py` (`0` errors) and inventoried in `generated/blocker-inventory.json` via `scripts/inventory_blockers.py` (`24` Tier 3 `type: 16` assemblies scanned for `ImplMap` with `0` P/Invokes).
2. **Full Project Extraction (`scripts/extract_unity_project.py` + `iamfish-extract:latest`)**:
   - Extract `Assets/`, `ProjectSettings/`, `Packages/`, and all **21** scenes from `original/I Am Fish/` (~9.8 GB `IAmFish_Data/`) using `AssetRipper 2.0.0` (`AssetRipper.GUI.Free --headless` HTTP API inside `docker-dev` container `iamfish-extract:latest`) with `ScriptLanguageVersion=CSharp8_0`, `ScriptContentLevel=Level2`, and `ScriptExportMode=Decompiled`.
   - Storage strategy: because workspace/Docker root (`/dev/nvme0n1p2`) had ~42–44.4 GB free, `generated/unity_project` symlinks to `/mnt/svn/iamfish_unity_project` (378.9 GB free), keeping all extracted assets and decompiled game C# gitignored.
   - **Empirical Outcome (`generated/extraction-report.json`)**:
     - Exited `0` with `"Export : Finished post-export"` (`20,041` log lines, `0` errors).
     - Extracted **21** scenes (`Assets/Scenes/Game/Bootstrap.unity`, `Gold_{1,2,3}_Master.unity`, `Flying_{1,2,3}_Master.unity`, `Piranha_{1,2,3}_Master.unity`, `Puffer_{1,2,3}_Master.unity`, `Aquarium_Master.unity`, `SpaceShuttle_Master.unity`, `GameIntro.unity`, `Cut_scene_reunion.unity`, `DefaultLoadingScreen.unity`, `MainMenuEnvironment.unity`, `MapScene.unity`, `UIPanels.unity`) matching `EditorBuildSettings.asset`, `ProjectVersion.txt` (`m_EditorVersion: 2020.3.9f1`), `51` `.asmdef` files, and `5,808` initial `.cs` files.
3. **C# 8.0 Remediation, UPM Replacement & Platform Shims (`scripts/prepare_unity_project.py`)**:
   - **UPM Package & GUID Remapping (`generated/prepare-report.json`, `generated/upm-guid-map.json`)**:
     - Configured `Packages/manifest.json` with **20** official Unity `2020.3.9f1` UPM packages (incl. `com.unity.render-pipelines.high-definition@10.5.0`, `com.unity.burst@1.4.7`, `com.unity.cinemachine@2.6.4`, `com.unity.collections@0.15.0-preview.21`, `com.unity.inputsystem@1.0.2`, `com.unity.jobs@0.8.0-preview.23`, `com.unity.mathematics@1.2.1`, `com.unity.memoryprofiler@0.2.9-preview.3`, `com.unity.nuget.newtonsoft-json@2.0.0`, `com.unity.polybrush@1.0.2`, `com.unity.postprocessing@3.1.0`, `com.unity.probuilder@4.5.0`, `com.unity.subsystemregistration@1.1.0`, `com.unity.terrain-tools@3.0.2-preview.3`, `com.unity.textmeshpro@3.0.6`, `com.unity.timeline@1.4.8`, `com.unity.ugui@1.0.0`, `com.unity.visualeffectgraph@10.5.0`, `com.unity.xr.legacyinputhelpers@2.1.7`, `com.unity.xr.management@4.0.5`) and **31** built-in modules (`51` total dependencies).
     - Remapped **114** unique UPM `m_Script` GUIDs (**14,534** references across **642** YAML files) to official UPM `.cs.meta` GUIDs, and removed **31** UPM-replaced script directories + **5** unused optional directories (`Autodesk.Fbx`, `FbxBuildTestAssets`, `System.Runtime.CompilerServices.Unsafe`, `Unity.Formats.Alembic.Runtime`, `Unity.Formats.Fbx.Runtime`).
     - Retained **16** script directories: **15** cross-platform/Editor-active directories (**2,983** `.cs` files across Tier 1, middleware, and guarded telemetry) + **1** Windows-only directory (`Rewired_Windows`, **393** `.cs` files) = **3,376** total retained `.cs` files (`0` C# > 8.0 file-scoped namespaces, `global using`, `record`, or raw string literals).
     - **3** pre-existing unresolved `m_Script` GUIDs remain across `Assets/` (`ef4defbfc9a3e4cd4668b6651fa1239d`, `554464af1205ce4d7a0bcaedb22f0356`, `29cbc25e15b0c220b4dfd07439ba9de0` — non-retained / non-UPM missing scripts from original game build).
   - **Assembly Definitions, Decompilation Fixes & Portability Guards**:
     - Configured `.asmdef` files (`allowUnsafeCode: true` where required; `Rewired_Windows.asmdef` restricted to `["WindowsStandalone64", "WindowsStandalone32"]`, excluding `"Editor"`; `IAF.Plugins` decoupled from `Rewired_Windows` via reflection in `IAF.Plugins/Rewired/Utils/ExternalTools.cs`).
     - Fixed `Rewired_Core` obfuscated-IL / C# 8.0 defects and residual ILSpy artifacts without breaking `.cs.meta` GUIDs.
     - Added clean shims and `#if` guards: `LocalPlatform : IPlatform` + `PlatformService` / `SteamManager` / `SteamPlatform` / `Bootstrap` / `IAF.Plugins/Steamworks` (`!DISABLESTEAMWORKS && (UNITY_STANDALONE || STEAMWORKS_NET)`), `TelemetryService` (`TELEMETRY_ENABLED` disabled), `FallbackGraphicsSettings : IGraphicsSettings` + `PCGraphicsSettings` (`#if UNITY_STANDALONE_WIN`), `TransitionHelper` / `ReflectionTools` (`#if UNITY_EDITOR`), `Bossa/RuntimeProcessRunner` (`#if UNITY_STANDALONE || UNITY_EDITOR`), and `IAF.Wwise/AkBasePathGetter` Android `StreamingAssets` path guard.
4. **Dual-Gate Unity `2020.3.9f1` Compilation Verification (`scripts/verify_unity_compile.py`)**:
   - **Gate A — Offline Unity `2020.3.9f1` Roslyn (`unity_csc.sh`) C# 8.0 Pre-Gate**:
     - Compiles `BuiltInPackages/com.unity.ugui` (`UnityEngine.UI`, `UnityEditor.UI`) and all Linux-Editor-active `.asmdef` + `Assembly-CSharp` targets inside `iamfish-unity:2020.3.9f1` (`docker-dev`) with `-langversion:8.0`, Unity `2020.3.9f1` preprocessor `#define`s, container `Managed/` + `NetStandard` DLLs, and read-only UPM `-r:` references.
     - **Empirical Result (`generated/unity-compile-report.json`)**: **PASSED** — **17/17** active assemblies compiled (`1` platform-skipped: `Rewired_Windows`), **0** compiler errors (`3,082` warnings, `10.43s`), log at `generated/logs/unity_roslyn_check.log`.
   - **Gate B — Official Unity `2020.3.9f1` Editor Batchmode Gate**:
     - Runs `/opt/unity/Editor/Unity -batchmode -nographics -quit -projectPath ...` inside `iamfish-unity:2020.3.9f1` using `.ulf` (`UNITY_LICENSE_FILE` / `--license-file`) or `UNITY_USERNAME` + `UNITY_PASSWORD` (+ optional `UNITY_SERIAL`).
     - **Empirical Result (`generated/unity-compile-report.json`)**: **`BLOCKED_NO_LICENSE`** — no `.ulf` license or Unity credentials exist on the host; generated `generated/logs/Unity_v2020.3.9f1.alf` (`901` bytes) for manual activation at `https://license.unity3d.com/manual`. Gate A does **not** substitute for Gate B.

### Phase 2: Android `arm64-v8a` IL2CPP `.apk` Build & Emulator Validation (Pending)
1. **Unblock Gate B**: Activate Unity `2020.3.9f1` via `.ulf` or credentials and confirm clean Unity Editor batchmode import + compilation (`unity_editor_exit_code == 0`, `unity_editor_cs_errors == 0`).
2. **Android Native Plugins & Input/Audio**:
   - Disable `Rewired_Windows.dll` / `Rewired_DirectInput.dll`; configure Rewired Android (`AndroidUnityInputHelper`) and touch/gamepad bindings.
   - Integrate Android Wwise native libraries (`libAkSoundEngine.so` + Android bank loading via `UnityWebRequest`/extracted `persistentDataPath`) or audio stub for initial boot.
   - Allow Unity `2020.3.9f1` + `com.unity.burst` to AOT-compile Burst jobs for `arm64-v8a`.
3. **Render Pipeline & Asset Footprint**:
   - Validate HDRP `10.5.0` on Android Vulkan (`arm64-v8a`) or migrate shaders, materials, and custom water passes (`Liquid`, `VehicleWaterSurface`, `WaterDepthPrePass`, `TranslucentShadowRenderer`) to **URP**; apply ASTC texture and Vorbis/ADPCM audio compression.
4. **Android Build & Docker Emulator Boot**:
   - Build Android `arm64-v8a` (IL2CPP) `.apk` and verify boot to `Bootstrap` / main menu / first level inside `docker/Dockerfile.android` (`Xvfb` + `/dev/kvm`).

## 3. Acceptance Criteria

### Phase 1: Extraction, Repo Hygiene & Unity `2020.3.9f1` C# Compilation
- [x] `AssetRipper 2.0.0` (`scripts/extract_unity_project.py`) extracts `Assets/`, `ProjectSettings/`, `Packages/`, and all **21** scenes (`Bootstrap`, `Gold_*`, `Flying_*`, `Piranha_*`, `Puffer_*`, `Aquarium_Master`, `SpaceShuttle_Master`, `GameIntro`, `Cut_scene_reunion`, menus/loading) into gitignored `generated/unity_project/` (`-> /mnt/svn/iamfish_unity_project`) with zero fatal errors (`generated/extraction-report.json`).
- [x] `scripts/prepare_unity_project.py` remaps UPM `m_Script` GUIDs (`114` scripts / `14,534` YAML refs across `642` files), configures `Packages/manifest.json` (`20` UPM packages + `31` modules), cleans UPM/unused dirs (`3,376` retained `.cs` files across `16` dirs), applies `LocalPlatform`/`FallbackGraphicsSettings`/platform `#if` guards, and leaves `git status` clean of extracted assets, binaries, game `.cs`, and secrets (`generated/prepare-report.json`).
- [x] Gate A offline Roslyn C# 8.0 pre-gate (`scripts/verify_unity_compile.py` inside `iamfish-unity:2020.3.9f1`) compiles all **17/17** Linux-Editor-active assemblies (`UnityEngine.UI`, `UnityEditor.UI`, `14` `.asmdef`s, `Assembly-CSharp`; `Rewired_Windows` platform-skipped) with **0** compiler errors (`generated/unity-compile-report.json`).
- [ ] **BLOCKED (`BLOCKED_NO_LICENSE` — requires Unity `.ulf` license or credentials to run Gate B)**: Reconstructed Unity project opens in Unity `2020.3.9f1` Editor (`iamfish-unity:2020.3.9f1` `-batchmode -nographics -quit`) and concludes compilation with `unity_editor_exit_code == 0` and `unity_editor_cs_errors == 0`. (`generated/logs/Unity_v2020.3.9f1.alf` generated for manual activation at `https://license.unity3d.com/manual`.)

### Phase 2: Android `arm64-v8a` IL2CPP Build & Emulator Validation (Pending)
- [ ] Android `arm64-v8a` (IL2CPP) `.apk` builds cleanly from Unity `2020.3.9f1`.
- [ ] Built `.apk` boots to the main menu / first scene (`Bootstrap` / `Gold_1_Master`) inside the Docker Android Emulator (`docker/Dockerfile.android`, headless `Xvfb` + `/dev/kvm`) without crashing on missing native symbols.

## 4. Edge Cases
- **Unlicensed CI/Container Unity Editor**: `unity_csc.sh` (Gate A) validates C# 8.0 syntax, `.asmdef` dependency edges, and type bindings offline, but does not run Unity's asset/shader importer, UPM package resolver, or serialization checks; Gate B remains mandatory once a `.ulf` or Unity credentials are supplied.
- **AssetRipper `2.0.0` Web API & Bind-Mounts**: `AssetRipper.GUI.Free --headless` binds `127.0.0.1`, exports into `<out>/ExportedProject/`, resets omitted checkbox fields on `/Settings/Update`, and calls `Directory.Delete(path, true)` (failing with `EBUSY` on a Docker bind-mount root); `scripts/extract_unity_project.py` handles all of these constraints automatically.
- **Pre-existing Unresolved GUIDs**: **3** `m_Script` GUIDs (`ef4defbfc9a3e4cd4668b6651fa1239d`, `554464af1205ce4d7a0bcaedb22f0356`, `29cbc25e15b0c220b4dfd07439ba9de0`) have no matching script in the extracted/UPM set and should be audited when Gate B opens the scenes in the Unity Editor.
- **Shader Stripping / HDRP Compute**: Android devices without Vulkan compute or Switch GLES paths will fail HDRP compute shaders unless migrated to URP in Phase 2.
- **Large Asset Footprint**: `IAmFish_Data` is ~9.8 GB; ASTC texture and Vorbis audio compression settings are required in Phase 2 for practical `.apk` size.

## 5. Out of Scope
- Committing extracted assets, decompiled game C# source, `.exe`/`.dll`, `.ulf` licenses, `.env`, `.apk`, or `.nro` binaries to git.
- Recompiling `UnityPlayer.dll` (`x86_64`) to C.
- Nintendo Switch `.nro` `bionic`/`egl` shim implementation (to be specified in a subsequent spec once Android IL2CPP ARM64 output is validated).
