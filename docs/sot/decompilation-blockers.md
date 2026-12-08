# Decompilation Scope & Blocker Inventory — *I Am Fish*

Empirical findings from the initial managed decompilation and static blocker inventory pass over `original/I Am Fish/`, synthesized from `generated/decompilation-report.json` and `generated/blocker-inventory.json` (both gitignored under `generated/`).

See also: [Game Stack & Technical Inventory](game-stack.md), [Architecture](architecture.md), [ADR 0002](../adr/0002-unity-project-reconstruction-strategy.md), and [Unity Project Extraction & Android Build Spec](../specs/unity-extraction-android/spec.md).

---

## 1. Decompilation Scope & Deferral Rationale

### 1.1 Three-Tier Managed Assembly Scope (`IAmFish_Data/Managed/`)
`original/I Am Fish/IAmFish_Data/Managed/` contains **155 DLLs** total (`ScriptingAssemblies.json` indexes **116** runtime assemblies: **65** `type: 2` `UnityEngine*.dll` engine modules and **51** `type: 16` game/middleware/package assemblies; the remaining **39** are Mono BCL/framework DLLs such as `mscorlib.dll`, `netstandard.dll`, `System.*.dll`, and `Mono.*.dll`).

| Tier | Scope | Tooling | Count | Purpose |
|---|---|---|---|---|
| **Tier 1** | Core game & studio assemblies (`DEFAULT_ASSEMBLIES`) | `tools/decompile_managed.py` (`ilspycmd 11.1.0.9782`) | **7** | Full `.csproj` + `.cs` recovery of gameplay, studio framework, plugin wrappers, Wwise, SDF/utils, and third-party shims. |
| **Tier 2** | Middleware, native-wrapper & render-pipeline assemblies | `scripts/decompile_all_managed.py` -> `tools/decompile_managed.py` | **20** | Full `.csproj` + `.cs` recovery of input (`Rewired_*`, `Unity.InputSystem`), telemetry, Alembic/FBX, Burst, vegetation/terrain/geometry, and HDRP/VFX/PostProcessing. |
| **Tier 3** | Remaining `type: 16` package assemblies (`Cinemachine`, `Unity.Collections`, `Unity.Jobs`, `Unity.Mathematics`, `Unity.ProBuilder*`, `Unity.TextMeshPro`, `Unity.Timeline`, `Newtonsoft.Json`, `UnityEngine.UI`, etc.) + 65 `type: 2` Unity modules + 39 BCL DLLs | `scripts/decompile_all_managed.py` (`ilspycmd --dump-table ImplMap` + `ModuleRef` scan) | **24** `type: 16` scanned (plus 104 engine/BCL excluded) | Excluded from full `.cs` emission to avoid redundant Unity/BCL noise; **100% of the 24 `type: 16` assemblies** were scanned at the ECMA-335 metadata level to verify zero unrecorded `[DllImport]` / P/Invoke dependencies. |

### 1.2 Explicit Deferral of `AssetRipper` (`docker/Dockerfile.extract`)
Full `AssetRipper 2.0.0` extraction of `original/I Am Fish/IAmFish_Data/` (scenes `level0`–`level20`, prefabs, shaders, materials, meshes, textures, `ProjectSettings/`) is **explicitly deferred** to the Unity project reconstruction execution phase in [the Unity Extraction & Android Spec](../specs/unity-extraction-android/spec.md):

1. **Docker & Disk-Space Constraints**: The `iamfish-extract` image (`docker/Dockerfile.extract`) is not yet built on the host (`docker-dev`), and `original/I Am Fish/` is **~11 GB** (`IAmFish_Data/` is **~9.8 GB** packed). Unpacking Unity assets typically expands 1.5–3x (**15–30+ GB**), which would pressure the observed host headroom (**45 GB** free on `/dev/sda1`, **43 GB** free on Docker root `/`).
2. **Managed & Native Observability**: All C# compilation errors, C# language-version mismatches, native `x86_64` P/Invoke surfaces, SDK integrations, OS/threading hazards, and HDRP/compute/middleware code references are completely observable from `Managed/`, `Plugins/x86_64/`, and host-readable `IAmFish_Data/` metadata using `ilspycmd` on the host.
3. **Details Pending `AssetRipper` Extraction**: The following asset-level questions cannot be answered from managed CIL alone and remain queued for the `AssetRipper` pass:
   - Exact shader variant counts, ShaderGraph / HDRP custom pass assets, and material GUID bindings across `level0`–`level20`.
   - Whether `AlembicStreamPlayer` (`Unity.Formats.Alembic.Runtime.dll`), `FbxPrefab`, `TerrainToMesh`, `ZFTrack`, or `VisualEffect` components are actually instantiated inside scene/prefab YAML despite having zero or minimal direct `Assembly-CSharp.dll` script references.
   - Texture compression formats, mesh vertex budgets, and per-level memory footprints required for Android `.apk` sizing and Switch ~3.28–3.5 GB RAM budgeting.

---

## 2. Extracted Counts, Failure Status & Metadata Findings

### 2.1 Decompilation Run Summary (`generated/decompilation-report.json`)
All **27** Tier 1 + Tier 2 assemblies decompiled cleanly with `exit_code == 0`, zero inline decompiler error markers (`ICSharpCode.Decompiler`, `Error decompiling`, `// IL_`, `// Method not decompiled`), and zero quarantined assemblies in `generated/decompiled_cs_partial/`.

