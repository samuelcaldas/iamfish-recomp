# Plan: Nintendo Switch Foundation

[Spec](spec.md). Three modules are built in parallel and meet only at [`switch/include/iamfish_exports.h`](../../../switch/include/iamfish_exports.h). The loader design, its findings and its open checks are in [loader.md](loader.md).

| Module | Folder | Provides |
|---|---|---|
| Loader | `switch/source/loader/`, `switch/source/main.c`, `switch/Makefile` | ELF mapping, relocation, symbol lookup, thread pointer setup, start-up, log, `.nro` build |
| Android layer | `switch/source/android/` | libc, pthread, liblog, libandroid, libdl and JNI as `libunity.so` expects them |
| Game services | `switch/source/game/`, `scripts/switch_runtime/` | EGL and GLES, input, audio, saves, the C# side of `iamfish_switch_bridge`, data layout for the SD card |

## Order
1. Foundation: the three modules, with host tests and a symbol gate.
2. Joint link: `libunity.so` resolved with zero missing symbols.
3. First boot with the libraries of the first Android build, menu and one level.
4. Memory, threads and frame rate on hardware.

State on 2026-12-29: step 3 reaches the main menu in the emulator. The pad works in the menus. A level and sound are open. Step 4 needs a real console.

## Sub-docs
- [Android layer](android-layer.md): evidence from the Unity libraries, start-up sequence, verified and assumed items, risks, and contract requests.
- [Button labels](button-labels.md): the names and pictures that replace those of an Xbox controller.
- [Game services](game-services.md): window, EGL, pad, saves, audio status, data packaging and the installer, with verified and assumed items.
- [Memory budget](memory-budget.md): full and applet mode budgets from the readiness numbers, accounting rules and what is still unmeasured.
- [ADR 0007](../../adr/0007-switch-input-route.md): the input route decision and its evidence.
