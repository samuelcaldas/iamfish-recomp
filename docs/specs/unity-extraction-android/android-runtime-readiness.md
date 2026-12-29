# Android Runtime Readiness: Blockers, Evidence and Decisions

- **Status**: `draft`. Static analysis only. Nothing has been compiled with the Android define set, run in Unity, or booted on a device.
- **Spec**: [Unity Project Extraction & Android Build](spec.md) · **Plan**: [Implementation Plan](plan.md)
- **Related**: [ADR 0003](../../adr/0003-cross-platform-bridge-and-urp-egl-strategy.md) (Switch bridge), [Decompilation & Blocker Inventory](../../sot/decompilation-blockers.md), [Quality Gates](../../sot/quality-gates.md)

**TL;DR:** Without fixes, the Android build would load a Wwise native library that does not exist, and Rewired would treat Android as Windows. Both are fixed by an opt-in installer that runs after `prepare_unity_project.py`. Five blockers remain for you to decide: compute-shader paths on GLES3, IL2CPP-unsafe serializers and `Reflection.Emit`, debug and telemetry endpoints, the Wwise native SDK, and gamepad mappings.

## 1. How to reproduce

```bash
# Read-only audit of the prepared project (writes generated/android-runtime-audit.json)
.venv/bin/python scripts/audit_android_runtime.py --project generated/unity_project

# Check the fixes (read-only); exit 0 installed, 1 pending, 2 anchor missing or conflict
.venv/bin/python scripts/install_android_runtime.py --check

# Apply them (run after prepare_unity_project.py on every build; not run on the shared project yet)
.venv/bin/python scripts/install_android_runtime.py --apply
```

The installer is importable as `android_runtime.installer.install_android_runtime(project, apply)` (`scripts/android_runtime/`), so `scripts/build_unity_android.py` can call it. Tests: `tests/test_android_runtime_*.py`.

## 2. Ranked blockers

Counts come from `generated/android-runtime-audit.json` as run on the prepared project. Code paths are relative to `generated/unity_project/Assets/Scripts/`; other paths are relative to the repository root.

