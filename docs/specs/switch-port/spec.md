# Spec: Nintendo Switch Foundation

- **Status**: `approved`. On 2026-12-28 the user gave full freedom over the Linux, Android and Switch editions.
- **Related**: [Plan](plan.md), [ADR 0003](../../adr/0003-cross-platform-bridge-and-urp-egl-strategy.md), [Android runtime readiness](../unity-extraction-android/android-runtime-readiness.md), [GLES3 readiness](../hdrp-urp-visual-remediation/gles3-readiness.md)

## Goal
A homebrew `.nro` that loads the game's own Android ARM64 libraries (`libunity.so`, `libil2cpp.so`) on Horizon OS and runs the same content as the Android build.

## Requirements
1. The `.nro` builds in Docker with one command and does not need the APK to build. One option more (`--all`) makes the Android build and the SD card folder too.
2. The loader maps, relocates and links ARM64 ELF libraries, runs their initializers and reports every unresolved symbol by name.
3. Every symbol `libunity.so` imports has an implementation, or a named stub that logs its first call. A static gate counts the missing ones.
4. A small JNI table serves only the calls Unity makes. This corrects ADR 0003, which expected to avoid JNI.
5. Graphics use GLES3 through `switch-mesa`. Input comes from `padUpdate`, audio goes to `audren` or `audout`, and saves go to `sdmc:/switch/iamfish/saves/`.
6. Game data is read from `sdmc:/switch/iamfish/`. No file exceeds the FAT32 limit of 4 GiB. The APK and the OBB stay as archives, because Unity opens them that way.
7. The log goes to `sdmc:/switch/iamfish/iamfish.log`.

## Acceptance of the foundation
- `.nro` builds with no warnings in our sources.
- The loader passes host tests on synthetic ELF files, and links the real `libunity.so` from the local Unity editor with a symbol report.
- Each module has host tests for what does not need Horizon.
- The state is written down as verified, assumed or missing. Building is not the same as booting.

## Edge cases
Missing or truncated library, wrong architecture, unsupported relocation, missing data folder, applet mode with little memory, controller disconnected, full SD card.

## Out of scope
- Performance tuning and touch controls.
- Anything that needs the licensed Nintendo SDK, console keys, firmware or a protection bypass. The user provides their own game files.
- Committing or shipping game or Unity binaries.
