# Architecture — I Am Fish Port & Reconstruction

## Overview
*I Am Fish* (PC) is built on **Unity 2020.3.9f1 (Mono)** with unobfuscated C# assemblies in `IAmFish_Data/Managed/` and a `28 MB` native `UnityPlayer.dll` (`x86_64`). Per [ADR 0002](../adr/0002-unity-project-reconstruction-strategy.md), the project follows a **Unity Project Reconstruction + Android-First** pipeline rather than lifting `UnityPlayer.dll` from `x86_64` to C:

1. **Extract & Reconstruct (Phase 1 — Extracted; Linux URP validation in progress)**:
   - Recover all **21** scenes, assets, `ProjectSettings/`, and C# scripts from `original/I Am Fish/` using `AssetRipper 2.0.0` (`scripts/extract_unity_project.py`) into gitignored `generated/unity_project/` (symlinked to `/mnt/dados/svn/iamfish_unity_project` for disk headroom).
   - Remediate Unity `2020.3.9f1` C# 8.0 compilation (`scripts/prepare_unity_project.py`): UPM package/GUID remapping, removal of the unreferenced embedded HDRP package for the URP target, `.asmdef` platform gating, decompilation defect fixes, and cross-platform shims (`LocalPlatform`, `FallbackGraphicsSettings`, `#if` guards). Preparation also runs `migrate_hdrp_to_urp.py` and generates `IamFishUrpSetup`; sky/fog/Volumes, specialized shaders, and custom passes remain under the all-scene remediation spec.
   - Verify compilation (`scripts/verify_unity_compile.py`): the licensed two-pass run passed **Gate A** (18 assemblies, 0 errors) and **Gate B** (0 C# errors) after HDRP package cleanup. Its SHA/mtime comparison found zero differences across 46,884 files. The default-environment Linux player build passed with zero C# or build errors; Vulkan smoke passed 21/21 scenes without exceptions, and the audit confirms URP with no HDRP assemblies. The strict audit still reports 588 conversion/visual blockers. The menu/Pet Shop defects remain; the latest UI flow built save buttons, but the save panel was not visible and map/gameplay remain unverified.
2. **Primary Target — Android (`arm64-v8a`, IL2CPP — Phase 2 Pending)**: Replace/stub PC-only native plugins (Steamworks, Rewired DirectInput, Wwise, Alembic), adapt HDRP rendering (Vulkan or URP migration), and build/boot-validate a native Android `.apk` in Docker.
3. **Secondary Target — Nintendo Switch (`.nro`, `devkitA64` / `libnx`)**: Use the clean `AArch64` Android IL2CPP + GLES/Vulkan output (or extracted C# + assets) as the base for Switch bring-up.

## Repository Layout
- `original/`: Untouched PC game binaries and assets under `original/I Am Fish/` (gitignored).
- `research/`: Binary/assembly catalogs, decompilation notes, and symbol maps.
- `scripts/`: Automated extraction, remediation, and verification pipeline (`decompile_all_managed.py`, `inventory_blockers.py`, `extract_unity_project.py`, `prepare_unity_project.py`, `verify_unity_compile.py`).
- `generated/`: Gitignored outputs — `unity_project/` (`-> /mnt/dados/svn/iamfish_unity_project`), `decompiled_cs/`, `upm-guid-map.json`, `logs/`, and `*-report.json` (`extraction-report.json`, `prepare-report.json`, `unity-compile-report.json`, `decompilation-report.json`, `blocker-inventory.json`).
- `runtime/`: Portable C11 runtime & shims (guest memory arena, platform detection, OS/API shims for validation and Switch bring-up).
- `android/`: Android NDK (`arm64-v8a`, `armeabi-v7a`) native harness and build scripts.
- `switch/`: Nintendo Switch (`devkitA64` / `libnx`) `.nro` harness and shim target.
- `docker/`: Containerized build & validation environments (`Dockerfile.unity`, `Dockerfile.extract`, `Dockerfile.desktop`, `Dockerfile.android`, `Dockerfile.switch`, `Dockerfile.switch-emulator`).
- `tools/`: Inspection (`inspect_game.py`), core Tier 1 decompilation (`decompile_managed.py`), Docker toolchain builder (`docker_tools.py`), build, and static verification (`check_all.py`) scripts.

## Containerized Build & Validation (Docker)
All extraction, compilation gates, platform builds, and automated runtime tests run inside Docker (`docker-dev` context) so the host remains clean and builds are reproducible:
- **Extraction (`docker/Dockerfile.extract`)**: `AssetRipper 2.0.0` + `ilspycmd` (`iamfish-extract:latest`).
- **Unity `2020.3.9f1` (`docker/Dockerfile.unity`)**: `unityci/editor:ubuntu-2020.3.9f1-android-3.2.2` (`iamfish-unity:2020.3.9f1`) for Roslyn Gate A and Unity Editor Gate B / Android IL2CPP builds.
- **Android (`docker/Dockerfile.android`)**: Builds and validates APKs/NDK targets using Android SDK/NDK, Gradle, and a headless `x86_64` Android Emulator (`/dev/kvm` + `Xvfb`/noVNC).
- **Nintendo Switch (`docker/Dockerfile.switch` & `docker/Dockerfile.switch-emulator`)**: Compiles `.nro` binaries with `devkitA64`/`libnx` + Mesa/SDL2 (`ld.lld` wrapper) and validates boot/rendering headlessly with `Ryujinx.Headless.SDL2` under `Xvfb` + Mesa LLVMpipe.

## Related Documentation
- [Game Stack & Technical Inventory](game-stack.md): Complete Unity, Mono, HDRP, Managed DLL, Native Plugin, Tooling, and Switch Hardware Limits inventory.
- [Decompilation Scope & Blocker Inventory](decompilation-blockers.md): Empirical decompilation, extraction, remediation, and 9-category blocker status.
- [HDRP-to-URP Visual Artifact Diagnosis & Remediation](../specs/hdrp-urp-visual-remediation/spec.md): Confirmed profile causes, screenshot evidence, and all-scene correction criteria; see its [scene matrix](../specs/hdrp-urp-visual-remediation/scene-matrix.md) for the structural inventory and pass status.
- [ADR 0002: Unity Project Reconstruction & Android-First Strategy](../adr/0002-unity-project-reconstruction-strategy.md)
- [Specifications Index](../specs/README.md)

## Linux build storage

[Managed Unity storage](../specs/unity-build-storage/spec.md) uses the dedicated source mount. The editor alternates two output directories and publishes the successful one through `generated/builds/linux`. Runtime diagnostics use `scripts/run_linux_probe.py`. Evidence stays outside the player. [Legacy inventory](../specs/unity-build-storage/legacy-build-inventory.md).
