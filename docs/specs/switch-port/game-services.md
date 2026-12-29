# Game services for the Switch

[Plan](plan.md) · [Spec](spec.md) · [Memory budget](memory-budget.md) · [ADR 0007: input route](../../adr/0007-switch-input-route.md)

This module gives the game what Unity expects from a console: a window and GLES3 context, pad input, saves, audio and a data layout on the SD card. Read this before changing `switch/source/game/`, `scripts/switch_runtime/`, `scripts/switch_install/`, `scripts/switch_package/` or `scripts/switch/package_data.py`.

## Status at a glance

| Area | Code | Host tests | Devkit build | On a console or emulator |
|---|---|---|---|---|
| Pure logic: pad layout, EGL bookkeeping, save commit | `game_*.c` (no platform calls) | Yes (C harness, ASan and UBSan) | n/a | No |
| Horizon glue: window, pad, EGL wrappers, GL log, exports | `game_module.c`, `game_display_nx.c`, `game_pad_nx.c`, `game_egl_wrap.c`, `game_gl_log.c`, `game_exports.c` | No | Yes, no warnings | Emulator: main menu drawn |
| Save ABI on stdio and Horizon | `game_save_abi.c`, `game_save_stdio.c` | Logic only | Yes | No |
| Audio output (`FMODAudioDevice`, `audout`) | `android_java_audio.c`, `android_audio_out_nx.c` | Yes (class and thread) | n/a | No |
| C# runtime (pad snapshot, stick mapping, save facade) | `scripts/switch_runtime/*.cs` | Yes (csc harness, run with dotnet) | n/a | No |
| Installer into the Unity project | `scripts/install_switch_runtime.py` | Yes (synthetic projects) | n/a | No |
| Data packager | `scripts/switch/package_data.py` | Yes (synthetic zips) | n/a | Emulator: tree of the partial build |

"Devkit build" means the object files compile with devkitA64 under `-Wall -Wextra -Werror` and `tools/build_switch.py` links `build/switch/iamfish.nro` with no warnings. A link proves that symbols resolve. It does not prove that anything runs.

## Graphics

- **Window.** `iamfish_game_init` mounts `sdmc:`, creates the default layer and native window, and sizes it from the console mode: 1280x720 handheld, 1920x1080 docked (`game_display_size_for_mode`). Failure stops start-up, as the loader requires.
- **Surface size.** switch-mesa answers a width and height of 0 until the first frame, and leaves the window at 1x1 when it destroys a surface. Unity asks before the first frame and would draw into 1x1 pixels. So `eglQuerySurface` answers with the size chosen at start-up (`iamfish_display_size`), and `eglCreateWindowSurface` restores the size of the window first. The Android layer reports the same size to Java.
- **EGL table.** `game_exports.c` exports the EGL names that `libunity.so` imports. Most resolve straight to switch-mesa. Eight are wrappers (`game_egl_wrap.c`): `eglChooseConfig`, `eglCreateWindowSurface`, `eglCreatePbufferSurface`, `eglDestroySurface`, `eglMakeCurrent`, `eglQuerySurface`, `eglGetCurrentSurface`, `eglSwapBuffers`. `eglGetProcAddress` returns the wrapper for those names, so a lookup by name sees the same behaviour.
- **Fake pbuffers.** switch-mesa has no pbuffer surfaces. `eglChooseConfig` removes the PBUFFER bit from `EGL_SURFACE_TYPE`, and `eglCreatePbufferSurface` returns a fake handle from a pool of 8. Fake handles bind as `EGL_NO_SURFACE`, which is allowed through `KHR_surfaceless_context`. The wrapper keeps the draw and read handles for each thread so `eglGetCurrentSurface` can answer.
- **Thread binding.** Mesa refuses a context that is current on another thread (`EGL_BAD_ACCESS`, from `eglcontext.c`). The wrapper keeps its own table of 8 bindings keyed by thread pointer. It reads the thread pointer with `__builtin_thread_pointer()`, which matches the loader's `-mtp=soft` setup.
- **Compressed textures.** switch-mesa enables ASTC and ETC2 only for the chip number `0x12b`, but `libdrm_nouveau` gives it the family, `0x120`. Every compressed texture was then expanded to RGBA in memory. `game_gpu_identity_nx.c` gives the full number, on the console as in the emulator. The log must say `gl renderer: NV12B`.
- **Memory log.** Each new peak of the heap is logged (`game_memory_log_nx.c`), and the [memory budget](memory-budget.md) uses these lines.
- **Texture copies.** switch-mesa offers `glCopyImageSubData`, but the call copies nothing in the emulator and reports no failure to Unity. The sky and height fog pass ends with such a copy, so until 2026-12-29 the Switch edition never showed sky or fog. `game_gl_copy.c` gives the game a copy through two framebuffers. Compressed textures and copies of several layers still go to the driver. Test: `tests/test_switch_gl_copy.py`. To see it in the emulator, start with `-iamfish-environment-debug=background-pre`: the menu must turn into a mask. A console was not tested.
- **GL log.** The first successful `eglMakeCurrent` logs `GL_VERSION`, renderer, shading language, texture limits and five extension flags (`game_gl_log.c`). These are the numbers the hardware must confirm. Nothing reads them yet.