| # | Blocker | Evidence | After the installer | Action |
|---|---|---|---|---|
| 1 | **Wwise native library is required on Android** but no `libAkSoundEngine.so` exists. The first Wwise call raises `DllNotFoundException`. The Android `AkSoundEngine` is never imported into the project, and the Windows `.dll` is not an Android library. | 1,077 `DllImport("AkSoundEngine")` calls active on Android (`IAF.Wwise/AkSoundEnginePINVOKE.cs:12`). The guard `WWISE_NATIVE_GUARD` in `scripts/prepare_unity_project.py:2459` includes `UNITY_ANDROID`. | **Fixed.** `wwise_native_opt_in` makes the managed stub the default. The native path needs the define `IAMFISH_WWISE_NATIVE`. | Decision 1 |
| 2 | **Rewired reports Windows on every non-Windows target.** `DetectPlatform` hard-codes `Platform.Windows` and `ScriptingBackend.Mono`. Rewired then picks Windows mappings and can try the SDL2 input source, which has no Android library. | `IAF.Plugins/Rewired/InputManager.cs:43`. SDL2 has 55 calls compiled for Android (`Rewired_Core/khKoCMFmEqTqMbBogGeOHIAKhUs.cs`). Input-source choice: `Rewired_Core/Rewired/ReInput.cs:20711` and `ConfigVars.cs:1392`. | **Fixed** for Android only. `rewired_android_platform` sets `Platform.Android` and IL2CPP under `#if UNITY_ANDROID`. The `#else` branch is the old text, so the Linux and Windows builds are unchanged. | None |
| 3 | **Compute shaders on GLES3.** Dispatch and `ComputeBuffer` run in 20 files (138 sites). 12 files have no guard at all, and 7 guard only with `graphicsDeviceType != Null`, which is true on every device. Only one file checks `supportsComputeShaders`. | `Assembly-CSharp/FloatBlur.cs:16`, `Assembly-CSharp/VehicularWaterSim.cs:283`, `IAF.Plugins/VoxelSystem/GPUVoxelizer.cs`, and `AwesomeTechnologies.VegetationStudioPro.Runtime/.../VegetationSystemPro.cs`. The GLES3 target has no compute (GLES 3.1 has it, but the project targets 3.0 by default). | Not fixed. The fallback changes what the game looks like. | Decision 2 |
| 4 | **IL2CPP-unsafe code that runs when the feature is used.** `BinaryFormatter` is not supported on IL2CPP. `DynamicMethod` needs runtime code generation. `XmlSerializer` needs AOT output. | `AwesomeTechnologies.VegetationStudioPro.Runtime/.../PersistentStorage/PersistentVegetationStoragePackage.cs:41,55,61,70` and `.../Utility/SerializationSurrogateUtil.cs:9` (BinaryFormatter); `.../Utility/ListExtensions.cs:16` (DynamicMethod); `Rewired_Core/Rewired/Utils/SerializationTools.cs:23` (XmlSerializer). `Assembly.Load` at `Rewired_Core/Rewired/InputManager_Base.cs:1081`, `Rewired_Core/UhOVPxuCCdiAibKBalqrqOsmLnwc.cs:202,366`, and `telemetry/Telemetry/Service.cs:475`. | Not fixed. Whether these run is a runtime question. | Decision 3 |
| 5 | **Debug and telemetry code ships in the player.** `AutoPerf` sends the device's local IP and the build hash to `http://77.68.110.100` (LGPD exposure). `WebServer` opens an `HttpListener` on `127.0.0.1:8080`. The `telemetry` assemblies compile for Android; only `TelemetryService` is disabled. No scene, prefab or `.asset` file references `AutoPerf` or `WebServer`, and no script adds them, so neither runs in the current project. | `Assembly-CSharp/AutoPerf.cs:823`, `Assembly-CSharp/WebServer.cs:17`, `telemetry/Telemetry/Service.cs:475`. | Not fixed. | Decision 4 |
| 6 | **Newtonsoft deserializes types the stripper can remove.** `LevelStateData` is a nested struct declared in 21 files and deserialized at 18 sites. `Type.GetType(string)` is used in `IAF.Wwise/AkTriggerHandler.cs` and `IAF.Plugins/FluffyUnderware/DevTools/ComponentPool.cs`. | Audit section `json_deserialized_types`. `Library/PackageCache/com.unity.nuget.newtonsoft-json@2.0.0` ships its own `link.xml` and an `AOT` DLL that is enabled for Android. | **Mitigated.** `Assets/link.xml` keeps the affected assemblies whole, and `IamFishAndroidAotHints.cs` instantiates the value-type generics. Narrow the link file later. | None now |
| 7 | **StreamingAssets read as a plain file.** On Android the path is `jar:file://`. `VersioningUtil.GetStringFromVersionInfo` reads without a guard, so it throws. `VersioningManager.Start` calls it at scene load. This is a logged exception, not a crash. | `IAF.Scripts.Utils/VersioningUtil.cs:106`, `Assembly-CSharp/VersioningManager.cs:46-52`. The other two reads at lines 34 and 95 already check `File.Exists`. | **Fixed.** `versioning_exists_guard` returns `""` when the file is missing. | None |
| 8 | **Rewired's Android helper is not in the game.** `RuntimeInitializeOnLoads.json` registers `Rewired.Platforms.Android.AndroidUnityInputHelper.Initialize` in the assembly `Rewired_Android`. That assembly is not in `Managed/`. | `original/I Am Fish/IAmFish_Data/RuntimeInitializeOnLoads.json` (one of its 17 entries). | Nothing to fix in code. Gamepad support depends on Unity's own input (Section 4). | Decision 5 |
| 9 | **Compiled code differs between Linux and Android.** The audit found 2,250 lines that compile only for Android and 1,196 that compile only for Linux. Gate A (Roslyn) has only ever run with the Linux Editor defines. | Audit `platform_flips`. Asmdef: only `Rewired_Windows` is excluded from Android (`Assets/Scripts/Rewired_Windows/Rewired_Windows.asmdef`). | Not checked by Unity yet. | Section 7, item 6 |

Ruled out (checked, safe): Steamworks (`IAF.Plugins/Steamworks/*` and `Assembly-CSharp/SteamPlatform.cs` sit behind `STEAMWORKS_GUARD`, which excludes Android, and `LocalPlatform` covers saves); `user32`, `kernel32`, `xinput*`, `hid` and `Rewired_DirectInput` (only in `Rewired_Windows`, excluded by its asmdef); `abci` (Alembic removed); `Bossa` `Process` (behind `UNITY_STANDALONE || UNITY_EDITOR`); `PCGraphicsSettings` (`GraphicsService.cs:57`, Android gets `FallbackGraphicsSettings`); and the `"UnityEditor.GameView"` string at `Rewired_Core/Rewired/ReInput.cs:18422` (a string literal, not an API use). The project has no `Assets/Plugins` folder, so no native library is imported into it at all.

