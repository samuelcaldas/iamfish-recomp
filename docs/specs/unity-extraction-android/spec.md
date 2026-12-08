# Spec: Unity Project Extraction & Android ARM64 Build

- **Status**: `draft`
- **Related ADR**: [ADR 0002: Unity Project Reconstruction & Android-First Strategy](../../adr/0002-unity-project-reconstruction-strategy.md)
- **Reference Inventory**: [Game Stack & Technical Inventory](../../sot/game-stack.md)
- **Blocker Analysis**: [Decompilation Scope & Blocker Inventory](../../sot/decompilation-blockers.md)

## 1. Goal & Why
Extract *I Am Fish* (Unity `2020.3.9f1`, Mono backend) from `original/I Am Fish/` into a compilable Unity project, adapt PC-only plugins/rendering for **Android (`arm64-v8a`, IL2CPP)**, and produce a clean Android build that:
1. Validates 100% of recovered C# logic and assets on a real ARM64 target.
2. Serves as the clean `AArch64` IL2CPP foundation for downstream Nintendo Switch (`.nro`) work.

## 2. Requirements
1. **Asset & Script Extraction**:
   - **Initial Managed Decompilation Pass (Completed)**: All **7** Tier 1 core assemblies and **20** Tier 2 middleware/rendering assemblies (`4,629` `.cs` files, `23,562,260` bytes) have been decompiled into gitignored `generated/decompiled_cs/` via `scripts/decompile_all_managed.py` (`0` errors) and inventoried in `generated/blocker-inventory.json` via `scripts/inventory_blockers.py` (see [Decompilation Scope & Blocker Inventory](../../sot/decompilation-blockers.md)). For Unity `2020.3.9f1` Roslyn C# 8.0 compilation, re-decompile Tier 1 with `ilspycmd -lv CSharp8_0` (verified `0` errors across all 7 Tier 1 DLLs) and use official UPM packages for Unity packages (`Burst`, `HDRP`/`URP`, `InputSystem`, etc.).
   - **Full Scene/Asset Extraction (`AssetRipper 2.0.0`, Deferred)**: Extraction of `level0`–`level20`, prefabs, shaders, materials, meshes, textures, and `ProjectSettings/` via `docker/Dockerfile.extract` (`iamfish-extract`) is currently **deferred** to the asset/scene reconstruction phase due to host disk headroom (`~11 GB` packed -> `15–30+ GB` unpacked vs ~45 GB free) and unbuilt `iamfish-extract` image.
   - Keep extracted/generated Unity project files gitignored (`generated/` or dedicated gitignored workspace) so copyrighted game assets/code are never committed.
2. **Unity Editor Target**:
   - Open and validate the reconstructed project in **Unity `2020.3.9f1`** (matching `globalgamemanagers`).
3. **Plugin & SDK Adaptation**:
   - **Steamworks**: Replace `steam_api64.dll` / Steamworks calls with a no-op C# shim.
   - **Telemetry**: Disable or stub `telemetry.dll` / `telemetry-analytics.dll` network calls.
   - **Rewired**: Disable `Rewired_Windows.dll` / `Rewired_DirectInput.dll`; enable Android gamepad/touch input.
   - **Wwise**: Configure Android Wwise native libraries (`AkSoundEngine.so`) or provide a stub/audio fallback during initial boot bring-up.
   - **Alembic (`abci.dll`)**: Provide Android `.so` or disable/bake non-essential Alembic caches for initial boot.
   - **Burst (`Unity.Burst.dll`)**: Allow Unity `2020.3.9f1` to recompile Burst jobs for `arm64-v8a`.
4. **Render Pipeline**:
   - Verify **HDRP** behavior on Android **Vulkan** or document/execute migration of shaders/materials to **URP** if Vulkan/HDRP proves incompatible or unperformant on target devices / Switch.

## 3. Acceptance Criteria
- [ ] `AssetRipper` completes extraction of `level0..level20`, `Assets/`, `ProjectSettings/`, and managed scripts without fatal errors.
- [ ] Reconstructed Unity project opens in Unity `2020.3.9f1` with zero C# compilation errors after decompilation fixes and Steamworks/Windows-plugin shims.
- [ ] Android `arm64-v8a` (IL2CPP) `.apk` builds cleanly.
- [ ] Built `.apk` boots to the main menu / first scene (`level0` / `TargetRenderHDRP`) inside the Docker Android Emulator (`docker/Dockerfile.android`, headless `Xvfb` + `/dev/kvm`) without crashing on missing native symbols.

## 4. Edge Cases
- **Decompilation artifacts**: ILSpy/AssetRipper may emit invalid C# for compiler-generated iterators (`IEnumerator`), lambdas, `unsafe` pointers, or Burst structs; fix per-file and record patterns.
- **Shader stripping / HDRP compute**: Android devices without Vulkan compute or Switch GLES paths will fail HDRP shaders unless migrated to URP.
- **Large asset footprint**: `IAmFish_Data` is ~9.8 GB; texture/audio compression settings (ASTC/Vorbis) will be needed for practical `.apk` size.

## 5. Out of Scope
- Committing extracted assets, decompiled game C# source, `.apk`, or `.nro` binaries to git.
- Recompiling `UnityPlayer.dll` (`x86_64`) to C.
- Nintendo Switch `.nro` `bionic`/`egl` shim implementation (to be specified in a subsequent spec once Android IL2CPP ARM64 output is validated).
