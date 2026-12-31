# Android Layer for the Switch Port

Part of the [Nintendo Switch Foundation plan](plan.md). This module serves the C library, pthread, liblog, libandroid, libdl and JNI calls that the Unity Android libraries make, on top of libnx and devkitA64 newlib.

## Scope
- Code: `switch/source/android/`. Symbol gate: `scripts/switch/audit_symbols.py`. Evidence extractor: `scripts/switch/extract_android_evidence.py`.
- Tests: `tests/test_switch_android_symbols.py` (gate), `tests/test_switch_android_host.py` (host C drivers for paths, JNI, Java classes and memory, skipped without a C compiler), `tests/test_switch_bionic_constants.py` (every hand-written bionic constant against the NDK headers).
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
- NEEDED of libunity: libandroid, liblog, libz, libEGL, libm, libdl, libc.
- JNI natives found by `RegisterNatives` in libunity include `initJni`, `nativeRender`, `nativeRecreateGfxState`, `nativeSendSurfaceChangedEvent`, `nativeResume`, `nativeFocusChanged`, `nativePause`, `nativeDone`, `nativeApplicationUnload`, and the input and audio natives (full list from `extract_android_evidence.py`).
- JNI classes and members Unity looks up (served by the layer): `UnityPlayer`, `ClassLoader`, `Locale`, `Context` methods (files, package, display metrics, `getProperty` for audio output rate and buffer, `SDK_INT`, `RELEASE`).
- Unity's own calls such as `sysconf(0x28)`, `clock_gettime` with ids 1 and 7, `mmap` with flags 0x22, `futex` (syscall 98), `sched_getaffinity` (syscall 123) and `prctl(PR_SET_NAME)` are handled as described in `switch/source/android/android_libc_*.c`.

## Start-up sequence
The loader owns the sequence; the layer supplies the parts it calls.

1. Loader calls `iamfish_android_init()`: JNI tables are built (the VM and env are valid from here on), TZ is set to `<-03>3`, the time service starts. Returns 0.
2. Loader loads `libunity.so` from `IAMFISH_DATA_ROOT/lib/`, then `libil2cpp.so`, and calls each `JNI_OnLoad(iamfish_jni_vm(), NULL)`. Its `RegisterNatives` calls fill the native table (`android_jni_register`). `JNI_OnLoad` must return 0x10006 (or a value below 0x10007).
3. Game module starts (`iamfish_game_init`).
4. `main.c` calls `iamfish_android_start_player()`: `initJni`, `nativeRecreateGfxState`, `nativeSendSurfaceChangedEvent`, `nativeResume`, `nativeFocusChanged(true)`.
5. `main.c` calls `iamfish_android_render_frame()` until it returns 0, then `iamfish_android_stop_player()`.

Change from the earlier evidence: `libmain.so` is not loaded. Its job (`NativeLoader.load`, which dlopens libunity and libil2cpp and calls JNI_OnLoad) is done by the loader in step 2. The `NativeLoader` natives are therefore not needed.

