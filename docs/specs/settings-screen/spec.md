# Settings Screen on Android and Switch

Status: approved. Asked by the user on 2026-12-29: "Lembre de ajustar a tela de settings do jogo para os novos contextos". Related: [touch and tilt](../touch-and-tilt/spec.md), [graphics settings on Linux](../urp-graphics-settings-and-textures.md), [plan](plan.md).

## What must be true
1. Android and Switch show no option of a computer: no keyboard keys, mouse sensitivity, window mode, monitor, or vertical sync.
2. **Video** has quality (how early objects become simpler; medium at first), texture quality, frame rate (30 at first on Switch, 60 on Android), resolution (100, 85, 70 or 50 % of the screen; menus and text stay sharp) and shadow quality (off, low, medium, high). Each one changes the picture.
3. **Controls** starts with a touch section: touch sensitivity, tilt steering on or off, tilt sensitivity. The buttons of the controller follow. The two tilt rows are absent without an accelerometer. With no controller connected, the list shows the standard buttons.
4. The tilt switch here and the tilt button on the screen are the same setting. A change works at once, without a restart.
5. Touch sensitivity does not depend on the sensitivity of the controller.
6. In every menu the cross moves the selection like the left stick. On Switch the first press of a controller already counts.
7. Every row can be reached and changed with a controller and with a finger. A list longer than the screen scrolls with the finger.
8. Settings survive a restart. Only options that the player changed are stored, so that a better default reaches everyone else.
9. The new texts exist in the 11 languages of the game, only with characters that the language already uses.
10. Linux shows the same options as before.

## Out of scope
Rebinding controller buttons, automatic quality, separate settings for docked and handheld.