### What switch-mesa offers (derived from source, not measured)

Taken from the switch-mesa 20.1.0-rc3 sources and the Mesa version code, not from a console:

- GLES 3.0 is reachable. GLES 3.1 is blocked because the Maxwell driver reports zero hardware atomic counters, so compute shaders and atomic counters are unavailable.
- ASTC and ETC2 are enabled only on Tegra X1 (`chipset == 0x12b`) and sampler-only for ASTC.
- RGBA16F is renderable and blendable. R11G11B10 float is renderable. R9G9B9E5 is sampler-only.
- The Switch build of Mesa uses TGSI, not NIR.

Each of these facts must be checked with the GL log on a real console or in an emulator before anything depends on it.

## Input

- **ABI.** `iamfish_pad_read(player, IamFishPadState*)` and `iamfish_pad_rumble(player, low, high)` are exported. The logical button bits are `IAMFISH_PAD_*` in `game_bridge.h`. `game_pad_layout.c` maps libnx raw bits to them. `_Static_assert`s in `game_pad_nx.c` check every raw bit against libnx.
- **Layouts.** Pro controller, Joy-Con pair, and single Joy-Con held vertically or sideways. Sideways layouts rotate the face and D-pad rings by a quarter turn. This is an assumption, to be checked on hardware.
- **Android route.** `game_pad_android.c` converts the same state into Android keycodes and axes, the form Unity's Android input path reads. This is the route chosen in [ADR 0007](../../adr/0007-switch-input-route.md). Face buttons go by letter, because the game shows the letters of an Xbox pad: A confirms. Player 1 also reads the Joy-Cons attached to the console, which Horizon reports as a separate pad. Keycode constants come from the Android SDK values and are not checked against an NDK header.
- **C# side.** `IamFishSwitchPadState` mirrors the C struct. `IamFishSwitchPadSnapshot` and `IamFishSwitchStick` map it to button tests and -1..1 axes with a 0.15 deadzone. These are pure and tested. Nothing connects them to Rewired, because the ADR route does not use them. They stay available for a native-path fallback.

## Audio

Unity mixes the sound itself, see [Game audio](../game-audio/spec.md). The way to the speaker:

- `libunity.so` opens OpenSL ES first. The layer has no `libOpenSLES.so`, so Unity takes the Java class `org.fmod.FMODAudioDevice`.
- `switch/source/android/android_java_audio.c` imitates that class. Its thread asks FMOD for the format (`fmodGetInfo`) and then for one block after the other (`fmodProcess`).
- `android_audio_out_nx.c` hands each block to `audout`: three blocks, 48 kHz, stereo, 16 bits. Another rate is refused and logged.
- The log says `audio: 48000 Hz, ...` when the speaker opens and `audio: first sound` when a block is not silent.

There is no microphone. Not tested on a real console.

## Saves

