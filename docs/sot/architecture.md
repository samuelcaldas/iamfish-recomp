# Architecture — I Am Fish Port & Recompilation

## Overview
*I Am Fish* (PC) is built on **Unity 2020.3.9f1 (Mono)** with unobfuscated C# assemblies in `IAmFish_Data/Managed/` and a `28 MB` native `UnityPlayer.dll` (`x86_64`). Per [ADR 0002](../adr/0002-unity-project-reconstruction-strategy.md), the project follows a **Unity Project Reconstruction + Android-First** pipeline rather than lifting `UnityPlayer.dll` from `x86_64` to C:

1. **Extract & Reconstruct**: Recover scenes, assets, and C# scripts from `original/I Am Fish/` using AssetRipper / ILSpy into a Unity `2020.3.9f1` workspace (gitignored under `generated/`).
2. **Primary Target — Android (`arm64-v8a`, IL2CPP)**: Replace/stub PC-only native plugins (Steamworks, Rewired DirectInput, Wwise, Alembic), adapt HDRP rendering (Vulkan or URP migration), and build a native Android `.apk`.
3. **Secondary Target — Nintendo Switch (`.nro`, `devkitA64` / `libnx`)**: Use the clean `AArch64` Android IL2CPP + GLES/Vulkan output (or extracted C# + assets) as the base for Switch bring-up.

## Repository Layout
- `original/`: Untouched PC game binaries and assets under `original/I Am Fish/` (gitignored).
- `research/`: Binary/assembly catalogs, decompilation notes, and symbol maps.
- `generated/`: Extracted Unity project, decompiled C#, and generated C/C++ artifacts (gitignored).
- `runtime/`: Portable C11 runtime & shims (guest memory arena, platform detection, OS/API shims for validation and Switch bring-up).
- `android/`: Android NDK (`arm64-v8a`, `armeabi-v7a`) native harness and build scripts.
- `switch/`: Nintendo Switch (`devkitA64` / `libnx`) `.nro` harness and shim target.
- `docker/`: Containerized build & validation environments (`Dockerfile.unity`, `Dockerfile.extract`, `Dockerfile.desktop`, `Dockerfile.android`, `Dockerfile.switch`, `Dockerfile.switch-emulator`).
- `tools/`: Inspection (`inspect_game.py`), decompilation (`decompile_managed.py`), Docker toolchain builder (`docker_tools.py`), build, and static verification (`check_all.py`) scripts.

## Containerized Build & Validation (Docker)
All platform builds and automated runtime tests run inside Docker (`docker-dev` context) so the host remains clean and builds are reproducible:
- **Android (`docker/Dockerfile.android`)**: Builds and validates APKs/NDK targets using Android SDK/NDK, Gradle, and a headless `x86_64` Android Emulator (`/dev/kvm` + `Xvfb`/noVNC).
- **Nintendo Switch (`docker/Dockerfile.switch` & `docker/Dockerfile.switch-emulator`)**: Compiles `.nro` binaries with `devkitA64`/`libnx` + Mesa/SDL2 (`ld.lld` wrapper) and validates boot/rendering headlessly with `Ryujinx.Headless.SDL2` under `Xvfb` + Mesa LLVMpipe.

## Related Documentation
- [Game Stack & Technical Inventory](game-stack.md): Complete Unity, Mono, HDRP, Managed DLL, Native Plugin, Tooling, and Switch Hardware Limits inventory.
- [ADR 0002: Unity Project Reconstruction & Android-First Strategy](../adr/0002-unity-project-reconstruction-strategy.md)
- [Specifications Index](../specs/README.md)