## Structure
| Area | Files |
|---|---|
| Paths (Android to SD card) | `android_paths.[ch]` (rules in `android_map_path`) |
| Struct layouts | `android_bionic.h` (static asserts), `android_stat.[ch]` |
| Error numbers and flags | `android_errno.[ch]` (newlib to Linux, both directions) |
| libc wrappers | `android_libc.h`, `android_libc_files.c`, `android_libc_stdio.c` (`__sF` stride 152 mapped to newlib stdin/stdout/stderr), `android_libc_sys.c`, `android_libc_time.c`, `android_libc_mem.c` and `android_vm.[ch]` (see [Memory](#memory)), `android_libc_misc.c` |
| pthread on libnx | `android_pthread.h`, `android_pthread_thread.c` (attach/detach hooks, three cores), `android_pthread_mutex.c`, `android_pthread_cond.c`, `android_pthread_api.c` (signature adapters) |
| dl and liblog | `android_dl.[ch]` (loader and table routing), `android_log.[ch]` |
| libandroid | `android_libandroid.[ch]` (looper, native window via the game hook) |
| JNI | `android_jni.h`, `android_jni_env.c`, `android_jni_calls.c`, `android_jni_handles.c`, `android_jni_natives.c`, `android_jni_served.c`, `android_jni_locals.c`, `android_jni_arrays.c`, `android_boot.[ch]` |
| Java classes | `android_java*.[ch]`, `android_package.[ch]`, `android_input.h` (see [Java classes](#java-classes)) |
| Files Unity reads from Linux | `android_system_files*.[ch]` |
| Diagnostics | `android_trace.[ch]` (library addresses on the stack when a memory request fails) |
| Export table | `android_exports.c` with `android_exports_libc.inc`, `android_exports_system.inc`, `android_stubs.def` |
| Entry points | `android_init.c` |

Export table convention: `{"symbol", (const void *)address}` in `.inc` or `.c` tables. Stubs are listed in `android_stubs.def` as `ANDROID_STUB(name)` (returns 0) or `ANDROID_STUB_ERR(name)` (returns -1 with ENOSYS). Each stub logs its first call.

## Java classes
There is no Java machine. Each class Unity calls is imitated in C, and a member that is not served is logged with its signature.

| Area | File |
|---|---|
| Strings, lists, boxed numbers, exceptions | `android_java_language.c`, `android_jni_arrays.c` |
| Files and folders | `android_java_files.c` |
| Package name, version and build id, read from `package.txt` | `android_java_package.c`, `android_package.c` |
| PlayerPrefs, stored as `saves/playerprefs.txt` | `android_java_preferences.c` |
| Pad as `KeyEvent` and `MotionEvent` ([ADR 0007](../../adr/0007-switch-input-route.md)) | `android_java_input.c` |
| Display, orientation, volume, constants | `android_java_display.c` |
| `Handler`, `Looper`, `HandlerThread`, `Message`, `Choreographer` | `android_java_looper.c`, one real thread per looper, frame times from the vertical sync |
| Java interfaces implemented in native code (`JNIBridge`) | `android_java_proxy.c` |

Local references end with the native call that made them (`android_jni_locals.c`). Without that, the pool of 8192 objects would run out in a few minutes.

`StreamingAssets` is read by Unity from `base.apk` and the OBB, which stay as archives on the card. `AssetManager` calls from Java (`open`, `list`) are not served.

## Memory
Unity and the C# collector reserve hundreds of MiB and use little of them. `android_vm.c` keeps reserved ranges without memory and backs them in 64 KiB units when `mprotect` or `mmap` makes them usable. File mappings are private copies of the file. The Horizon part is `android_vm_nx.c`.

## Waiting and system files
- `futex` uses the address arbiter of Horizon, with timeouts (`android_futex_nx.c`).
- `/dev/urandom` reads the random device of newlib (`android_random_nx.c`).
- An `.obb` or `.apk` that exists only as `.partNNN` pieces is opened through a read-only newlib device, `parts:` (`android_parts.c`, `android_parts_nx.c`). A piece of the wrong size, from a copy that stopped, makes the open fail. The device also reads ahead (`android_read_cache.c`: 16 KiB at a new place, doubled up to 512 KiB while requests follow one another, 8 blocks for all open files, 4 MiB at most), because the game asks for about 16 KiB at a time; an archive stored whole is opened through it for that reason. The engine opens the same archive for almost every asset, so each archive is opened once and stays open (`android_archive.c`), and the 30-byte headers inside it are remembered (`android_read_heads.c`).
- `/proc/cpuinfo`, `/proc/meminfo` and `/sys/devices/system/cpu` are written below `system/` on the card at each start.
- `dlopen` of a library that is not loaded fails. A handle that pretended to work made Unity use the GL functions of an absent library.

## C# runtime (libil2cpp)
The first APK (2026-12-29) gave the real `libil2cpp.so` and a third library, `lib_burst_generated.so`. Together they need 55 names that libunity does not use. They are in `android_libc_runtime.[ch]` and `android_exports_runtime.inc`. Check them with `scripts/switch/audit_symbols.py --built-libs DIR`, where `DIR` holds the `.so` files of the APK. The gate shows that a name exists, not that it behaves correctly.

### Garbage collector
The collector (`bdwgc/pthread_stop_world.c`) stops the other threads with `pthread_kill`. Each stopped thread runs a signal handler that stores its stack pointer, posts a semaphore and waits in `sigsuspend`. Horizon has no signals, so the layer imitates them:

1. `sigaction` keeps the handler of each signal (`android_signals.c`).
2. `android_pthread_kill` pauses the target with `threadPause`, reads its registers with `threadDumpContext` and writes them below the target's stack pointer, where the collector finds references held only in registers (`android_signals_nx.c`).
3. The handler runs on the target's stack but on the sender's thread, with `pthread_self` answering as the target (`android_stack_switch.c`).
4. In `sigsuspend`, control returns to the sender and the target stays paused. The restart signal lets the handler finish, and `threadResume` follows.

The sender holds the locks of `malloc` and of the mapping table until every thread is running again, because the collector maps memory while the others are paused. Code that runs in that window must not log.

Tested: `tests/test_switch_signals.py` builds Unity's own collector for AArch64 and runs it over this code under qemu, with six threads that hold their data only in local variables. The libnx part (`android_signals_nx.c`) has its own test: `.venv/bin/python scripts/switch/run_emulator.py --seconds 110 --arguments=" -iamfish-gc-stress"` stops and restarts six allocating threads for 80 s and logs `gc stress: passed`. It found that the emulator reports a pause before the thread has stopped, so the layer read an old stack pointer and overwrote live data; the game froze minutes later. The layer now waits for two equal readings and writes 16 KiB below the pointer. Passed twice on 2026-12-29 (about 97,000 rounds each). With the fix, a 25 minute run through the menus into Gold_1 ended alive and still drawing (`outputs/switch_emulator/2026-12-29_111431`); before it, the game froze after about 1,000 s. Not run on a console. The official kernel does not report `x0` to `x18` of a thread inside a system call; the compiler already treats them as lost there.

## Verified and assumed
Verified:
- Gate result above; every name Unity imports is in a table or owned by game.
- All 233 JNI slots are bound; GetVersion, FindClass, GetMethodID, NewStringUTF, GetStringUTFChars, RegisterNatives, GetJavaVM, GetEnv, ExceptionCheck tested on the host; an unimplemented slot logs and returns 0.
- Host C drivers pass with `-Werror` (path mapping, errno and flag translation, stat and dirent layout, log lines, dl routing, `dl_iterate_phdr`, JNI table, RegisterNatives, boot call).
- devkitA64 (`devkitpro/devkita64`) compiles every layer file with `-Wall -Wextra` and no diagnostics.
- Every libc, sysbase, libm and libnx reference of the layer resolves in devkitA64's archives.

Assumed, not verified on a device:
- Bionic `FILE` is 152 bytes; `pthread` and `sem` layouts only need the first bytes.
- Thread attach and detach names match `switch/source/loader/thread_block.h` (on `fix/urp-588`); the weak declarations in `android_hooks.h` follow that header.
- `ANativeWindow_fromSurface` returns the game's `iamfish_native_window()`.
- Nothing has run on a console. In the emulator (2026-12-29) the game reaches its main menu with the picture correct and no crash.

## Risks
- Float and double returns: stubs return integer 0.
- `mprotect` only decides whether memory exists. Read-only and execute rights are not enforced.
- Newlib `strerror` and `perror` messages are newlib's, not bionic's.
- Stat nanosecond fields are zero; directory entry types are unknown.
- Static buffers in `readdir`, `dlopen` handle names and the looper token are not thread-safe.

## Requests for other modules
- Loader: call `iamfish_thread_attach` on the main thread (already documented in `thread_block.h`).
- Game module: provide `iamfish_native_window()` and the EGL names.

## Threads and memory
- Each thread finds its record through a thread-local pointer. The main thread and threads made by other modules get a record of their own.
- Every thread, the main one included, runs at priority `0x3B`, the only one Horizon time-slices, so a spinning worker cannot hold a core. A main thread with a higher priority froze the game: it waited on a spin lock by yielding, and Horizon never yields to a lower priority, so the owner of the lock did not run.
- Unity names its threads with `prctl(PR_SET_NAME)`, and the name decides the cores (`android_thread_cores.c`): the drawing thread (`UnityGfx...`) has core 1 for itself, job threads (`Job....`) prefer core 2 and may use the main core 0, and all others start on core 2. Without this the drawing thread shared a core with the job threads.
- A finished detached thread is reclaimed when the next thread starts. Key destructors run at thread exit.
- Semaphores live inside the caller's `sem_t`, so their number is not limited. `pthread_once` may be nested.
- Static recursive mutexes are recognised by their bionic initial value.
- `munmap` accepts part of a block. The memory is freed only when every page of the block has been unmapped.

The host tests do not cover code that needs libnx. That code runs in the emulator only.

## Characters are bent on the processor

With `gpuSkinning` on, Unity bends characters in a compute shader. The Switch emulator does not run the memory instructions (`Ld`, `St`) that the driver makes of it, so every fish was invisible. The Android package, which the Switch edition uses, is built with the setting off (`skin_on_processor` in `scripts/build_unity_android.py`). Seen on 2026-12-29: the fish shows in the opening scene of Gold_1. The cost on a console is not measured.

## Three physics steps per frame at most

The game allows 0.33 s of physics per frame, which is 20 steps. On a slow device each slow frame asks for 20 steps in the next one, and the frame rate stays at the bottom. The Android package allows 0.05 s, which is 3 steps (`limit_physics_steps` in `scripts/build_unity_android.py`). Below 20 frames per second the game now runs in slow motion. Measured on the emulator on 2026-12-29 in the opening scene of Gold_1: from 3 to 4 frames per second before, to 6 to 8 after. The other time is spread over the whole of Unity's drawing and scripts, with no single cause. A console was not measured.

## The name of the controller

Rewired chooses a button map by the name of the controller. The layer first said "Microsoft X-Box 360 pad". On Android such a pad sends its Back button as the BACK key, so Rewired waited for that key and `-` did nothing in the game. Sending BACK is no solution: the game's keyboard map reads the same key as pause and as B. The layer now says "Razer Serval". Its map in `ControllerDataFiles` has the same sticks, triggers and buttons, and takes this button from `BUTTON_SELECT`. `tests/test_switch_controller_name.py` compares both maps when the project is extracted.

## The controller lists its axes

Unity ignores each axis that `InputDevice.getMotionRanges` does not list. The layer lists both sticks, both triggers and the directional cross (`android_java_input.c`). Tested in the emulator on 2026-12-29 with `-iamfish-player-probe`: the game receives both sticks, A, B, X, Y, L, R, ZL, ZR and `+`. The right stick turns the camera, ZR and ZL choose the control mode in the pause menu.

## Touch screen and accelerometer

Part of [Touch, Tilt and Threads](../touch-and-tilt/spec.md).

- `game_touch_nx.c` reads the fingers and gravity with libnx. `android_touch.c` turns two sets of fingers into the events that Android would send: one for each finger that leaves or lands, one move for the others. They come from device 2, which is not in the list of devices, so Rewired does not take the screen for a controller.
- `android_sensors.c` answers the `ASensor` functions with one accelerometer at about 60 samples a second. The console gives the pull of gravity in g and Android the push against it in m/s2, so the sign changes. The axes come from descriptions of the hardware and are not proven on a console.
- Tested on the host by `tests/test_switch_android_devices.c`.
