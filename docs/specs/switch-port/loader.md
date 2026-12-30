# Loader: design, findings and status

- **Status**: implemented; both libraries load and run their initializers in the Ryujinx emulator, not yet on a console.
- **Related**: [Plan](plan.md), [Spec](spec.md), [ADR 0003](../../adr/0003-cross-platform-bridge-and-urp-egl-strategy.md), [contract header](../../../switch/include/iamfish_exports.h), [Android runtime readiness](../unity-extraction-android/android-runtime-readiness.md).

## What the loader does
1. Reads the library from the SD card in place (no whole-file buffer): header, program headers, dynamic table, symbol and hash tables.
2. Validates: ELF64, little endian, AArch64, shared object, segments inside the file, no writable and executable page, no `PT_TLS`, no packed Android relocations.
3. Reserves one contiguous image. The image is written in heap memory, moved to the code region, and each span then gets its final permission (R+X for code, RW for data).
4. Applies relocations and reads `DT_INIT` and `DT_INIT_ARRAY` through the heap view, before the move takes that view away.
5. Flushes the instruction cache for the code only (the pages between code and data have no permission: a console stops
   when they are flushed, the emulator does not notice), then runs the initializers.
6. Calls `JNI_OnLoad(vm, NULL)` when the library exports it and the Android layer provides a VM.

Start-up order (`loader_startup.c`): `iamfish_android_init`, `iamfish_game_init`, then for each library in order: load, initializers, `JNI_OnLoad`. This is the same order as Unity's `NativeLoader` in `libmain.so`, which calls `dlopen` and then `JNI_OnLoad` for each library.

## Relocations and symbols
- Supported: `R_AARCH64_RELATIVE`, `R_AARCH64_ABS64`, `R_AARCH64_GLOB_DAT`, `R_AARCH64_JUMP_SLOT`, `DT_RELR` (packed relative relocations).
- Named fatal errors: `R_AARCH64_TLS_*`, `R_AARCH64_TLSDESC`, `R_AARCH64_IRELATIVE`, `R_AARCH64_COPY`, `DT_ANDROID_REL/RELA` (packed Android relocations), any `PT_TLS`.
- Lookup order for an undefined symbol: loaded libraries in load order, then the game table, then the Android table, then the unresolved path. Weak undefined symbols become 0. Other unresolved names become one stub each (functions) or one zeroed 256-byte block (data).
- Stubs: 2048 entries in `.text` (`horizon_stubs.c`), each `movz x16, #index; b common`. The common path saves every argument register, logs the first call by name and returns 0.
- Symbol lookup: `DT_HASH` and `DT_GNU_HASH`, versions ignored, defined global or weak symbols only.

## Findings from the real Unity libraries
Read in place from the local editor, never copied. Numbers from `scripts/switch/report_symbols.py` and the probe, checked against pyelftools.

| Library | RELATIVE | ABS64 | GLOB_DAT | JUMP_SLOT | Undefined (non-weak) | PT_TLS | Hash |
|---|---|---|---|---|---|---|---|
| Development `libunity.so` | 80964 | 260 | 28 | 381 | 366 (365 functions, `__sF` data) | none | DT_HASH |
| Release `libunity.so` | 52502 | 256 | 24 | 368 | 353 | none | DT_HASH |
| Release `libmain.so` | 9 | 0 | 0 | 11 | 11 | none | DT_HASH |

- No RELR, no packed Android relocations, no TLS relocations in any of the three.
- Thread pointer: `libunity.so` has 8832 `mrs ..., TPIDR_EL0` and no `msr`. 8826 of them read offset `0x28` within 8 instructions (stack guard, bionic slot 5); the other 6 were not traced. No `svc` instruction, so raw syscalls are not a concern for the loader.
- Undefined symbols that belong to the Android layer include `dl_iterate_phdr`, `dlopen`, `dlsym`, `dladdr`, `__errno`, `syscall`, the `pthread_*` family, `__android_log_*`, `__system_property_get`, `ALooper_*`, `ASensor*`, `ANativeWindow_*`, `eglGetProcAddress` and the `egl*` family, `inflate*`, and `__sF`.
- `libmain.so` is Unity's `NativeLoader` for Java: its `JNI_OnLoad` registers the `com/unity3d/player/NativeLoader` natives, and `load()` calls `dlopen` and `JNI_OnLoad` on `libunity.so` and `libil2cpp.so`. The Switch loader does that job itself, so `libmain.so` is not loaded. `JNI_OnLoad` is exported by both `libunity.so` and `libmain.so`, so lookup is per library.

