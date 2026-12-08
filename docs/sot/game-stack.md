# Game Stack & Technical Inventory — *I Am Fish*

Observed directly from `original/I Am Fish/` (see [port.json](../../port.json) for PE hashes and base addresses, and [Decompilation Scope & Blocker Inventory](decompilation-blockers.md) for the full 9-category blocker audit).

## 1. Build Identity
- **Title / Studio**: `IAmFish` / `Bossa Studios` (`IAmFish_Data/app.info`)
- **Version / Branch**: `release-curve-v-1-1-1`, commit `4d5f1be1`, build `09/09/2021 17:28:05.82` (`StreamingAssets/VersionInfo/`)
- **Default Scenes** (`VersionInfo/defaultScenes.txt`):
  - `Assets/Scenes/TargetRenderHDRP.unity`
  - `Assets/ThirdParty/DinosPerf/t_perfrep.unity`

## 2. Engine & Runtime
- **Engine**: Unity **2020.3.9f1** (header of `IAmFish_Data/globalgamemanagers`)
- **Scripting Backend**: **Mono** (`MonoBleedingEdge/EmbedRuntime/`, `MonoBleedingEdge/etc/`) — JIT-compiled .NET CIL, **not** IL2CPP.
- **Native PE Modules (`x86_64`)**:
  - `IAmFish.exe` (889,528 bytes, base `0x140000000`, entry `0x1260`, 8 sections) — minimal Unity launcher.
  - `UnityPlayer.dll` (28,057,480 bytes, base `0x180000000`, entry `0x152f6b4`, 8 sections) — compiled Unity engine (rendering, PhysX, job system, asset loading, Mono host).
  - `UnityCrashHandler64.exe` (1,249,672 bytes) — crash reporter (out of scope for ports).
- **Boot Config (`IAmFish_Data/boot.config`)**:
  - `gfx-enable-gfx-jobs=1`, `gfx-enable-native-gfx-jobs=1`, `wait-for-native-debugger=0`, `hdr-display-enabled=0`, `gc-max-time-slice=3`, `single-instance=`.
- **Startup Initializers (`IAmFish_Data/RuntimeInitializeOnLoads.json`)**:
  - **17** registered `[RuntimeInitializeOnLoadMethod]` hooks across `Assembly-CSharp` (`SRDebugger.AutoInitialize`), `Unity.InputSystem`, `Cinemachine` (6), `Unity.XR.Management` (`XRGeneralSettings`), `Bossa` (`NoticeKeys`), `Unity.MemoryProfiler`, `Unity.RenderPipelines.HighDefinition.Runtime`, `Unity.RenderPipelines.Core.Runtime`, and `Rewired_Android` (`Rewired.Platforms.Android.AndroidUnityInputHelper`).

## 3. Render Pipeline & Graphics Stack
- **Pipeline**: **HDRP (High Definition Render Pipeline)** — confirmed by:
  - `Unity.RenderPipelines.HighDefinition.Runtime.dll`
  - `Unity.RenderPipelines.HighDefinition.Config.Runtime.dll`
  - `Unity.RenderPipelines.Core.Runtime.dll`
  - `Unity.RenderPipelines.Core.ShaderLibrary.dll`
  - `Unity.RenderPipelines.ShaderGraph.ShaderGraphLibrary.dll`
  - `Unity.Postprocessing.Runtime.dll`
- **Porting Implication**: HDRP requires compute shaders and Vulkan/Metal/DX11+ (does not support OpenGL ES 3.x). For Android and Switch targets, either target **Vulkan** (high-end Android) or migrate materials/lighting/shaders to **URP (Universal Render Pipeline)** for broad compatibility and performance.

