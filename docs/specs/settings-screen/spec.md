# Settings Screen on Android and Switch

Status: approved. Asked by the user on 2026-12-29: "Lembre de ajustar a tela de settings do jogo para os novos contextos". Extended by the user on 2026-12-31: the video settings of the menu must really work, and phones start at 30 frames per second; and that the Switch starts with everything low, half resolution and no shadows, all adjustable in the menu, with an alternative for the docked mode. Related: [touch and tilt](../touch-and-tilt/spec.md), [graphics settings on Linux](../urp-graphics-settings-and-textures.md), [plan](plan.md).

## What must be true
1. Android and Switch show no option of a computer: no keyboard keys, mouse sensitivity, window mode, monitor, or vertical sync.
2. **Video** has quality (how early objects become simpler; the start values differ by device, see 16), texture quality, frame rate (30 at first; a phone kept at 60 got hot and slowed down after about 3 minutes), resolution (100, 85, 70 or 50 % of the screen; menus and text stay sharp) shadow quality (off, low, medium, high) and anti-aliasing (off at first, or on). Each one has a measured effect, see [video options](#video-options).
3. **Controls** starts with a touch section: touch sensitivity, tilt steering on or off, tilt sensitivity. The buttons of the controller follow. The two tilt rows are absent without an accelerometer. With no controller connected, the list shows the standard buttons.
4. The tilt switch here and the tilt button on the screen are the same setting. A change works at once, without a restart.
5. Touch sensitivity does not depend on the sensitivity of the controller.
6. In every menu the cross moves the selection like the left stick. On Switch the first press of a controller already counts.
7. Every row can be reached and changed with a controller and with a finger. A list longer than the screen scrolls with the finger.
8. Settings survive a restart. Only options that the player changed are stored, so that a better default reaches everyone else.
9. The new texts exist in the 11 languages of the game, only with characters that the language already uses.
10. Linux shows the same options as before.

11. A video option works as soon as it is changed. On Android and Switch there is no button to apply and no question that takes the change back after 15 seconds: none of these options can make the screen unreadable. Linux keeps both, because it can choose a window mode that the screen cannot show.
   The lowest resolution is 50 %, and menus and text stay sharp at every value, so the way back is always readable.
12. The first start of the version with this change sets a stored frame rate aside, once, and starts at 30. The earlier screen stored a rate also when the player took a change back, so a stored 60 may be no choice. The old value stays in the settings file as `iamfish.handheld.earlierFrameRate` (0: none was stored). A rate chosen after that is kept. All other stored options stay as they are.
13. An option that has no effect on a device is not shown there. "Effect" means a measured difference between two of its choices in a scene that uses it, not in every scene.
14. The frame rates offered are those the display can show differently: 30 and 60, 90 on a 90 Hz display, 120 from 120 Hz up. The screen always shows the rate in use. A stored rate that this display cannot show stays stored, and the next lower one is used.
15. Anti-aliasing reaches every camera that draws the game, also one that a cutscene or level brings later, and works at every resolution.
16. The start values depend on the device. The player can change each option, and a stored choice is kept. For the Switch in the hand the user decided them on 2026-12-31, after the [measurements on the console](../switch-performance/spec.md#package-g-on-the-console).

   | | Phone | Switch in the hand, phone with 4 GB or less | Switch in the dock |
   |---|---|---|---|
   | Resolution | 100 % | 50 % (640x360) | 50 % (960x540) |
   | Quality | medium | low | medium |
   | Textures | high | low | medium |
   | Shadows | high | off | off |
   | Anti-aliasing | off | off | off |
   | Frame rate | 30 | 30 | 30 |

17. The dock keeps its own choices, apart from those made in the hand. The mode is the one in which the game starts, because the size of the picture is set then; a change of mode while it runs counts from the next start. A phone with little memory starts like the Switch in the hand, because the game ended there while level 1 loaded (Moto G30, 2026-12-31).
   The values for the dock are a first estimate, not yet measured on a console.

## Video options
State on 2026-12-31, read from the code. "Before" is what the player found: a change waited for the Y button, and then a question took it back after 15 seconds without an answer.

| Row | Android and Switch before | Now | What proves it |
|---|---|---|---|
| Quality | worked after Y and the question | at once | triangles drawn |
| Texture quality | same | at once | memory of textures, picture |
| Frame rate | no effect: the project turns vertical sync on, and Unity then ignores the limit (measured on 2026-12-31 in the Switch emulator: 60 with a limit of 30, 29.8 without vertical sync) | at once; 30 at first | frames per second |
| Resolution | same | at once | picture |
| Shadow quality | same | at once | shadow casters drawn |
| Anti-aliasing | not shown | at once (FXAA); the pipeline's last pass is corrected, [below](#anti-aliasing-at-a-reduced-resolution) | picture |
| Vertical sync, window mode, monitor | not shown | not shown | |
| Fog, ambient occlusion, reflections (SSR), stop NaN | not shown, they need the original renderer | not shown | |

The rows keep the order of the original screen: texture quality, quality, frame rate, resolution, anti-aliasing, shadow quality. The controller follows it and skips hidden rows.

Acceptance, on both emulators: change a value, see its effect at once, wait more than 15 seconds, leave the screen, restart, and find the value and its effect again. Resolution is checked with and without anti-aliasing, and the menu text stays sharp.

### Anti-aliasing at a reduced resolution
Unity's last pass smooths edges and enlarges the picture at once, deciding for each pixel of the screen. Seen on 2026-12-31 in the Switch emulator at 50 %: blocks at the edges, worse than without anti-aliasing. Two corrections were tried and did not work: interpolated reads in the shader (package F: still blocks, because OpenGL ES ignores the sampler a shader names) and also a bilinear filter on the picture (a changed copy of F: no blocks, but dotted edges).

The order is the cause. `scripts/install_smooth_edges.py` embeds the universal render pipeline package so that the small picture is smoothed first and then enlarged, at the cost of one more pass in the small size, only with both options in use. `scripts/urp_diagnostics/simulate_edges.py` compares the orders on a capture; it reproduces both failures, and shows clean edges for this one. Every Android build runs the change. Seen on 2026-12-31 in package G, at 50 %, on both emulators: clean edges.

### Proof
Package G, 2026-12-31, main menu, by the controller on the Switch emulator and by touch on the Android emulator:

| | Switch emulator | Android emulator |
|---|---|---|
| Frame rate 30 / 60 | about 29 / 55 to 58 | not measurable, the emulator draws about 4 frames per second |
| Resolution 50 %, with and without anti-aliasing | clean | clean with it |
| Shadows off | casters 36 to 0 | not tried |
| Quality low / medium / high, level 1, on the roof, changed in the pause menu | 1,390 / 1,480 / 1,530 draws; 3.40 / 3.44 / 3.76 million triangles. Inside the shop there is no difference | not tried |
| Values after a restart | all six (package E) | resolution, anti-aliasing |
| Old stored 60 becomes 30 | yes (package D) | starts at 30 |

Not proved: a phone or a console, and texture quality by memory or picture.

### Review
Reviewed by Codex on 2026-12-31, read only: 2 blockers, 7 important, 2 minor. Points 13 to 16, the order and the acceptance answer them. Not taken: a button that restores the defaults, because the original screen has none.

## Out of scope
Number of extra lights (the levels need them to look right). Rebinding controller buttons, automatic quality, a change between dock and hand without a new start.
