# Button labels on Switch

Part of the [Nintendo Switch Foundation](spec.md). The game's own labels are those of an Xbox controller.

## What must be true

- On the console every label names a button that its controller has: ZL, ZR, L, R, + and -.
- A, B, X and Y stay. The layer sends each button by its letter, not by its place, so the letters on screen match the letters under the thumb. A confirms and B goes back.
- The Linux and Android editions keep the original labels.
- No picture carries a logo or a brand.

## How

| Original | Switch |
|---|---|
| LT, RT (picture, text, settings screen) | ZL, ZR |
| LB, RB | L, R |
| Menu button, View button | +, - |
| Controller picture with a logo | Controller picture without one |

- `scripts/switch_labels/SwitchLabels.cs` replaces pictures and texts after each scene loads, prefabs included. It changes the translated button names before any label reads them. It runs when the device says that Nintendo made it, or with the argument `-iamfish-switch-labels` on any edition, and logs `[iamfish-labels]`.
- `scripts/switch_labels/pictures/` holds six pictures made for this project.
- `python3 scripts/install_switch_labels.py [--check | --apply]` puts both into the project. The Android build runs it.

## Out of scope

The large controller drawing of the controls screen has no logo and stays. Its shape is not that of a Switch controller.