| Assembly | Tier | DLL Size (B) | `.cs` Files | Total `.cs` Bytes | Status |
|---|---:|---:|---:|---:|---|
| `Assembly-CSharp.dll` | 1 | 1,160,192 | 765 | 1,833,340 | `ok` (exit `0`) |
| `Bossa.dll` | 1 | 107,008 | 100 | 125,357 | `ok` (exit `0`) |
| `IAF.Plugins.dll` | 1 | 1,522,688 | 916 | 2,821,361 | `ok` (exit `0`) |
| `IAF.Wwise.dll` | 1 | 332,288 | 208 | 609,699 | `ok` (exit `0`) |
| `IAF.Scripts.Utils.dll` | 1 | 42,496 | 52 | 56,573 | `ok` (exit `0`) |
| `IAF.Scripts.Utils.SDFr.dll` | 1 | 22,528 | 15 | 27,512 | `ok` (exit `0`) |
| `IAF.ThirdParty.dll` | 1 | 16,384 | 5 | 29,472 | `ok` (exit `0`) |
| `Rewired_Core.dll` | 2 | 2,404,352 | 530 | 7,858,097 | `ok` (exit `0`) |
| `Rewired_Windows.dll` | 2 | 954,368 | 394 | 2,043,898 | `ok` (exit `0`) |
| `Unity.InputSystem.dll` | 2 | 921,088 | 302 | 1,624,140 | `ok` (exit `0`) |
| `telemetry.dll` | 2 | 34,816 | 21 | 48,564 | `ok` (exit `0`) |
| `telemetry-analytics.dll` | 2 | 17,920 | 4 | 22,863 | `ok` (exit `0`) |
| `Unity.Formats.Alembic.Runtime.dll` | 2 | 85,504 | 81 | 117,727 | `ok` (exit `0`) |
| `Unity.Formats.Fbx.Runtime.dll` | 2 | 5,632 | 4 | 2,010 | `ok` (exit `0`) |
| `Autodesk.Fbx.dll` | 2 | 3,072 | 1 | 130 | `ok` (exit `0`) |
| `AwesomeTechnologies.VegetationStudioPro.Runtime.dll` | 2 | 430,592 | 328 | 1,011,019 | `ok` (exit `0`) |
| `AwesomeTechnologies.TouchReactSystemPro.Runtime.dll` | 2 | 16,896 | 7 | 22,847 | `ok` (exit `0`) |
| `VacuumShaders.TerrainToMesh.dll` | 2 | 29,184 | 5 | 51,323 | `ok` (exit `0`) |
| `ZFTrack.dll` | 2 | 48,128 | 13 | 61,592 | `ok` (exit `0`) |
| `clipper_library.dll` | 2 | 55,296 | 27 | 115,265 | `ok` (exit `0`) |
| `Unity.Burst.dll` | 2 | 163,328 | 27 | 309,073 | `ok` (exit `0`) |
| `Unity.Burst.Unsafe.dll` | 2 | 5,632 | 3 | 9,095 | `ok` (exit `0`) |
| `Unity.RenderPipelines.HighDefinition.Runtime.dll` | 2 | 2,372,096 | 478 | 4,048,658 | `ok` (exit `0`) |
| `Unity.RenderPipelines.HighDefinition.Config.Runtime.dll` | 2 | 5,120 | 6 | 2,277 | `ok` (exit `0`) |
| `Unity.RenderPipelines.Core.Runtime.dll` | 2 | 219,136 | 196 | 377,634 | `ok` (exit `0`) |
| `Unity.Postprocessing.Runtime.dll` | 2 | 147,968 | 100 | 269,632 | `ok` (exit `0`) |
| `Unity.VisualEffectGraph.Runtime.dll` | 2 | 46,592 | 41 | 63,102 | `ok` (exit `0`) |
| **Total (Tier 1 + Tier 2)** | **1–2** | **11,170,304** | **4,629** | **23,562,260** | **27/27 `ok`, 0 error markers** |

- **Tier 3 `ImplMap` Safety Scan**: All **24** Tier 3 `type: 16` assemblies scanned with `0` scan errors, `0` `ImplMap` rows, and `0` `[DllImport]` targets.
- **Note on `stderr`**: Every `ilspycmd` run emitted only the non-fatal tool version notice (`11.1.0.9782` vs `11.2.0.10050`), captured in `generated/logs/<AssemblyStem>.log`.

