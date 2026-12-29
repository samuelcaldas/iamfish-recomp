# ADR 0007: Switch input route

- Status: Accepted on 2026-12-28. The bridge is built (`android_java_input.c`) and tested on the host. In the emulator (2026-12-29) the pad opens the save screen and a new game from the main menu.
- Date: 2026-12-28
- Context: [Game services](../specs/switch-port/game-services.md#input), [ADR 0003](0003-cross-platform-bridge-and-urp-egl-strategy.md)

## Context

The Switch build has to get pad input into the Unity player that is built for Android. Three routes were examined, using the game files and the Unity libraries from the Android build.

1. **Rewired custom platform.** Rewired's `ReInput` dispatches to custom platforms only for XboxOne, PS4, Ouya and a few others. `CustomInputManager` is internal. Rewired has a Nintendo Switch map, but its plugin comes from the licensed Nintendo SDK, which is not available. The game files contain no Joy-Con, Pro Controller or custom-controller strings, so the data for a custom controller is missing too. A custom platform would need code that Rewired hides or that the project cannot use.
2. **Native pad path.** The C# side reads `iamfish_pad_read` directly and feeds Rewired a custom controller. `CustomController` has public setters, but its constructor is internal and it needs data the game does not have. This route also means maintaining a second, non-Android input path.
3. **Android input bridge.** Unity's Android path reads gamepad events from the Java side (keycodes and axes). The Switch build converts the pad state into the same keycodes and axes (`game_pad_android.c`) and passes them to the Android layer. `libunity.so` imports no `AInputQueue`, `AInputEvent` or `AMotionEvent` functions, so the Android input path is reached through the Java layer.

## Decision

Use route 3. The Switch build converts pad state into Android gamepad keycodes and axes, and the Android layer delivers them as Java `InputEvent` objects. Rewired keeps its default Android path (`UnityInput`, the REWIRED_PATCH from the Android installer), so the Unity side changes nothing.

Keep the C# pad snapshot (`scripts/switch_runtime/`) as a fallback for the native route. It is not wired to Rewired.

## Consequences

- The Android layer has to build Java `InputEvent` objects from the converted state, a cross-module dependency. It is the main risk.
- Keycode and axis constants come from the Android SDK, not an NDK header. They are checked by the game-services host test only against themselves.
- ADR 0003 expected to avoid JNI. The Switch spec already corrects that with a small JNI table, and input uses it.
- If the Android layer cannot build the events, route 2 is the fallback. Route 1 is not viable without changes to Rewired.

## Evidence

- Rewired dispatch: `generated/unity_project/Assets/Scripts/` (`Rewired_Core/Rewired/ReInput.cs`, around lines 20720 to 20990), read only.
- `CustomInputManager` is internal; `CustomController` has an internal constructor (same files).
- Rewired's NintendoSwitch plugin lives in the `Rewired_NintendoSwitch` assembly, from the licensed SDK.
- No Nintendo, Joy-Con, Pro Controller or custom-controller strings in `original/I Am Fish/IAmFish_Data/globalgamemanagers.assets` or `level0`.
- `libunity.so` (Android IL2CPP, read only): imports ALooper and ANativeWindow functions, no AInputQueue or AInputEvent functions, and reaches Java input through JNI method names.
