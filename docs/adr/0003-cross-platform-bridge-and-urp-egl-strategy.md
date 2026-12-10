# ADR 0003: Cross-Platform Bridge, URP/EGL Migration & Switch Integration

- **Status**: Accepted
- **Date**: 2026-12-08
- **Related**: [ADR 0002](0002-unity-project-reconstruction-strategy.md), [Architecture](../sot/architecture.md), [Game Stack](../sot/game-stack.md)

## Context
As we progress through the **Linux (`StandaloneLinux64`) → Android (`arm64-v8a`, IL2CPP) → Nintendo Switch (`.nro`)** pipeline:
1. All three targets share the same reconstructed Unity `2020.3.9f1` codebase (`generated/unity_project/`) via conditional compilation (`#if UNITY_STANDALONE_LINUX`, `#if UNITY_ANDROID`, `#if IAMFISH_SWITCH_SHIM`) and platform-restricted `.asmdef` files.
2. Android IL2CPP produces two native `AArch64` libraries (`libunity.so` + `libil2cpp.so`) invoked by a thin Java `UnityPlayerActivity` host. Because the Nintendo Switch is also `AArch64`, a Switch `.nro` `so_loader` wrapper can load these `.so` binaries directly.
3. The original PC game uses **HDRP**, which requires Vulkan/compute shaders and cannot run on OpenGL ES 3.x (EGL).

## Decision
1. **Embed Switch-Ready C# Bridge in Android `libil2cpp.so`**:
   - Route platform-specific subsystems (audio, controller input, save paths) behind C# interfaces/bridges (`[DllImport("iamfish_switch_bridge")]` guarded by `#if IAMFISH_SWITCH_SHIM` or runtime fallback).
   - On Switch, the `.nro` `so_loader` resolves these bridge symbols directly to `libnx` (`audren` / `switch-sdl2` for audio, `padUpdate` for Joy-Con/Pro Controller, `sdmc:/switch/iamfish/saves/` for `persistentDataPath`), avoiding complex `OpenSL ES`, `AInputEvent`, and `JNI` emulation.
2. **HDRP (Vulkan) → URP (OpenGL ES 3.x / EGL) Conversion**:
   - Convert HDRP materials/shaders/lighting to **URP (`com.unity.render-pipelines.universal`)** inside the Unity project before building Android, and set Android Graphics API to **OpenGL ES 3.x (`OpenGLES3`)** so `libunity.so` natively targets `EGL` (`switch-mesa` + `libdrm_nouveau` on Switch).
3. **Switch Resource Budgets**:
   - Enforce **ASTC** texture compression, per-level scene streaming with `Resources.UnloadUnusedAssets()`, **2–3** Unity Job/Burst worker threads (3 game cores on Switch), and cooperative `svcSleepThread(0)` yielding in `pthread` shims.

## Consequences
- Single Unity codebase supports Linux smoke testing, Android `.apk`, and Switch `.nro` `so_loader` bring-up.
- URP + OpenGLES3 trades PC HDRP visual fidelity for broad Android GPU compatibility and direct `switch-mesa` EGL integration.

## Community Precedents (`libunity.so` + `libil2cpp.so` → Switch `libnx`)
- **Animal Crossing: Pocket Camp Complete (`acpc_nx`)**: loads Android ARM64 `libunity.so`, `libmain.so`, and `libil2cpp.so` on Switch using an `so_loader` over `libnx` (derived from TheOfficialFloW / fgsfds).
- **Ticket to Earth (`tte_nx`)**: native `libnx` wrapper running the Unity Android ARM64 build with a minimal JNI shim layer.
- **Daggerfall Unity (`daggerfall_nx`)**: loads the Unity Android ARM64 build on Switch via `so_loader`.
- **Sonic Dream Team-NX**: Unity wrapper running on Switch with Vulkan via Mesa/NVK.