### 2.2 Host-Readable `IAmFish_Data/` Metadata
- **`ScriptingAssemblies.json`**: 116 entries (65 `type: 2` Unity engine modules + 51 `type: 16` game/middleware/package assemblies).
- **`RuntimeInitializeOnLoads.json`**: 17 boot-time hooks, including `SRDebugger.AutoInitialize` (`OnLoadBeforeScene`, `OnLoad`), `UnityEngine.InputSystem.InputSystem.RunInitializeInPlayer`, `Cinemachine.*` (6 hooks), `UnityEngine.XR.Management.XRGeneralSettings` (2 hooks), `Bossa.NoticeKeys.Init`, `Unity.MemoryProfiler.MetadataInjector.PlayerInitMetadata`, `UnityEngine.Rendering.HighDefinition.HDRuntimeReflectionSystem.Initialize`, `XRSystem.XRSystemInit`, `UnityEngine.Rendering.DebugUpdater.RuntimeInit`, and `Rewired.Platforms.Android.AndroidUnityInputHelper.Initialize`.
- **`boot.config`**: `gfx-enable-gfx-jobs=1`, `gfx-enable-native-gfx-jobs=1`, `wait-for-native-debugger=0`, `hdr-display-enabled=0`, `gc-max-time-slice=3`, `single-instance=`.
- **`Plugins/Steamworks.NET.txt`**: Steamworks.NET `14.0.0`, Steamworks SDK `1.48`, Steam API DLL `05.69.73.98`.
- **`Plugins/x86_64/lib_burst_generated.txt`**: Burst LLVM 10 COFF build (`--platform=Windows --backend=burst-llvm-10 --target=X64_SSE2 --float-precision=Standard`, 270 compilation defines).
- **`StreamingAssets/VersionInfo/`**: `commitHash.txt` (`4d5f1be1 release-curve-v-1-1-1 0 129163 12347`), `lastBuildTime.txt` (`09/09/2021 17:28:05.82`), `defaultScenes.txt` (`Assets/Scenes/TargetRenderHDRP.unity,Assets/ThirdParty/DinosPerf/t_perfrep.unity`), `configSettings.txt` (`false true true false`), `buildScenes.txt` (empty).
- **`StreamingAssets/telemetry/config.json`**: `AWS-Analytics` listener (`telemetry/analytics`), `MaxResponseTime: 1000`, `EventAllocationPool: 1024`, `UserDataFile: "telemetry/user.json"`.
- **`StreamingAssets/Audio/GeneratedSoundBanks/`**: **106** files totaling **447,588,620 bytes (~426.9 MiB)** (`Windows/` contains **105** files / **447,518,699 bytes**: `22` `.bnk` = 411,906,205 B, `37` `.wem` = 33,768,786 B, `24` `.xml` = 1,324,487 B, `22` `.txt` = 519,221 B; plus `Wwise_IDs.h` = 69,921 B in `GeneratedSoundBanks/`).

---

## 3. Compilation & Portability Blocker Inventory