## 3. Chosen approach

- **Static audit first, no Unity run.** `scripts/audit_android_runtime.py` evaluates every `#if` with the Android define set and the Linux player set, then applies each assembly's asmdef platform filter. A `DllImport` counts as active only when its code compiles for Android.
- **Fixes are exact-text patches, not rewrites.** Each one asserts its anchor, reports `anchor_missing` instead of guessing, and is idempotent. The second `--apply` changes no bytes (tested on a sandbox copy in `tmp/`).
- **Android-scoped or behaviour-neutral.** The Rewired and Wwise patches sit under `#if UNITY_ANDROID` or `!UNITY_STANDALONE_LINUX`, so the Linux compiled text is unchanged (tested).
- **Prepare owns the source; the installer owns the Android edits.** The installer imports `WWISE_NATIVE_GUARD` and the write helpers from `prepare_unity_project.py`, so it cannot drift from them. It must run after prepare on every build, because prepare regenerates `AkSoundEnginePINVOKE.cs`.

## 4. Input and saves

**Gamepad through the current input library (Rewired).** Without the native plugin: yes, for Android, once blocker 2 is fixed. The Linux SDL2 and Windows DirectInput/XInput libraries are not used on Android. Rewired's Unity-input backend (`UnityInput`) uses the joystick axes in `ProjectSettings/InputManager.asset` (485 joystick and axis entries). Hardware maps for Android exist in `Rewired_Core/Rewired/Data/Mapping/HardwareJoystickMap.cs` (`case Platform.Android`). Not verified on a device: which Android gamepads map correctly, and whether the mappings need `Rewired_Android`, which is not shipped (blocker 8).

- Unity's `activeInputHandler: 2` (Both) at `ProjectSettings/ProjectSettings.asset:627` is kept. The Unity Editor may reject or warn about it on Android. Confirm at Gate B. The Lean touch code uses `UnityEngine.InputSystem`, so the InputSystem package must stay.
- Touch input: no touch-specific code was found beyond `Lean.Common/LeanInput.cs`. Decision 5 covers whether to add a touch overlay.

**Saves.** `LocalPlatform` writes `Application.persistentDataPath/SaveData/_SaveData_<slot>.sav` synchronously from the save call (`Assembly-CSharp/LocalPlatform.cs:80`, `WriteToFile`). It does not depend on `OnApplicationQuit`, which is unreliable on Android. It creates the directory first and catches errors. The language consumer handles an empty culture name: `CultureInfo.CurrentUICulture.Name` returns `""`, not null, and `LocalizationService.GetClosestSupportedLanguage` lowercases it (`Bootstrap.cs:65`). Note: on Android, `persistentDataPath` is removed on uninstall. Decide whether that is acceptable.

## 5. Nintendo Switch bridge: what it needs (not implemented)

ADR 0003 names `iamfish_switch_bridge` but no code exists for it. The findings below change its design.

- **Input.** Unity's Android input reads an `AInputQueue` through the activity. A `.nro` loader cannot provide that without emulating Android input events. The natural route is a managed input source: Rewired has a `Platform.Custom` namespace and `ExternalTools.getPlatformInitializerDelegate` (`IAF.Plugins/Rewired/Utils/ExternalTools.cs`). A C# `Custom` source would read a C ABI `iamfish_pad_*` that wraps `padUpdate`, and the bridge would supply button and stick state. This is plausible but unverified. It needs a spike.
- **Audio.** Wwise on Switch needs the Wwise Switch library. Until then the managed stub is the only option.
- **Saves.** In Unity's Android runtime, `Application.persistentDataPath` is obtained through JNI (assumed from the Android player design; verify). A minimal JNI table would then be needed, which contradicts ADR 0003's "avoid JNI". ADR 0003's own precedent list (Ticket to Earth) also uses a minimal JNI layer. Either the loader returns the `sdmc:` path through that table, or C# gets a bridge call. No C# change is required if the JNI table returns the path.
- **Native libraries Unity needs.** `libunity.so` and `libil2cpp.so` link to Android system libraries (`libandroid`, `liblog`, `libEGL`, `libGLESv3`, `libOpenSLES`). The `.nro` loader must provide them. This is unverified until the loader is built.

## 6. Verified versus assumed

