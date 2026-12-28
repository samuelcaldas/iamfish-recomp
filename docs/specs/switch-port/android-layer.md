# Android Layer for the Switch Port

Part of the [Nintendo Switch Foundation plan](plan.md). This module serves the C library, pthread, liblog, libandroid, libdl and JNI calls that the Unity Android libraries make, on top of libnx and devkitA64 newlib.

## Scope
- Code: `switch/source/android/`. Symbol gate: `scripts/switch/audit_symbols.py`. Evidence extractor: `scripts/switch/extract_android_evidence.py`.
- Tests: `tests/test_switch_android_symbols.py` (gate), `tests/test_switch_android_host.py` (host C drivers, skipped without a C compiler).
- Contract: `switch/include/iamfish_exports.h` is not changed here. Requested changes are at the end.

## Evidence (verified)
Read from the Unity 2020.3.9f1 `arm64-v8a` IL2CPP libraries (read only, never copied into git). Counts are imports per variant.

| Library | Variant | Imports | Implemented | Stub | Owned by game |
|---|---|---|---|---|---|
| libunity.so | Release | 353 | 280 | 53 | 20 (EGL) |
| libunity.so | Development | 366 | 290 | 56 | 20 (EGL) |
| libmain.so | both | 11 | 11 | 0 | 0 |

- Missing: 0 in both variants (gate passes with `IAMFISH_ANDROID_LIBS_DIR`).
- Origins (Release libunity): libc 260, libm 32, libdl 6, libandroid 27, EGL 20, liblog 3, zlib 5. No OpenSL, no C++ runtime, no GLES symbols (GLES is resolved at run time through `eglGetProcAddress`).
- NEEDED of libunity: libandroid, liblog, libz, libEGL, libm, libdl, libc. Zlib needs `-lz` from the devkitPro portlib; the loader Makefile does not link it yet.
- JNI natives found by `RegisterNatives` in libunity include `initJni`, `nativeRender`, `nativeRecreateGfxState`, `nativeSendSurfaceChangedEvent`, `nativeResume`, `nativeFocusChanged`, `nativePause`, `nativeDone`, `nativeApplicationUnload`, and the input and audio natives (full list from `extract_android_evidence.py`).
- JNI classes and members Unity looks up (served by the layer): `UnityPlayer`, `ClassLoader`, `Locale`, `Context` methods (files, package, display metrics, `getProperty` for audio output rate and buffer, `SDK_INT`, `RELEASE`).
- Unity's own calls such as `sysconf(0x28)`, `clock_gettime` with ids 1 and 7, `mmap` with flags 0x22, `futex` (syscall 98), `sched_getaffinity` (syscall 123) and `prctl(PR_SET_NAME)` are handled as described in `switch/source/android/android_libc_*.c`.

## Start-up sequence
The loader owns the sequence; the layer supplies the parts it calls.

1. Loader calls `iamfish_android_init()`: JNI tables are built (the VM and env are valid from here on), TZ is set to `<-03>3`, the time service starts. Returns 0.
2. Loader loads `libunity.so` from `IAMFISH_DATA_ROOT/lib/`, then `libil2cpp.so`, and calls each `JNI_OnLoad(iamfish_jni_vm(), NULL)`. Its `RegisterNatives` calls fill the native table (`android_jni_register`). `JNI_OnLoad` must return 0x10006 (or a value below 0x10007).
3. Game module starts (`iamfish_game_init`).
4. Someone must call `android_boot_init_player()` once the natives are registered. It calls `UnityPlayer.initJni(activity)`. It is not called by the loader yet (see requests).
5. Then the render loop: `nativeRecreateGfxState(surface)`, `nativeSendSurfaceChangedEvent`, `nativeResume`, `nativeFocusChanged(true)`, then `nativeRender()` per frame. Exit: `nativePause`, `nativeDone`, `nativeApplicationUnload`.

Change from the earlier evidence: `libmain.so` is not loaded. Its job (`NativeLoader.load`, which dlopens libunity and libil2cpp and calls JNI_OnLoad) is done by the loader in step 2. The `NativeLoader` natives are therefore not needed.