Every category below separates **Unity `2020.3.9f1` Compilation Blockers** (must be fixed before the reconstructed project compiles in the Editor), **Android `arm64-v8a` IL2CPP Portability Blockers** (must be fixed/adapted for the primary Android target), and **Downstream Nintendo Switch (`.nro` / Horizon OS) Portability Blockers** (governed by [Game Stack §8](game-stack.md#8-nintendo-switch-hardware--os-limits)).

### Category 1: Decompilation & C# Language-Version Artifacts
- **Target Compiler Mismatch (Unity `2020.3.9f1` Compilation Blocker)**: `ilspycmd 11.1.0.9782` defaults to `-lv Latest`, emitting C# 10/11/12 constructs that Unity `2020.3.9f1`'s Roslyn **C# 8.0** compiler rejects:
  - **File-scoped namespaces (`C# 10.0`)**: **3,572** files across 26 of 27 decompiled assemblies (all except `Autodesk.Fbx.dll`), e.g. `generated/decompiled_cs/Assembly-CSharp/Code.Audio/UnderwaterState.cs`.
  - **Primary constructors on types (`C# 12.0`)**: **118** matches across **105** files in 10 assemblies (`IAF.Plugins.dll`: 56, `Assembly-CSharp.dll`: 13, `Rewired_Core.dll`: 10, `Rewired_Windows.dll`: 10, `Unity.InputSystem.dll`: 8, `Unity.RenderPipelines.HighDefinition.Runtime.dll`: 8, `Unity.Formats.Alembic.Runtime.dll`: 7, `AwesomeTechnologies.VegetationStudioPro.Runtime.dll`: 3, `Unity.Burst.dll`: 2, `Bossa.dll`: 1), e.g. `Gerstner.Wave`, `IAF.Feedback.FeedbackService.Payload`, `PCGraphicsSettings.POINTSTRUCT`, `SurfaceSimPosition`, `SurfaceSimVelocity`, `VoiceoverService.VoiceOverEntry`, `Bossa/TransformValues.cs`, `Steamworks.AccountID_t`.
  - **Unsigned right-shift operator `>>>` (`C# 11.0`)**: **4** matches across 4 files (`Unity.InputSystem/.../MemoryHelpers.cs`, `AwesomeTechnologies.VegetationStudioPro.Runtime/.../Int128.cs`, `clipper_library/ClipperLib/Int128.cs`, `Unity.Burst/.../X86.cs`).
  - **Verified Mitigation (`-lv CSharp8_0`)**: Running a live `ilspycmd -lv CSharp8_0` differential pass over all 7 Tier 1 assemblies (**2,061** `.cs` files) succeeded with `exit_code == 0` for all 7 assemblies and showed **578** identical files, **1,417** namespace-syntax-only diffs, and **66** non-namespace syntax diffs (`IAF.Plugins.dll`: 55, `Assembly-CSharp.dll`: 9, `Bossa.dll`: 1, `IAF.Scripts.Utils.dll`: 1). Re-decompiling into the Unity workspace with `-lv CSharp8_0` eliminates the C# > 8.0 blocker class in one pass.
- **`unsafe` / `fixed` Blocks (Unity `2020.3.9f1` Compilation Blocker)**: **1,557** matches across **179** files (`Rewired_Windows.dll`: 547, `Unity.InputSystem.dll`: 512, `Unity.Burst.dll`: 366, `Unity.RenderPipelines.HighDefinition.Runtime.dll`: 71, `Unity.RenderPipelines.Core.Runtime.dll`: 34, `Unity.Burst.Unsafe.dll`: 14, `AwesomeTechnologies.VegetationStudioPro.Runtime.dll`: 8, `telemetry.dll`: 5). Any reconstructed assembly retaining `unsafe` code requires `allowUnsafeCode: true` in its `.asmdef` (or PlayerSettings `Allow 'unsafe' Code`).
- **Inline Decompiler Errors & Compiler-Generated Names**: **0** inline error markers (`ICSharpCode.Decompiler`, `Error decompiling`, `// IL_`, `// Method not decompiled`) and **0** residual `<>c__DisplayClass` / `d__` state-machine artifacts across all 4,629 files.

### Category 2: Steamworks (`steam_api64.dll`)
- **Unity Compilation & Android/Switch Portability Blocker**:
  - **Native PC Binaries**: `original/I Am Fish/IAmFish_Data/Plugins/x86_64/steam_api64.dll` (402,152 B), `steam_api64.cdx` (262,944 B), `steam_emu.ini` (2,651 B).
  - **Managed `[DllImport]` Surface**: **1,023** `steam_api64` declarations (`IAF.Plugins/Steamworks/NativeMethods.cs` [908] + `Rewired_Windows/xLlXABYyLtpBZGZosnUCeflvBcnb.cs` [115]), **115** `steam_api` declarations (`Rewired_Windows`), and **9** `sdkencryptedappticket64` declarations (`IAF.Plugins/Steamworks/NativeMethods.cs`).
  - **Hardcoded Game Coupling (`Assembly-CSharp.dll`, 35 matches; `IAF.Plugins.dll`, 479 matches)**:
    - `PlatformService.Initialise()` (`generated/decompiled_cs/Assembly-CSharp/PlatformService.cs`) unconditionally instantiates `_platform = new SteamPlatform();` with no platform abstraction switch.
    - `SteamPlatform` (`generated/decompiled_cs/Assembly-CSharp/SteamPlatform.cs`) hardcodes `STEAM_APPLICATION_ID = 1472560`, invokes `SteamFriends`, `SteamUserStats`, and `SteamApps`, and keys save file paths under `Application.persistentDataPath/SaveData/<GetUsername()>/` (falling back to `SaveData/_SaveData_<slot>.sav` when username is empty).
    - `IAmFish.Core.Bootstrap.Bootstrap.SetLocalizedImage()` (`generated/decompiled_cs/Assembly-CSharp/IAmFish.Core.Bootstrap/Bootstrap.cs`) directly queries `SteamManager.Initialized` / `SteamApps.GetCurrentGameLanguage()`.
  - **Remediation**: Implement an Android/Switch `LocalPlatform : IPlatform` (local save storage under `Application.persistentDataPath`, OS `CultureInfo` language detection, no-op achievements/rich-presence/overlay) selected in `PlatformService.Initialise()`, guard `Bootstrap` against missing `SteamManager`, and strip `Steamworks` / `steam_api64.dll` on non-Steam targets.

### Category 3: Rewired & Input (`Rewired_Core.dll`, `Rewired_Windows.dll`, `Rewired_DirectInput.dll`)
- **Unity Compilation & Android/Switch Portability Blocker**:
  - **Native PC Binary**: `Plugins/x86_64/Rewired_DirectInput.dll` (12,800 B).
  - **`Rewired_Windows.dll` (`510` `[DllImport]` declarations across 17 Windows/Steam libraries)**: `steam_api` (115), `steam_api64` (115), `user32.dll`/`User32.dll` (87), `Rewired_DirectInput` (52, e.g. `Rewired.Libraries.SharpDX.DirectInput/DirectInput.cs`), `kernel32.dll`/`Kernel32.dll`/`Kernel32` (43), `hid.dll` (28), `setupapi.dll` (17), `bthprops.cpl` (14), `xinput1_1`/`1_2`/`1_3`/`9_1_0` (8 each), `xinput1_4` (4), `msvcrt.dll` (3).
  - **`Rewired_Core.dll`**: Contains **110** P/Invokes (`SDL2`: 55, `libSDL2-2.0.so.0`: 55 in `generated/decompiled_cs/Rewired_Core/khKoCMFmEqTqMbBogGeOHIAKhUs.cs`) for Linux/desktop controller probing, and is obfuscated internally while exposing clean public `Rewired.*` APIs.
  - **Game Input Entrypoint**: `IAmFish.Input.RewiredInputSystem` (`generated/decompiled_cs/Assembly-CSharp/IAmFish.Input/RewiredInputSystem.cs`) and **43** `IAF.Plugins/Rewired.*` files (**271** total matches in Tier 1). Meanwhile, `Unity.InputSystem.dll` is present in `Managed/` and referenced by `Lean.Common/LeanHelper.cs` and `Lean.Common/LeanInput.cs` (`10` matches), and `RuntimeInitializeOnLoads.json` already registers `Rewired.Platforms.Android.AndroidUnityInputHelper.Initialize`.
  - **Remediation**: Exclude `Rewired_Windows.dll` and `Rewired_DirectInput.dll` from Android/Switch builds; configure Rewired's Android/Unity input backend (or replace `IInputSystem` with a `Unity.InputSystem` / touch-overlay implementation if Rewired's obfuscated editor/native assets cannot be reconstructed cleanly).

### Category 4: Wwise Audio (`IAF.Wwise.dll`, `Ak*.dll`, `StreamingAssets/Audio/`)
- **Android `arm64-v8a` & Switch Portability Blocker**:
  - **Native PC Plugins (`Plugins/x86_64/`)**: `AkSoundEngine.dll` (3,239,936 B), `AkWaapiClient.dll` (520,704 B), `AkStereoDelay.dll` (132,096 B), `AkGuitarDistortion.dll` (130,560 B), `AkPitchShifter.dll` (125,952 B).
  - **Managed `[DllImport("AkSoundEngine")]`**: **1,077** declarations in `generated/decompiled_cs/IAF.Wwise/AkSoundEnginePINVOKE.cs`. **0** managed WAAPI calls were found in Tier 1/2 (`AkWaapiClient.dll` is unused at runtime).
  - **Game Audio Surface**: **170** references across **58** `Assembly-CSharp.dll` files (`AkSoundEngine.PostEvent`, `SetState`, `SetRTPCValue`, etc., across `AudioEmitterSplineManager`, `FishController`, `FishMovementAudio`, `UnderwaterState`, `GameConfigurationService`, `VoiceoverService`, UI panels, and level triggers).
  - **Windows-Hardcoded Bank Path Resolution (`IAF.Wwise.dll`, 18 matches across 6 files)**:
    - `AkBasePathGetter.cs` (`generated/decompiled_cs/IAF.Wwise/AkBasePathGetter.cs`) sets `DefaultPlatformName = "Windows"` and checks `File.Exists(Path.Combine(text2, "Init.bnk"))` against `Application.streamingAssetsPath`, which fails on Android (`jar:file://` APK assets cannot be read via `System.IO.File`).
    - `AkCommonUserSettings.cs` probes `Path.Combine(Application.dataPath, "Plugins" + Path.DirectorySeparatorChar)`.
    - `StreamingAssets/Audio/GeneratedSoundBanks/` currently ships **only** `Windows/` (**105** files, **447,518,699 bytes**: 22 `.bnk`, 37 `.wem`, 24 `.xml`, 22 `.txt`, plus `Wwise_IDs.h` [69,921 B] at `GeneratedSoundBanks/Wwise_IDs.h` for **106** files / **447,588,620 bytes [~426.9 MiB]** total).
  - **Remediation**: Either (a) integrate the matching Wwise Android SDK (`libAkSoundEngine.so` + DSP plugins) and update `AkBasePathGetter` / `StreamingAssets` bank loading for Android APK paths (with `.bnk`/`.wem` re-packaging or bank extraction/copy to `persistentDataPath`), or (b) build an `AkSoundEngine` C# stub / Unity `AudioSource` bridge for initial Android boot validation before full audio restoration. Note the ~427 MiB bank footprint against Switch RAM limits.

### Category 5: Telemetry & Network Reporting (`telemetry.dll`, `telemetry-analytics.dll`, `StreamingAssets/telemetry/`)
- **Android / Switch Portability & Privacy Blocker**:
  - **Hardcoded Activation & Config Path**: `IAmFish.Core.Services.TelemetryService` (`generated/decompiled_cs/Assembly-CSharp/IAmFish.Core.Services/TelemetryService.cs`) defines `#define TELEMETRY_ENABLED`, checks `File.Exists(Path.Combine(Application.streamingAssetsPath, "telemetry/config.json"))` (fails on Android `jar:file://`), and emits `"Steam"` in `GameStarted`. Called from **64** sites across **27** `Assembly-CSharp.dll` files (`Shell.cs`, `AchievementService.cs`, `FishController.cs`, `LevelRunModel.cs`, etc.).
  - **External Network Endpoints & Threads**:
    - `telemetry.dll`: `Telemetry.Service` queries `http://ipinfo.io/geo` and sleeps `Thread.Sleep(_maxResponseTime)`; `Telemetry.NtpService` spawns a raw `new Thread(SyncNtpTime)` with `Thread.Sleep(10000)` (`10s`). `Telemetry.Events.GameStarted` reads `SystemInfo.deviceModel`.
    - `telemetry-analytics.dll`: `AWSAnalyticsListener` (`https://4nzws25sc9.execute-api.eu-west-1.amazonaws.com/KinesisProducer-approach1`, `https://1k4ky47q80.execute-api.eu-west-1.amazonaws.com/iamfish`) and `AnalyticsListener` (`https://pubsub.googleapis.com/v1/projects/`) using `System.Net.Http.HttpClient`.
    - `Assembly-CSharp.dll`: `IAF.Feedback.FeedbackService` (`https://europe-west1-telemetry-test-0.cloudfunctions.net/AddComment`), `SRDebugger.Internal.BugReportApi`/`SRDebugApi` (`http://srdebugger.stompyrobot.uk/...`), `AutoPerf.cs` (`http://77.68.110.100/bop/logrun.php?i2=`), and `WebServer.cs` (`http://127.0.0.1:8080/`).
  - **Remediation**: Strip `#define TELEMETRY_ENABLED` / make `TelemetryService` a clean no-op `IShellService`, remove `telemetry.dll` and `telemetry-analytics.dll` (or guard behind a disabled flag), and strip `SRDebugger` / `AutoPerf` / `WebServer` debug endpoints from release port builds.

### Category 6: Alembic & FBX (`Unity.Formats.Alembic.Runtime.dll`, `abci.dll`, `Autodesk.Fbx.dll`)
- **Android / Switch Portability Blocker**:
  - **Native PC Plugin**: `Plugins/x86_64/abci.dll` (4,651,008 B).
  - **Managed `[DllImport("abci")]`**: **85** declarations in `generated/decompiled_cs/Unity.Formats.Alembic.Runtime/UnityEngine.Formats.Alembic.Sdk/NativeMethods.cs`, plus `AlembicStreamPlayer`, `AbcAPI`, `AlembicShotAsset`, `AlembicShotPlayable`, and `AlembicRecorder` (**9** hits across 5 files; `Unity.Formats.Fbx.Runtime.dll` adds **3** `FbxPrefab`/`HandleUpdate`/`StringPair` hits).
  - **Tier 1 C# Usage**: **0** direct code references in `Assembly-CSharp.dll` or other Tier 1 assemblies.
  - **Pending AssetRipper Check**: Because `AlembicStreamPlayer` and `AlembicShotAsset` can be attached directly as scene/Timeline components without C# caller scripts, `AssetRipper` extraction must verify whether any level/cutscene references Alembic `.abc` caches.
  - **Remediation**: Disable or omit `abci.dll` / `Autodesk.Fbx.dll` for initial Android bring-up; if any cutscene uses `AlembicStreamPlayer`, either bake to skeletal/blendshape meshes or integrate an Android `arm64-v8a` `libabci.so`.

### Category 7: Unity Burst & Jobs (`Unity.Burst.dll`, `Unity.Burst.Unsafe.dll`, `lib_burst_generated.dll`)
- **Android `arm64-v8a` & Switch Portability Blocker**:
  - **Native PC Artifact**: `Plugins/x86_64/lib_burst_generated.dll` (290,816 B, compiled for `--platform=Windows --target=X64_SSE2` per `lib_burst_generated.txt`).
  - **`[BurstCompile]` & `Unity.Jobs` Usage**:
    - **99** `[BurstCompile]` / `BurstRuntime` matches across **77** files: `Assembly-CSharp.dll` (**3** core water physics jobs: `SurfaceSimPosition`, `SurfaceSimVelocity`, `WaterForcesService.ComputeWaterForcesJob`), `IAF.Scripts.Utils.SDFr.dll` (**5** in `SDFr.SDFVolume`), `AwesomeTechnologies.VegetationStudioPro.Runtime.dll` (**74** culling/terrain/mask jobs), and `Unity.Burst.dll` (**17**).
    - **297** `Unity.Jobs` matches across **96** files (`AwesomeTechnologies.VegetationStudioPro.Runtime.dll`: 269, `Assembly-CSharp.dll`: 16 including `GerstnerDebug` and `VehicularWaterSim`, `IAF.Scripts.Utils.SDFr.dll`: 11, `Unity.Burst.dll`: 1).
    - **0** user-code references to `Unity.Burst.Unsafe` in Tier 1/2.
  - **Portability Impact**:
    - **Android (`arm64-v8a`, IL2CPP)**: Compatible — Unity `2020.3.9f1` + `com.unity.burst` recompiles `[BurstCompile]` jobs AOT for `arm64-v8a` automatically once `lib_burst_generated.dll` (`x86_64`) is excluded. Note that `Unity.Burst/.../X86.cs` triggers `unsafe` + C# 11 `>>>` if decompiled directly; install the official `com.unity.burst` UPM package instead of compiling decompiled Burst internals.
    - **Nintendo Switch (Horizon OS)**: Retail Switch exposes only **3 CPU cores** to games (cores 0–2) with cooperative scheduling. VegetationStudioPro's **74** `[BurstCompile]` jobs + water simulation jobs must cap `JobsUtility.JobWorkerCount` to **2–3 workers** to avoid starving the main/render threads.

### Category 8: HDRP, Shaders, VFX & Terrain/Vegetation Middleware
- **Primary Android (`arm64-v8a`) & Switch Portability Blocker**:
  - **HDRP Core Coupling (`150` Tier 1 references across `25` files)**:
    - `GraphicsService.cs` (`generated/decompiled_cs/Assembly-CSharp/GraphicsService.cs`) unconditionally instantiates `_graphicsSettings = new PCGraphicsSettings();` (ignoring `XboxGraphicsSettings.cs`) and binds `HDAdditionalCameraData`, `FrameSettings`, `FrameSettingsOverrideMask`, and `VolumeManager`.
    - Custom water, liquid, and shadow passes directly subclass or import `UnityEngine.Rendering.HighDefinition` (`CustomPass` in `Liquid.cs`, `PostWaterTransparentFX.cs`, `PreWaterTransparentFX.cs`, `VehicleWaterSurface.cs`; `WaterDepthPrePass.cs`, `WaterForcesService.cs` calling `Shader.Find("HDRP/Lit")`, `TranslucentShadowManager.cs`, `TranslucentShadowRenderer.cs`, `CutsceneCameraFX.cs`, `WaterMaps.cs`, `WaterIntersectionMask.cs`), plus `IAF.Scripts.Utils/VolumeHack.cs`.
  - **Compute Shaders, `ComputeBuffer` & `CommandBuffer` (`88` matches across `26` files)**:
    - `Assembly-CSharp.dll` (**64** hits across **18** files): `VehicularWater`, `VehicularWaterArbitrary`, `VehicularWaterSim`, `WaterDepthPrePass`, `WaterIntersectionMask`, `MeshVolumeArbitrary`, `FloatBlur`, `InterpolateWaterTextures`, `ComputeShaderExtensions`, and `sc.terrain.proceduralpainter` (`Shader.Find("Hidden/TerrainPainter/Modifier")`).
    - `IAF.Plugins.dll` (**18** hits across **5** files): `VoxelSystem` (`GPUVoxelizer`, `GPUVoxelData`, `Kernel`) and `FluffyUnderware.Curvy` (`CurvyGLRenderer`, `CurvyUtility`).
    - `IAF.Scripts.Utils.SDFr.dll` (**6** hits across **3** files): `SDFBaker`, `AVolumePreview`, `VolumeComputeMethods`.
  - **VFX Graph (`25` matches across `7` `Assembly-CSharp.dll` files)**: `CarVisuals`, `EmitOnRigidbodyMove`, `GameEffectEnableAutoDisable`, `Checkpoint`, `PlayVisualEffect`, `StopVisualEffect`, `VisualsAreaTrigger` use `UnityEngine.VFX.VisualEffect`.
  - **Terrain / Vegetation / Geometry Middleware**:
    - `AwesomeTechnologies.VegetationStudioPro.Runtime.dll` (328 files) + `AwesomeTechnologies.TouchReactSystemPro.Runtime.dll` (7 files) have **8** direct hits in `Assembly-CSharp.dll` (`sc.terrain.proceduralpainter/TerrainPainter.cs` + demo/MapMagic classes).
    - `VacuumShaders.TerrainToMesh.dll` (5 files), `ZFTrack.dll` (13 files), and `clipper_library.dll` (27 files) have **0** direct `Assembly-CSharp.dll` references (scene/prefab serialization pending `AssetRipper`).
  - **Portability Impact**:
    - **Android**: HDRP does **not** support OpenGL ES 3.x and requires **Vulkan** + compute shaders (`Shader.Find("HDRP/Lit")`, `CustomPass`, `VoxelSystem`, `SDFr`). Even on Vulkan-capable Android devices, HDRP mobile bandwidth/compute costs are heavy; if Vulkan validation fails or frame-times are unviable, water/custom passes (`Liquid`, `VehicleWaterSurface`, `WaterDepthPrePass`, `TranslucentShadowRenderer`) must be ported to **URP (`ScriptableRenderFeature`)**.
    - **Nintendo Switch**: Tegra X1 Maxwell (256 CUDA cores) cannot sustain desktop HDRP passes or heavy compute-based voxelization/SSR/SSAO within thermal/RAM budgets; URP migration with simplified water shaders is required downstream.

### Category 9: Other Unity / Windows / OS / Threading Incompatibilities
Summarizing the remaining cross-cutting defects from `generated/blocker-inventory.json` (`2,705` total `[DllImport]` declarations across `22` native library targets in Tier 1+2):

1. **Direct Win32 P/Invokes in Game Code (`Assembly-CSharp.dll`)**:
   - `PCGraphicsSettings.cs` declares **6** `user32.dll`/`User32.dll` P/Invokes (`MoveWindow`, `GetActiveWindow`, `GetWindowRect`, `EnumDisplayMonitors`, `GetMonitorInfo`, `MonitorFromPoint`) for multi-monitor window placement. Must be guarded (`#if UNITY_STANDALONE_WIN`) or replaced by a mobile `IGraphicsSettings` implementation.
2. **Win32/Desktop BCL & OS APIs**:
   - `IAF.Plugins/Steamworks/InteropHelp.cs` imports `Microsoft.Win32.SafeHandles`.
   - `Bossa/RuntimeProcessRunner.cs` instantiates `System.Diagnostics.Process` (`new Process`), which is unsupported on Android sandboxes and Nintendo Switch Horizon OS.
   - `Managed/` ships 9 desktop-oriented BCL assemblies (`Accessibility.dll`, `Mono.Data.Sqlite.dll`, `Mono.Posix.dll`, `Mono.Security.dll`, `Mono.WebBrowser.dll`, `Novell.Directory.Ldap.dll`, `System.Drawing.Design.dll`, `System.Drawing.dll`, `System.Windows.Forms.dll`), though **0** references to `Mono.*`, `Novell.*`, `System.Windows.Forms`, or `System.Drawing` were found in Tier 1/2 code.
3. **Unguarded `UnityEditor` Namespaces & Reflection Strings**:
   - `Unity.RenderPipelines.HighDefinition.Runtime.dll` contains **17** files under `namespace UnityEditor.Rendering.HighDefinition;` (material/surface enums baked into the runtime DLL by HDRP 10.x). Use official Unity UPM packages (`com.unity.render-pipelines.high-definition` / `core`) rather than importing decompiled HDRP C#.
   - **13** unguarded `UnityEditor` reflection/attribute strings exist across `Bossa.dll` (`PlatformSpecificFactory.cs`, `TransitionHelper.cs` calling `Type.GetType("UnityEditor.GameView,UnityEditor")`), `Rewired_Core.dll` (`ReInput.cs`), `Unity.RenderPipelines.HighDefinition.Runtime.dll` (`HDRPCameraBinder.cs`), and `Unity.VisualEffectGraph.Runtime.dll` (9 `[VFXPropertyBinding]` attributes).
4. **Android `StreamingAssets` & `Application.dataPath` File I/O Hazards**:
   - **4** files (`Assembly-CSharp/IAmFish.Core.Services/TelemetryService.cs`, `IAF.Scripts.Utils/VersioningUtil.cs`, `IAF.Wwise/AkBasePathGetter.cs`, `Unity.Formats.Alembic.Runtime/.../AlembicStreamDescriptor.cs`) call `File.Exists` / `File.ReadAllText` directly on `Path.Combine(Application.streamingAssetsPath, ...)`. On Android, `Application.streamingAssetsPath` is a `jar:file://` APK URI, so `System.IO.File` always fails unless migrated to `UnityWebRequest` or `BetterStreamingAssets`.
   - **2** files (`IAF.Plugins/.../PathSelectorAttribute.cs`, `IAF.Wwise/AkCommonUserSettings.cs`) reference `Application.dataPath` (`Plugins/`).
5. **Threading & Switch Cooperative Scheduling Hazards**:
   - `Assembly-CSharp/SRFileUtil.cs` (`DeleteDirectory`) calls `Thread.Sleep(0);` in its `IOException` retry handler.
   - **7** files call `Thread.Sleep(...)` (`SRFileUtil.cs`, 4 files in `Rewired_Windows.dll`, `telemetry/Telemetry/NtpService.cs`, `telemetry/Telemetry/Service.cs`, `Unity.Formats.Alembic.Runtime/.../AbcAPI.cs`), and **3** files spawn unmanaged `new Thread(...)` (`Rewired_Core/.../ThreadHelper.cs`, `Rewired_Windows/...`, `telemetry/Telemetry/NtpService.cs`). While Switch cooperative threads do yield on `svcSleepThread(0)`, `Rewired_Windows` and `telemetry` threads must be removed on Switch/Android and `SRFileUtil` audited.
6. **Boot Config & Asset Footprint (`boot.config`, `RuntimeInitializeOnLoads.json`)**:
   - `boot.config` enables `gfx-enable-native-gfx-jobs=1` and `single-instance=`; `RuntimeInitializeOnLoads.json` auto-initializes `SRDebugger.AutoInitialize` and `XRGeneralSettings` (even though *I Am Fish* is not a VR title).
   - `IAmFish_Data/` is **~9.8 GB** on PC vs **~3.28–3.5 GB** usable Switch RAM (and practical Android `.apk` / `.obb` / Play Asset Delivery limits), requiring ASTC texture compression, Vorbis/ADPCM audio compression, and streaming/strip passes.

---

## 4. Prioritized Remediation Roadmap

Aligned with [Unity Project Extraction & Android Build Spec](../specs/unity-extraction-android/spec.md):

1. **P0 — Re-decompile Tier 1 with `-lv CSharp8_0` & Use UPM Packages for Unity Packages**:
   - Re-run `ilspycmd -lv CSharp8_0` on the **7** Tier 1 assemblies (or strip C# 10/12 syntax), enable `allowUnsafeCode` where needed, and install official Unity `2020.3.9f1` UPM packages (`Burst`, `Collections`, `Jobs`, `Mathematics`, `InputSystem`, `TextMeshPro`, `Timeline`, `Cinemachine`, `HDRP`/`URP`) instead of compiling decompiled package DLLs.
2. **P0 — Run `AssetRipper` (`docker/Dockerfile.extract`)**:
   - Provision disk headroom and run `AssetRipper 2.0.0` to extract `level0`–`level20`, prefabs, shaders, materials, and `ProjectSettings/`, resolving the pending Alembic/FBX/TerrainToMesh/ZFTrack/shader-variant unknowns.
3. **P0 — Implement `LocalPlatform` & Disable PC Telemetry / Win32 P/Invokes**:
   - Replace `new SteamPlatform()` in `PlatformService.cs` with a cross-platform `LocalPlatform : IPlatform` (and guard `Bootstrap.SetLocalizedImage()`).
   - Replace `new PCGraphicsSettings()` (`user32.dll`) in `GraphicsService.cs` with a `MobileGraphicsSettings : IGraphicsSettings` stub/implementation.
   - Disable `TELEMETRY_ENABLED`, `telemetry.dll`, `telemetry-analytics.dll`, `SRDebugger`, `AutoPerf`, and `Bossa/RuntimeProcessRunner.cs` on Android/Switch.
4. **P1 — Replace / Adapt Input, Audio & `StreamingAssets` I/O**:
   - Drop `Rewired_Windows.dll` and `Rewired_DirectInput.dll`; wire Rewired Android (`AndroidUnityInputHelper`) + touch/gamepad bindings or migrate `IInputSystem` to `Unity.InputSystem`.
   - Stub `AkSoundEngine` for initial Android smoke boot, then integrate Wwise Android (`libAkSoundEngine.so`) and fix `AkBasePathGetter` / `VersioningUtil` for Android `jar:file://` `StreamingAssets` access.
   - Drop `abci.dll` / `Autodesk.Fbx.dll` unless `AssetRipper` reveals active runtime Alembic scenes.
5. **P1/P2 — Rendering & Memory Adaptation (Vulkan HDRP -> URP + ASTC + Burst Cap)**:
   - Test HDRP under Android Vulkan (`arm64-v8a`); if compute shaders, `CustomPass` water (`Liquid`, `VehicleWaterSurface`, `WaterDepthPrePass`), or performance fail on target GPUs/Switch, migrate materials and custom water passes to **URP** with ASTC textures and cap Burst workers to `2–3` for downstream Nintendo Switch `.nro` bring-up.