## 4. Managed Assemblies (`IAmFish_Data/Managed/`)
`IAmFish_Data/Managed/` contains **155 DLLs** total. `ScriptingAssemblies.json` indexes **116** runtime assemblies (**65** `type: 2` `UnityEngine*.dll` modules + **51** `type: 16` game/middleware/package assemblies), alongside **39** Mono BCL/framework DLLs (including 9 desktop-oriented BCL assemblies such as `System.Windows.Forms.dll`, `System.Drawing.dll`, `Mono.Data.Sqlite.dll`, `Mono.Posix.dll`, and `Novell.Directory.Ldap.dll`). All game and middleware DLLs are **unobfuscated** .NET CIL assemblies except `Rewired_Core.dll` / `Rewired_Windows.dll` (internal obfuscation behind public `Rewired.*` APIs).

An initial decompilation pass (`ilspycmd 11.1.0.9782`, `-lv Latest` default) across **27** Tier 1 + Tier 2 assemblies produced **4,629** `.cs` files (`23,562,260` bytes) with **0** inline decompiler errors, plus a clean ECMA-335 `ImplMap` scan (`0` P/Invokes) across the remaining **24** Tier 3 `type: 16` assemblies (see [Decompilation Scope & Blocker Inventory](decompilation-blockers.md)).

### Game & Studio Code
- `Assembly-CSharp.dll` (1,160,192 bytes) — core gameplay, fish controllers (`Goldfish_*`, `Puffer_*`, `Piranha_*`, `Flying_*`), level logic, achievements, collectibles.
- `Bossa.dll` (107,008 bytes) — Bossa Studios shared framework/utilities.
- `IAF.Plugins.dll` (1,522,688 bytes) — managed wrappers for third-party/native plugins.
- `IAF.Wwise.dll` (332,288 bytes) — Wwise audio integration layer.
- `IAF.Scripts.Utils.dll` (42,496 bytes) & `IAF.Scripts.Utils.SDFr.dll` (22,528 bytes) — utility & signed distance field helpers.
- `IAF.ThirdParty.dll` (16,384 bytes) — third-party managed shims.

### Key Middleware & Unity Packages
- **Input**: `Rewired_Core.dll` (2,404,352 bytes), `Rewired_Windows.dll` (954,368 bytes)
- **Camera**: `Cinemachine.dll` (237,568 bytes)
- **Performance / Jobs**: `Unity.Burst.dll`, `Unity.Burst.Unsafe.dll`
- **UI / Cutscenes**: `Unity.TextMeshPro.dll`, `Unity.Timeline.dll`
- **Terrain / Vegetation / Geometry**:
  - `AwesomeTechnologies.VegetationStudioPro.Runtime.dll` (430,592 bytes)
  - `AwesomeTechnologies.TouchReactSystemPro.Runtime.dll` (16,896 bytes)
  - `VacuumShaders.TerrainToMesh.dll` (29,184 bytes)
  - `ZFTrack.dll` (48,128 bytes)
  - `clipper_library.dll` (55,296 bytes)
- **Serialization / Telemetry**: `Newtonsoft.Json.dll` (657,408 bytes), `telemetry.dll` (34,816 bytes), `telemetry-analytics.dll` (17,920 bytes)
- **FBX**: `Autodesk.Fbx.dll`, `FbxBuildTestAssets.dll`

## 5. Native Plugins (`IAmFish_Data/Plugins/x86_64/`)
PC-only native DLLs that must be replaced with Android/Switch equivalents, recompiled by Unity, or stubbed:

| Plugin DLL | Role | Porting Strategy (Android / Switch) |
|---|---|---|
| `AkSoundEngine.dll` (+ `AkGuitarDistortion.dll`, `AkPitchShifter.dll`, `AkStereoDelay.dll`, `AkWaapiClient.dll`) | Audiokinetic **Wwise** sound engine & DSP | Replace with Wwise Android SDK (`.so`/`.aar`) or stub/map to Unity Audio |
| `Rewired_DirectInput.dll` | **Rewired** Windows DirectInput backend | Disable Windows DLL; use Rewired Android/touch/gamepad backend |
| `abci.dll` | **Alembic** importer/playback | Replace with Android `.so` or bake Alembic caches into standard Unity meshes/animations |
| `lib_burst_generated.dll` | **Unity Burst** AOT-compiled jobs (`x86_64`, `lib_burst_generated.txt`: `--platform=Windows --backend=burst-llvm-10 --target=X64_SSE2`) | Recompiled automatically by Unity Burst for `arm64-v8a` during Android IL2CPP build |
| `steam_api64.dll` | **Steamworks.NET** (`Plugins/Steamworks.NET.txt`: v14.0.0, SDK 1.48) | Stub achievements/stats/cloud calls (`Steamworks` no-op shim) |

