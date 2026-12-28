# Plan: Unity 2020.3.9f1 Extraction & Android ARM64 Build

- **Spec**: [Unity 2020.3.9f1 Project Extraction & Android ARM64 Build](spec.md) (`Status: draft`)
- **Related ADR**: [ADR 0002: Unity Project Reconstruction & Android-First Strategy](../../adr/0002-unity-project-reconstruction-strategy.md)

## 1. Architecture & Pipeline Overview

The port follows a two-phase pipeline inside gitignored `generated/unity_project/` (symlinked to `/mnt/svn/iamfish_unity_project` to preserve root NVMe headroom):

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
   - Export `arm64-v8a` `.apk` from `iamfish-unity:2020.3.9f1`.
   - Boot and verify scene entry (`Bootstrap` / main menu) inside `docker/Dockerfile.android` (`Xvfb` + `/dev/kvm`).
