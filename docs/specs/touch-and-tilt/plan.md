# Plan: Touch, Tilt and Threads

Implements the [spec](spec.md).

1. **Drawing thread.** `IamFishAndroidBuild.cs` turns multithreaded rendering on; the speed probe logs `SystemInfo.renderingThreadingMode`. On Switch, `android_thread_cores.[ch]` picks the core of a thread from the name that Unity gives it.
2. **Touch and tilt in C#.** `scripts/touch_controls/runtime/`: `TouchInputSystem` wraps the game's `RewiredInputSystem` and merges the result into the one `InputStates` that the whole game reads. `scripts/install_touch_controls.py` copies it and changes the one line of `PlayerInputService.Initialise`.
3. **Touch on Switch.** libnx touch points become Android `MotionEvent`s from a second device with the touch screen source, one event for each finger that lands or leaves.
4. **Tilt on Switch.** The layer answers the `ASensor` functions that `libunity.so` imports, with the console's six-axis sensor in Android's units and axes.
5. **Checks.** Host tests for event and axis conversion, Android emulator from cold start to swimming with touches only, Switch emulator with touches, and the controller tests again on both.