## 6. Assets & Extracted Unity Project (`IAmFish_Data/` -> `generated/unity_project/`)
Total packed PC data size is ~9.8 GB:
- **Managers & Config**: `globalgamemanagers`, `globalgamemanagers.assets` (+ `.resS`), `resources.assets` (+ `.resS`), `RuntimeInitializeOnLoads.json`, `ScriptingAssemblies.json`.
- **Scenes & Shared Assets**: `level0` through `level20` (with `.resS` streaming files) and `sharedassets0.assets` through `sharedassets20.assets` (with `.resS` / `.resource`).
- **Extracted Unity `2020.3.9f1` Workspace (`generated/unity_project/` -> `/mnt/svn/iamfish_unity_project`, gitignored)**:
  - `scripts/extract_unity_project.py` (`AssetRipper 2.0.0`) recovered `Assets/`, `ProjectSettings/` (`m_EditorVersion: 2020.3.9f1`), `Packages/`, **21** scene files (`Bootstrap.unity`, `Gold_{1,2,3}_Master.unity`, `Flying_{1,2,3}_Master.unity`, `Piranha_{1,2,3}_Master.unity`, `Puffer_{1,2,3}_Master.unity`, `Aquarium_Master.unity`, `SpaceShuttle_Master.unity`, `GameIntro.unity`, `Cut_scene_reunion.unity`, `DefaultLoadingScreen.unity`, `MainMenuEnvironment.unity`, `MapScene.unity`, `UIPanels.unity`), `51` `.asmdef` files, and `5,808` initial `.cs` files.
  - `scripts/prepare_unity_project.py` remapped `114` UPM `m_Script` GUIDs (`14,534` refs across `642` YAML files), configured `Packages/manifest.json` (`20` UPM packages + `31` built-in modules), removed `31` UPM-replaced + `5` unused optional script folders, and retained `16` script directories (**3,376** `.cs` files: `2,983` active cross-platform/Editor + `393` Windows-only `Rewired_Windows`).
- **StreamingAssets**:
  - `StreamingAssets/Audio/GeneratedSoundBanks/` — Wwise soundbanks (**106** files, **447,588,620 bytes / ~426.9 MiB** total: `Windows/` holds **105** files / **447,518,699 bytes** across 22 `.bnk`, 37 `.wem`, 24 `.xml`, 22 `.txt`, plus `Wwise_IDs.h` [69,921 B] in `GeneratedSoundBanks/`).
  - `StreamingAssets/VersionInfo/` — build metadata (`commitHash.txt`, `defaultScenes.txt`, `lastBuildTime.txt`, `configSettings.txt`, `buildScenes.txt`).
  - `StreamingAssets/telemetry/` — telemetry configuration (`config.json`, `AWS-Analytics`).

## 7. Required Tooling
- **Extraction, Decompilation & Remediation**:
  - **AssetRipper (`2.0.0`)** + **ILSpy (`ilspycmd`)** (`docker/Dockerfile.extract` / `iamfish-extract:latest`, plus `ilspycmd` on host via `dotnet tool`): `scripts/extract_unity_project.py` extracts scenes, prefabs, meshes, textures, shaders, `ProjectSettings/`, and managed C# scripts (`generated/unity_project/`); `tools/decompile_managed.py` / `scripts/decompile_all_managed.py` decompile standalone C# (`generated/decompiled_cs/`); `scripts/prepare_unity_project.py` prepares the Unity project for C# 8.0 and cross-platform compilation.
  - **Python `.venv`** (`pefile`, `capstone`, `unicorn`, `pyelftools`, `Pillow`) — PE/ELF inspection (`tools/inspect_game.py`) and static checks (`tools/check_all.py`).