## Structure
| Area | Files |
|---|---|
| Paths (Android to SD card) | `android_paths.[ch]` (rules in `android_map_path`) |
| Struct layouts | `android_bionic.h` (static asserts), `android_stat.[ch]` |
| Error numbers and flags | `android_errno.[ch]` (newlib to Linux, both directions) |
| libc wrappers | `android_libc.h`, `android_libc_files.c`, `android_libc_stdio.c` (`__sF` stride 152 mapped to newlib stdin/stdout/stderr), `android_libc_sys.c`, `android_libc_time.c`, `android_libc_mem.c` (anonymous mappings only), `android_libc_misc.c` |
| pthread on libnx | `android_pthread.h`, `android_pthread_thread.c` (attach/detach hooks, three cores), `android_pthread_mutex.c`, `android_pthread_cond.c`, `android_pthread_api.c` (signature adapters) |
| dl and liblog | `android_dl.[ch]` (loader and table routing), `android_log.[ch]` |
| libandroid | `android_libandroid.[ch]` (looper, native window via the game hook) |
| JNI | `android_jni.h`, `android_jni_env.c`, `android_jni_calls.c`, `android_jni_handles.c`, `android_jni_natives.c`, `android_jni_served.c`, `android_boot.[ch]` |
| Export table | `android_exports.c` with `android_exports_libc.inc`, `android_exports_system.inc`, `android_stubs.def` |
| Entry points | `android_init.c` |

Export table convention: `{"symbol", (const void *)address}` in `.inc` or `.c` tables. Stubs are listed in `android_stubs.def` as `ANDROID_STUB(name)` (returns 0) or `ANDROID_STUB_ERR(name)` (returns -1 with ENOSYS). Each stub logs its first call.

## Verified and assumed
Verified:
- Gate result above; every name Unity imports is in a table or owned by game.
- All 233 JNI slots are bound; GetVersion, FindClass, GetMethodID, NewStringUTF, GetStringUTFChars, RegisterNatives, GetJavaVM, GetEnv, ExceptionCheck tested on the host; an unimplemented slot logs and returns 0.
- Host C drivers pass with `-Werror` (path mapping, errno and flag translation, stat and dirent layout, log lines, dl routing, `dl_iterate_phdr`, JNI table, RegisterNatives, boot call).
- devkitA64 (`devkitpro/devkita64`) compiles every layer file with `-Wall -Wextra` and no diagnostics.
- Every libc, sysbase, libm and libnx reference of the layer resolves in devkitA64's archives. Unresolved after that: the loader and game hooks (below) and zlib.

Assumed, not verified on a device:
- Bionic `_SC_PAGESIZE` is 40 (the value libunity passes); bionic `FILE` is 152 bytes; `pthread` and `sem` layouts only need the first bytes.
- Thread attach and detach names match `switch/source/loader/thread_block.h` (on `fix/urp-588`); the weak declarations in `android_hooks.h` follow that header.
- `ANativeWindow_fromSurface` returns the game's `iamfish_native_window()`.
- Nothing has run on a console or emulator. No `.nro` has been linked yet (the layer is not merged with the loader).

## Risks
- Float and double returns: stubs return integer 0. `ASensor_getResolution` returns a float and is therefore unreliable (sensors are absent anyway).
- `mmap` of files is refused; only anonymous mappings are served. `mprotect` is a no-op.
- `futex` is a polling sleep, not a real wait queue. Expect latency under contention.
- Newlib `strerror` and `perror` messages are newlib's, not bionic's.
- Stat nanosecond fields are zero; directory entry types are unknown.
- Zlib link: `-lz` (devkitPro portlib) must be added to the loader Makefile.
- Static buffers in `readdir`, `dlopen` handle names and the looper token are not thread-safe.
- The StreamingAssets read path uses Java `AssetManager` (`getAssets`), which is served only as an object; `open` and `list` are not served. Game files must be on the SD card under the mapped folders.

## Requests for other modules
- Contract (`switch/include/iamfish_exports.h`): add a function, for example `int iamfish_android_start_player(void)`, that the game module or loader calls after `libunity` is loaded to run `UnityPlayer.initJni`. Without it nothing calls `initJni`.
- Loader Makefile: link `-lz` (portlib zlib), and keep `source/android` in `SOURCE_DIRS` (already there).
- Loader: call `iamfish_thread_attach` on the main thread (already documented in `thread_block.h`).
- Game module: provide `iamfish_native_window()` and the EGL names.
- Merge: `fix/urp-588` contains the loader; this layer has not been merged into `switch-android`, as the work was limited to its own branch.

## Threads and memory
- Each thread finds its record through a thread-local pointer. The main thread and threads made by other modules get a record of their own.
- Game threads run at priority `0x3B`, the only one Horizon time-slices, so a spinning worker cannot hold a core.
- A finished detached thread is reclaimed when the next thread starts. Key destructors run at thread exit.
- Semaphores live inside the caller's `sem_t`, so their number is not limited. `pthread_once` may be nested.
- Static recursive mutexes are recognised by their bionic initial value.
- `munmap` accepts part of a block. The memory is freed only when every page of the block has been unmapped.

These points are compiled and reviewed, not run: the host tests do not cover code that needs libnx.
