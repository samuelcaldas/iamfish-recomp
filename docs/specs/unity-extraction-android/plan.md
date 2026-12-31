# Plan: Unity 2020.3.9f1 Extraction & Android ARM64 Build

- **Spec**: [Unity 2020.3.9f1 Project Extraction & Android ARM64 Build](spec.md) (`Status: draft`)
- **Related ADR**: [ADR 0002: Unity Project Reconstruction & Android-First Strategy](../../adr/0002-unity-project-reconstruction-strategy.md)

## 1. Architecture & Pipeline Overview

The port follows a two-phase pipeline inside gitignored `generated/unity_project/` (symlinked to `~/iamfish-fast/unity_project` to preserve root NVMe headroom):

1. **Phase 1 — Extraction, C# 8.0 Remediation & Verification (`scripts/`)**:
   - `scripts/extract_unity_project.py`: Builds/runs `iamfish-extract:latest` (`docker/Dockerfile.extract`, `AssetRipper 2.0.0`) in Docker context `docker-dev`, drives the container-local `AssetRipper.GUI.Free --headless` HTTP API (`CSharp8_0`, `Level2`, `Decompiled`), promotes `ExportedProject/*` into `generated/unity_project/`, and writes `generated/extraction-report.json`.
   - `scripts/prepare_unity_project.py`: Idempotently updates `Packages/manifest.json` (`20` UPM packages + `31` built-in modules), remaps `114` UPM `m_Script` GUIDs (`14,534` refs across `642` YAML files, cached in `generated/upm-guid-map.json`), removes `31` UPM-replaced + `5` unused optional script folders, configures `.asmdef`s (`allowUnsafeCode`, `Rewired_Windows` restricted to `WindowsStandalone64`/`WindowsStandalone32`), fixes `Rewired_Core`/ILSpy C# 8.0 defects, applies `LocalPlatform` / `FallbackGraphicsSettings` / `#if` platform guards, and writes `generated/prepare-report.json`.
   - `scripts/verify_unity_compile.py`: Executes **Gate A** (offline `unity_csc.sh` Roslyn C# 8.0 pre-gate inside `iamfish-unity:2020.3.9f1`) and **Gate B** (headless Unity `2020.3.9f1` Editor `-batchmode -nographics -quit`), writing `generated/unity-compile-report.json`.

2. **Phase 2 — Android `arm64-v8a` IL2CPP Build & Emulator Boot (Pending)**:
   - Unblock Gate B with a valid Unity `.ulf` license or credentials, validate Unity Editor import/shader compilation, adapt Wwise/Rewired/HDRP->URP + ASTC compression for Android, build `arm64-v8a` `.apk`, and boot-test in `docker/Dockerfile.android`.

## 2. Phase 1 Task Status (Implemented)

| Task | Module / Script | Status | Empirical Output |
|---|---|---|---|
| **M1: AssetRipper `2.0.0` Extraction** | `scripts/extract_unity_project.py` | **Done** | `21` scenes, `5,808` initial `.cs`, `51` `.asmdef`s (`generated/extraction-report.json`) |
| **M2: UPM Remap, C# 8.0 & Shims** | `scripts/prepare_unity_project.py` | **Done** | `3,376` retained `.cs` (`16` dirs), `114` UPM GUIDs remapped, `0` C# > 8.0 markers (`generated/prepare-report.json`) |
| **M3 Gate A: Roslyn C# 8.0 Pre-Gate** | `scripts/verify_unity_compile.py --gate-a-only` | **Passed** | `17/17` active assemblies, `0` errors (`generated/logs/unity_roslyn_check.log`) |
| **M3 Gate B: Unity Editor Batchmode** | `scripts/verify_unity_compile.py --gate-b-only` | **Blocked (`BLOCKED_NO_LICENSE`)** | Generated `generated/logs/Unity_v2020.3.9f1.alf` (`901` B) (`generated/unity-compile-report.json`) |
| **M4: SDD Docs & Hygiene** | `docs/specs/*`, `docs/sot/*`, `CLAUDE.md` | **Done** | Linked SDD docs + `python3 tools/check_all.py` |

## 3. Unblocking Gate B (Next Immediate Action)
1. Upload `generated/logs/Unity_v2020.3.9f1.alf` to `https://license.unity3d.com/manual` to download `Unity_lic.ulf` (or set `UNITY_USERNAME` and `UNITY_PASSWORD` in gitignored `.env`).
2. Run:
   ```bash
   python3 scripts/verify_unity_compile.py --license-file /path/to/Unity_lic.ulf
   ```
3. Verify `generated/unity-compile-report.json` reports `gate_b_unity_editor.unity_editor_exit_code == 0` and `unity_editor_cs_errors == 0`, and investigate the `3` pre-existing missing `m_Script` GUIDs (`ef4defbfc9a3e4cd4668b6651fa1239d`, `554464af1205ce4d7a0bcaedb22f0356`, `29cbc25e15b0c220b4dfd07439ba9de0`).

## 4. Phase 2 Execution Plan (Pending Gate B)

Readiness findings, ranked blockers and open decisions: [Android Runtime Readiness](android-runtime-readiness.md). Audit and installer: `scripts/audit_android_runtime.py`, `scripts/install_android_runtime.py`.

1. **Android Build Profile & Native Plugins**:
   - Switch active build target to `Android` (`arm64-v8a`, `IL2CPP`, `.NET 4.x`) in headless Unity Editor build script.
   - Replace/stub `AkSoundEngine` (`IAF.Wwise`) for initial silent boot or bundle Wwise Android `libAkSoundEngine.so` + Android SoundBanks (`UnityWebRequest`/extracted `persistentDataPath`).
   - Configure Rewired Android input or a touch/gamepad adapter without `Rewired_Windows`. The Android helper named in the original `RuntimeInitializeOnLoads.json` lives in `Rewired_Android`, which is not shipped (see [readiness](android-runtime-readiness.md)).
2. **Rendering & Asset Optimization**:
   - Test HDRP `10.5.0` on Android Vulkan; if unsupported or unperformant on target mobile/Switch GPUs, migrate materials and custom water passes (`Liquid`, `VehicleWaterSurface`, `WaterDepthPrePass`, `TranslucentShadowRenderer`) to **URP** (`ScriptableRenderFeature`).
   - Apply ASTC texture compression and Vorbis audio compression to reduce the ~9.8 GB PC footprint.
3. **APK Build & Emulator Smoke Test**:
   - Export `arm64-v8a` `.apk` with the local editor (see section 5; the Docker image has no Android module).
   - Boot and verify scene entry (`Bootstrap` / main menu) inside `docker/Dockerfile.android` (`Xvfb` + `/dev/kvm`).

## 5. Android APK Build Pipeline (Prepared, NOT Built)

> **Status: prepared only.** The pipeline and its offline tests exist on branch `android-build`. No APK has been compiled and no Gradle, Unity or emulator run has happened. Acceptance criteria in the spec stay open until a build passes the gates below.
>
> **Numbering:** the spec calls the Android build "Phase 2"; the build brief calls it "Phase 3". This section is the build pipeline for that work. The spec is unchanged.

### 5.1 Commands
- Prerequisites, read only (no Unity, no storage lock, no directories created): `python3 scripts/build_unity_android.py --check-only`. Writes `generated/android-prerequisites-report.json`; exit `0` only when `PREFLIGHT_PASSED`.
- Build (after the check passes): `python3 scripts/build_unity_android.py --scenes test --max-obb-gib 12`. `--scenes` has no default for a build: `test` holds the menu and the levels of the speed tests, `all` the whole game (4.66 GB on 2026-12-31, which the Switch card packer refuses because of its Zip64 entries). The default limit is `2` GiB, the Google Play expansion-file limit, so the full ~10.6 GiB payload is blocked without the override. Use the override only for sideload and emulator tests.
- Output: `~/source/iamfish-runtime/builds/android/<run-id>/IAmFish.apk` and `main.1.com.example.iamfishport.obb`; `builds/android/current` points at the last passing run. Report: `generated/android-build-report.json`; log: `generated/logs/unity_android_build.log`.

### 5.2 Build settings (`scripts/unity_android/IamFishAndroidBuild.cs`)
- ARM64 only, IL2CPP, OpenGL ES 3 only (automatic graphics APIs off), ASTC textures, Gradle, development build, scripting API .NET 4.6.
- Linear colour is forced on the build's ProjectSettings copy, so the shared project is unchanged.
- SDK range: min `24`, target `30`. Target `30` is the highest API that the 2020.3.9f1 editor knows (`AndroidApiLevel30` is in `UnityEditor.dll`, `31` is not). Min `24` is the floor for current 64-bit devices with GLES 3; Unity 2020.3 accepts 19 and above.
- Tools come from the editor's bundled Android module: NDK r19c (`AndroidNdkRootR19`), embedded OpenJDK 1.8, SDK platform 30 with build-tools 30.0.2, bundled Gradle 5.6.4. Nothing is downloaded or installed.
- Package id `com.example.iamfishport` is a placeholder. Replace it before any store upload.
- Signing uses Unity's debug keystore. No release keystore is involved.

### 5.3 Size handling
- The Linux player data is `10.6 GiB` (measured from `builds/linux/current/IAmFish_Data`, mostly `.resS` streams). Unity's expansion-file mode puts it in one main OBB (written as `IAmFish.main.obb`; the device needs it at `Android/obb/<package>/main.<version code>.<package>.obb`), so the APK keeps only code and small resources.
- The build checks the projected OBB before starting (`obb_projection`), and the artifacts after the build: one OBB, its size against `--max-obb-gib`, APK size under 4 GiB, and `lib/arm64-v8a/{libunity,libil2cpp}.so` present with no other ABI.
- The OBB has to be pushed next to the APK: `adb push main.1.com.example.iamfishport.obb /sdcard/Android/obb/com.example.iamfishport/`. `adb install` copies only the APK.
- ASTC conversion may shrink the payload; the projection is an estimate from PC data. The first real build measures it.

### 5.4 Disk
- Android Library (separate from Linux, keyed by target): Linux measured `18 GiB`, so about `20 GiB` is assumed for Android. The check refuses to start below that headroom.
- Staging copy plus OBB: roughly two payloads. Gradle and IL2CPP scratch: about `5 GiB`.
- Planning number at the current payload: about `47 GiB` free for a first build. The volume had `153 GiB` free when checked.

### 5.5 Open risks and changes needed outside this branch
- **Size:** the full game does not fit the Play expansion limit. A Play-compatible release needs a scene subset, Play Asset Delivery, or runtime downloads. This is runtime work outside this pipeline.
- **Network on first build:** Unity's AGP `3.6.0` resolves through `google()` and `jcenter()`. `jcenter()` is read-only and may not resolve everything. The sandbox has no Gradle cache yet.
- **Wwise:** `WWISE_NATIVE_GUARD` enables native Wwise on `UNITY_ANDROID`, so the APK needs `libAkSoundEngine.so` for `arm64-v8a` or the guard must change. This belongs to the native-plugins track.
- **Emulator (`docker/Dockerfile.android`):** installs an `x86_64` default system image, which may not run an ARM64-only APK. It also installs JDK 21, NDK 27 and Gradle 8.9, which Unity 2020.3 does not use. The emulator's data partition must hold about 12 GiB. Fixing the image is not part of this pipeline.
- **Verification not yet done:** no compile of the APK, no `aapt2 dump badging` on a real APK, no install and no boot.