- **Unity & Android Toolchain**:
  - **Docker Unity Editor** (`docker/Dockerfile.unity`, `unityci/editor:ubuntu-2020.3.9f1-android-3.2.2`, image `iamfish-unity:2020.3.9f1`): exact **Unity `2020.3.9f1` LTS** with **Android Build Support** (IL2CPP + `arm64-v8a` + OpenJDK + Android NDK/SDK). Driven by `scripts/verify_unity_compile.py`: **Gate A** (offline `unity_csc.sh` Roslyn C# 8.0 pre-gate) **PASSED** (`17/17` active assemblies, `0` errors); **Gate B** (official Unity Editor `-batchmode -nographics -quit`) is currently **`BLOCKED_NO_LICENSE`** awaiting a `.ulf` license or Unity credentials (`generated/logs/Unity_v2020.3.9f1.alf` generated for manual activation at `https://license.unity3d.com/manual`).
  - **Docker Android Environment** (`docker/Dockerfile.android`): Ubuntu 24.04 + Android SDK (`platforms;android-34`, `build-tools;34.0.0`), NDK `27.2.12479018`, CMake `3.22.1`, Gradle `8.9`, and headless `x86_64` Android Emulator (`/dev/kvm` + Xvfb/noVNC).
  - **Docker Build Helper** (`tools/docker_tools.py`): builds `unity`, `extract`, `android`, `switch`, `switch-emulator`, or `all` images in the `docker-dev` context.
- **Nintendo Switch Toolchain & Validation**:
  - **Docker Switch Toolchain** (`docker/Dockerfile.switch`): `devkitpro/devkita64` + `libnx` + `switch-sdl2`, `switch-mesa`, `switch-libdrm_nouveau`, `switch-glad`, `switch-zlib`, `lld` wrapper (`switch_lld.ld`).
  - **Docker Switch Emulator** (`docker/Dockerfile.switch-emulator`): `Ryujinx.Headless.SDL2` under `Xvfb` + Mesa LLVMpipe / Vulkan for automated `.nro` boot and smoke validation.

## 8. Nintendo Switch Hardware & OS Limits
Target constraints on retail Switch hardware (Horizon OS) that govern memory budgets, threading, and rendering:

| Resource | Limit | Porting Impact for *I Am Fish* |
|---|---|---|
| **Total Physical RAM** | **4 GB LPDDR4** | Shared between Horizon OS, CPU, and GPU (unified memory). |
| **Usable App RAM** | **~3.28–3.5 GB** (Title-Takeover / NSP mode); **~440–600 MB** (Applet mode) | Applet mode is insufficient; must run in full-memory / Title-Takeover mode. `IAmFish_Data` (~9.8 GB on PC) requires aggressive ASTC texture compression, asset streaming, and strict GC/heap ceilings to stay under ~3.2 GB. |
| **CPU Cores** | **4x ARM Cortex-A57 @ 1.02 GHz** (**3 cores** available to games: cores 0–2; core 3 reserved for OS) | Cap Unity Job System / Burst worker threads to **2–3 workers** to avoid starving the main/render threads. |
| **Threading Model** | **Cooperative scheduling per core** (`libnx` / Horizon OS) | Threads on the same core only yield on blocking sync primitives, priority changes, or explicit `svcSleepThread(0)` / yield. Spinlocks without yielding will deadlock or starve other threads. |
| **GPU** | **Tegra X1 Maxwell** (256 CUDA cores, 307.2 MHz handheld / 768 MHz docked) | Supports OpenGL 4.6, GLES 3.2, Vulkan, and `deko3d`. PC **HDRP** passes exceed thermal/bandwidth limits; target **URP** or stripped shaders with reduced shadow/post-processing budgets. |

