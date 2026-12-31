# Settings Screen on Android and Switch: Plan

[Spec](spec.md). Everything is put into the project by `scripts/install_device_settings.py`; every Android build runs it and Switch gets it from the Android package.

- `scripts/settings_screen/runtime/HandheldGraphicsSettings.cs`: the video options. Resolution and shadows write to the URP asset, because URP ignores the shadow values of `QualitySettings`. The defaults are in one place in this file.
- `scripts/settings_screen/runtime/FrameRates.cs`: which frame rates a display can show; tested without Unity by `tests/settings_screen/Checks.cs`.
- `scripts/settings_screen/runtime/HandheldRows.cs`: which rows of the original screen stay, and the touch section, made from copies of original rows.
- `scripts/settings_screen/runtime/PanelRows.cs`: after a page opens, links the rows that are really visible, so a controller does not stop at a hidden row, and measures the page again. Also used on Linux.
- `scripts/settings_screen/runtime/MenuCross.cs`: the cross of the controller in menus.
- `scripts/settings_screen/runtime/TouchScroll.cs`: scrolling with a finger.
- `scripts/settings_screen/phrases.json`: the new texts. The installer adds them to the localization files; `HandheldPhrases.cs` reads them from there, because the first scene holds an older copy of those files.
- `scripts/settings_screen/runtime/StandardButtons.cs`: the button list while no controller is connected.
- `scripts/touch_controls/runtime/TouchSettings.cs`: the touch and tilt settings, read by the controls in every frame.

See the screen on Linux with `-iamfish-handheld-settings`.

## Checks
`python3 scripts/check_settings_compile.py` compiles the screen in seconds, without the editor. `tests/test_install_device_settings.py` (patches, texts, characters) and `tests/test_touch_controls.py` (tilt sensitivity). On both emulators: all three pages by controller and by touch, then the acceptance of the spec for each video option.