**Verified by reading code or files:** the asmdef platform filter; the Linux and Android define sets and the directive evaluator (unit-tested); the 1,077 Wwise and 1,023 Steam imports and their active counts; the Rewired `DetectPlatform` hard-code; the Android-branch behaviour of `DoesPlatformUseSDL2` (Windows, OSX and Linux only); the saves path; the Newtonsoft package's AOT DLL and its `link.xml`; the installer's exact anchors (all found in the real project in check mode); idempotence and Linux-text neutrality on a sandbox copy.

**Assumed, not verified:**
- Unity's `BuildTargetGroup` value 7 is Android (the audit reads `scriptingDefineSymbols` under that key).
- Rewired's `Platform.Android` path uses Unity input and no native code.
- The Rewired Windows primary input source default (in its config, not inspected) decides whether SDL2 is chosen on Android before blocker 2 is fixed.
- The Unity `Newtonsoft.Json` assembly name used in link decisions (the link file keeps whole assemblies, so this does not block the build).
- `UNITY_64` is defined for arm64 IL2CPP. The Android define set includes it.

**Not done:** no Android-define Roslyn compile, no Unity Editor import (Gate B is still blocked on a licence), no device run, no reading of the 3.3 GB `Assets/Scenes` (deliberately skipped on the shared disk).

## 7. Open decisions and next steps

1. **Wwise.** Stub for first boot (installer default), the Wwise Android SDK (a licensed third-party library), or silence. The Windows banks (~427 MiB, `StreamingAssets/Audio/GeneratedSoundBanks/Windows/`) are useless on Android. Native Wwise also needs `AkBasePathGetter.DefaultPlatformName` to be `Android`, which is currently `"Windows"`.
2. **Compute on GLES3.** (a) Disable the 20 compute paths on Android, which removes water simulation and vegetation compute. (b) Port those passes to fragment shaders. (c) Require GLES 3.1 (`Min OpenGL ES Version`) and accept that 3.0 devices are excluded. This overlaps the GLES3 shader work.
3. **IL2CPP-unsafe features.** Disable the persistent vegetation storage (`BinaryFormatter`), the `ListExtensions` dynamic accessors and the Rewired XML path on Android, or replace them. The audit cannot tell whether they run.
4. **Debug and telemetry on release.** Recommended: exclude `telemetry`, `telemetry-analytics`, `AutoPerf`, `WebServer` and `SRDebugger` auto-initialisation from Android. This is a privacy decision (LGPD) and a behaviour change for anyone using those tools.
5. **Gamepads and touch.** Obtain or write Rewired's Android helper (`Rewired_Android`), add a touch overlay, or accept gamepad-only input. Confirm the Android gamepad layout on a device.
6. **Next step (not a decision).** Run the Roslyn compile of every active assembly with the Android define set before the first Android build, as Gate A does for Linux. This is the only check that covers the 2,250 Android-only lines (blocker 9).

## 8. Changes needed in files owned by others

- **`scripts/prepare_unity_project.py`:** change `WWISE_NATIVE_GUARD` (line 2459) to `... (UNITY_STANDALONE_WIN || (UNITY_ANDROID && IAMFISH_WWISE_NATIVE) || UNITY_SWITCH)`. This is the proper fix for blocker 1. The installer applies the same edit today, so the change can wait.
- **`scripts/build_unity_android.py`:** done: it applies the installer on every build and stops when a fix has lost its anchor. Still open: define `IAMFISH_WWISE_NATIVE` when native Wwise is chosen, set `managedStrippingLevel` (currently empty in `ProjectSettings.asset:546`), and set the minimum GLES version if compute is kept.
- **`scripts/build_unity_linux.py`:** no change. The Linux build still runs Rewired as Windows (pre-existing, outside Android scope).

Pre-existing issues found and left alone: the Linux player also reports Windows to Rewired (blocker 2's cause); `Assets/Editor` defines Linux build helpers (no Android change needed).

## First run on a phone (2026-12-29)

Galaxy S23 (SM-S911B, Adreno 740, Android 17), build with eight scenes. Run it with `scripts/run_android_emulator.py --serial ID`; without `--serial` the script talks to emulators only.

- Works: start, menu in the phone's language, new game, the opening film, and the aquarium where play begins. Sound plays (peaks 0.10 to 0.27). No crash and no exception.
- Speed: 100 to 120 frames per second in the menus, mostly 40 to 60 in the opening, 21 to 22 in the aquarium. The cause of the drop was not looked for.
- Memory: 2.3 GB in total, 1.4 GB of it graphics.
- Open: the game has no touch controls, so moving the fish needs a gamepad (movement was not tested). The control hints in the aquarium are drawn as white shapes that hide their text. The glass and the shelf at the back are too bright.