## Thread block
- Libraries read `TPIDR_EL0`, not `TPIDRRO_EL0` (verified: the `mrs` survey above has no `TPIDRRO_EL0`). libnx's `__aarch64_read_tp` reads `TPIDRRO_EL0` (verified by disassembling `libnx.a`), and so do its IPC buffer and thread variables. The loader leaves that register alone and sets `TPIDR_EL0` to its own block.
- `iamfish_thread_attach()` ([thread_block.h](../../../switch/source/loader/thread_block.h)) allocates 512 bytes, places the pointer at offset 256 (room for negative slots), writes the pointer into slot 0 and the process-wide guard into offset `0x28`. It is idempotent and `iamfish_thread_detach()` frees the block.
- Every thread that runs library code must call attach first. The Android layer's pthread wrapper does this. The main thread is attached in `main.c`.

## Memory on Horizon
- `svcMapProcessCodeMemory` moves the image from the heap to the code region, using `envGetOwnProcessHandle()`. It is the same call that loads `.nro` files. `svcSetProcessMemoryPermission` then sets RX, RW or R per span.
- CodeMemory objects (`svcCreateCodeMemory`) were tried first and dropped: as far as we know the kernel maps their slave view as R or RX only, so writable data would be refused.
- The heap copy is never freed, because it backs the mapped image.

## Verified, assumed, missing
**Verified (executed on the host):**
- Parser, validation and relocation on 14 host tests (`tests/test_switch_loader_core.py`, `test_switch_loader_thread.py`, `test_switch_loader_tool.py`), using the portable core with a plain buffer and a runtime base that differs from the buffer.
- The real `libunity.so` (Development and Release) and `libmain.so`: relocation counts, the undefined-symbol set and the `JNI_OnLoad` offset match pyelftools (`tests/test_switch_loader_real.py`).
- Thread-block contract on the host (`thread_probe.c`).
- Named errors for bad magic, machine, type, truncation, W+X, TLS, packed tags and TLS relocations.

**Verified in the emulator (Ryujinx 1.4.0, 2026-12-29):**
- `libunity.so` and `libil2cpp.so` are mapped, relocated and protected, their initializers run, and both `JNI_OnLoad` calls return `0x10006`.
- The game runs to its main menu (see [Android layer](android-layer.md)).
- The thread block works on the main thread. The kernel of the emulator is not the real one, so a console can still differ.

**Findings of the first boot:**
- libnx mounts the SD card before `main`. Mounting it again returns an error, so the code asks for the device first.
- Without a homebrew launcher there is no process handle. [process_handle.c](../../../switch/source/loader/process_handle.c) copies our own through a local session.
- The emulator refuses a `.nro` without the metadata section, opens the file for writing, and needs more than 4 GiB of shared memory in Docker.

**Assumed (to check first on a console or an emulator):**
- The homebrew launcher grants the process handle and both calls. The loader checks this and reports it.
- Horizon leaves `TPIDR_EL0` zero for the main thread and keeps it per thread across switches (the thread context stores it).
- The libnx default heap is large enough for the image copies (about 38 MB for the Development `libunity.so` image, before `libil2cpp.so`). Not tuned.

**Missing:**
- Thread-local storage (`PT_TLS`) and the TLS relocation types. Not used by the real libraries, so they fail with a named error.
- Symbols from libraries loaded later are not visible to earlier ones (for example, if `libunity.so` needed `libil2cpp.so`, the call would go to a stub). `libmain.so` loads `libunity.so` before `libil2cpp.so` (its strings show this order), so the loader keeps it. Whether `libunity.so` needs symbols from `libil2cpp.so` is not measured yet.
- Unloading. Libraries stay loaded for the whole run.
- Errors after a partial map leak the mapping. Acceptable for a process that exits.

## Layout on the SD card (assumed)
- `sdmc:/switch/iamfish/lib/libunity.so` and `sdmc:/switch/iamfish/lib/libil2cpp.so`. The game-services layout in `scripts/switch_runtime` must agree.
- Log: `sdmc:/switch/iamfish/iamfish.log`, appended, one line per event.

## Contract changes wanted
- None required for the loader.
- Wanted from the Android layer: wire `dl_iterate_phdr` to `loader_iterate_phdr` (from [loader_api.h](../../../switch/source/loader/loader_api.h)), and `dlopen`/`dlsym` to the loader's registry (`loader_symbol_in_library`). Neither is in the contract header because the loader's own API is not part of the contract.
- Wanted from the game and Android modules: the weak defaults in `fallback_modules.c` show what each must provide. `iamfish_jni_vm()` must return a valid `JavaVM` before start-up, because `JNI_OnLoad` is called during start-up.

## Build and test
- Build: `python3 tools/build_switch.py` (uses the local devkitPro when `DEVKITPRO` is set, otherwise the `iamfish-switch` image). Output: `build/switch/iamfish.nro`, log in `generated/logs/`.
- Tests: `.venv/bin/python -m unittest discover -s tests -p "test_switch_loader*.py"`. Skipped without a C compiler; the real-library test is skipped without the Unity editor.
- Symbol report: `.venv/bin/python scripts/switch/report_symbols.py LIB.so [...] [--output PATH]` writes JSON under `generated/switch/`.
- `tools/check_all.py` does not run these tests yet. Adding them to it is a wanted change to that tool.