- **ABI.** `iamfish_save_read`, `iamfish_save_write`, `iamfish_save_exists` and `iamfish_save_remove` take a file name only. They store under `IAMFISH_DATA_ROOT/saves/`. Names allow `[A-Za-z0-9._-]`, cannot start with a dot, cannot contain `..`, and are at most 48 characters.
- **Atomic commit.** Writes go to `NAME.tmp`. The existing final file moves to `NAME.bak`, the temp file is renamed to the final name, and then the backup is removed. A failed publish restores the backup. A load recovers the backup when the final file is missing. The rename never replaces an existing file.
- **Unity side.** `LocalPlatform.cs` calls `IAF.Switch.IamFishSwitchFiles` instead of `System.IO`. The facade uses the disk store unless `IAMFISH_SWITCH_SHIM` is defined, so non-Switch behaviour does not change. The installer applies the patch; see [Installer](#installer).

## Threads

Any thread that calls library code must call `iamfish_thread_attach()` first and `iamfish_thread_detach()` last, as set out in `switch/source/loader/thread_block.h`. The game module creates no threads yet. A future audio pump must follow this rule.

## Data packaging

`scripts/switch/package_data.py --apk APK [--obb OBB] --out DIR` writes the `sdmc:/switch/iamfish` tree.

- `lib/` gets the APK's `lib/arm64-v8a/*.so` files, except `libmain.so`, which the loader never loads. The loader loads `libunity.so` and `libil2cpp.so` from `lib/`, so the packager refuses an APK without them.
- `base.apk` and `obb/main.<code>.<package>.obb` stay whole, because Unity opens them as archives.
- `package.txt` holds the version and the build id of the APK. Unity accepts an OBB only with the matching id.
- Files over 4 GiB - 64 KiB are split into `NAME.partNNN` pieces. The Android layer reads them as one file ([split files](android-layer.md#waiting-and-system-files)).
- `manifest.json` lists each file with its size and SHA-256, and each piece too.
- Every archive entry is checked before writing: unsafe names, FAT-invalid characters, symlinks, duplicates, case collisions, Zip64 entries under 4 GiB, non-AArch64 libraries, corrupt entries and declared-size mismatch. The packager also checks free space (with a 5% margin), stages the output, and renames it into place only when every file succeeded. `--dry-run` writes only the report.
- The report goes to `outputs/package_data/<timestamp>.json`. Refusals also produce a report and exit code 2.

## Installer

`scripts/install_switch_runtime.py` follows the Android installer. `--check` is the default. `--apply` copies `scripts/switch_runtime/*.cs` into `Assets/Scripts/IAF.Switch/` with `.meta` files, and applies five exact-text patches to `LocalPlatform.cs`. It refuses to overwrite a file of the same name that lacks the marker. It exits 2 on a missing anchor. Run it after `scripts/prepare_unity_project.py`, which can regenerate `LocalPlatform.cs`. Tests run only on synthetic copies in temp folders.

The C# files are compiled by the harness with `csc -langversion:8.0` and warnings as errors. They have not been compiled inside Unity: the Gate A/B compile has not been run on the patched project.

## Build and test

```bash
python3 tools/build_switch.py                       # build/switch/iamfish.nro
python3 tools/build_switch.py --sd                  # .nro and last Android build into the SD card folder
python3 tools/build_switch.py --all                 # Unity build, .nro and SD card folder
python3 tools/check_all.py                          # static checks; also runs test_switch* files
.venv/bin/python -m unittest tests.test_switch_game_host tests.test_switch_game_csharp \
    tests.test_switch_game_installer tests.test_switch_data_package -v
.venv/bin/python scripts/install_switch_runtime.py --check   # reads generated/unity_project only
```

The host test builds with plain gcc and again with ASan and UBSan. The C# test skips when `dotnet` or the reference pack is missing.

## Verified, assumed, missing

**Verified in this repo:** the host tests above pass; the Horizon glue and the loader compile and link with no warnings; `check_all.py` passes; the installer and packager pass their synthetic tests, including installer order independence.

**Assumed, to check on hardware:** the GL limits and extension list (derived from source, see above); the sideways pad layouts; the Android keycode values; `IAMFISH_SWITCH_SHIM` being defined by the Switch build (nothing sets it yet).

**Missing:** the Rewired wiring (not needed by the chosen route); Unity compile of the patched `LocalPlatform.cs`; any run on a console; swimming with the sticks in a level.

## Contract requests

- Build script: define `IAMFISH_SWITCH_SHIM` for Switch builds of the C# side.
- Loader: already calls `iamfish_game_init` and resolves through `iamfish_game_exports`. Nothing further requested.
