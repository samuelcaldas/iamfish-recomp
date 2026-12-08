# ADR 0002: Unity Project Reconstruction & Android-First Strategy

- **Status**: Accepted
- **Date**: 2026-12-08
- **Supersedes (strategy)**: Initial PC `x86_64 -> C` static recompilation assumption in [architecture.md](../sot/architecture.md)

## Context
Inspection of the unpacked game binaries in `original/I Am Fish/` revealed critical architectural facts:
1. **Engine & Scripting Backend**: *I Am Fish* (v1.1.1, Bossa Studios) is built on **Unity 2020.3.9f1** using the **Mono** backend (`MonoBleedingEdge/`), **not** IL2CPP and not a monolithic C/C++ game binary.
2. **Code Accessibility**: All game logic resides in unobfuscated .NET CIL assemblies inside `original/I Am Fish/IAmFish_Data/Managed/` (`Assembly-CSharp.dll`, `Bossa.dll`, `IAF.Plugins.dll`, `IAF.Wwise.dll`, etc.), with readable original class/method symbols intact.
3. **Native Binary Reality**: `IAmFish.exe` (889 KB) is a minimal launcher; `UnityPlayer.dll` (28 MB, `x86_64`) is the compiled Unity engine (DirectX, PhysX, Mono JIT host, asset loader). Statically lifting a 28 MB `x86_64` engine + JIT runtime to C for ARM64 targets (Android/Switch) would require reimplementing DirectX, Win32 threading/TLS, and W^X-restricted JIT execution.
4. **Render Pipeline & Plugins**: The game uses **HDRP** (`Unity.RenderPipelines.HighDefinition.Runtime.dll`) and `x86_64` native plugins (Wwise, Rewired DirectInput, Alembic `abci.dll`, Unity Burst `lib_burst_generated.dll`, Steamworks `steam_api64.dll`).

## Decision
We pivot from `x86_64 -> C` static recompilation of `UnityPlayer.dll` to a **Unity Project Reconstruction + Android-First** pipeline:
1. **Extract & Reconstruct**: Decompile the managed C# assemblies (`ILSpy` / `AssetRipper`) and extract scenes, prefabs, assets, and settings into a **Unity `2020.3.9f1`** project.
2. **Primary Target — Android (`arm64-v8a`, IL2CPP)**:
   - Replace/stub PC-only native plugins (`steam_api64.dll`, `Rewired_DirectInput.dll`, `x86_64` Wwise/Alembic) with Android equivalents or stubs.
   - Address HDRP compatibility (Vulkan on high-end Android or migration to URP for broad Android/Switch GPU support).
   - Export a native Android `.apk` (`IL2CPP` ARM64) directly from Unity.
3. **Secondary Target — Nintendo Switch (`.nro` homebrew via `devkitA64` / `libnx`)**:
   - Leverage the clean **ARM64 (AArch64)** Android IL2CPP + GLES3/Vulkan output (or the extracted C# + assets) rather than lifting `x86_64` PC binaries, since Switch (`AArch64`) shares the same CPU ISA and POSIX/GLES-aligned graphics model.

## Alternatives Considered
- **Static `x86_64 -> C` recompilation of `IAmFish.exe` + `UnityPlayer.dll`**: Rejected as disproportionate effort; requires lifting 28 MB of Unity C++ internals plus Mono JIT + DirectX11 + Win32.
- **Direct rewrite in Godot/custom engine for Switch**: Kept as a fallback for Switch if an Android `libunity.so` ARM64 shim proves too heavy, though PhysX/water/aquarium physics would need reimplementation.

## Consequences
- Orders of magnitude less reverse engineering: C# gameplay code and Unity scenes are recovered almost losslessly.
- Engineering effort shifts to: (a) fixing C# decompilation artifacts, (b) plugin/SDK replacement (Wwise, Rewired, Steamworks, Alembic, Burst), and (c) HDRP-to-mobile/Switch rendering adaptation (see [Game Stack]( ../sot/game-stack.md) and [Unity Extraction Spec](../specs/unity-extraction-android/spec.md)).
